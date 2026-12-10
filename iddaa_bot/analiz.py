"""Ana analiz: bütün pazarları modele bağlar, çapraz karşılaştırır, anomali ve tahmin üretir."""
import math
import re
import unicodedata
from collections import defaultdict

import numpy as np
from scipy.optimize import minimize, least_squares

from . import pazarlar as P
from .model import GOL, KORNER, gol_olasiliklari, korner_olasiliklari, marj_ayikla

OYUNCU_ST = {12: "gol", 3: "ilk", 942: "2+", 789: "hat", 788: "iki_yari", 859: "gol_veya_asist",
             798: "gol_ve_asist", 797: "asist", 889: "cifte"}
LADDER_ST = {912: "Şut", 913: "İsabetli şut", 914: "Faul", 915: "Ofsayt", 917: "Taç", 918: "Kale vuruşu",
             890: "Kaleci kurtarışı"}
ATLANAN_NEDEN = {
    718: "46 seçenekli İY/MS skor pazarının sonuç sırası bültende yok",
    11: "Fark pazarının sonuç sırası bültende yok",
    866: "Sonuç sırası bültende yok",
    802: "Penaltı: başka pazarla bağlantısı yok",
}


def _acik(o):
    return o > 1.0001


class Satir:
    """Tek bir bahis seçeneği."""
    __slots__ = ("pazar", "st", "sov", "ad", "oran", "sonuc", "tam", "p_adil", "p_model", "grup", "iddaa_oran", "p_tum")

    def __init__(self, pazar, st, sov, ad, oran, sonuc):
        self.pazar, self.st, self.sov, self.ad, self.oran, self.sonuc = pazar, st, sov, ad, oran, sonuc
        self.tam = False
        self.p_adil = None
        self.p_model = None
        self.grup = None
        self.iddaa_oran = None
        self.p_tum = None


def analiz_et(mac):
    ev, dep = mac["ev"], mac["dep"]
    gol_pz, korner_pz, aralik_pz, tek_secenek, oyuncu_pz, ladder_pz, atlanan = [], [], [], [], [], [], []

    for pz in mac["pazarlar"]:
        st, sov, ors = pz["st"], pz["sov"], pz["oranlar"]
        adlar = [o["ad"] for o in ors]
        n = len(ors)
        if st in OYUNCU_ST:
            oyuncu_pz.append(pz)
            continue
        if st in LADDER_ST:
            ladder_pz.append(pz)
            continue
        if st in P.KORNER_ARALIK_ST and n == 3:
            aralik_pz.append(pz)
            continue
        if st == 937 or st == 830:
            for o in ors:
                if not _acik(o["oran"]) or not o["ad"]:
                    continue
                s = P.kombo_sonucu(o["ad"], ev, dep) if st == 937 else P.ozel_sonucu(o["ad"])
                if s:
                    tek_secenek.append(Satir(pz["ad"], st, sov, s["ad"], o["oran"], s))
            continue
        sonuclar = P.gol_pazari(st, sov, n, adlar)
        hedef = gol_pz
        if sonuclar is None:
            sonuclar = P.korner_pazari(st, sov, n, adlar)
            hedef = korner_pz
        if sonuclar is None:
            atlanan.append((pz["ad"], ATLANAN_NEDEN.get(st, "Modelle bağlantısı kurulamadı")))
            continue
        satirlar = [Satir(pz["ad"], st, sov, s["ad"], o["oran"], s) for s, o in zip(sonuclar, ors)]
        for s, o in zip(satirlar, ors):
            s.iddaa_oran = mac["iddaa_oranlari"].get((st, sov, o["n"]))
        hedef.append(satirlar)

    # --- tam pazarlarda kâr payı ayıklama
    marjlar = []
    for grp in gol_pz + korner_pz:
        if all(_acik(s.oran) for s in grp):
            fair = marj_ayikla([s.oran for s in grp])
            for s, p in zip(grp, fair):
                s.tam, s.p_adil = True, float(p)
            marjlar.append(sum(1 / s.oran for s in grp))
    tipik_marj = float(np.median(marjlar)) if marjlar else 1.1

    def ctx_kor(x):
        me, md, f, k = x
        return {"pk": korner_olasiliklari(me, md, f, k), "kp": (me, md, f, k), "pg": None, "gp": None}

    # --- gol modeli
    def ctx_gol(x):
        le, ld, f, rho = x
        return {"pg": gol_olasiliklari(le, ld, f, rho), "gp": (le, ld, f, rho), "pk": None, "kp": None}

    def kayip(grps, ctxf, haric=None):
        sec = [s for g in grps if g[0].tam and g is not haric for s in g]
        maskeli = [s for s in sec if s.sonuc.get("maske") is not None]
        digerleri = [s for s in sec if s.sonuc.get("maske") is None]
        M = np.stack([s.sonuc["maske"] for s in maskeli]).astype(np.float64) if maskeli else None
        w = np.array([s.p_adil for s in maskeli])
        sabit = float(np.sum(w * np.log(np.maximum(w, 1e-9)))) if maskeli else 0.0
        anahtar = "pg" if ctxf is ctx_gol else "pk"

        def L(x):
            ctx = ctxf(x)
            t = sabit
            if M is not None:
                t -= float(np.sum(w * np.log(np.maximum(M @ ctx[anahtar], 1e-9))))
            for s in digerleri:
                pm = max(s.sonuc["fn"](ctx), 1e-9)
                t += s.p_adil * math.log(max(s.p_adil, 1e-9) / pm)
            return t
        return L

    gp = None
    if any(g[0].tam for g in gol_pz):
        r = minimize(kayip(gol_pz, ctx_gol), x0=[1.5, 1.1, 0.45, 0.0], method="L-BFGS-B",
                     bounds=[(0.05, 6), (0.05, 6), (0.3, 0.6), (-0.25, 0.25)])
        gp = tuple(float(v) for v in r.x)

    kp = None
    if any(g[0].tam for g in korner_pz):
        r = minimize(kayip(korner_pz, ctx_kor), x0=[5.0, 4.0, 0.47, 15.0], method="L-BFGS-B",
                     bounds=[(0.5, 14), (0.5, 14), (0.3, 0.6), (2, 200)])
        kp = tuple(float(v) for v in r.x)

    ctx = {"pg": gol_olasiliklari(*gp) if gp else None, "gp": gp,
           "pk": korner_olasiliklari(*kp) if kp else None, "kp": kp}

    # --- korner aralık pazarlarının sınırlarını modelden çıkar
    for pz in aralik_pz:
        ors = [o["oran"] for o in pz["oranlar"]]
        if kp is None or not all(_acik(o) for o in ors):
            atlanan.append((pz["ad"], "Korner modeli/oranlar eksik"))
            continue
        fair = marj_ayikla(ors)
        en = None
        for a in range(0, 13):
            for b in range(a + 1, 13):
                ss = P.korner_aralik(pz["st"], a, b)
                e = sum((s["fn"](ctx) - p) ** 2 for s, p in zip(ss, fair))
                if en is None or e < en[0]:
                    en = (e, ss)
        satirlar = [Satir(pz["ad"] + " (aralık modelden çıkarıldı)", pz["st"], pz["sov"], s["ad"], o, s)
                    for s, o in zip(en[1], ors)]
        for s, p in zip(satirlar, fair):
            s.tam, s.p_adil = True, float(p)
        marjlar.append(sum(1 / o for o in ors))
        korner_pz.append(satirlar)

    tum = [s for g in gol_pz + korner_pz for s in g] + tek_secenek
    for s in tum:
        u = s.sonuc["uzay"]
        try:
            if (u == "gol" and gp is None) or (u == "korner" and kp is None):
                continue
            s.p_model = s.sonuc["fn"](ctx)
        except TypeError:
            s.p_model = None  # ilgili model yok
        if s.p_adil is None and _acik(s.oran):
            s.p_adil = min(0.999, (1 / s.oran) / tipik_marj)

    # --- her pazarı, o pazar HARİÇ diğer bütün pazarlardan yeniden fiyatla (kendi oranı kendi değerini etkilemesin)
    for s in tum:
        s.p_tum = s.p_model
    for grps, ctxf, par, sinir in ((gol_pz, ctx_gol, gp, [(0.05, 6), (0.05, 6), (0.3, 0.6), (-0.25, 0.25)]),
                                   (korner_pz, ctx_kor, kp, [(0.5, 14), (0.5, 14), (0.3, 0.6), (2, 200)])):
        if par is None:
            continue
        for grp in grps:
            if not grp[0].tam or grp[0].p_model is None:
                continue
            r = minimize(kayip(grps, ctxf, haric=grp), x0=list(par), method="L-BFGS-B", bounds=sinir)
            c2 = ctxf(r.x)
            c2 = {**ctx, "pg": c2["pg"] if c2["pg"] is not None else ctx["pg"], "gp": c2["gp"] or ctx["gp"],
                  "pk": c2["pk"] if c2["pk"] is not None else ctx["pk"], "kp": c2["kp"] or ctx["kp"]}
            for s in grp:
                s.p_model = s.sonuc["fn"](c2)

    # --- pazar bazında uyumsuzluk
    pazar_uyum = []
    for grp in gol_pz + korner_pz:
        if not grp[0].tam or grp[0].p_model is None:
            continue
        kl = sum(s.p_adil * math.log(max(s.p_adil, 1e-9) / max(s.p_model, 1e-9)) for s in grp)
        pazar_uyum.append((grp[0].pazar, kl, sum(1 / s.oran for s in grp)))
    pazar_uyum.sort(key=lambda x: -x[1])

    # --- aynı olay / ters olay
    ayni, ters, en_iyi = _olay_eslestir(tum, ctx)

    # --- tam pazarların en iyi fiyatlarla toplamı (çapraz dutch/arbitraj)
    dutch = []
    for grp in gol_pz + korner_pz:
        if not all(_acik(s.oran) for s in grp):
            continue
        en_iyi_oranlar = [en_iyi.get(id(s), (s.oran, s.pazar)) for s in grp]
        toplam = sum(1 / o for o, _ in en_iyi_oranlar)
        dutch.append((grp[0].pazar, toplam, [(s.ad, o, pz) for s, (o, pz) in zip(grp, en_iyi_oranlar)]))
    dutch.sort(key=lambda x: x[1])

    from .tarama import tara, oyuncu_mantik, barem_mantik
    kombinasyon = tara(tum, ctx)
    kombinasyon["oyuncu"] = oyuncu_mantik(oyuncu_pz)
    kombinasyon["barem"] = barem_mantik(ladder_pz)

    oyuncu = _oyuncu_analizi(oyuncu_pz, gp)
    ladder = [_ladder_analizi(pz, LADDER_ST[pz["st"]]) for pz in ladder_pz]
    ladder = [x for x in ladder if x]

    return {"kombinasyon": kombinasyon, "mac": mac, "gp": gp, "kp": kp, "ctx": ctx, "satirlar": tum, "gol_pz": gol_pz, "korner_pz": korner_pz,
            "tipik_marj": tipik_marj, "pazar_uyum": pazar_uyum, "ayni": ayni, "ters": ters, "dutch": dutch,
            "oyuncu": oyuncu, "ladder": ladder, "atlanan": atlanan}


def _olay_eslestir(satirlar, ctx):
    """Maske tabanlı seçenekleri olası durumlar üzerinden karşılaştırır."""
    imza = {}
    for s in satirlar:
        u = s.sonuc["uzay"]
        if u is None or s.p_model is None or not _acik(s.oran):
            continue
        p = ctx["pg"] if u == "gol" else ctx["pk"]
        onemli = p > 1e-6
        m = s.sonuc["maske"][onemli]
        imza[id(s)] = (u, m.tobytes(), (~m).tobytes(), s)
    gruplar = defaultdict(list)
    for u, b, nb, s in imza.values():
        gruplar[(u, b)].append(s)
    ayni, en_iyi = [], {}
    for (u, b), ss in gruplar.items():
        if len({(s.pazar, s.ad) for s in ss}) > 1:
            best = max(ss, key=lambda s: s.oran)
            for s in ss:
                en_iyi[id(s)] = (best.oran, best.pazar + " / " + best.ad)
            fark = max(s.oran for s in ss) / min(s.oran for s in ss) - 1
            ayni.append((fark, ss))
    ayni.sort(key=lambda x: -x[0])
    ters = []
    for (u, b), ss in gruplar.items():
        karsi = None
        for (u2, b2), ss2 in gruplar.items():
            if u2 == u and imza[id(ss2[0])][1] == imza[id(ss[0])][2]:
                karsi = ss2
                break
        if karsi:
            a = max(ss, key=lambda s: s.oran)
            k = max(karsi, key=lambda s: s.oran)
            if a.pazar == k.pazar and len(ss) == 1 and len(karsi) == 1:
                continue  # aynı pazarın kendi iki tarafı: bu zaten pazarın kâr payı
            ters.append((1 / a.oran + 1 / k.oran, a, k))
    tekil, gor = [], set()
    for t in sorted(ters, key=lambda x: x[0]):
        anahtar = frozenset([(t[1].pazar, t[1].ad), (t[2].pazar, t[2].ad)])
        if anahtar not in gor:
            gor.add(anahtar)
            tekil.append(t)
    return ayni, tekil, en_iyi


# ---------------------------------------------------------------- oyuncu pazarları
def _anahtar(ad):
    """'Ernest Muçi' ile 'Ernest Muci' aynı kişi sayılsın."""
    a = ad.replace("ı", "i").replace("İ", "I")
    a = unicodedata.normalize("NFKD", a)
    return "".join(c for c in a if not unicodedata.combining(c)).lower().strip()


def _oyuncu_analizi(pzs, gp):
    if not pzs or gp is None:
        return None
    lam_top = gp[0] + gp[1]
    f = gp[2]
    gozlem = []  # (tur, oyuncular, oran)
    gorunen = {}
    for pz in pzs:
        tur = OYUNCU_ST[pz["st"]]
        for o in pz["oranlar"]:
            ad = (o["ad"] or "").strip()
            if not _acik(o["oran"]) or not ad or ad == "-":
                continue
            ad = re.sub(r"\s+\d+\+$", "", ad)
            parca = [x.strip() for x in ad.split(" veya ")] if tur == "cifte" else [ad]
            if tur == "cifte" and len(parca) != 2:
                continue
            for x in parca:
                gorunen.setdefault(_anahtar(x), x)
            gozlem.append((tur, [_anahtar(x) for x in parca], o["oran"]))
    turler = sorted({g[0] for g in gozlem})
    oyuncular = sorted({p for g in gozlem if g[0] != "asist" for p in g[1]})
    asistli = sorted({p for g in gozlem if g[0] in ("asist", "gol_veya_asist", "gol_ve_asist") for p in g[1]})
    if "gol" not in turler or len(oyuncular) < 2:
        return None
    oi = {p: i for i, p in enumerate(oyuncular)}
    ai = {p: i for i, p in enumerate(asistli)}
    ti = {t: i for i, t in enumerate(turler)}
    no, na = len(oyuncular), len(asistli)

    def olas(tur, ps, mu, nu):
        m = mu[oi[ps[0]]]
        if tur == "gol":
            return 1 - math.exp(-m)
        if tur == "ilk":
            return m / lam_top * (1 - math.exp(-lam_top))
        if tur == "2+":
            return 1 - math.exp(-m) * (1 + m)
        if tur == "hat":
            return 1 - math.exp(-m) * (1 + m + m * m / 2)
        if tur == "iki_yari":
            return (1 - math.exp(-m * f)) * (1 - math.exp(-m * (1 - f)))
        if tur == "cifte":
            return 1 - math.exp(-(mu[oi[ps[0]]] + mu[oi[ps[1]]]))
        n = nu[ai[ps[0]]]
        if tur == "asist":
            return 1 - math.exp(-n)
        if tur == "gol_veya_asist":
            return 1 - math.exp(-(m + n))
        if tur == "gol_ve_asist":
            return (1 - math.exp(-m)) * (1 - math.exp(-n))

    nt = len(turler)

    def ayir(x):
        mu = np.exp(np.clip(x[:no], -8, 1.5))
        nu = np.exp(np.clip(x[no:no + na], -8, 1.5))
        c = x[no + na:no + na + nt]
        k = x[no + na + nt:]
        return mu, nu, c, k

    def p_imp(pm, tur, c, k):
        # kâr payı 'power' biçiminde: uzun oranlara daha fazla kâr payı yüklenir
        return math.exp(c[ti[tur]] + k[ti[tur]] * math.log(max(pm, 1e-9)))

    def res(x):
        mu, nu, c, k = ayir(x)
        r = []
        for tur, ps, o in gozlem:
            pm = olas(tur, ps, mu, nu)
            r.append(math.log(1 / o) - math.log(p_imp(pm, tur, c, k)))
        r.extend(0.3 * c)
        r.extend(2.0 * (k - 1))
        return r

    x0 = np.concatenate([np.full(no, math.log(0.25)), np.full(na, math.log(0.2)), np.full(nt, 0.1), np.full(nt, 1.0)])
    lo = np.concatenate([np.full(no + na, -8), np.full(nt, -1), np.full(nt, 0.5)])
    hi = np.concatenate([np.full(no + na, 1.5), np.full(nt, 1), np.full(nt, 1.5)])
    sol = least_squares(res, x0, bounds=(lo, hi))
    mu, nu, c, k = ayir(sol.x)
    sonuc = []
    for tur, ps, o in gozlem:
        pm = olas(tur, ps, mu, nu)
        tutarli = 1 / p_imp(pm, tur, c, k)
        sonuc.append({"tur": tur, "oyuncu": " veya ".join(gorunen[p] for p in ps), "oran": o, "p_model": pm,
                      "tutarli_oran": tutarli, "sapma": o / tutarli - 1})
    sonuc.sort(key=lambda x: -abs(x["sapma"]))
    gol_bek = sorted(((gorunen[p], float(mu[i])) for p, i in oi.items()), key=lambda x: -x[1])
    return {"sapmalar": sonuc, "gol_beklentisi": gol_bek}


# ---------------------------------------------------------------- istatistik baremleri
def _ladder_analizi(pz, isim):
    from scipy.stats import nbinom
    kayit = []
    for o in pz["oranlar"]:
        m = re.match(r"(.+?)\s+(\d+)\+$", (o["ad"] or "").strip())
        if m and _acik(o["oran"]):
            kayit.append((m.group(1), int(m.group(2)), o["oran"]))
    konular = []
    for k, _, _ in kayit:
        if k not in konular:
            konular.append(k)
    taraflar = [k for k in konular if k != "Toplam"]
    if not kayit or len(taraflar) > 2:
        return None
    N = 80

    def dagilim(mu, k):
        r = np.arange(N)
        return nbinom.pmf(r, k, k / (k + mu))

    def ust(p, n):
        return float(p[n:].sum())

    def model(x):
        mus = np.exp(x[:len(taraflar)])
        k = math.exp(x[len(taraflar)])
        marj = math.exp(x[len(taraflar) + 1])
        d = {t: dagilim(m, k) for t, m in zip(taraflar, mus)}
        if len(taraflar) == 2:
            d["Toplam"] = np.convolve(d[taraflar[0]], d[taraflar[1]])[:N]
        return d, marj

    def res(x):
        d, marj = model(x)
        r = []
        for k_, n, o in kayit:
            if k_ not in d:
                continue
            r.append(math.log(1 / o) - math.log(max(ust(d[k_], n), 1e-9) * marj))
        return r

    ort = [np.mean([n for k_, n, _ in kayit if k_ == t]) for t in taraflar]
    if not taraflar:
        return None
    x0 = np.array([math.log(max(m, 0.5)) for m in ort] + [math.log(20), 0.1])
    sol = least_squares(res, x0)
    d, marj = model(sol.x)
    satir = []
    for k_, n, o in kayit:
        if k_ not in d:
            continue
        pm = ust(d[k_], n)
        tutarli = 1 / (pm * marj)
        satir.append({"secenek": f"{k_} {n}+", "oran": o, "p_model": pm, "tutarli_oran": tutarli,
                      "sapma": o / tutarli - 1})
    bek = {t: float(np.exp(sol.x[i])) for i, t in enumerate(taraflar)}
    return {"pazar": isim, "satirlar": satir, "beklenen": bek}

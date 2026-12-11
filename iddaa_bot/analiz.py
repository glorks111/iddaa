"""Ana analiz: bütün pazarları modele bağlar, çapraz karşılaştırır, anomali ve tahmin üretir."""
import math
import re
import unicodedata
from collections import defaultdict

import numpy as np
from scipy.optimize import minimize, least_squares

from . import pazarlar as P
from .model import GOL, KORNER, KART, gol_olasiliklari, korner_olasiliklari, kart_olasiliklari, marj_ayikla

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
    gol_pz, korner_pz, kart_pz, aralik_pz, tek_secenek, oyuncu_pz, ladder_pz, atlanan = [], [], [], [], [], [], [], []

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
        for fonk, hedef in ((P.gol_pazari, gol_pz), (P.korner_pazari, korner_pz), (P.kart_pazari, kart_pz)):
            sonuclar = fonk(st, sov, n, adlar)
            if sonuclar is not None:
                break
        if sonuclar is None:
            atlanan.append((pz["ad"], ATLANAN_NEDEN.get(st, "Modelle bağlantısı kurulamadı")))
            continue
        satirlar = [Satir(pz["ad"], st, sov, s["ad"], o["oran"], s) for s, o in zip(sonuclar, ors)]
        for s, o in zip(satirlar, ors):
            s.iddaa_oran = mac["iddaa_oranlari"].get((st, sov, o["n"]))
        hedef.append(satirlar)

    # --- tam pazarlarda kâr payı ayıklama
    marjlar = []
    for grp in gol_pz + korner_pz + kart_pz:
        if all(_acik(s.oran) for s in grp):
            fair = marj_ayikla([s.oran for s in grp])
            for s, p in zip(grp, fair):
                s.tam, s.p_adil = True, float(p)
            marjlar.append(sum(1 / s.oran for s in grp))
    tipik_marj = float(np.median(marjlar)) if marjlar else 1.1

    # uzay: (olasılık anahtarı, parametre anahtarı, olasılık fonksiyonu, başlangıç, sınırlar)
    UZAY = {
        "gol": ("pg", "gp", gol_olasiliklari, [1.5, 1.1, 0.45, 0.0], [(0.05, 6), (0.05, 6), (0.3, 0.6), (-0.25, 0.25)]),
        "korner": ("pk", "kp", korner_olasiliklari, [5.0, 4.0, 0.47, 15.0], [(0.5, 14), (0.5, 14), (0.3, 0.6), (2, 200)]),
        "kart": ("pc", "cp", kart_olasiliklari, [2.0, 2.2, 0.4, 20.0], [(0.2, 7), (0.2, 7), (0.2, 0.6), (2, 200)]),
    }
    GRUP = {"gol": gol_pz, "korner": korner_pz, "kart": kart_pz}
    ctx = {"pg": None, "gp": None, "pk": None, "kp": None, "pc": None, "cp": None, "istat": {}}

    def ctx_uzay(uzay, x, taban):
        pa, ka, f, _, _ = UZAY[uzay]
        return {**taban, pa: f(*x), ka: tuple(float(v) for v in x)}

    def kayip(uzay, grps, taban, haric=None):
        sec = [s for g in grps if g[0].tam and g is not haric for s in g]
        maskeli = [s for s in sec if s.sonuc.get("maske") is not None]
        digerleri = [s for s in sec if s.sonuc.get("maske") is None]
        M, ters = _sikistir(np.stack([s.sonuc["maske"] for s in maskeli])) if maskeli else (None, None)
        w = np.array([s.p_adil for s in maskeli])
        sabit = float(np.sum(w * np.log(np.maximum(w, 1e-9)))) if maskeli else 0.0
        pa = UZAY[uzay][0]

        def L(x):
            c = ctx_uzay(uzay, x, taban)
            t = sabit
            if M is not None:
                t -= float(np.sum(w * np.log(np.maximum(M @ np.bincount(ters, c[pa], M.shape[1]), 1e-9))))
            for s in digerleri:
                pm = max(s.sonuc["fn"](c), 1e-9)
                t += s.p_adil * math.log(max(s.p_adil, 1e-9) / pm)
            return t
        return L

    for uzay, grps in GRUP.items():
        if any(g[0].tam for g in grps):
            pa, ka, f, x0, sinir = UZAY[uzay]
            r = minimize(kayip(uzay, grps, ctx), x0=x0, method="L-BFGS-B", bounds=sinir)
            ctx = ctx_uzay(uzay, r.x, ctx)
    gp, kp, cp = ctx["gp"], ctx["kp"], ctx["cp"]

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

    # --- istatistik baremleri (kombo bahislerdeki şut/isabetli şut bileşenleri için de kullanılır)
    ladder = []
    for pz in ladder_pz:
        # "İY ..." baremleri (ilk yarı) ayrı bir merdiven olarak analiz edilir
        iy = [o for o in pz["oranlar"] if (o["ad"] or "").startswith("İY ")]
        ms = [o for o in pz["oranlar"] if not (o["ad"] or "").startswith("İY ")]
        for parca, ek in ((ms, ""), (iy, " (İlk yarı)")):
            if not parca:
                continue
            if ek:
                parca = [{**o, "ad": o["ad"][3:]} for o in parca]
            L_ = _ladder_analizi({**pz, "oranlar": parca}, LADDER_ST[pz["st"]] + ek)
            if L_:
                ladder.append(L_)
    for L_ in ladder:
        if L_.get("dagilim"):
            ctx["istat"][L_["pazar"]] = L_["dagilim"]

    tum = [s for g in gol_pz + korner_pz + kart_pz for s in g] + tek_secenek
    for s in tum:
        try:
            s.p_model = s.sonuc["fn"](ctx)
        except (TypeError, KeyError):
            s.p_model = None  # ilgili model yok
        if s.p_adil is None and _acik(s.oran):
            s.p_adil = min(0.999, (1 / s.oran) / tipik_marj)

    # --- her pazarı, o pazar HARİÇ diğer bütün pazarlardan yeniden fiyatla (kendi oranı kendi değerini etkilemesin)
    for s in tum:
        s.p_tum = s.p_model
    for uzay, grps in GRUP.items():
        pa, ka, f, x0, sinir = UZAY[uzay]
        if ctx[ka] is None:
            continue
        adaylar = []
        for grp in grps:
            if not grp[0].tam or grp[0].p_model is None:
                continue
            digerleri = [g for g in grps if g[0].tam and g is not grp]
            if not digerleri:
                continue  # başka pazar yoksa karşılaştırma yapılamaz
            # bu pazar, takımlar arası dağılımı / yarı dağılımını bilen TEK pazarsa, onsuz model o bilgiyi kuramaz
            bilgi = _bilgi_turu(grp, uzay)
            if any(b and not any(_bilgi_turu(g, uzay)[i] for g in digerleri) for i, b in enumerate(bilgi)):
                continue
            adaylar.append(grp)
        if not adaylar:
            continue
        # Hızlı yol: her pazarı çıkarıp baştan uydurmak yerine, tam uyumun etrafında pazar başına
        # kayıp türevlerini bir kez hesaplayıp tek Newton adımıyla "o pazar olmasaydı" parametrelerini bul.
        tahmin = _loo_newton(uzay, grps, adaylar, ctx, UZAY, ctx_uzay) if LOO_HIZLI else {}
        for grp in adaylar:
            x2 = tahmin.get(id(grp))
            if x2 is None:
                r = minimize(kayip(uzay, grps, ctx, haric=grp), x0=list(ctx[ka]), method="L-BFGS-B", bounds=sinir)
                x2 = r.x
            c2 = ctx_uzay(uzay, x2, ctx)
            for s in grp:
                s.p_model = s.sonuc["fn"](c2)

    # --- pazar bazında uyumsuzluk
    pazar_uyum = []
    for grp in gol_pz + korner_pz + kart_pz:
        if not grp[0].tam or grp[0].p_model is None:
            continue
        kl = sum(s.p_adil * math.log(max(s.p_adil, 1e-9) / max(s.p_model, 1e-9)) for s in grp)
        pazar_uyum.append((grp[0].pazar, kl, sum(1 / s.oran for s in grp)))
    pazar_uyum.sort(key=lambda x: -x[1])

    # --- aynı olay / ters olay
    ayni, ters, en_iyi = _olay_eslestir(tum, ctx)

    # --- tam pazarların en iyi fiyatlarla toplamı (çapraz dutch/arbitraj)
    dutch = []
    for grp in gol_pz + korner_pz + kart_pz:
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

    # takım analizi (form, puan durumu, rekabet geçmişi, korner) — tahmini değiştirmez, ikinci görüş/uyum kontrolü
    takim_analizi = None
    try:
        from . import takim as TK
        from . import veri as V
        takim_analizi = TK.analiz(V.takim_verisi(mac["no"]), ev, dep)
    except Exception:  # noqa: BLE001
        takim_analizi = None

    return {"kombinasyon": kombinasyon, "mac": mac, "gp": gp, "kp": kp, "cp": cp, "ctx": ctx, "satirlar": tum,
            "takim": takim_analizi,
            "gol_pz": gol_pz, "korner_pz": korner_pz, "kart_pz": kart_pz,
            "tipik_marj": tipik_marj, "pazar_uyum": pazar_uyum, "ayni": ayni, "ters": ters, "dutch": dutch, "en_iyi": en_iyi,
            "oyuncu": oyuncu, "ladder": ladder, "atlanan": atlanan}


_BILGI_ON = {}


LOO_HIZLI = True


def _sikistir(maskeler):
    """Maske matrisinin aynı sütunlarını (pazarların hiçbirinin ayırt etmediği ızgara durumlarını)
    birleştirir: M @ p  ==  M_kisa @ bincount(ters, p). Korner ızgarasında ~38 bin -> birkaç bin sütun."""
    B = np.ascontiguousarray(np.packbits(np.asarray(maskeler, bool), axis=0).T)
    anahtar = B.view(np.dtype((np.void, B.shape[1]))).ravel()
    _, ilk, ters = np.unique(anahtar, return_index=True, return_inverse=True)
    return np.asarray(maskeler, np.float64)[:, ilk], ters.ravel()


def _loo_newton(uzay, grps, adaylar, ctx, UZAY, ctx_uzay):
    """Her aday pazar için 'o pazar hariç' parametre tahmini: x_g = x* + H_(-g)^-1 · ∇L_g(x*) (sınırdaki
    parametreler sabit tutulur). Pazar başına kayıplar tek bir olasılık ızgarasından vektörel hesaplanır."""
    pa, ka, f, _, sinir = UZAY[uzay]
    xs = np.array(ctx[ka], float)
    tam = [g for g in grps if g[0].tam]
    gi = {id(g): i for i, g in enumerate(tam)}
    maskeli, maske_grup, w, digerleri = [], [], [], []
    for i, g in enumerate(tam):
        for s in g:
            if s.sonuc.get("maske") is not None:
                maskeli.append(s.sonuc["maske"])
                maske_grup.append(i)
                w.append(s.p_adil)
            else:
                digerleri.append((i, s))
    M, ters = _sikistir(np.stack(maskeli)) if maskeli else (None, None)
    w = np.array(w)
    maske_grup = np.array(maske_grup, int)

    def kayiplar(x):
        c = ctx_uzay(uzay, x, ctx)
        out = np.zeros(len(tam))
        if M is not None:
            q = np.maximum(M @ np.bincount(ters, c[pa], M.shape[1]), 1e-12)
            np.add.at(out, maske_grup, w * np.log(np.maximum(w, 1e-12) / q))
        for i, s in digerleri:
            pm = max(s.sonuc["fn"](c), 1e-12)
            out[i] += s.p_adil * math.log(max(s.p_adil, 1e-12) / pm)
        return out

    lo = np.array([b[0] for b in sinir], float)
    hi = np.array([b[1] for b in sinir], float)
    h = 1e-3 * np.maximum(np.abs(xs), 0.1)
    serbest = [i for i in range(len(xs)) if xs[i] - 2 * h[i] > lo[i] and xs[i] + 2 * h[i] < hi[i]]
    n = len(serbest)
    if n == 0:
        return {}
    E = np.eye(len(xs))
    L0 = kayiplar(xs)
    G = np.zeros((len(tam), n))
    Hs = np.zeros((len(tam), n, n))
    arti, eksi = {}, {}
    for a, i in enumerate(serbest):
        arti[a] = kayiplar(xs + h[i] * E[i])
        eksi[a] = kayiplar(xs - h[i] * E[i])
        G[:, a] = (arti[a] - eksi[a]) / (2 * h[i])
        Hs[:, a, a] = (arti[a] - 2 * L0 + eksi[a]) / h[i] ** 2
    for a in range(n):
        for b in range(a + 1, n):
            i, j = serbest[a], serbest[b]
            pp = kayiplar(xs + h[i] * E[i] + h[j] * E[j])
            pm = kayiplar(xs + h[i] * E[i] - h[j] * E[j])
            mp = kayiplar(xs - h[i] * E[i] + h[j] * E[j])
            mm = kayiplar(xs - h[i] * E[i] - h[j] * E[j])
            Hs[:, a, b] = Hs[:, b, a] = (pp - pm - mp + mm) / (4 * h[i] * h[j])
    Gt, Ht = G.sum(0), Hs.sum(0)
    sonuc = {}
    for grp in adaylar:
        k = gi[id(grp)]
        Hr = Ht - Hs[k]
        try:
            ozd = np.linalg.eigvalsh(Hr)
            if ozd.min() <= 1e-9 * max(ozd.max(), 1e-12):
                continue  # o pazar olmadan model belirsiz: tam uydurmaya bırak
            adim = -np.linalg.solve(Hr, Gt - G[k])
        except np.linalg.LinAlgError:
            continue
        x2 = xs.copy()
        x2[serbest] += adim
        if np.any(x2 < lo) or np.any(x2 > hi) or np.any(np.abs(adim) > 0.25 * np.maximum(np.abs(xs[serbest]), 0.2)):
            continue  # büyük kayma: Newton adımı güvenilmez, tam uydurmaya bırak
        sonuc[id(grp)] = x2
    return sonuc


def _bilgi_turu(grp, uzay):
    """Pazar (takım payı bilgisi, yarı bilgisi) taşıyor mu? Maske, toplam/yarı toplamlarının ya da takım
    skorlarının fonksiyonu değilse o bilgiyi taşır."""
    izg = {"gol": GOL, "korner": KORNER, "kart": KART}[uzay]
    if uzay not in _BILGI_ON:
        def anahtar(*xs):
            k = np.zeros(xs[0].shape, np.int64)
            for x in xs:
                k = k * 64 + x
            return k
        def hazirla(k):  # anahtara göre sıralama ve grup sınırları uzay başına bir kez hesaplanır
            sira = np.argsort(k, kind="stable")
            sinir = np.flatnonzero(np.diff(k[sira])) + 1
            return sira, np.r_[0, sinir]
        _BILGI_ON[uzay] = (hazirla(anahtar(izg.T1, izg.T2)), hazirla(anahtar(izg.H, izg.A)))
    k_yari, k_takim = _BILGI_ON[uzay]

    def fonksiyon_mu(m, k):
        sira, bas = k
        ms = m[sira].astype(np.int8)
        return bool(np.array_equal(np.minimum.reduceat(ms, bas), np.maximum.reduceat(ms, bas)))
    takim = half = False
    for s in grp:
        m = s.sonuc.get("maske")
        if m is None:
            takim = half = True
            continue
        if not fonksiyon_mu(m, k_yari):
            takim = True
        if not fonksiyon_mu(m, k_takim):
            half = True
    return takim, half


def _olay_eslestir(satirlar, ctx):
    """Maske tabanlı seçenekleri olası durumlar üzerinden karşılaştırır."""
    imza = {}
    for s in satirlar:
        u = s.sonuc["uzay"]
        if u is None or s.p_model is None or not _acik(s.oran):
            continue
        p = ctx[P.ANAHTAR[u]]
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
    """'Ernest Muçi' ile 'Ernest Muci', 'Kokcu, Orkun' ile 'Orkun Kökçü' aynı kişi sayılsın."""
    if "," in ad:
        soy, ad_ = [x.strip() for x in ad.split(",", 1)]
        ad = f"{ad_} {soy}"
    a = ad.replace("ı", "i").replace("İ", "I").replace("-", " ")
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
            mb = re.search(r"\s+(\d+)\+$", ad)
            if mb:
                ad = ad[:mb.start()]
                if int(mb.group(1)) == 2 and tur == "asist":
                    tur_ = "asist2"
                elif int(mb.group(1)) != 1:
                    continue
                else:
                    tur_ = tur
            else:
                tur_ = tur
            parca = [x.strip() for x in ad.split(" veya ")] if tur == "cifte" else [ad]
            if tur == "cifte" and len(parca) != 2:
                continue
            for x in parca:
                gorunen.setdefault(_anahtar(x), x)
            gozlem.append((tur_, [_anahtar(x) for x in parca], o["oran"]))
    turler = sorted({g[0] for g in gozlem})
    oyuncular = sorted({p for g in gozlem if g[0] not in ("asist", "asist2") for p in g[1]})
    asistli = sorted({p for g in gozlem if g[0] in ("asist", "asist2", "gol_veya_asist", "gol_ve_asist") for p in g[1]})
    if "gol" not in turler or len(oyuncular) < 2:
        return None
    oi = {p: i for i, p in enumerate(oyuncular)}
    ai = {p: i for i, p in enumerate(asistli)}
    ti = {t: i for i, t in enumerate(turler)}
    no, na = len(oyuncular), len(asistli)

    def olas(tur, ps, mu, nu):
        if tur == "asist":
            return 1 - math.exp(-nu[ai[ps[0]]])
        if tur == "asist2":
            n_ = nu[ai[ps[0]]]
            return 1 - math.exp(-n_) * (1 + n_)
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

    # res'in vektörel hali (least_squares sayısal türev için onu yüzlerce kez çağırır)
    g_tur = [g[0] for g in gozlem]
    g_ti = np.array([ti[t] for t in g_tur])
    g_m0 = np.array([oi.get(g[1][0], 0) for g in gozlem])
    g_m1 = np.array([oi.get(g[1][-1], 0) for g in gozlem])
    g_n0 = np.array([ai.get(g[1][0], 0) for g in gozlem])
    g_lo = np.log([1 / g[2] for g in gozlem])
    maske = {t: np.array([x == t for x in g_tur]) for t in set(g_tur)}

    def res(x):
        mu, nu, c, k = ayir(x)
        m, m2 = mu[g_m0], mu[g_m1]
        n = nu[g_n0] if na else np.zeros(len(gozlem))
        em = np.exp(-m)
        pm = np.zeros(len(gozlem))
        for t, mk in maske.items():
            if t == "asist":
                v = 1 - np.exp(-n)
            elif t == "asist2":
                v = 1 - np.exp(-n) * (1 + n)
            elif t == "gol":
                v = 1 - em
            elif t == "ilk":
                v = m / lam_top * (1 - math.exp(-lam_top))
            elif t == "2+":
                v = 1 - em * (1 + m)
            elif t == "hat":
                v = 1 - em * (1 + m + m * m / 2)
            elif t == "iki_yari":
                v = (1 - np.exp(-m * f)) * (1 - np.exp(-m * (1 - f)))
            elif t == "cifte":
                v = 1 - np.exp(-(m + m2))
            elif t == "gol_veya_asist":
                v = 1 - np.exp(-(m + n))
            elif t == "gol_ve_asist":
                v = (1 - em) * (1 - np.exp(-n))
            else:
                continue
            pm[mk] = v[mk]
        lp = c[g_ti] + k[g_ti] * np.log(np.maximum(pm, 1e-9))
        return np.concatenate([g_lo - lp, 0.3 * c, 2.0 * (k - 1)])

    x0 = np.concatenate([np.full(no, math.log(0.25)), np.full(na, math.log(0.2)), np.full(nt, 0.1), np.full(nt, 1.0)])
    lo = np.concatenate([np.full(no + na, -8), np.full(nt, -1), np.full(nt, 0.5)])
    hi = np.concatenate([np.full(no + na, 1.5), np.full(nt, 1), np.full(nt, 1.5)])
    sol = least_squares(res, x0, bounds=(lo, hi), max_nfev=400)
    mu, nu, c, k = ayir(sol.x)
    gozlem_sayisi = defaultdict(int)
    for tur, ps, o in gozlem:
        for p_ in ps:
            gozlem_sayisi[p_] += 1
    sonuc = []
    for tur, ps, o in gozlem:
        if all(gozlem_sayisi[p_] < 2 for p_ in ps):
            continue  # tek pazarda görünen oyuncu: karşılaştıracak başka fiyat yok
        pm = olas(tur, ps, mu, nu)
        tutarli = 1 / p_imp(pm, tur, c, k)
        sonuc.append({"tur": tur, "oyuncu": " veya ".join(gorunen[p] for p in ps), "oran": o, "p_model": pm,
                      "tutarli_oran": tutarli, "sapma": o / tutarli - 1})
    sonuc.sort(key=lambda x: -abs(x["sapma"]))
    gol_bek = sorted(((gorunen[p], float(mu[i])) for p, i in oi.items()), key=lambda x: -x[1])
    return {"sapmalar": sonuc, "gol_beklentisi": gol_bek}


# ---------------------------------------------------------------- istatistik baremleri
def _ladder_analizi(pz, isim):
    from .model import _nb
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
        return _nb(r, mu, k)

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
    sol = least_squares(res, x0, loss="soft_l1", f_scale=0.05)  # tek hatalı fiyat uydurmayı bozmasın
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
    dag = None
    if len(taraflar) == 2:
        dag = {"ev": d[taraflar[0]], "dep": d[taraflar[1]], "toplam": d["Toplam"]}
    return {"pazar": isim, "satirlar": satir, "beklenen": bek, "dagilim": dag}

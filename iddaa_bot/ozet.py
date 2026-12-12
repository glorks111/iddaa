"""Uygulama ekranı için yapılandırılmış özet: beş tahmin + öne çıkan anomaliler (JSON'a çevrilebilir)."""
from . import gecmis as G
from .model import GOL, KORNER, KART


def _acik(s):
    return s.oran and s.oran > 1.0001 and s.p_model is not None


def ozet_verisi(a):
    m, ctx = a["mac"], a["ctx"]
    tm, en_iyi = a["tipik_marj"], a.get("en_iyi", {})
    S = [s for s in a["satirlar"] if _acik(s)]
    pg = ctx.get("pg")

    def d(s, p=None):
        if s is None:
            return None
        p = s.p_model if p is None else p
        x = {"pazar": s.pazar, "ad": s.ad, "oran": round(s.oran, 2), "p": round(float(p), 4),
             "adil": round(1 / max(float(p), 1e-9), 2),
             "goreli": round(float(s.oran * p * tm - 1), 4)}
        if s.p_adil:
            x["site"] = round(float(s.p_adil), 4)
        b = en_iyi.get(id(s))
        if b and b[0] > s.oran * 1.005:
            x["en_iyi"], x["en_iyi_yer"] = round(b[0], 2), b[1]
        return x

    def bul(st, ad, sov=None):
        for s in S:
            if s.st == st and s.ad == ad and (sov is None or abs((s.sov or 0) - sov) < 1e-6):
                return s
        return None

    sonuc = {
        "mac": {"no": m["no"], "ev": m["ev"], "dep": m["dep"], "tarih": m.get("tarih", ""),
                "pazar": len(m["pazarlar"]), "oran": sum(len(p["oranlar"]) for p in m["pazarlar"])},
        "marj": round(float(tm - 1), 4),
    }
    if a.get("gp"):
        le, ld, f, _ = a["gp"]
        sonuc["beklenen"] = {"gol_ev": round(le, 2), "gol_dep": round(ld, 2), "iy_pay": round(f, 2)}
        if a.get("kp"):
            sonuc["beklenen"].update({"korner_ev": round(a["kp"][0], 1), "korner_dep": round(a["kp"][1], 1)})
        if a.get("cp"):
            sonuc["beklenen"].update({"kart_ev": round(a["cp"][0], 1), "kart_dep": round(a["cp"][1], 1)})

    if pg is not None:
        H, A, T = GOL.H, GOL.A, GOL.T
        p_ms = {"1": float(pg[H > A].sum()), "0": float(pg[H == A].sum()), "2": float(pg[H < A].sum())}
        ms_sec = max(p_ms, key=p_ms.get)
        ms = {"olasilik": {k: round(v, 4) for k, v in p_ms.items()}}
        s = bul(1, ms_sec)
        ms["secim"] = d(s) if s else {"ad": ms_sec, "p": round(p_ms[ms_sec], 4)}
        ikinci = "0" if ms_sec != "0" else sorted((k for k in p_ms if k != "0"), key=lambda k: -p_ms[k])[0]
        cs = [x for x in S if x.st == 92 and set(x.ad.split("-")) == {ms_sec, ikinci}]
        if cs:
            ms["guvenli"] = d(cs[0])
        sonuc["ms"] = ms

        iyms = sorted([x for x in S if x.st == 90], key=lambda x: -x.p_model)
        iy = [x for x in S if x.st == 88]
        h1, a1 = GOL.h1, GOL.a1
        r1 = {"1": h1 > a1, "0": h1 == a1, "2": h1 < a1}
        r2 = {"1": H > A, "0": H == A, "2": H < A}
        p_iyms = {f"{i}/{j}": float(pg[r1[i] & r2[j]].sum()) for i in r1 for j in r2}
        if iyms:
            liste = [d(x) for x in iyms[:3]]
            pazar_yok = False
        else:  # sitede İY/MS pazarı açılmamış: iki yarıyı ayrı hesaplayan modelden
            liste = [{"ad": k, "p": round(v, 4), "adil": round(1 / max(v, 1e-9), 2)}
                     for k, v in sorted(p_iyms.items(), key=lambda kv: -kv[1])[:3]]
            pazar_yok = True
        if iy:
            iy_sec = d(max(iy, key=lambda x: x.p_model))
        else:
            p_iy = {k: float(pg[m_].sum()) for k, m_ in r1.items()}
            k = max(p_iy, key=p_iy.get)
            iy_sec = {"ad": f"İY {k}", "p": round(p_iy[k], 4)}
        sonuc["iyms"] = {"liste": liste, "iy": iy_sec, "pazar_yok": pazar_yok,
                         "olasilik": {k: round(v, 4) for k, v in p_iyms.items()}}

        cizgi = []
        for c in (0.5, 1.5, 2.5, 3.5, 4.5):
            cizgi.append({"cizgi": c, "ust": round(float(pg[T > c].sum()), 4)})
        au_sec = [x for x in (bul(101, "2.5 Üst", 2.5), bul(101, "2.5 Alt", 2.5)) if x]
        au = {"cizgiler": cizgi}
        if au_sec:
            en = max(au_sec, key=lambda x: x.p_model)
            au["secim"] = d(en)
            deg = [x for x in S if x.st == 101 and x.p_model >= 0.5 and x.oran >= 1.25]
            if deg:
                dd = max(deg, key=lambda x: x.oran * x.p_model)
                if dd is not en:
                    au["deger"] = d(dd)
        else:
            p25 = float(pg[T > 2.5].sum())
            au["secim"] = {"ad": "2.5 Üst" if p25 >= 0.5 else "2.5 Alt", "p": round(max(p25, 1 - p25), 4)}
        sonuc["au"] = au

        p_kg = float(pg[(H > 0) & (A > 0)].sum())
        kg_sec = [x for x in (bul(89, "KG Var"), bul(89, "KG Yok")) if x]
        sonuc["kg"] = {"p_var": round(p_kg, 4),
                       "secim": d(max(kg_sec, key=lambda x: x.p_model)) if kg_sec else
                       {"ad": "KG Var" if p_kg >= 0.5 else "KG Yok", "p": round(max(p_kg, 1 - p_kg), 4)}}

        pv = {}
        for h in range(7):
            for dd in range(7):
                pv[(h, dd)] = float(pg[(H == h) & (A == dd)].sum())
        sirali = sorted(pv, key=lambda k: -pv[k])
        ust = float(pg[T > 2.5].sum()) >= 0.5
        kgv = p_kg >= 0.5

        def uygun(k, au_k, kg_k):
            h, dd = k
            r = "1" if h > dd else ("0" if h == dd else "2")
            return r == ms_sec and (not au_k or (h + dd > 2.5) == ust) and (not kg_k or (h > 0 and dd > 0) == kgv)

        tahmin, aciklama = sirali[0], "en olası skor"
        for au_k, kg_k, ac in ((True, True, "MS, Alt/Üst ve KG ile uyumlu"),
                               (True, False, "MS ve Alt/Üst ile uyumlu"),
                               (False, True, "MS ve KG ile uyumlu"),
                               (False, False, "MS ile uyumlu")):
            k = next((k for k in sirali if uygun(k, au_k, kg_k)), None)
            if k:
                tahmin, aciklama = k, ac
                break
        liste = []
        for k in sirali[:6]:
            s = bul(86, f"{k[0]}:{k[1]}")
            x = {"skor": f"{k[0]}-{k[1]}", "p": round(pv[k], 4)}
            if s:
                x["oran"] = round(s.oran, 2)
                b = en_iyi.get(id(s))
                if b and b[0] > s.oran * 1.005:
                    x["en_iyi"], x["en_iyi_yer"] = round(b[0], 2), b[1]
            liste.append(x)
        s = bul(86, f"{tahmin[0]}:{tahmin[1]}")
        sonuc["skor"] = {"tahmin": f"{tahmin[0]}-{tahmin[1]}", "p": round(pv[tahmin], 4),
                         "oran": round(s.oran, 2) if s else None, "aciklama": aciklama, "liste": liste}

    # ---------------------------------------------- geçmişte benzer oranlı maçlar
    g = None
    if pg is not None:
        try:
            g = G.mac_icin(p_ms["1"], p_ms["0"], p_ms["2"], float(pg[T > 2.5].sum()))
        except Exception:  # noqa: BLE001
            g = None
        if g:
            _gecmis_bagla(sonuc, g, S, bul, d)

    # ---------------------------------------------- oran kombinasyonları (aynı oranlı eski maçlar)
    try:
        k = _kombinasyon(bul, pg, m)
        if k:
            sonuc["kombinasyon"] = k
    except Exception:  # noqa: BLE001
        pass

    # ---------------------------------------------- takım formu / puan durumu (ikinci görüş)
    if a.get("takim"):
        try:
            _form_bagla(sonuc, a["takim"])
        except Exception:  # noqa: BLE001
            pass

    # ---------------------------------------------- dört kaynak ayrı ayrı + ortak sonuç
    if pg is not None:
        try:
            _kaynaklar(sonuc, bul, pv, p_ms, float(pg[T > 2.5].sum()), p_kg, g, a.get("takim"))
        except Exception:  # noqa: BLE001
            pass

    # ---------------------------------------------- öne çıkan anomaliler
    aday = [s for s in S if s.p_adil and s.p_model >= 0.03 and not s.sonuc.get("yaklasik")]
    deger = sorted([s for s in aday if s.p_model >= 0.2], key=lambda s: -(s.oran * s.p_model))[:4]
    surpriz = sorted([s for s in aday if 0.05 <= s.p_model < 0.2 and s.oran >= 3.5],
                     key=lambda s: -(s.oran * s.p_model))[:3]
    ayni = []
    for fark, ss in a.get("ayni", [])[:4]:
        if fark < 0.05:
            break
        fiyat = sorted({(x.pazar, x.ad, round(x.oran, 2)) for x in ss}, key=lambda t: -t[2])
        ayni.append({"fark": round(float(fark), 4), "p": round(float(ss[0].p_model), 4),
                     "fiyatlar": [{"pazar": p, "ad": n, "oran": o} for p, n, o in fiyat[:5]]})
    k = a.get("kombinasyon") or {}
    hatalar = []
    if k:
        hatalar = [x["aciklama"] for x in k.get("mantik", [])] + list(k.get("oyuncu", (0, []))[1]) + \
                  list(k.get("barem", (0, []))[1])
    arbitraj = [t for t in a.get("ters", []) if t[0] < 1] + [x for x in k.get("bolunu", []) if x["toplam"] < 1]
    sonuc["anomali"] = {
        "deger": [d(s) for s in deger],
        "surpriz": [d(s) for s in surpriz],
        "ayni": ayni,
        "mantik": hatalar[:5],
        "mantik_sayisi": len(hatalar),
        "arbitraj_sayisi": len(arbitraj),
        "tarama": {"ikili": k.get("ikili", 0), "uclu": k.get("uclu", 0), "dortlu": k.get("dortlu", 0)},
    }
    return sonuc


def _takim_kisa(t):
    """Arayüz için takım özeti (JSON-uyumlu, küçük)."""
    def oz(x):
        if not x:
            return None
        k = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in x.items() if k != "maclar"}
        k["maclar"] = x["maclar"][:6]
        return k
    return {"ad": t["ad"], "genel": oz(t["genel"]), "yer": oz(t["yer"]), "lig": oz(t["lig"]), "tablo": t["tablo"]}


def _form_bagla(sonuc, tk):
    """Form modelinin olasılıklarını tahminlerin yanına koyar (p_form, uyum_form); en sağlam seçimde form
    çelişiyorsa o seçim düşer. Geri test: oran ile form aynı yöndeyken isabet daha yüksek (bkz. takim.py)."""
    fo = tk.get("form_olasilik")
    sonuc["takim"] = {"ev": _takim_kisa(tk["ev"]), "dep": _takim_kisa(tk["dep"]), "h2h": tk.get("h2h", []),
                      "h2h_ozet": {k: round(v, 3) for k, v in (tk.get("h2h_ozet") or {}).items()},
                      "form_olasilik": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in (fo or {}).items()} or None}
    if not fo:
        return

    def ms_uyum(ad):
        if ad in ("1", "0", "2"):
            return round(fo[ad], 4), max(("1", "0", "2"), key=lambda k: fo[k]) == ad
        if "-" in ad:  # çifte şans
            a, b = ad.split("-")
            p = fo[a] + fo[b]
            return round(p, 4), p >= 0.5
        return None, None

    ms = sonuc.get("ms")
    if ms:
        for x in (ms.get("secim"), ms.get("guvenli")):
            if x:
                x["p_form"], x["uyum_form"] = ms_uyum(x["ad"])
    au = sonuc.get("au")
    if au and au.get("secim") and au["secim"]["ad"].startswith("2.5"):
        ust = au["secim"]["ad"].endswith("Üst")
        au["secim"]["p_form"] = round(fo["ust25"] if ust else 1 - fo["ust25"], 4)
        au["secim"]["uyum_form"] = (fo["ust25"] >= 0.5) == ust
    kg = sonuc.get("kg")
    if kg and kg.get("secim"):
        var = kg["secim"]["ad"].endswith("Var")
        kg["secim"]["p_form"] = round(fo["kg"] if var else 1 - fo["kg"], 4)
        kg["secim"]["uyum_form"] = (fo["kg"] >= 0.5) == var
    b = sonuc.get("banko")
    if b:
        ad = b.get("ad", "")
        if b["tur"] in ("MS", "Çifte Şans"):
            b["p_form"], b["uyum_form"] = ms_uyum(ad.replace("MS ", "").replace("ÇŞ ", ""))
        elif ad.startswith("2.5"):
            ust = ad.endswith("Üst")
            b["p_form"], b["uyum_form"] = round(fo["ust25"] if ust else 1 - fo["ust25"], 4), (fo["ust25"] >= 0.5) == ust
        elif b["tur"] == "KG":
            var = ad.endswith("Var")
            b["p_form"], b["uyum_form"] = round(fo["kg"] if var else 1 - fo["kg"], 4), (fo["kg"] >= 0.5) == var
        if b.get("uyum_form") is False:
            sonuc["banko_dusen"] = {**b, "neden": "Takım formu bu seçimle çelişiyor"}
            del sonuc["banko"]


def _gecmis_bagla(sonuc, g, S, bul, d):
    """Beş tahmine geçmiş benzer maçların gerçek sonuçlarını ekler: p_gecmis, p_ortak, uyum."""
    n = g["n"]

    def isaretle(x, p_model, p_gec, p_ortak=None):
        if not x:
            return
        x["p_gecmis"] = round(float(p_gec), 4)
        x["p_ortak"] = round(float(p_model if p_ortak is None else p_ortak), 4)
        x["uyum"] = bool((p_gec >= 0.5) == (x["p_ortak"] >= 0.5)) if p_ortak is not None or p_model is not None else None

    # MS: geçmiş düzeltmesi uygulanmaz (geri testte iyileştirmedi); uyum = geçmişte en sık sonuç aynı mı
    ms = sonuc.get("ms")
    if ms:
        sec = ms["secim"]["ad"]
        emp = {k: g["ms"][k]["p"] for k in ("1", "0", "2")}
        ms["gecmis"] = {k: round(v, 4) for k, v in emp.items()}
        ms["secim"]["p_gecmis"] = round(emp[sec], 4)
        ms["secim"]["p_ortak"] = ms["secim"]["p"]
        ms["secim"]["uyum"] = max(emp, key=emp.get) == sec
        if ms.get("guvenli"):
            a, b = ms["guvenli"]["ad"].split("-")
            ms["guvenli"]["p_gecmis"] = round(emp[a] + emp[b], 4)
            ms["guvenli"]["p_ortak"] = ms["guvenli"]["p"]
            ms["guvenli"]["uyum"] = True
    # Alt/Üst: 2.5'te küçük piyasa-sapması düzeltmesi; taraf ortak olasılığa göre
    au = sonuc.get("au")
    if au:
        pu_model = next(c["ust"] for c in au["cizgiler"] if c["cizgi"] == 2.5)
        pu = min(max(pu_model + g["duzeltme"]["u25"], 0.01), 0.99)
        ust = pu >= 0.5
        s25 = bul(101, "2.5 Üst" if ust else "2.5 Alt", 2.5)
        p_sec = pu if ust else 1 - pu
        p_gec = g["au"]["2.5"]["p"] if ust else 1 - g["au"]["2.5"]["p"]
        au["secim"] = d(s25, pu_model if ust else 1 - pu_model) if s25 else {"ad": "2.5 Üst" if ust else "2.5 Alt",
                                                                           "p": round(p_sec, 4)}
        au["secim"]["p_ortak"] = round(p_sec, 4)
        au["secim"]["p_gecmis"] = round(p_gec, 4)
        au["secim"]["uyum"] = (g["au"]["2.5"]["p"] >= 0.5) == ust
        for c in au["cizgiler"]:
            c["gecmis"] = round(g["au"][str(c["cizgi"])]["p"], 4)
    # KG: model ile geçmiş eşit ağırlık
    kg = sonuc.get("kg")
    if kg:
        p_ortak = (kg["p_var"] + g["kg"]["p"]) / 2
        var = p_ortak >= 0.5
        s_kg = bul(89, "KG Var" if var else "KG Yok")
        p_mod = kg["p_var"] if var else 1 - kg["p_var"]
        kg["secim"] = d(s_kg, p_mod) if s_kg else {"ad": "KG Var" if var else "KG Yok", "p": round(p_mod, 4)}
        kg["secim"]["p_ortak"] = round(p_ortak if var else 1 - p_ortak, 4)
        kg["secim"]["p_gecmis"] = round(g["kg"]["p"] if var else 1 - g["kg"]["p"], 4)
        kg["secim"]["uyum"] = (g["kg"]["p"] >= 0.5) == var
        kg["p_gecmis"] = round(g["kg"]["p"], 4)
    # İY/MS ve skor: geçmiş frekansları
    iyms = sonuc.get("iyms")
    if iyms:
        for x in iyms["liste"]:
            x["p_gecmis"] = round(g["iyms"][x["ad"]]["p"], 4) if x["ad"] in g["iyms"] else None
        iyms["gecmis_en"] = sorted(({"ad": k, "p": round(v["p"], 4)} for k, v in g["iyms"].items()),
                                   key=lambda x: -x["p"])[:3]
    sk = sonuc.get("skor")
    if sk:
        emp = {x["skor"]: x["p"] for x in g["skor"]}
        for x in sk["liste"]:
            x["p_gecmis"] = round(emp.get(x["skor"], 0.0), 4)
            x["p_ortak"] = round((x["p"] + x["p_gecmis"]) / 2, 4)
        sk["p_gecmis"] = round(emp.get(sk["tahmin"], 0.0), 4)
        sk["gecmis_en"] = [{"skor": x["skor"], "p": round(x["p"], 4)} for x in g["skor"][:5]]

    # En sağlam seçim: model ve geçmiş uyumlu, ortak olasılığı en yüksek, oranı 1.20 ve üstü
    adaylar = []
    for ad, x in (("MS", ms and ms["secim"]), ("Çifte Şans", ms and ms.get("guvenli")), ("Alt/Üst", au and au["secim"]),
                  ("KG", kg and kg["secim"])):
        if x and x.get("oran") and x.get("uyum") and x["oran"] >= 1.2:
            adaylar.append({"tur": ad, **x})
    for c in (1.5, 3.5):
        for yon in ("Üst", "Alt"):
            s = bul(101, f"{c} {yon}", c)
            if not s or s.oran < 1.2:
                continue
            p_gec = g["au"][str(c)]["p"] if yon == "Üst" else 1 - g["au"][str(c)]["p"]
            if (p_gec >= 0.5) and s.p_model >= 0.5:
                x = d(s)
                x.update({"p_gecmis": round(p_gec, 4), "p_ortak": x["p"], "uyum": True})
                adaylar.append({"tur": "Alt/Üst", **x})
    if adaylar:
        en = max(adaylar, key=lambda x: (x["p_ortak"] + x["p_gecmis"]) / 2)
        if (en["p_ortak"] + en["p_gecmis"]) / 2 >= 0.6:
            sonuc["banko"] = en

    sonuc["gecmis"] = {
        "n": n, "toplam": g["toplam_mac"], "lig_sayisi": g.get("lig_sayisi"), "ilk_yil": g.get("ilk_yil"), "yaricap": round(g["yaricap"], 2), "olusturma": g["olusturma"],
        "ms": {k: round(v["p"], 4) for k, v in g["ms"].items()},
        "ms_beklenen": {k: round(g["imp"][k], 4) for k in ("1", "0", "2")},
        "au": {k: round(v["p"], 4) for k, v in g["au"].items()},
        "kg": round(g["kg"]["p"], 4), "iy_au": {k: round(v["p"], 4) for k, v in g["iy_au"].items()},
        "skor": [{"skor": x["skor"], "p": round(x["p"], 4)} for x in g["skor"]],
        "korner": g["korner"], "kart": g["kart"], "ornek": g["ornek"],
    }


def _poisson_skor(le, ld, n=7):
    import math
    pe = [math.exp(-le) * le ** k / math.factorial(k) for k in range(n)]
    pd = [math.exp(-ld) * ld ** k / math.factorial(k) for k in range(n)]
    return {(h, d): pe[h] * pd[d] for h in range(n) for d in range(n)}


def _form_golleri(tk):
    """Takım formundan beklenen gol: ev (iç saha) attığı ile dep (deplasman) yediğinin ortalaması ve tersi."""
    def al(t):
        for k in ("yer", "lig", "genel"):
            x = t.get(k)
            if x and x.get("n", 0) >= 3:
                return x
        return None
    e, d = al(tk["ev"]), al(tk["dep"])
    if not e or not d:
        return None
    le = max(0.2, (e["atilan"] + d["yenen"]) / 2)
    ld = max(0.2, (d["atilan"] + e["yenen"]) / 2)
    return le, ld


def _kaynaklar(sonuc, bul, pv, p_ms, p_u25, p_kg, g, tk):
    """Dört kaynağı ayrı ayrı ve birlikte değerlendirir.
    1) Tek pazar: her pazarın kendi oranı (kâr payı ayıklanmış), başka orana bakmadan.
    2) Çapraz model: tüm oranların ikili/üçlü/dörtlü çapraz taramasıyla birlikte uydurulan tek skor dağılımı.
    3) Geçmiş: bu oran profiline en yakın 500 eski maçın gerçek sonuçları.
    4) Takım formu: son maçlar + puan durumu (form modeli; skor için form gollerinden Poisson).
    Ortak: geri testte işe yarayan ağırlıklar (MS: model; 2.5: model + geçmiş düzeltmesi; KG ve skor: model ile
    geçmiş eşit). Formun olasılığa ek katkısı geri testte ~0 çıktı: oy vermez, çelişirse uyarır/veto eder."""
    fo = (tk or {}).get("form_olasilik") if tk else None

    def adil(st, ad, sov=None):
        x = bul(st, ad, sov)
        return round(float(x.p_adil), 4) if x is not None and x.p_adil else None

    satir = []
    # MS
    tek = {k: adil(1, k) for k in ("1", "0", "2")}
    gec = {k: g["ms"][k]["p"] for k in ("1", "0", "2")} if g else None
    frm = {k: fo[k] for k in ("1", "0", "2")} if fo else None
    ort = dict(p_ms)
    def ms_kisa(dct):
        if not dct or any(v is None for v in dct.values()):
            return None
        k = max(dct, key=dct.get)
        return {"ad": k, "p": round(float(dct[k]), 4)}
    satir.append({"pazar": "Maç sonucu", "tek": ms_kisa(tek), "capraz": ms_kisa(p_ms), "gecmis": ms_kisa(gec),
                  "form": ms_kisa(frm), "ortak": ms_kisa(ort)})

    def ikili(ad_e, ad_h, pe):
        if pe is None:
            return None
        return {"ad": ad_e, "p": round(float(pe), 4)} if pe >= 0.5 else {"ad": ad_h, "p": round(1 - float(pe), 4)}
    # 2.5
    au = sonuc.get("au", {}).get("secim", {})
    pu_ort = au.get("p_ortak")
    if pu_ort is not None:
        pu_ort = pu_ort if au.get("ad") == "2.5 Üst" else 1 - pu_ort
    else:
        pu_ort = p_u25
    satir.append({"pazar": "2.5 Alt/Üst", "tek": ikili("2.5 Üst", "2.5 Alt", adil(101, "2.5 Üst", 2.5)),
                  "capraz": ikili("2.5 Üst", "2.5 Alt", p_u25),
                  "gecmis": ikili("2.5 Üst", "2.5 Alt", g["au"]["2.5"]["p"] if g else None),
                  "form": ikili("2.5 Üst", "2.5 Alt", fo["ust25"] if fo else None),
                  "ortak": ikili("2.5 Üst", "2.5 Alt", pu_ort)})
    # KG
    pk_ort = (p_kg + g["kg"]["p"]) / 2 if g else p_kg
    satir.append({"pazar": "Karşılıklı gol", "tek": ikili("KG Var", "KG Yok", adil(89, "KG Var")),
                  "capraz": ikili("KG Var", "KG Yok", p_kg),
                  "gecmis": ikili("KG Var", "KG Yok", g["kg"]["p"] if g else None),
                  "form": ikili("KG Var", "KG Yok", fo["kg"] if fo else None),
                  "ortak": ikili("KG Var", "KG Yok", pk_ort)})

    # İY/MS: tek pazar, çapraz model, geçmiş; ortak = model + geçmiş eşit (formda ilk yarı verisi yetersiz)
    adlar = [f"{x}/{y}" for x in ("1", "0", "2") for y in ("1", "0", "2")]
    iy_tek, iy_mod = {}, dict((sonuc.get("iyms") or {}).get("olasilik") or {})
    for k in adlar:
        x = bul(90, k)
        if x is not None:
            iy_mod[k] = float(x.p_model)
            if x.p_adil:
                iy_tek[k] = float(x.p_adil)
    if iy_mod:
        iy_gec = {k: g["iyms"][k]["p"] for k in adlar if g and k in g["iyms"]}
        iy_ort = {k: (iy_mod[k] + iy_gec[k]) / 2 if k in iy_gec else iy_mod[k] for k in iy_mod}

        def en_ad(dct):
            if not dct:
                return None
            k = max(dct, key=dct.get)
            return {"ad": k, "p": round(float(dct[k]), 4)}
        satir.append({"pazar": "İY / MS", "tek": en_ad(iy_tek), "capraz": en_ad(iy_mod), "gecmis": en_ad(iy_gec),
                      "form": None, "ortak": en_ad(iy_ort)})

    # Skor: her kaynağın kendi en olası skoru; ortak = model + geçmiş eşit, ortak MS/Alt-Üst/KG ile uyumlu olan
    def en(dct):
        if not dct:
            return None
        k = max(dct, key=dct.get)
        return {"ad": f"{k[0]}-{k[1]}", "p": round(float(dct[k]), 4)}
    tek_s = {}
    for (h, d_) in pv:
        x = adil(86, f"{h}:{d_}")
        if x:
            tek_s[(h, d_)] = x
    gec_s = {}
    if g:
        for x in g["skor"]:
            try:
                h, d_ = (int(v) for v in x["skor"].split("-"))
            except ValueError:
                continue
            gec_s[(h, d_)] = x["p"]
    fg = _form_golleri(tk) if tk else None
    frm_s = _poisson_skor(*fg) if fg else None
    ort_s = {k: (pv[k] + gec_s.get(k, 0.0)) / 2 if gec_s else pv[k] for k in pv}
    ms_o = max(ort, key=ort.get)
    ust_o, kg_o = pu_ort >= 0.5, pk_ort >= 0.5

    def uygun(k, a_, b_):
        h, d_ = k
        r = "1" if h > d_ else ("0" if h == d_ else "2")
        return r == ms_o and (not a_ or (h + d_ > 2.5) == ust_o) and (not b_ or (h > 0 and d_ > 0) == kg_o)
    sirali = sorted(ort_s, key=lambda k: -ort_s[k])
    sec, neden = sirali[0], "ortak dağılımda en olası skor"
    for a_, b_, ac in ((True, True, "ortak MS, Alt/Üst ve KG ile uyumlu"), (True, False, "ortak MS ve Alt/Üst ile uyumlu"),
                       (False, True, "ortak MS ve KG ile uyumlu"), (False, False, "ortak MS ile uyumlu")):
        k = next((k for k in sirali if uygun(k, a_, b_)), None)
        if k:
            sec, neden = k, ac
            break
    satir.append({"pazar": "Skor", "tek": en(tek_s), "capraz": en(pv), "gecmis": en(gec_s), "form": en(frm_s),
                  "ortak": {"ad": f"{sec[0]}-{sec[1]}", "p": round(float(ort_s[sec]), 4)}})
    if fg:
        sonuc.setdefault("beklenen", {})["form_gol"] = [round(fg[0], 2), round(fg[1], 2)]

    # bu maçın farkı: ortak olasılıklar, bütün geçmiş maçların ortalamasıyla karşılaştırılır
    try:
        sonuc["fark"] = _fark(sonuc, bul, ort, pk_ort, iy_ort if iy_mod else {}, ort_s, g)
    except Exception:  # noqa: BLE001
        pass

    # uyum sayısı: ortak sonucu kaç kaynak destekliyor
    for r in satir:
        o = r["ortak"]["ad"] if r.get("ortak") else None
        kaynak = [r[k] for k in ("tek", "capraz", "gecmis", "form") if r.get(k)]
        r["destek"] = sum(1 for x in kaynak if x["ad"] == o)
        r["kaynak"] = len(kaynak)
    sonuc["kaynaklar"] = satir

    # skor kartı ortak sonuca göre
    sk = sonuc.get("skor")
    if sk:
        ad = f"{sec[0]}-{sec[1]}"
        s86 = bul(86, f"{sec[0]}:{sec[1]}")
        sk.update({"tahmin": ad, "p": round(float(pv[sec]), 4), "p_ortak": round(float(ort_s[sec]), 4),
                   "oran": round(s86.oran, 2) if s86 else None, "aciklama": neden})
        if gec_s:
            sk["p_gecmis"] = round(gec_s.get(sec, 0.0), 4)
        top3 = sorted(ort_s, key=lambda k: -ort_s[k])[:3]
        sk["ortak_en"] = [{"skor": f"{k[0]}-{k[1]}", "p": round(float(ort_s[k]), 4)} for k in top3]


def _fark(sonuc, bul, p_ms, p_kg, p_iyms, p_skor, g):
    """Bu maçta ortalama bir maça göre belirgin şekilde DAHA OLASI ve DAHA AZ OLASI sonuçlar.
    'En olası sonuç' değildir: maçın kendine özgü yanını gösterir."""
    tb = (g or {}).get("taban") or G.taban()
    aday = []

    def ekle(tur, ad, p, b, st=None, sad=None, sov=None):
        if p is None or b is None or b <= 0:
            return
        x = {"tur": tur, "ad": ad, "p": round(float(p), 4), "taban": round(float(b), 4), "kat": round(float(p / b), 2)}
        s_ = bul(st, sad or ad, sov) if st else None
        if s_ is not None:
            x["oran"] = round(s_.oran, 2)
        aday.append(x)
    for k, ad in (("1", "1"), ("0", "X"), ("2", "2")):
        ekle("Maç sonucu", ad, p_ms.get(k), tb["ms"][k], 1, k)
    for k, p in p_iyms.items():
        ad = k.replace("0", "X")
        ekle("İY/MS", ad, p, tb["iyms"].get(k), 90, k)
    gau = (g or {}).get("au") or {}
    for c in (sonuc.get("au") or {}).get("cizgiler", []):
        if c["cizgi"] < 1.5:
            continue
        key = str(c["cizgi"])
        pu = (c["ust"] + gau[key]["p"]) / 2 if key in gau else c["ust"]
        ekle("Gol", f"{key} Üst", pu, tb["au"][key], 101, f"{key} Üst", c["cizgi"])
        ekle("Gol", f"{key} Alt", 1 - pu, 1 - tb["au"][key], 101, f"{key} Alt", c["cizgi"])
    ekle("Karşılıklı gol", "KG Var", p_kg, tb["kg"], 89, "KG Var")
    ekle("Karşılıklı gol", "KG Yok", 1 - p_kg, 1 - tb["kg"], 89, "KG Yok")
    for (h, a), p in p_skor.items():
        key = f"{h}-{a}"
        if key in tb["skor"]:
            ekle("Skor", key, p, tb["skor"][key], 86, f"{h}:{a}")

    def sec(liste, n, tur_basina=2):
        out, say = [], {}
        for x in liste:
            if say.get(x["tur"], 0) >= tur_basina:
                continue
            say[x["tur"]] = say.get(x["tur"], 0) + 1
            out.append(x)
            if len(out) >= n:
                break
        return out
    # Ana tahminlerle çelişen sonuç gösterilmez: ortak MS, ortak KG, ortak 2.5 yönü ve en sağlam seçim
    ms_o = max(p_ms, key=p_ms.get)
    kg_var = p_kg >= 0.5
    gol_sec = []  # (yön, çizgi)
    au_s = (sonuc.get("au") or {}).get("secim") or {}
    for ad_ in (au_s.get("ad"), (sonuc.get("banko") or {}).get("ad")):
        if ad_ and (ad_.endswith(" Üst") or ad_.endswith(" Alt")):
            try:
                gol_sec.append((ad_.split()[1], float(ad_.split()[0])))
            except (ValueError, IndexError):
                pass
    banko = sonuc.get("banko") or {}
    if banko.get("tur") == "KG":
        kg_var = banko["ad"] == "KG Var"

    def gol_uyum(yon, L):
        for y, M in gol_sec:
            if yon == "Üst" and y == "Alt" and L >= M:
                return False
            if yon == "Alt" and y == "Üst" and L <= M:
                return False
        return True

    def uyumlu(x):
        t, ad_ = x["tur"], x["ad"]
        if t == "Maç sonucu":
            return ad_.replace("X", "0") == ms_o
        if t == "İY/MS":
            return ad_.split("/")[1].replace("X", "0") == ms_o
        if t == "Karşılıklı gol":
            return (ad_ == "KG Var") == kg_var
        if t == "Gol":
            L, yon = ad_.split()
            return gol_uyum(yon, float(L))
        if t == "Skor":
            h, a = (int(v) for v in ad_.split("-"))
            r = "1" if h > a else ("0" if h == a else "2")
            if r != ms_o or ((h > 0 and a > 0) != kg_var):
                return False
            return all(gol_uyum("Üst" if h + a > M else "Alt", M) for _, M in gol_sec)
        return True

    secimler = {ms_o.replace("0", "X"), "KG Var" if kg_var else "KG Yok", au_s.get("ad"), banko.get("ad")}
    # daha olası: en az %25 fazla ve kayda değer olasılık; sıralama: kat farkı x olasılığın kökü
    artik = sorted([x for x in aday if x["kat"] >= 1.25 and x["p"] >= 0.06 and uyumlu(x)],
                   key=lambda x: -(x["kat"] - 1) * x["p"] ** 0.5)
    eksik = sorted([x for x in aday if x["kat"] <= 0.75 and x["taban"] >= 0.07 and x["ad"] not in secimler
                    and not (x["tur"] != "Skor" and uyumlu(x) and x["tur"] in ("Maç sonucu", "Karşılıklı gol"))],
                   key=lambda x: x["kat"] * (1 / x["taban"]) ** 0.25)
    return {"artik": sec(artik, 5), "eksik": sec(eksik, 3, 1)}


def _ah_hesap(pg):
    """Model gol dağılımından Asya handikap: ev olasılığının %50'ye en yakın olduğu çeyrek çizgi ve o olasılık."""
    import numpy as np
    D = (GOL.H - GOL.A).ravel()
    P = np.asarray(pg).ravel()

    def yarim(c):  # tam/yarım çizgi: iade hariç ev kazanma olasılığı
        w, l = P[D + c > 1e-9].sum(), P[D + c < -1e-9].sum()
        return w / (w + l) if w + l > 0 else 0.5
    en = None
    for c4 in range(-14, 15):
        c = c4 / 4
        p = (yarim(c - 0.125 * 2) + yarim(c + 0.125 * 2)) / 2 if c4 % 2 else yarim(c)
        if en is None or abs(p - 0.5) < abs(en[1] - 0.5):
            en = (c, float(p))
    return en


def _us_adil(oranlar, toplam=1):
    """Kâr payını üs yöntemiyle ayıkla: sum((1/o)^k) = toplam olacak k (uzak ihtimalleri orantılıdan az şişirir)."""
    q = [1 / o for o in oranlar]
    lo, hi = 1.0, 3.0
    for _ in range(40):
        k = (lo + hi) / 2
        if sum(x ** k for x in q) > toplam:
            lo = k
        else:
            hi = k
    return [x ** ((lo + hi) / 2) for x in q]


def _kombinasyon(bul, pg, m=None):
    """Nesine oranlarının (MS 1-X-2, 2.5 Alt/Üst, Asya handikap karşılığı, ilk görülen açılış oranları) bütün
    1'li…4'lü kombinasyonları: her birinde o oranları aynı olan geçmiş maçların sonuçları.
    Not: sapmalar "fırsat" olarak işaretlenmez. Geri test (2023-07 sonrası 25 bin maç, kombinasyonlar yalnız
    öncesinden): 1-X-2 + 2.5 aynı olan geçmiş maçlar piyasadan belirgin saptığında (≥6 puan, z≥2.5; 346 durum)
    gerçekleşen piyasaya uydu: "yüksek" denenlerde kombinasyon %47, piyasa %34, gerçek %35; "düşük" denenlerde
    kombinasyon %23, piyasa %36, gerçek %41."""
    from . import veri as V
    o = [bul(1, k) for k in ("1", "0", "2")]
    if not all(o):
        return None
    adil = lambda xs: [1 / x / sum(1 / y for y in xs) for x in xs]  # noqa: E731
    p1, p0, p2 = adil([x.oran for x in o])
    u, al = bul(101, "2.5 Üst", 2.5), bul(101, "2.5 Alt", 2.5)
    pu = adil([u.oran, al.oran])[0] if (u and al) else None
    deger = {"1": p1, "X": p0, "2": p2, "Ü": pu}
    oran = {"1": o[0].oran, "X": o[1].oran, "2": o[2].oran, "Ü": u.oran if u else None}
    if pg is not None:
        ah = _ah_hesap(pg)
        deger["AH"] = ah
        oran["AH"] = ah[0]
    ac = getattr(V, "ACILIS", None) or {}
    ms_a, au_a = ac.get("ms"), ac.get("au")  # Nesine'de ilk görülen oranlar (uygulamanın/sunucunun kaydı)
    if ms_a and all(ms_a):
        for k, v, x in zip(("1a", "Xa", "2a"), adil(ms_a), ms_a):
            deger[k], oran[k] = v, x
    if au_a and all(au_a) and pu is not None:
        deger["Üa"], oran["Üa"] = adil([au_a[1], au_a[0]])[0], au_a[1]
    # Nesine'nin diğer pazarları (1.5/3.5 Üst, KG, İY, İY/MS, handikap…): türetilmiş tabloyla karşılaştırılacak
    # adil olasılık. Kâr payı "üs yöntemiyle" ayıklanır (orantılı yöntem uzak ihtimalleri şişirir).
    turev_ad = set(G.yukle().get("tablo_adlar") or [])
    for pz in (m or {}).get("pazarlar", []):
        sov = pz.get("sov") or 0
        sv = ("%g" % sov) if sov else "0"
        on = f"{pz['st']}|{sv}|"
        if not any(a.startswith(on) for a in turev_ad):
            continue
        o = sorted(pz["oranlar"], key=lambda x: x["n"])
        if not o or any(x["oran"] <= 1.0001 for x in o):
            continue
        ps = _us_adil([x["oran"] for x in o], 2 if pz["st"] == 77 else 1)
        for i, (x, pv) in enumerate(zip(o, ps)):
            k = on + str(i)
            if k in turev_ad and 0.06 <= pv <= 0.97 and k not in deger:
                deger[k], oran[k] = pv, x["oran"]
    if p1 is not None:  # çifte şans: gerçek 1-X-2'den (Nesine ÇŞ oranı varsa onun olasılığı)
        cs = next((pz for pz in (m or {}).get("pazarlar", []) if pz["st"] == 92), None)
        if cs and len(cs["oranlar"]) == 3 and all(x["oran"] > 1.0001 for x in cs["oranlar"]):
            o = sorted(cs["oranlar"], key=lambda x: x["n"])
            for i, (x, pv) in enumerate(zip(o, _us_adil([x["oran"] for x in o], 2))):
                if 0.06 <= pv <= 0.97:
                    deger[f"92|0|{i}"], oran[f"92|0|{i}"] = pv, x["oran"]
    liste = G.kombinasyonlar(deger)
    if not liste:
        return None
    for k in liste:
        k["oranlar"] = {v: oran[v] for v in k["degisken"]}
    bek = {"MS 1": p1, "MS X": p0, "MS 2": p2}
    if pg is not None:
        H, A, T = GOL.H, GOL.A, GOL.T
        bek.update({"1.5 Üst": float(pg[T > 1.5].sum()), "2.5 Üst": pu if pu is not None else float(pg[T > 2.5].sum()),
                    "3.5 Üst": float(pg[T > 3.5].sum()), "KG Var": float(pg[(H > 0) & (A > 0)].sum())})
    # kombinasyonların ortak görüşü: her sonuç için kombinasyonlardaki yüzdelerin ortancası, en azı, en çoğu ve
    # kaç kombinasyonda %50/%60 üstü çıktığı (eski tablolarda "kaç satır ne diyor" sayımı)
    ortak = []
    for ad in liste[0]["sonuc"]:
        d = sorted(k["sonuc"][ad] for k in liste)
        ortak.append({"ad": ad, "orta": d[len(d) // 2], "en_az": d[0], "en_cok": d[-1],
                      "u50": sum(x >= 0.5 for x in d), "u60": sum(x >= 0.6 for x in d)})
    ortak.sort(key=lambda x: -x["orta"])
    # sıkıştır: sonuç adları bir kez, her kombinasyonda binde değerler listesi (241 kombinasyon ~250 KB -> ~90 KB)
    adlar = list(liste[0]["sonuc"].keys())
    for k in liste:
        k["s"] = [int(round(k["sonuc"][ad] * 1000)) for ad in adlar]
        del k["sonuc"]
        k.pop("anahtar", None)
        k.pop("tol", None)
    return {"liste": liste, "adlar": adlar, "beklenen": {k: round(v, 4) for k, v in bek.items()}, "ortak": ortak,
            "degiskenler": {k: oran[k] for k in deger if deger[k] is not None},
            "test": {"n": 25000, "uyari": 346, "yuksek": [47, 34, 35], "dusuk": [23, 36, 41]},
            "toplam": int(G.yukle()["n"])}

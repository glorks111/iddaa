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
        sonuc["iyms"] = {"liste": [d(x) for x in iyms[:3]],
                         "iy": d(max(iy, key=lambda x: x.p_model)) if iy else None}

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
    if pg is not None:
        try:
            g = G.mac_icin(p_ms["1"], p_ms["0"], p_ms["2"], float(pg[T > 2.5].sum()))
        except Exception:  # noqa: BLE001
            g = None
        if g:
            _gecmis_bagla(sonuc, g, S, bul, d)

    # ---------------------------------------------- takım formu / puan durumu (ikinci görüş)
    if a.get("takim"):
        try:
            _form_bagla(sonuc, a["takim"])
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
        "n": n, "toplam": g["toplam_mac"], "yaricap": round(g["yaricap"], 2), "olusturma": g["olusturma"],
        "ms": {k: round(v["p"], 4) for k, v in g["ms"].items()},
        "ms_beklenen": {k: round(g["imp"][k], 4) for k in ("1", "0", "2")},
        "au": {k: round(v["p"], 4) for k, v in g["au"].items()},
        "kg": round(g["kg"]["p"], 4), "iy_au": {k: round(v["p"], 4) for k, v in g["iy_au"].items()},
        "skor": [{"skor": x["skor"], "p": round(x["p"], 4)} for x in g["skor"]],
        "korner": g["korner"], "kart": g["kart"], "ornek": g["ornek"],
    }

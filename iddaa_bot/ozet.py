"""Uygulama ekranı için yapılandırılmış özet: beş tahmin + öne çıkan anomaliler (JSON'a çevrilebilir)."""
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

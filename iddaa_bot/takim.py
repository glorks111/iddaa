"""Takım analizi: son maçlar (form), puan durumu, rekabet geçmişi, korner ortalamaları.

Kaynak: Nesine istatistik sayfasının (istatistik.nesine.com/<maç no>) kendi yüklediği servis:
  apistats.nesine.com/api/v3/HeadToHead/<no>/CornerAndCards     son maçlar + skorlar + korner
  apistats.nesine.com/api/v3/HeadToHead/<no>/LeagueTable        puan tablosu
  apistats.nesine.com/api/v3/HeadToHead/<no>/CompetitionHistory aralarındaki maçlar

Form modeli (form_model.json): yalnızca son 6 lig maçı + sezon puan/averajından 1-X-2, 2.5 Üst, KG olasılığı.
football-data'daki ~98 bin maçta eğitildi. Geriye dönük testte oranlara eklendiğinde log-loss neredeyse hiç
değişmedi (form zaten oranlarda); ama oran tahmini ile form AYNI yöndeyken isabet daha yüksek, çeliştiğinde
daha düşük (2.5 Üst %58.4 / %56.2, KG %56.9 / %53.3; tablosuz model %58.5 / %56.5 ve %56.9 / %53.8; 2023+ test, n≈23 bin). Bu yüzden ikinci görüş/uyum
kontrolü olarak kullanılır, olasılığı değiştirmez.
"""
import json
import math
import os

import numpy as np

ADRES = "https://apistats.nesine.com/api/v3/HeadToHead/{no}/{tur}"
TURLER = ("CornerAndCards", "LeagueTable", "CompetitionHistory")
SON = 6

_MODEL = None


def _model():
    global _MODEL
    if _MODEL is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "form_model.json"), encoding="utf-8") as f:
            _MODEL = json.load(f)
    return _MODEL


def _skor(m, obi):
    for s in m.get("SC") or []:
        if s.get("OBI") == obi and s.get("HTS") is not None and s.get("ATS") is not None:
            return int(s["HTS"]), int(s["ATS"])
    return None


def _sev(m, tip, deger):
    """SEV: Type 1 tüm maç, 2 ilk yarı, 3 ikinci yarı; ValueType 1 sarı kart, 2 kırmızı kart, 3 korner ("ev-dep").
    (CRN alanı yalnızca yarı yarı korner verir; sayfadaki Korner & Kart tablosuyla karşılaştırılarak çözüldü.)"""
    for c in m.get("SEV") or []:
        if c.get("Type") != tip:
            continue
        for v in c.get("values") or []:
            if v.get("ValueType") == deger:
                try:
                    a, b = (int(x) for x in str(v.get("Values", "")).split("-"))
                    return a, b
                except ValueError:
                    return None
    return None


def _mac(m, tid):
    """Takımın gözünden bir maç: attığı, yediği, iç saha mı, ilk yarı, korner/kart (lehine, aleyhine)."""
    ms = _skor(m, 99)
    if ms is None:
        return None
    ev = (m.get("HT") or {}).get("TID") == tid
    iy = _skor(m, 1)
    k = _sev(m, 1, 3)
    ki = _sev(m, 2, 3)
    sk = _sev(m, 1, 1)
    at, ye = (ms[0], ms[1]) if ev else (ms[1], ms[0])
    rakip = (m.get("AT") if ev else m.get("HT")) or {}
    return {
        "at": at, "ye": ye, "ev": ev, "rakip": rakip.get("NS") or rakip.get("N") or "",
        "iy": (iy[0], iy[1]) if iy and ev else (iy[1], iy[0]) if iy else None,
        "k": (k[0], k[1]) if k and ev else (k[1], k[0]) if k else None,
        "ki": (ki[0] + ki[1]) if ki else None,
        "kart": (sk[0], sk[1]) if sk and ev else (sk[1], sk[0]) if sk else None,
        "tarih": m.get("FMD") or "", "lig": (m.get("LG") or {}).get("N") or "",
        "s": "G" if at > ye else "B" if at == ye else "M",
    }


def _blok(son, tfft, ft):
    for b in ((son or {}).get("d") or {}).get("ML") or []:
        if b.get("TFT") != tfft:
            continue
        for t in b.get("TT") or []:
            if t.get("FT") == ft:
                return t.get("TMS") or []
    return []


def _ozet(maclar):
    m = [x for x in maclar if x][:SON]
    if not m:
        return None
    n = len(m)
    at = [x["at"] for x in m]
    ye = [x["ye"] for x in m]
    kor = [x["k"] for x in m if x["k"]]
    iy = [sum(x["iy"]) for x in m if x["iy"]]
    return {
        "n": n, "form": "".join(x["s"] for x in m),
        "puan": sum(3 if x["s"] == "G" else 1 if x["s"] == "B" else 0 for x in m) / n,
        "atilan": sum(at) / n, "yenen": sum(ye) / n,
        "ust25": sum(1 for a, b in zip(at, ye) if a + b > 2) / n,
        "kg": sum(1 for a, b in zip(at, ye) if a > 0 and b > 0) / n,
        "iy_gol": sum(iy) / len(iy) if iy else None,
        "korner_lehine": sum(k[0] for k in kor) / len(kor) if kor else None,
        "korner_aleyhine": sum(k[1] for k in kor) / len(kor) if kor else None,
        "sari_kart": (sum(x["kart"][0] for x in m if x["kart"]) / sum(1 for x in m if x["kart"])) if any(x["kart"] for x in m) else None,
        "iy_korner": (sum(x["ki"] for x in m if x["ki"] is not None) / max(1, sum(1 for x in m if x["ki"] is not None)))
        if any(x["ki"] is not None for x in m) else None,
        "maclar": [{k: x[k] for k in ("tarih", "rakip", "ev", "at", "ye", "s", "lig")} for x in m],
    }


def _tablo(tablo, tid):
    """Genel tablodan takım satırı (FT 8 genel, 9 iç saha, 10 deplasman)."""
    for l in ((tablo or {}).get("d") or {}).get("LTL") or []:
        for g in l.get("LTSL") or []:
            for t in g.get("LTTL") or []:
                if t.get("FT") != 8:
                    continue
                satirlar = t.get("LTR") or []
                for r in satirlar:
                    if r.get("TID") == tid:
                        try:
                            ag, yg = (int(x) for x in str(r.get("AVG", "0:0")).split(":"))
                        except ValueError:
                            ag = yg = 0
                        return {"sira": r.get("PST"), "takim_sayisi": len(satirlar), "oynanan": r.get("MC") or 0,
                                "g": r.get("WIN"), "b": r.get("DRW"), "m": r.get("LO"), "puan": r.get("PNT"),
                                "ag": ag, "yg": yg, "lig": l.get("LN") or "", "grup": g.get("TTL") or "",
                                "bolge": (r.get("PRM") or {}).get("N") or ""}
    return None


def _form_olasiliklari(fe, fd, te, td):
    """Yalnız-form modeli (lojistik). Puan tablosu yoksa (kupa, play-off, küçük lig) tablosuz model."""
    if not (fe and fd and fe["n"] >= 4 and fd["n"] >= 4):
        return None
    M = _model()
    x = [fe["atilan"], fe["yenen"], fe["ust25"], fe["kg"], fe["puan"],
         fd["atilan"], fd["yenen"], fd["ust25"], fd["kg"], fd["puan"]]
    if te and td and te["oynanan"] >= 4 and td["oynanan"] >= 4:
        x += [te["puan"] / te["oynanan"] - td["puan"] / td["oynanan"],
              (te["ag"] - te["yg"]) / te["oynanan"] - (td["ag"] - td["yg"]) / td["oynanan"],
              (te["ag"] + te["yg"]) / te["oynanan"] + (td["ag"] + td["yg"]) / td["oynanan"]]
        mu, sd, W = M["mu"], M["sd"], M["modeller"]
    else:
        mu, sd, W = M["mu10"], M["sd10"], M["modeller10"]
    z = np.r_[1.0, (np.array(x) - np.array(mu)) / np.array(sd)]
    p = {k: 1 / (1 + math.exp(-float(np.dot(w, z)))) for k, w in W.items()}
    s = p["1"] + p["0"] + p["2"]
    return {"1": p["1"] / s, "0": p["0"] / s, "2": p["2"] / s, "ust25": p["ust25"], "kg": p["kg"],
            "tablolu": len(x) == 13}


def analiz(veriler, ev_adi="", dep_adi=""):
    """veriler: {"CornerAndCards": json, "LeagueTable": json, "CompetitionHistory": json} (eksik olabilir)."""
    son = veriler.get("CornerAndCards") or veriler.get("LastMatches")
    genel = _blok(son, 1, 5)
    if len(genel) < 2:
        return None
    tid_e, tid_d = genel[0].get("TID"), genel[1].get("TID")
    sonuc = {"ev": {"ad": genel[0].get("N") or ev_adi, "tid": tid_e}, "dep": {"ad": genel[1].get("N") or dep_adi, "tid": tid_d}}
    for taraf, i, tid in (("ev", 0, tid_e), ("dep", 1, tid_d)):
        t = sonuc[taraf]
        t["genel"] = _ozet([_mac(m, tid) for m in genel[i].get("ML") or []])
        yer = _blok(son, 1, 2)
        t["yer"] = _ozet([_mac(m, tid) for m in yer[i].get("ML") or []]) if len(yer) > i else None  # ev: iç saha, dep: deplasman
        lig = _blok(son, 2, 5)
        t["lig"] = _ozet([_mac(m, tid) for m in lig[i].get("ML") or []]) if len(lig) > i else None
        t["tablo"] = _tablo(veriler.get("LeagueTable"), tid)
    h2h = []
    for m in (_blok(veriler.get("CompetitionHistory"), 1, 3)[:1] or [{}])[0].get("ML") or []:
        ms = _skor(m, 99)
        if ms is None:
            continue
        h2h.append({"tarih": m.get("FMD") or "", "ev": (m.get("HT") or {}).get("NS") or (m.get("HT") or {}).get("N"),
                    "dep": (m.get("AT") or {}).get("NS") or (m.get("AT") or {}).get("N"), "skor": f"{ms[0]}-{ms[1]}",
                    "ev_tid": (m.get("HT") or {}).get("TID")})
    sonuc["h2h"] = h2h[:6]
    if h2h:
        g = [(int(x["skor"].split("-")[0]), int(x["skor"].split("-")[1])) for x in h2h[:6]]
        sonuc["h2h_ozet"] = {"n": len(g), "ust25": sum(1 for a, b in g if a + b > 2) / len(g),
                             "kg": sum(1 for a, b in g if a and b) / len(g),
                             "ev_galibiyet": sum(1 for x, (a, b) in zip(h2h, g) if (a > b if x["ev_tid"] == tid_e else b > a)) / len(g),
                             "beraberlik": sum(1 for a, b in g if a == b) / len(g)}
    fe, fd = sonuc["ev"]["lig"] or sonuc["ev"]["genel"], sonuc["dep"]["lig"] or sonuc["dep"]["genel"]
    sonuc["form_olasilik"] = _form_olasiliklari(fe, fd, sonuc["ev"]["tablo"], sonuc["dep"]["tablo"])
    return sonuc

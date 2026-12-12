"""Güncel maçlar için tahmin üretimi (Nesine bülteni + Avrupa oranları + motor).

Her maç için kullanıcının istediği önemli marketlerde (MS, 2,5 A/Ü, KG, İY/MS, skor, İY,
İY 1,5 A/Ü, 3,5 A/Ü, MS+A/Ü, toplam gol):
  - en olası sonuç (YZ) ve oranı eşleşen geçmiş maçlarda kaç kez geldiği,
  - kombinasyonlarda %90+ çıkan sonuçlar (excel yöntemi),
  - oranı en çok benzeyen sonuçlanmış maçların listesi (İY ve MS skorlarıyla).
"""
from __future__ import annotations

import math

import numpy as np

from . import nesine as N
from . import sonuclar as S
from .motor import MIN_N, Motor


def _f(v):
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def _y(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v) * 100, 1)


def _sinyal(s):
    if s is None:
        return None
    return {"yuzde": round(s.yuzde * 100, 1), "n": s.n, "tutan": s.tutan,
            "kombinasyon": s.oran_kombinasyonu, "tolerans": round(s.tolerans * 100)}


def _skor(a, b):
    return "-" if a is None or (isinstance(a, float) and math.isnan(a)) else f"{int(a)}-{int(b)}"


def _adil(oranlar):
    i = [1 / o for o in oranlar]
    return [x / sum(i) for x in i]


def avrupa_deger(mac: dict, av: dict, t: dict) -> list[dict]:
    """Nesine oranı, keskin Avrupa piyasasının (önce Pinnacle, yoksa ortalama) adil oranından yüksek mi?
    Değer = adil ihtimal x Nesine oranı; 1'in üstü uzun vadede kâr demektir."""
    out = []
    if not av:
        return out
    for kaynak, k in (("Pinnacle", ("pin_1", "pin_x", "pin_2")), ("Avrupa ort.", ("a1", "ax", "a2"))):
        o = [_f(av.get(x)) for x in k]
        if all(o) and min(o) > 1:
            for ad, q, no, ao in zip(("MS 1", "MS X", "MS 2"), _adil(o), (t["o1"], t["ox"], t["o2"]), o):
                if no and no > 1:
                    out.append({"sonuc": ad, "nesine_oran": no, "adil_oran": round(1 / q, 2), "avrupa_oran": ao,
                                "deger": round(q * no, 3), "kaynak": kaynak})
            break
    u, a = _f(av.get("a_ust")), _f(av.get("a_alt"))
    if u and a and u > 1 and a > 1:
        qu, qa = _adil([u, a])
        for ad, q, no, ao in (("2.5 Üst", qu, t["o_ust"], u), ("2.5 Alt", qa, t["o_alt"], a)):
            if no and no > 1:
                out.append({"sonuc": ad, "nesine_oran": no, "adil_oran": round(1 / q, 2), "avrupa_oran": ao,
                            "deger": round(q * no, 3), "kaynak": "Avrupa ort."})
    out.sort(key=lambda d: -d["deger"])
    return out


AVRUPA_KOD = {"MS 1": "MS1", "MS X": "MSX", "MS 2": "MS2", "2.5 Üst": "UST2.5", "2.5 Alt": "ALT2.5"}


SUPHELI_PAY = 0.05     # kâr payı çıkarılmış ihtimalde Nesine-Avrupa farkı
FIRSAT_ESLESME = 0.80   # eşleşmede en az %80 gelmiş
FIRSAT_ORAN = 1.50      # Nesine oranı en az 1,50
DARALTMA = 20           # eşleşme yüzdesini küçük örneklemde YZ'ye doğru çeker (n=20 maç kadar ağırlık)


def firsat_puani(p_avrupa, yz, tutan, n, oran, hareket_=None, pay_farki=None):
    """Fırsat puanı = birleşik ihtimal x Nesine oranı x oran hareketi çarpanı.
    Birleşik ihtimal: Avrupa adil ihtimali (keskin piyasa) + YZ + eski maçlardaki eşleşme (daraltılmış).
    Oran hareketi: Nesine oranı ilk görüldüğünden belirgin düştüyse (para girişi / şüpheli hareket) çarpan büyür."""
    yz_ = yz if yz == yz else None
    taban = yz_ if yz_ is not None else (p_avrupa if p_avrupa is not None else tutan / max(n, 1))
    p_esl = (tutan + DARALTMA * taban) / (n + DARALTMA) if n else taban
    if p_avrupa is not None:
        p = 0.5 * p_avrupa + 0.25 * (yz_ if yz_ is not None else p_avrupa) + 0.25 * p_esl
    else:
        p = 0.5 * (yz_ if yz_ is not None else p_esl) + 0.5 * p_esl
    carpan, supheli = 1.0, []
    if hareket_ is not None and hareket_ <= -0.05:          # oran %5+ düştü
        carpan += min(-hareket_, 0.30) / 2
        supheli.append(f"Nesine oranı %{-hareket_ * 100:.0f} düştü")
    # Kâr payları çıkarıldıktan sonra Nesine bu sonuca Avrupa'dan 5+ puan fazla ihtimal veriyorsa
    # (yani normal kâr payından fazla kırmışsa) şüpheli
    if pay_farki is not None and pay_farki >= SUPHELI_PAY:
        carpan += min(pay_farki, 0.15)
        supheli.append(f"Nesine bu sonucu Avrupa'dan {pay_farki * 100:.0f} puan fazla kırmış")
    return p, p_esl, p * oran * carpan, carpan, supheli


def firsatlar(mac: dict, a, deger: list[dict]) -> list[dict]:
    """Eşleşmede %80+ gelmiş, Nesine oranı 1,50+ sonuçlar; fırsat puanına göre sıralı."""
    avr = {AVRUPA_KOD[d["sonuc"]]: (1 / d["adil_oran"], d["avrupa_oran"]) for d in deger}
    out = []
    for grup, kodlar in S.GRUPLAR:
        for kod in kodlar:
            nes = S.NESINE.get(kod)
            no = N.oran(mac, *nes) if nes else None
            ey = a.sonuc[kod]["en_yuksek"]
            if not no or no < FIRSAT_ORAN or not ey or ey.yuzde < FIRSAT_ESLESME or ey.n < MIN_N:
                continue
            pa, ao = avr.get(kod, (None, None))
            hr = N.hareket(mac, *nes)
            im = N.ima(mac, *nes)
            pf = (im - pa) if (im is not None and pa is not None) else None
            p, p_esl, puan, carpan, supheli = firsat_puani(pa, a.sonuc[kod]["yz"], ey.tutan, ey.n, no, hr, pf)
            out.append({"grup": grup, "sonuc": S.ADLAR[kod], "oran": no,
                        "eslesme": round(ey.yuzde * 100, 1), "tutan": ey.tutan, "n": ey.n,
                        "kombinasyon": ey.oran_kombinasyonu,
                        "eslesme_duzeltilmis": round(p_esl * 100, 1),
                        "yz": _y(a.sonuc[kod]["yz"]), "avrupa_ihtimal": _y(pa), "avrupa_oran": ao,
                        "pay_farki": round(pf * 100, 1) if pf is not None else None,
                        "hareket": round(hr * 100, 1) if hr is not None else None,
                        "ihtimal": round(p * 100, 1), "puan": round(puan, 3), "carpan": round(carpan, 3),
                        "supheli": supheli})
    out.sort(key=lambda d: -d["puan"])
    return out[:6]


def mac_analiz(motor: Motor, mac: dict, esik: float, maske=None, eslesen: int = 15) -> dict:
    t = N.temel_oranlar(mac)
    av = mac.get("avrupa") or {}
    if _f(av.get("a1")) and _f(av.get("ax")) and _f(av.get("a2")):
        o1, ox, o2, kaynak = av["a1"], av["ax"], av["a2"], "Avrupa ort."
    else:
        o1, ox, o2, kaynak = t["o1"], t["ox"], t["o2"], "Nesine"
    ust, alt = _f(av.get("a_ust")), _f(av.get("a_alt"))
    if not (ust and alt):
        ust, alt = _f(t["o_ust"]), _f(t["o_alt"])
    if not (o1 and ox and o2) or min(o1, ox, o2) <= 1.0:
        return {}
    x = motor.ozellik(o1, ox, o2, ust, alt)
    a = motor.analiz(x, esik=esik, maske=maske)

    gruplar, yuzde90 = [], []
    for grup, kodlar in S.GRUPLAR:
        satirlar = []
        for kod in kodlar:
            r = a.sonuc[kod]
            nes = S.NESINE.get(kod)
            no = N.oran(mac, *nes) if nes else None
            p = r["yz"] if not math.isnan(r["yz"]) else (r["en_iyi"].yuzde if r["en_iyi"] else 0)
            ey = r["en_yuksek"]
            satirlar.append({
                "sonuc": S.ADLAR[kod], "yz": _y(r["yz"]), "nesine_oran": no,
                "deger": round(p * no, 2) if no else None,
                "en_yuksek": {"yuzde": round(ey.yuzde * 100, 1), "n": ey.n, "tutan": ey.tutan} if ey else None,
            })
            if ey and ey.yuzde >= min(esik, 0.80) and ey.n >= MIN_N:
                im = N.ima(mac, *nes) if nes else None
                yuzde90.append({"grup": grup, "sonuc": S.ADLAR[kod], **_sinyal(ey),
                                "uzlasi": f"{r['oy']}/{r['denenen']}", "yz": _y(r["yz"]),
                                "nesine_oran": no, "ima": _y(im),
                                "fark": round((ey.yuzde - im) * 100, 1) if im is not None else None})
        satirlar.sort(key=lambda s: -(s["yz"] or 0))
        gruplar.append({"grup": grup, "secenekler": satirlar[:3]})
    # En şaşırtıcı (Nesine'nin verdiği ihtimalden en çok fazla gelen) önce
    yuzde90.sort(key=lambda s: (-(s["fark"] if s["fark"] is not None else -99), -s["yuzde"]))
    deger = avrupa_deger(mac, av, t)
    firsat = firsatlar(mac, a, deger)
    # Şüpheli oran hareketleri (şike / para girişi işareti): ilk görülenden %10+ düşüş veya Avrupa'dan çok düşük
    supheli = []
    avr_p = {AVRUPA_KOD[d["sonuc"]]: 1 / d["adil_oran"] for d in deger}
    for kod in ("MS1", "MSX", "MS2", "UST2.5", "ALT2.5", "KGVAR", "KGYOK", "IYMS1/2", "IYMS2/1", "IY1", "IY2"):
        nes = S.NESINE.get(kod)
        hr = N.hareket(mac, *nes)
        no = N.oran(mac, *nes)
        im = N.ima(mac, *nes)
        pf = (im - avr_p[kod]) if (im is not None and kod in avr_p) else None
        if hr is not None and hr > -0.10:
            hr = None if abs(hr) < 0.005 else hr
        if (hr is not None and hr <= -0.10) or (pf is not None and pf >= SUPHELI_PAY):
            supheli.append({"sonuc": S.ADLAR[kod], "oran": no,
                            "hareket": round(hr * 100, 1) if hr is not None else None,
                            "ima": _y(im), "avrupa_ihtimal": _y(avr_p.get(kod)),
                            "pay_farki": round(pf * 100, 1) if pf is not None else None})

    em = motor.eslesen_maclar(x, adet=eslesen, maske=maske)
    eslesenler = [{
        "tarih": r.tarih.strftime("%d.%m.%Y"), "lig": r.lig, "mac": f"{r.ev} - {r.dep}",
        "oran": f"{r.o1:.2f} / {r.ox:.2f} / {r.o2:.2f}",
        "au": f"{r.o_alt:.2f} / {r.o_ust:.2f}" if r.o_ust == r.o_ust and r.o_alt == r.o_alt else "",
        "iy": _skor(r.iyg_ev, r.iyg_dep), "ms": _skor(r.msg_ev, r.msg_dep),
        "fark": round(float(r.fark) * 100, 1),
    } for r in em.itertuples()]

    return {
        "kod": mac["kod"], "tarih": mac["tarih"], "saat": mac["saat"], "lig": mac["lig"],
        "ulke": mac["ulke"], "ev": mac["ev"], "dep": mac["dep"], "mbs": mac.get("mbs"),
        "nesine": {k: t[k] for k in ("o1", "ox", "o2", "o_alt", "o_ust")},
        "avrupa": {k: _f(av.get(k)) for k in ("a1", "ax", "a2", "a_alt", "a_ust", "pin_1", "pin_x",
                                              "pin_2", "b365_1", "b365_x", "b365_2")} if av else None,
        "kaynak": kaynak,
        "adil": {k: round(v * 100, 1) for k, v in a.ozellik.items() if not math.isnan(v)},
        "kombinasyon_sayisi": len(a.kombinasyonlar),
        "gruplar": gruplar, "yuzde90": yuzde90[:20], "deger": deger, "firsat": firsat, "supheli": supheli, "eslesen": eslesenler,
        "kombinasyonlar": [{"ad": k, "tolerans": round(t_ * 100), "n": n} for k, t_, n in a.kombinasyonlar],
        "sinyaller": [s.__dict__ for s in a.sinyaller],
    }


def hepsi(motor: Motor, maclar: list[dict], esik: float = 0.90, log=print) -> list[dict]:
    sonuc = []
    for i, m in enumerate(maclar):
        r = mac_analiz(motor, m, esik)
        if r:
            sonuc.append(r)
        if (i + 1) % 100 == 0:
            log(f"  {i + 1}/{len(maclar)} maç analiz edildi")
    return sonuc

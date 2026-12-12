"""Nesine güncel bülten (maç öncesi) okuyucu.

Kaynak: Nesine'nin kendi sitesinin kullandığı herkese açık bülten JSON'u.
Her çalıştırmada bülten sıkıştırılmış olarak data/nesine/ altına kaydedilir; zamanla
Nesine oranlarının kendi arşivi oluşur (eski iddaa excellerinin aynısı).
"""
from __future__ import annotations

import gzip
import json
import os
from datetime import datetime

import requests

from .gecmis import KOK

URL = "https://cdnbulten.nesine.com/api/bulten/getprebultenfull"
ARSIV = os.path.join(KOK, "nesine")


def cek(kaydet: bool = True) -> list[dict]:
    r = requests.get(URL, timeout=90, headers={"User-Agent": "Mozilla/5.0 (oran-analiz)"})
    r.raise_for_status()
    veri = r.json()
    maclar = cozumle(veri)
    ilk = ilk_oranlar()
    for m in maclar:
        if m["kod"] in ilk:
            m["ilk"] = ilk[m["kod"]]
    if kaydet:
        arsivle(maclar)
    return maclar


# Arşivde saklanan marketler (sonuçlar.py'deki marketler); diğerleri yer kaplamasın
ARSIV_MARKET = {1, 3, 5, 7, 9, 11, 12, 13, 14, 20, 29, 38, 43, 48, 49, 155, 268, 342, 343}


def arsivle(maclar: list[dict]) -> str:
    """Günlük tek dosya: aynı gün tekrar çalışınca maçlar güncellenir (maç saatine yakın oran kalır),
    bültenden düşen (başlamış) maçlar silinmez."""
    os.makedirs(ARSIV, exist_ok=True)
    yol = os.path.join(ARSIV, datetime.now().strftime("%Y%m%d") + ".json.gz")
    eski = {}
    if os.path.exists(yol):
        try:
            with gzip.open(yol, "rt", encoding="utf-8") as f:
                eski = {m["kod"]: m for m in json.load(f)}
        except (OSError, ValueError):
            eski = {}
    zaman = datetime.now().strftime("%d.%m.%Y %H:%M")
    for m in maclar:
        k = dict(m)
        k.pop("avrupa", None)
        k["oranlar"] = {a: v for a, v in m["oranlar"].items() if int(a.split("|")[0]) in ARSIV_MARKET}
        k["cekildi"] = zaman
        # Oran hareketi için maçın ilk görüldüğü oranlar saklanır (günler boyunca taşınır)
        onceki = eski.get(m["kod"]) or {}
        ilk = m.get("ilk") or {}
        k["ilk_oranlar"] = onceki.get("ilk_oranlar") or ilk.get("oranlar") or k["oranlar"]
        k["ilk_cekildi"] = onceki.get("ilk_cekildi") or ilk.get("zaman") or zaman
        k.pop("ilk", None)
        eski[m["kod"]] = k
    with gzip.open(yol, "wt", encoding="utf-8") as f:
        json.dump(list(eski.values()), f, ensure_ascii=False, separators=(",", ":"))
    return yol


def cozumle(veri: dict) -> list[dict]:
    sg = veri["sg"]
    ligler = {l["LID"]: (l.get("N", ""), l.get("CC", "")) for l in sg.get("LA", [])}
    maclar = []
    for e in sg.get("EA", []):
        if e.get("TYPE") != 1 or not e.get("HN"):
            continue
        oranlar = {}
        for m in e.get("MA", []):
            sov = m.get("SOV") or 0.0
            anahtar = f"{m['MTID']}|{float(sov):g}"
            oranlar[anahtar] = [o.get("O") for o in sorted(m.get("OCA", []), key=lambda o: o.get("N", 0))]
        if "1|0" not in oranlar:
            continue
        lig, ulke = ligler.get(e.get("LC"), ("", ""))
        maclar.append({
            "kod": e.get("C"), "tarih": e.get("D"), "saat": e.get("T"),
            "ev": e["HN"], "dep": e["AN"], "lig": lig, "ulke": ulke,
            "mbs": e.get("MA", [{}])[0].get("MBS") if e.get("MA") else None,
            "oranlar": oranlar,
        })
    maclar.sort(key=lambda m: (datetime.strptime(m["tarih"], "%d.%m.%Y"), m["saat"], m["kod"] or 0))
    return maclar


def oran(mac: dict, mtid: int, sov, no: int):
    """Bir maçın Nesine oranını döndürür; oynanamayan (1.00) veya yoksa None."""
    liste = mac["oranlar"].get(f"{mtid}|{float(sov or 0):g}")
    if not liste or no > len(liste):
        return None
    o = liste[no - 1]
    return o if o and o > 1.0 else None


def temel_oranlar(mac: dict) -> dict:
    ms = mac["oranlar"].get("1|0", [None] * 3)
    au = mac["oranlar"].get("12|2.5")
    return {
        "o1": ms[0], "ox": ms[1], "o2": ms[2],
        "o_alt": au[0] if au else None, "o_ust": au[1] if au and len(au) > 1 else None,
    }


def ima(mac: dict, mtid: int, sov, no: int):
    """Nesine oranının verdiği (kâr payı çıkarılmış) ihtimal. Market kapalıysa None."""
    liste = mac["oranlar"].get(f"{mtid}|{float(sov or 0):g}")
    if not liste or no > len(liste) or not liste[no - 1] or liste[no - 1] <= 1.0:
        return None
    acik = [o for o in liste if o and o > 1.0]
    if len(acik) == len(liste):
        return (1 / liste[no - 1]) / sum(1 / o for o in acik)
    return (1 / liste[no - 1]) / 1.17     # bazı seçenekler kapalı: tipik Nesine kâr payı


def ilk_oranlar() -> dict:
    """Arşivdeki tüm günlerden her maçın ilk görüldüğü oranlar: kod -> {oranlar, zaman}."""
    out = {}
    if not os.path.isdir(ARSIV):
        return out
    for ad in sorted(os.listdir(ARSIV)):
        if not ad.endswith(".json.gz"):
            continue
        try:
            with gzip.open(os.path.join(ARSIV, ad), "rt", encoding="utf-8") as f:
                for m in json.load(f):
                    if m.get("kod") not in out:
                        out[m["kod"]] = {"oranlar": m.get("ilk_oranlar") or m.get("oranlar"),
                                         "zaman": m.get("ilk_cekildi") or m.get("cekildi")}
        except (OSError, ValueError):
            continue
    return out


def hareket(mac: dict, mtid: int, sov, no: int):
    """Nesine oranı ilk görüldüğünden bu yana yüzde kaç değişti (eksi = düştü, para giriyor)."""
    ilk = (mac.get("ilk") or {}).get("oranlar") or {}
    liste = ilk.get(f"{mtid}|{float(sov or 0):g}")
    simdi = oran(mac, mtid, sov, no)
    if not liste or no > len(liste) or not simdi or not liste[no - 1] or liste[no - 1] <= 1.0:
        return None
    return simdi / liste[no - 1] - 1

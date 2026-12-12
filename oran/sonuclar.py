"""Maç skorundan tüm iddaa market sonuçlarını üretir.

Her sonuç: kod, Türkçe ad, Nesine market kimliği (MTID, SOV, seçenek no), İY skoru gerekir mi.
Nesine market numaraları sitenin kendi BetListConstants tanımlarından çözüldü.
"""
from __future__ import annotations

import numpy as np

# (kod, ad, (MTID, SOV veya None, seçenek N), iy_gerekli)
SONUCLAR: list[tuple] = []


def _ekle(kod, ad, nesine, iy=False):
    SONUCLAR.append((kod, ad, nesine, iy))


for i, s in enumerate(["1", "X", "2"], 1):
    _ekle(f"MS{s}", f"MS {s}", (1, None, i))
for i, s in enumerate(["1-X", "1-2", "X-2"], 1):
    _ekle(f"CS{s}", f"Çifte Şans {s}", (3, None, i))
for i, s in enumerate(["1", "X", "2"], 1):
    _ekle(f"IY{s}", f"İY {s}", (7, None, i), True)
for i, s in enumerate(["1", "X", "2"], 1):
    _ekle(f"2Y{s}", f"2.Yarı {s}", (9, None, i), True)
for i, s in enumerate(["1/1", "1/X", "1/2", "X/1", "X/X", "X/2", "2/1", "2/X", "2/2"], 1):
    _ekle(f"IYMS{s}", f"İY/MS {s}", (5, None, i), True)
for mt, cizgi in [(11, 1.5), (12, 2.5), (13, 3.5), (155, 4.5)]:
    _ekle(f"ALT{cizgi}", f"{cizgi} Alt", (mt, cizgi, 1))
    _ekle(f"UST{cizgi}", f"{cizgi} Üst", (mt, cizgi, 2))
_ekle("ALT0.5", "0.5 Alt (0-0)", None)
_ekle("UST0.5", "0.5 Üst (gol var)", None)
_ekle("IYALT0.5", "İY 0.5 Alt", None, True)
_ekle("IYUST0.5", "İY 0.5 Üst", None, True)
_ekle("IYALT1.5", "İY 1.5 Alt", (14, 1.5, 1), True)
_ekle("IYUST1.5", "İY 1.5 Üst", (14, 1.5, 2), True)
_ekle("EVALT1.5", "Ev 1.5 Alt", (20, 1.5, 1))
_ekle("EVUST1.5", "Ev 1.5 Üst", (20, 1.5, 2))
_ekle("DEPALT1.5", "Dep 1.5 Alt", (29, 1.5, 1))
_ekle("DEPUST1.5", "Dep 1.5 Üst", (29, 1.5, 2))
_ekle("KGVAR", "KG Var", (38, None, 1))
_ekle("KGYOK", "KG Yok", (38, None, 2))
for i, s in enumerate(["0-1", "2-3", "4-5", "6+"], 1):
    _ekle(f"TG{s}", f"Toplam Gol {s}", (43, None, i))
_ekle("TEK", "Tek", (49, None, 1))
_ekle("CIFT", "Çift", (49, None, 2))
for i, s in enumerate(["1.Y", "Eşit", "2.Y"], 1):
    _ekle(f"ECG{s}", f"En Çok Gol {s}", (48, None, i), True)
for h in (-2.0, -1.0, 1.0, 2.0):
    for i, s in enumerate(["1", "X", "2"], 1):
        _ekle(f"H({h:+g}){s}", f"Handikap ({h:+g}) {s}", (268, h, i))
for mt, cizgi in [(342, 1.5), (343, 2.5)]:
    n = 1
    for au in ("Alt", "Üst"):
        for s in ("1", "X", "2"):
            _ekle(f"MS{s}&{au}{cizgi}", f"MS {s} & {cizgi} {au}", (mt, cizgi, n))
            n += 1

# Maç skoru (Nesine market 777, seçenek sırası sitenin kendi tanımından)
SKORLAR = ["1-0", "2-0", "2-1", "3-0", "3-1", "3-2", "4-0", "4-1", "4-2", "5-0", "5-1", "6-0",
           "0-0", "1-1", "2-2", "3-3", "0-1", "0-2", "1-2", "0-3", "1-3", "2-3", "0-4", "1-4",
           "2-4", "0-5", "1-5", "0-6"]
for i, sk in enumerate(SKORLAR, 1):
    _ekle(f"SKOR{sk}", f"Skor {sk}", (777, None, i))
_ekle("SKORDiğer", "Skor Diğer", (777, None, 29))
# İlk yarı skoru (Nesine oranı eşlenmedi, sadece olasılık)
IY_SKORLAR = ["0-0", "1-0", "0-1", "1-1", "2-0", "0-2", "2-1", "1-2"]
for sk in IY_SKORLAR:
    _ekle(f"IYSKOR{sk}", f"İY Skor {sk}", None, True)
_ekle("IYSKORDiğer", "İY Skor Diğer", None, True)

# Kullanıcının istediği önemli marketler (bariz/oynanamayan 0.5 Üst, ±2 handikap vb. yok)
GRUPLAR = [
    ("MS", ["MS1", "MSX", "MS2"]),
    ("2,5 A/Ü", ["ALT2.5", "UST2.5"]),
    ("KG", ["KGVAR", "KGYOK"]),
    ("İY/MS", [f"IYMS{a}/{b}" for a in "1X2" for b in "1X2"]),
    ("Skor", [f"SKOR{k}" for k in SKORLAR] + ["SKORDiğer"]),
    ("İY", ["IY1", "IYX", "IY2"]),
    ("İY 1,5 A/Ü", ["IYALT1.5", "IYUST1.5"]),
    ("İY Skor", [f"IYSKOR{k}" for k in IY_SKORLAR] + ["IYSKORDiğer"]),
    ("3,5 A/Ü", ["ALT3.5", "UST3.5"]),
    ("MS + 2,5 A/Ü", [f"MS{s}&{au}2.5" for au in ("Alt", "Üst") for s in "1X2"]),
    ("Toplam Gol", ["TG0-1", "TG2-3", "TG4-5", "TG6+"]),
]

KODLAR = [s[0] for s in SONUCLAR]
ADLAR = {s[0]: s[1] for s in SONUCLAR}
NESINE = {s[0]: s[2] for s in SONUCLAR}
IY_GEREKLI = np.array([s[3] for s in SONUCLAR])


def _sonuc(a, b):
    return np.where(a > b, 0, np.where(a == b, 1, 2))


def matris(ev, dep, iy_ev, iy_dep) -> tuple[np.ndarray, np.ndarray]:
    """Skor dizilerinden (N,) -> (N,K) 0/1 sonuç matrisi ve (N,K) geçerlilik maskesi."""
    ev, dep = np.asarray(ev, float), np.asarray(dep, float)
    iy_ev, iy_dep = np.asarray(iy_ev, float), np.asarray(iy_dep, float)
    n = len(ev)
    top = ev + dep
    iy_top = iy_ev + iy_dep
    ms = _sonuc(ev, dep)
    iy = _sonuc(iy_ev, iy_dep)
    ikinci_ev, ikinci_dep = ev - iy_ev, dep - iy_dep
    y2 = _sonuc(ikinci_ev, ikinci_dep)
    ikinci_top = top - iy_top
    ecg = np.where(iy_top > ikinci_top, 0, np.where(iy_top == ikinci_top, 1, 2))
    sut = {}
    for i, s in enumerate(["1", "X", "2"]):
        sut[f"MS{s}"] = ms == i
        sut[f"IY{s}"] = iy == i
        sut[f"2Y{s}"] = y2 == i
    sut["CS1-X"] = ms != 2
    sut["CS1-2"] = ms != 1
    sut["CSX-2"] = ms != 0
    harf = ["1", "X", "2"]
    for a in range(3):
        for b in range(3):
            sut[f"IYMS{harf[a]}/{harf[b]}"] = (iy == a) & (ms == b)
    for c in (0.5, 1.5, 2.5, 3.5, 4.5):
        sut[f"ALT{c}"] = top < c
        sut[f"UST{c}"] = top > c
    for c in (0.5, 1.5):
        sut[f"IYALT{c}"] = iy_top < c
        sut[f"IYUST{c}"] = iy_top > c
    sut["EVALT1.5"], sut["EVUST1.5"] = ev < 1.5, ev > 1.5
    sut["DEPALT1.5"], sut["DEPUST1.5"] = dep < 1.5, dep > 1.5
    sut["KGVAR"] = (ev > 0) & (dep > 0)
    sut["KGYOK"] = ~sut["KGVAR"]
    sut["TG0-1"] = top <= 1
    sut["TG2-3"] = (top >= 2) & (top <= 3)
    sut["TG4-5"] = (top >= 4) & (top <= 5)
    sut["TG6+"] = top >= 6
    sut["TEK"] = top % 2 == 1
    sut["CIFT"] = top % 2 == 0
    for i, s in enumerate(["1.Y", "Eşit", "2.Y"]):
        sut[f"ECG{s}"] = ecg == i
    for h in (-2.0, -1.0, 1.0, 2.0):
        hs = _sonuc(ev + h, dep)
        for i, s in enumerate(harf):
            sut[f"H({h:+g}){s}"] = hs == i
    for c in (1.5, 2.5):
        for au, kosul in (("Alt", top < c), ("Üst", top > c)):
            for i, s in enumerate(harf):
                sut[f"MS{s}&{au}{c}"] = (ms == i) & kosul
    for sk in SKORLAR:
        a, b = map(int, sk.split("-"))
        sut[f"SKOR{sk}"] = (ev == a) & (dep == b)
    sut["SKORDiğer"] = ~np.any([sut[f"SKOR{sk}"] for sk in SKORLAR], axis=0)
    for sk in IY_SKORLAR:
        a, b = map(int, sk.split("-"))
        sut[f"IYSKOR{sk}"] = (iy_ev == a) & (iy_dep == b)
    sut["IYSKORDiğer"] = ~np.any([sut[f"IYSKOR{sk}"] for sk in IY_SKORLAR], axis=0)
    y = np.zeros((n, len(KODLAR)), dtype=np.float32)
    for j, k in enumerate(KODLAR):
        y[:, j] = sut[k]
    iy_var = ~np.isnan(iy_ev) & ~np.isnan(iy_dep)
    gecerli = np.ones_like(y, dtype=bool)
    gecerli[:, IY_GEREKLI] = iy_var[:, None]
    y[~gecerli] = 0
    return y, gecerli

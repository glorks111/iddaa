"""Geri test: motor gerçekten tutuyor mu?

Son sezonların maçları "bugünkü maç" gibi motora verilir; motor sadece o tarihten önceki
maçları görür. İki şey ölçülür:
  1) Her markette YZ'nin en olası dediği sonuç gerçekte yüzde kaç tuttu (MS, A/Ü, KG, İY/MS, skor...).
  2) Excel yöntemi: bir kombinasyonda %80/%85/%90/%95+ gelmiş sonuçlar gerçekte yüzde kaç tuttu.
Oranı bilinen marketlerde (MS, 2,5 A/Ü) kâr/zarar da hesaplanır.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import sonuclar as S
from .gecmis import guncel_sezon
from .motor import MIN_N, ONEMLI, Motor
from .tahmin import FIRSAT_ESLESME, FIRSAT_ORAN, firsat_puani

ORAN_KOLON = {"MS1": "o1", "MSX": "ox", "MS2": "o2", "UST2.5": "o_ust", "ALT2.5": "o_alt"}
DILIMLER = [0.80, 0.85, 0.90, 0.95, 1.01]


def calistir(gecmis: pd.DataFrame, ornek: int = 1200, esik: float = 0.90, tohum: int = 7,
             log=print) -> dict:
    son = guncel_sezon()
    havuz = gecmis[(gecmis["sezon"] >= son - 1) & gecmis["o_ust"].notna() & gecmis["iyg_ev"].notna()]
    if havuz.empty:
        return {}
    baslangic = havuz["tarih"].min()
    egitim = gecmis[gecmis["tarih"] < baslangic]
    motor = Motor(egitim)
    test = havuz.sample(min(ornek, len(havuz)), random_state=tohum)
    Y, M = S.matris(test["msg_ev"], test["msg_dep"], test["iyg_ev"], test["iyg_dep"])
    kol = {k: S.KODLAR.index(k) for k in ONEMLI}
    secim, sinyal, surpriz, firsat = [], [], [], []
    for i, (_, r) in enumerate(test.iterrows()):
        x = motor.ozellik(r["o1"], r["ox"], r["o2"], r["o_ust"], r["o_alt"])
        a = motor.analiz(x, esik=esik)
        for grup, kodlar in S.GRUPLAR:
            en = max(kodlar, key=lambda k: -1 if np.isnan(a.sonuc[k]["yz"]) else a.sonuc[k]["yz"])
            j = kol[en]
            if not M[i, j]:
                continue
            ok = ORAN_KOLON.get(en)
            secim.append({"grup": grup, "kod": en, "yz": a.sonuc[en]["yz"], "tuttu": bool(Y[i, j]),
                          "oran": r[ok] if ok else np.nan})
            for k in kodlar:
                ey = a.sonuc[k]["en_yuksek"]
                if ey and ey.yuzde >= DILIMLER[0] and ey.n >= MIN_N and M[i, kol[k]]:
                    ok = ORAN_KOLON.get(k)
                    sinyal.append({"grup": grup, "sonuc": S.ADLAR[k], "soylenen": ey.yuzde, "n": ey.n,
                                   "tuttu": bool(Y[i, kol[k]]), "oran": r[ok] if ok else np.nan})
        # Oranın verdiği ihtimalden fazla gelmiş görünen sonuçlar (MS, 2,5 A/Ü: geçmiş oranı var)
        i1 = 1 / np.array([r["o1"], r["ox"], r["o2"]]); i2 = 1 / np.array([r["o_ust"], r["o_alt"]])
        im = {"MS1": i1[0] / i1.sum(), "MSX": i1[1] / i1.sum(), "MS2": i1[2] / i1.sum(),
              "UST2.5": i2[0] / i2.sum(), "ALT2.5": i2[1] / i2.sum()}
        for k, q in im.items():
            # Sayfadaki fırsat kuralı: eşleşme %80+, oran 1,50+, puan = birleşik ihtimal x oran
            ey = a.sonuc[k]["en_yuksek"]
            o = r[ORAN_KOLON[k]]
            if ey and ey.yuzde >= FIRSAT_ESLESME and ey.n >= MIN_N and o >= FIRSAT_ORAN:
                p, _, puan, _, _ = firsat_puani(q, a.sonuc[k]["yz"], ey.tutan, ey.n, o)
                firsat.append({"yz": p, "ev": puan, "tuttu": bool(Y[i, kol[k]]), "oran": o})
            d = a.deger(k, q)
            if d and d[0] > 0.03:
                surpriz.append({"ima": q, "eslesme": d[1], "tuttu": bool(Y[i, kol[k]]), "oran": r[ORAN_KOLON[k]]})
        if (i + 1) % 200 == 0:
            log(f"  geri test {i + 1}/{len(test)}")
    sc, sg = pd.DataFrame(secim), pd.DataFrame(sinyal)
    pazar = sc.groupby("grup", sort=False).agg(mac=("tuttu", "size"), isabet=("tuttu", "mean"),
                                               yz_ortalama=("yz", "mean")).reset_index()
    oranli = sc.dropna(subset=["oran"])
    roi = oranli.groupby("grup", sort=False).apply(
        lambda d: (d["tuttu"] * d["oran"]).sum() / len(d) - 1, include_groups=False)
    pazar["kar_zarar"] = pazar["grup"].map(roi)
    if len(sg):
        sg["dilim"] = pd.cut(sg["soylenen"], DILIMLER, right=False,
                             labels=["%80-85", "%85-90", "%90-95", "%95+"])
        excel = sg.groupby("dilim", observed=True).agg(
            sinyal=("tuttu", "size"), soylenen=("soylenen", "mean"), gercek=("tuttu", "mean")).reset_index()
        excel_grup = sg[sg["soylenen"] >= 0.90].groupby("grup", sort=False).agg(
            sinyal=("tuttu", "size"), soylenen=("soylenen", "mean"), gercek=("tuttu", "mean")).reset_index()
    else:
        excel = excel_grup = pd.DataFrame()
    ozet = {"egitim_mac": len(egitim), "test_mac": len(test), "test_baslangic": str(baslangic.date())}
    fr = pd.DataFrame(firsat)
    if len(fr):
        tablo = []
        for esik_ev in (0.0, 0.95, 1.0, 1.05):
            f = fr[fr["ev"] >= esik_ev]
            if len(f):
                tablo.append({"deger_esigi": esik_ev, "sinyal": len(f), "yz": f["yz"].mean(), "gercek": f["tuttu"].mean(),
                              "ort_oran": f["oran"].mean(), "kar": (f["tuttu"] * f["oran"]).sum() / len(f) - 1})
        firsat_tablo = pd.DataFrame(tablo)
    else:
        firsat_tablo = pd.DataFrame()
    sp = pd.DataFrame(surpriz)
    if len(sp):
        ozet.update({"surpriz_sinyal": len(sp), "surpriz_ima": sp["ima"].mean(), "surpriz_eslesme": sp["eslesme"].mean(),
                     "surpriz_gercek": sp["tuttu"].mean(), "surpriz_kar": (sp["tuttu"] * sp["oran"]).sum() / len(sp) - 1})
    return {"ozet": ozet, "pazar": pazar, "excel": excel, "excel_grup": excel_grup, "firsat": firsat_tablo, "detay": sc}

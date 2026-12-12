"""Oran kombinasyonu eşleştirme motoru + YZ benzerlik modeli.

Eski iddaa excellerindeki yöntemin otomatik hâli:
  1) Analiz edilen maçın oranları seçilir (MS1, MSX, MS2, 2,5 Üst ve kombinasyonları).
  2) Bu oranlara eşit/çok yakın oranlı, sonuçlanmış geçmiş maçlar bulunur.
  3) Bu maçlarda önemli marketlerin (MS, A/Ü, KG, İY, İY/MS, skor...) her sonucunun kaç kez geldiği sayılır.
  4) 15 oran seçimi x 4 tolerans denenir; her market için en çok gelen sonuç ve en yüksek yüzde bulunur.

Farklı bahis şirketlerinin kâr payı farklı olduğu için oranlar karşılaştırılmadan önce
"adil orana" (kâr payı çıkarılmış olasılık) çevrilir.

YZ katmanı: ağırlıklı k-en-yakın-komşu (kNN) — oran uzayında en benzer 400 geçmiş maçın
sonuçlarından, yakınlığa göre ağırlıklandırılmış olasılık.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import sonuclar as S

OZELLIKLER = ["MS1", "MSX", "MS2", "Ü2.5"]
TOLERANSLAR = [0.01, 0.02, 0.04, 0.07]   # adil olasılıkta göreli fark (≈ oranda ±%1 … ±%7)
MIN_N = 15
KNN_K = 400
ONEMLI = [k for _, kodlar in S.GRUPLAR for k in kodlar]
ONEMLI_IDX = np.array([S.KODLAR.index(k) for k in ONEMLI])


def _simetrik() -> np.ndarray:
    """Ev/deplasman yer değiştirince değişmeyen sonuçlar (A/Ü, KG, toplam gol, beraberlikler...).
    Yönlü sonuçlar (MS 1, İY 2, skor 2-1...) sadece MS1 veya MS2 oranını içeren kombinasyonlarla eşleşir;
    yoksa ev sahibi favori ve deplasman favori maçlar aynı kümeye girer."""
    sk = [(a, b, c, d) for a in range(7) for b in range(7) for c in range(a + 1) for d in range(b + 1)]
    ev, dep, iev, idep = (np.array(x) for x in zip(*sk))
    y1, _ = S.matris(ev, dep, iev, idep)
    y2, _ = S.matris(dep, ev, idep, iev)
    return (y1[:, ONEMLI_IDX] == y2[:, ONEMLI_IDX]).all(axis=0)


SIMETRIK = _simetrik()


def adil(o1, ox, o2):
    """1X2 oranlarından kâr payı çıkarılmış olasılıklar."""
    i = np.array([1 / o1, 1 / ox, 1 / o2], dtype=float)
    return i / i.sum(axis=0)


def adil_au(ust, alt):
    if ust is None or alt is None or not (ust > 1 and alt > 1):
        return np.nan
    iu, ia = 1 / ust, 1 / alt
    return iu / (iu + ia)


def wilson_alt(p, n, z=1.645):
    """%90 güvenle gerçek oranın alt sınırı (küçük örneklemi cezalandırır)."""
    if n <= 0:
        return 0.0
    m = p + z * z / (2 * n)
    s = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (m - s) / (1 + z * z / n)


def wilson_v(p, n, z=1.645):
    n = np.maximum(np.asarray(n, float), 1)
    m = p + z * z / (2 * n)
    s = z * np.sqrt(np.maximum(p * (1 - p) / n + z * z / (4 * n * n), 0))
    return (m - s) / (1 + z * z / n)


@dataclass
class Sinyal:
    kod: str
    ad: str
    oran_kombinasyonu: str
    tolerans: float
    n: int
    tutan: int
    yuzde: float
    guven: float


@dataclass
class Analiz:
    ozellik: dict
    sinyaller: list = field(default_factory=list)        # önemli marketlerde eşik üstü (kombinasyon bazında)
    kombinasyonlar: list = field(default_factory=list)   # (ad, tol, n)
    sonuc: dict = field(default_factory=dict)            # kod -> {en_iyi, en_yuksek, oy, denenen, yz}
    knn: np.ndarray | None = None
    P: list = field(default_factory=list)                # kombinasyon başına (K,) gelme oranı
    N: list = field(default_factory=list)                # kombinasyon başına (K,) eşleşen maç

    def deger(self, kod: str, q: float, min_n: int = MIN_N, z: float = 1.645):
        """Sürpriz/değer: eşleşmede gelme oranının güven alt sınırı, oranın verdiği ihtimali (q) ne kadar aşıyor?
        En iyi kombinasyonu döndürür: (fark, p, n, tutan, kombinasyon, tolerans) ya da None."""
        if not self.P:
            return None
        j = ONEMLI.index(kod)
        p = np.array([x[j] for x in self.P])
        n = np.array([x[j] for x in self.N])
        ok = n >= min_n
        if not ok.any():
            return None
        lb = wilson_v(p, n, z)
        f = np.where(ok, lb - q, -9)
        c = int(np.argmax(f))
        ad, t, _ = self.kombinasyonlar[c]
        return float(f[c]), float(p[c]), int(n[c]), int(round(p[c] * n[c])), ad, t


class Motor:
    def __init__(self, gecmis: pd.DataFrame):
        g = gecmis.reset_index(drop=True)
        self.g = g
        q = adil(g["o1"].to_numpy(), g["ox"].to_numpy(), g["o2"].to_numpy())
        qu = np.array([adil_au(u, a) for u, a in zip(g["o_ust"].to_numpy(), g["o_alt"].to_numpy())])
        self.X = np.vstack([q[0], q[1], q[2], qu]).T.astype(np.float64)   # (N,4)
        Y, M = S.matris(g["msg_ev"], g["msg_dep"], g["iyg_ev"], g["iyg_dep"])
        # sadece önemli marketler tutulur (hız + bellek)
        self.Y, self.M = Y[:, ONEMLI_IDX], M[:, ONEMLI_IDX]
        self.YM = self.Y * self.M

    def ozellik(self, o1, ox, o2, ust=None, alt=None) -> np.ndarray:
        q = adil(o1, ox, o2)
        return np.array([q[0], q[1], q[2], adil_au(ust, alt)])

    # ------------------------------------------------------------------
    def analiz(self, x: np.ndarray, esik: float = 0.90, min_n: int = MIN_N,
               maske: np.ndarray | None = None) -> Analiz:
        X, YM, M = self.X, self.YM, self.M
        if maske is not None:
            X, YM, M = X[maske], YM[maske], M[maske]
        mevcut = [i for i in range(4) if not np.isnan(x[i])]
        fark = {i: np.abs(X[:, i] / x[i] - 1.0) for i in mevcut}
        yakin = {(i, t): fark[i] <= t for i in mevcut for t in TOLERANSLAR}
        a = Analiz(ozellik={OZELLIKLER[i]: float(x[i]) for i in range(4)})

        K = len(ONEMLI)
        en_iyi_g = np.full(K, -1.0)
        en_iyi = [None] * K
        en_yuksek_p = np.full(K, -1.0)
        en_yuksek = [None] * K
        oy = np.zeros(K)
        denenen = np.zeros(K)
        for r in range(1, len(mevcut) + 1):
            for alt_kume in itertools.combinations(mevcut, r):
                ad = "+".join(OZELLIKLER[i] for i in alt_kume)
                for t in TOLERANSLAR:
                    m = yakin[(alt_kume[0], t)]
                    for i in alt_kume[1:]:
                        m = m & yakin[(i, t)]
                    n_satir = int(m.sum())
                    if n_satir < min_n:
                        continue
                    n = M[m].sum(axis=0)
                    tut = YM[m].sum(axis=0)
                    p = np.where(n > 0, tut / np.maximum(n, 1), 0.0)
                    a.kombinasyonlar.append((ad, t, n_satir))
                    yonlu_ok = (0 in alt_kume) or (2 in alt_kume)
                    a.P.append(p)
                    a.N.append(np.where(yonlu_ok | SIMETRIK, n, 0))
                    gecerli = (n >= min_n) & (yonlu_ok | SIMETRIK)
                    denenen += gecerli
                    for j in np.nonzero(gecerli)[0]:
                        pj, nj = float(p[j]), int(n[j])
                        g = wilson_alt(pj, nj)
                        if g > en_iyi_g[j]:
                            en_iyi_g[j] = g
                            en_iyi[j] = Sinyal(ONEMLI[j], S.ADLAR[ONEMLI[j]], ad, t, nj, int(tut[j]), pj, g)
                        if pj > en_yuksek_p[j] or (pj == en_yuksek_p[j] and nj > en_yuksek[j].n):
                            en_yuksek_p[j] = pj
                            en_yuksek[j] = Sinyal(ONEMLI[j], S.ADLAR[ONEMLI[j]], ad, t, nj, int(tut[j]), pj, g)
                        if pj >= esik:
                            oy[j] += 1
                            a.sinyaller.append(Sinyal(ONEMLI[j], S.ADLAR[ONEMLI[j]], ad, t, nj,
                                                      int(tut[j]), pj, g))
                    break   # en dar yeterli tolerans bulundu
        a.knn = self.knn(x, X, YM, M)
        for j, kod in enumerate(ONEMLI):
            a.sonuc[kod] = {"en_iyi": en_iyi[j], "en_yuksek": en_yuksek[j], "oy": int(oy[j]),
                            "denenen": int(denenen[j]), "yz": float(a.knn[j])}
        return a

    def knn(self, x, X=None, YM=None, M=None, k: int = KNN_K) -> np.ndarray:
        X = self.X if X is None else X
        YM = self.YM if YM is None else YM
        M = self.M if M is None else M
        kol = [0, 2] + ([3] if not np.isnan(x[3]) else [])
        Z = X[:, kol]
        idx = np.nonzero(~np.isnan(Z).any(axis=1))[0]
        if len(idx) == 0:
            return np.full(len(ONEMLI), np.nan)
        d = np.sqrt(((Z[idx] - x[kol]) ** 2).sum(axis=1))
        k = min(k, len(idx))
        sec = np.argpartition(d, k - 1)[:k]
        dd = d[sec]
        h = max(float(np.median(dd)), 1e-4)
        w = np.exp(-(dd / h) ** 2)
        satir = idx[sec]
        pay = (YM[satir] * w[:, None]).sum(axis=0)
        payda = (M[satir] * w[:, None]).sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(payda > 0, pay / payda, np.nan)

    def eslesen_maclar(self, x: np.ndarray, adet: int = 25, maske=None) -> pd.DataFrame:
        """Excel'deki gibi: oranları en çok benzeyen sonuçlanmış maçlar (en yakından uzağa)."""
        X = self.X if maske is None else self.X[maske]
        g = self.g if maske is None else self.g[maske]
        kol = [i for i in range(4) if not np.isnan(x[i])]
        Z = X[:, kol]
        uygun = ~np.isnan(Z).any(axis=1)
        if not uygun.any():
            kol = [0, 1, 2]
            Z = X[:, kol]
            uygun = ~np.isnan(Z).any(axis=1)
        idx = np.nonzero(uygun)[0]
        d = np.abs(Z[idx] / x[kol] - 1).max(axis=1)   # en kötü oran farkı
        k = min(adet, len(idx))
        sira = np.argsort(d)[:k]
        out = g.iloc[idx[sira]][["tarih", "lig", "ev", "dep", "o1", "ox", "o2", "o_ust", "o_alt",
                                 "iyg_ev", "iyg_dep", "msg_ev", "msg_dep"]].copy()
        out["fark"] = d[sira]
        return out

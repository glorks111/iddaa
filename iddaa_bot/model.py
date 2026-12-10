"""Olasılık modelleri.

Gol modeli: ev/deplasman x 1.yarı/2.yarı dört bağımsız Poisson; maç sonu skora
Dixon-Coles düşük skor düzeltmesi (rho). Parametreler: lam_ev, lam_dep, f (ilk yarı payı), rho.

Korner modeli: aynı dört boyutlu yapı, Poisson yerine (aşırı yayılımlı) negatif binom.
Parametreler: mu_ev, mu_dep, f, k (yayılım).

Her iki model de bütün olası maç durumlarını (ızgara) ve olasılıklarını üretir;
pazar sonuçları bu ızgara üzerinde mantıksal maskelerdir.
"""
import numpy as np
from scipy.special import gammaln


def _poisson(r, lam):
    lam = max(float(lam), 1e-12)
    return np.exp(r * np.log(lam) - lam - gammaln(r + 1))


class Izgara:
    """4 boyutlu durum uzayı: (ev 1Y, dep 1Y, ev 2Y, dep 2Y)."""

    def __init__(self, n):
        self.n = n
        r = np.arange(n)
        h1, a1, h2, a2 = np.meshgrid(r, r, r, r, indexing="ij")
        self.h1, self.a1, self.h2, self.a2 = (x.ravel() for x in (h1, a1, h2, a2))
        self.H = self.h1 + self.h2
        self.A = self.a1 + self.a2
        self.T = self.H + self.A
        self.T1 = self.h1 + self.a1
        self.T2 = self.h2 + self.a2


GOL = Izgara(9)
KORNER = Izgara(14)
KART = Izgara(8)


def _dc_tau(H, A, l1, l2, rho):
    t = np.ones(H.shape)
    t[(H == 0) & (A == 0)] = 1 - l1 * l2 * rho
    t[(H == 0) & (A == 1)] = 1 + l1 * rho
    t[(H == 1) & (A == 0)] = 1 + l2 * rho
    t[(H == 1) & (A == 1)] = 1 - rho
    return np.clip(t, 1e-6, None)


def gol_olasiliklari(lam_ev, lam_dep, f, rho, g=GOL):
    r = np.arange(g.n)
    pe1 = _poisson(r, lam_ev * f)
    pd1 = _poisson(r, lam_dep * f)
    pe2 = _poisson(r, lam_ev * (1 - f))
    pd2 = _poisson(r, lam_dep * (1 - f))
    p = pe1[g.h1] * pd1[g.a1] * pe2[g.h2] * pd2[g.a2]
    p = p * _dc_tau(g.H, g.A, lam_ev, lam_dep, rho)
    return p / p.sum()


def _nb(r, mu, k):
    # k büyüdükçe Poisson'a yaklaşır; varyans = mu + mu^2/k
    k = max(float(k), 1e-3)
    mu = max(float(mu), 1e-12)
    # nbinom(n=k, p=k/(k+mu))
    return np.exp(gammaln(r + k) - gammaln(k) - gammaln(r + 1) + k * np.log(k / (k + mu)) + r * np.log(mu / (k + mu)))


def korner_olasiliklari(mu_ev, mu_dep, f, k, g=KORNER):
    r = np.arange(g.n)
    pe1 = _nb(r, mu_ev * f, k * f)
    pd1 = _nb(r, mu_dep * f, k * f)
    pe2 = _nb(r, mu_ev * (1 - f), k * (1 - f))
    pd2 = _nb(r, mu_dep * (1 - f), k * (1 - f))
    p = pe1[g.h1] * pd1[g.a1] * pe2[g.h2] * pd2[g.a2]
    return p / p.sum()


def marj_ayikla(oranlar):
    """Tam (bütün sonuçları açık) bir pazarın kâr payını 'power' yöntemiyle ayıklar.
    Uzun oranlardaki fazla kâr payını (favori-uzun oran yanlılığı) dikkate alır."""
    q = 1.0 / np.asarray(oranlar, float)
    if len(q) < 2:
        return q
    lo, hi = (1.0, 4.0) if q.sum() > 1 else (0.2, 1.0)
    for _ in range(80):
        k = (lo + hi) / 2
        if (q ** k).sum() > 1:
            lo = k
        else:
            hi = k
    p = q ** ((lo + hi) / 2)
    return p / p.sum()


def kart_olasiliklari(mu_ev, mu_dep, f, k):
    return korner_olasiliklari(mu_ev, mu_dep, f, k, g=KART)

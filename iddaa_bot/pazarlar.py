"""Pazar anlamları: her pazar kodunun (st) her sonucunu modelin durum uzayında bir
olaya (maske) ya da olasılık fonksiyonuna çevirir.

Sonuç tanımı: {"ad": str, "uzay": "gol"|"korner"|None, "maske": np.array|None,
               "fn": callable(ctx)->olasılık}
"""
import re
import numpy as np

from .model import GOL, KORNER, KART

G, K, C = GOL, KORNER, KART
ANAHTAR = {"gol": "pg", "korner": "pk", "kart": "pc"}


def _m(uzay, maske, ad):
    maske = np.asarray(maske, bool)
    anahtar = ANAHTAR[uzay]
    return {"ad": ad, "uzay": uzay, "maske": maske,
            "fn": lambda ctx, m=maske, a=anahtar: float(ctx[a][m].sum())}


def _fn(ad, fn, yaklasik=False):
    return {"ad": ad, "uzay": None, "maske": None, "fn": fn, "yaklasik": yaklasik}


def _sonuc3(H, A):
    return [H > A, H == A, H < A]


def _au(x, L):
    return [x < L, x > L]


# ---------------------------------------------------------------- gol pazarları
def gol_pazari(st, sov, n_sonuc, adlar):
    """Bilinen gol pazarları. Bilinmiyorsa None."""
    H, A, T = G.H, G.A, G.T
    h1, a1, h2, a2, T1, T2 = G.h1, G.a1, G.h2, G.a2, G.T1, G.T2
    L = sov
    tablo = {
        1: (["1", "0", "2"], lambda: _sonuc3(H, A)),
        88: (["İY 1", "İY 0", "İY 2"], lambda: _sonuc3(h1, a1)),
        36: (["2Y 1", "2Y 0", "2Y 2"], lambda: _sonuc3(h2, a2)),
        92: (["1-0", "1-2", "0-2"], lambda: [H >= A, H != A, H <= A]),
        77: (["İY 1-0", "İY 1-2", "İY 0-2"], lambda: [h1 >= a1, h1 != a1, h1 <= a1]),
        100: ([f"H{L:+g} 1", f"H{L:+g} 0", f"H{L:+g} 2"], lambda: _sonuc3(H + L, A)),
        101: ([f"{L} Alt", f"{L} Üst"], lambda: _au(T, L)),
        60: ([f"İY {L} Alt", f"İY {L} Üst"], lambda: _au(T1, L)),
        603: ([f"Ev {L} Alt", f"Ev {L} Üst"], lambda: _au(H, L)),
        604: ([f"Dep {L} Alt", f"Dep {L} Üst"], lambda: _au(A, L)),
        722: ([f"Ev İY {L} Alt", f"Ev İY {L} Üst"], lambda: _au(h1, L)),
        723: ([f"Dep İY {L} Alt", f"Dep İY {L} Üst"], lambda: _au(a1, L)),
        7: ([f"1&{L}A", f"0&{L}A", f"2&{L}A", f"1&{L}Ü", f"0&{L}Ü", f"2&{L}Ü"],
            lambda: [r & u for u in _au(T, L) for r in _sonuc3(H, A)]),
        724: ([f"İY1&İY{L}A", f"İY0&İY{L}A", f"İY2&İY{L}A", f"İY1&İY{L}Ü", f"İY0&İY{L}Ü", f"İY2&İY{L}Ü"],
              lambda: [r & u for u in _au(T1, L) for r in _sonuc3(h1, a1)]),
        700: ([f"{L}A&KG Var", f"{L}Ü&KG Var", f"{L}A&KG Yok", f"{L}Ü&KG Yok"],
              lambda: [u & k for k in [(H > 0) & (A > 0), (H == 0) | (A == 0)] for u in _au(T, L)]),
        698: (["1&KG Var", "1&KG Yok", "0&KG Var", "0&KG Yok", "2&KG Var", "2&KG Yok"],
              lambda: [r & k for r in _sonuc3(H, A) for k in [(H > 0) & (A > 0), (H == 0) | (A == 0)]]),
        699: (["İY1&İYKG Var", "İY1&İYKG Yok", "İY0&İYKG Var", "İY0&İYKG Yok", "İY2&İYKG Var", "İY2&İYKG Yok"],
              lambda: [r & k for r in _sonuc3(h1, a1) for k in [(h1 > 0) & (a1 > 0), (h1 == 0) | (a1 == 0)]]),
        90: (["1/1", "1/0", "1/2", "0/1", "0/0", "0/2", "2/1", "2/0", "2/2"],
             lambda: [i & m for i in _sonuc3(h1, a1) for m in _sonuc3(H, A)]),
        91: (["Tek", "Çift"], lambda: [T % 2 == 1, T % 2 == 0]),
        719: (["İY Tek", "İY Çift"], lambda: [T1 % 2 == 1, T1 % 2 == 0]),
        4: (["0-1 gol", "2-3 gol", "4-5 gol", "6+ gol"],
            lambda: [T <= 1, (T >= 2) & (T <= 3), (T >= 4) & (T <= 5), T >= 6]),
        89: (["KG Var", "KG Yok"], lambda: [(H > 0) & (A > 0), (H == 0) | (A == 0)]),
        720: (["İY KG Var", "İY KG Yok"], lambda: [(h1 > 0) & (a1 > 0), (h1 == 0) | (a1 == 0)]),
        821: (["2Y KG Var", "2Y KG Yok"], lambda: [(h2 > 0) & (a2 > 0), (h2 == 0) | (a2 == 0)]),
        6: (["Gol 1Y fazla", "Gol eşit", "Gol 2Y fazla"], lambda: _sonuc3(T1, T2)),
        84: (["Ev golü 1Y fazla", "Ev golü eşit", "Ev golü 2Y fazla"], lambda: _sonuc3(h1, h2)),
        85: (["Dep golü 1Y fazla", "Dep golü eşit", "Dep golü 2Y fazla"], lambda: _sonuc3(a1, a2)),
        69: (["Ev iki yarıyı kazanır", "Ev iki yarıyı kazanamaz"], lambda: [(h1 > a1) & (h2 > a2), ~((h1 > a1) & (h2 > a2))]),
        72: (["Dep iki yarıyı kazanır", "Dep iki yarıyı kazanamaz"], lambda: [(h1 < a1) & (h2 < a2), ~((h1 < a1) & (h2 < a2))]),
        727: (["Ev bir yarı kazanır", "Ev hiç yarı kazanamaz"], lambda: [(h1 > a1) | (h2 > a2), ~((h1 > a1) | (h2 > a2))]),
        728: (["Dep bir yarı kazanır", "Dep hiç yarı kazanamaz"], lambda: [(h1 < a1) | (h2 < a2), ~((h1 < a1) | (h2 < a2))]),
        861: (["Ev iki yarıda gol atar", "Atamaz"], lambda: [(h1 > 0) & (h2 > 0), ~((h1 > 0) & (h2 > 0))]),
        862: (["Dep iki yarıda gol atar", "Atamaz"], lambda: [(a1 > 0) & (a2 > 0), ~((a1 > 0) & (a2 > 0))]),
        729: (["İki yarı da 1.5 Alt", "Değil"], lambda: [(T1 < 1.5) & (T2 < 1.5), ~((T1 < 1.5) & (T2 < 1.5))]),
        730: (["İki yarı da 1.5 Üst", "Değil"], lambda: [(T1 > 1.5) & (T2 > 1.5), ~((T1 > 1.5) & (T2 > 1.5))]),
        528: (["İki yarı da 1.5 Alt", "Değil"], lambda: [(T1 < 1.5) & (T2 < 1.5), ~((T1 < 1.5) & (T2 < 1.5))]),
        529: (["İki yarı da 1.5 Üst", "Değil"], lambda: [(T1 > 1.5) & (T2 > 1.5), ~((T1 > 1.5) & (T2 > 1.5))]),
    }
    if st in tablo:
        ad_list, maskeler = tablo[st]
        ms = maskeler()
        if len(ms) != n_sonuc:
            return None
        return [_m("gol", m, a) for m, a in zip(ms, ad_list)]

    if st in (86, 717) and adlar and all(adlar):  # Maç skoru / İY skoru
        x, y = (H, A) if st == 86 else (h1, a1)
        on = "" if st == 86 else "İY "
        out, kapsanan = [], np.zeros(x.shape, bool)
        for a in adlar:
            mm = re.match(r"\s*(\d+)\s*[:\-]\s*(\d+)", a)
            if mm:
                mk = (x == int(mm.group(1))) & (y == int(mm.group(2)))
                kapsanan |= mk
                out.append(("skor", mk, on + a.strip()))
            else:
                out.append(("diger", None, on + "Diğer skor"))
        return [_m("gol", ~kapsanan if t == "diger" else mk, a) for t, mk, a in out]

    if st == 87 and n_sonuc == 3:  # İlk golü hangi takım atar: 1 / Gol olmaz / 2
        def ilk(ctx, taraf):
            le, ld = ctx["gp"][0], ctx["gp"][1]
            p0 = float(ctx["pg"][G.T == 0].sum())
            return (1 - p0) * (le if taraf == 1 else ld) / (le + ld)
        return [_fn("İlk golü Ev", lambda c: ilk(c, 1)),
                _m("gol", G.T == 0, "Gol olmaz"),
                _fn("İlk golü Dep", lambda c: ilk(c, 2))]
    return None


# ---------------------------------------------------------------- korner pazarları
KORNER_ARALIK_ST = (67, 68)


def korner_pazari(st, sov, n_sonuc, adlar):
    H, A, T = K.H, K.A, K.T
    h1, a1, T1 = K.h1, K.a1, K.T1
    L = sov
    tablo = {
        48: ([f"Korner {L} Alt", f"Korner {L} Üst"], lambda: _au(T, L)),
        49: ([f"İY Korner {L} Alt", f"İY Korner {L} Üst"], lambda: _au(T1, L)),
        822: ([f"Ev Korner {L} Alt", f"Ev Korner {L} Üst"], lambda: _au(H, L)),
        823: ([f"Dep Korner {L} Alt", f"Dep Korner {L} Üst"], lambda: _au(A, L)),
        863: ([f"Korner H{L:+g} Ev", f"Korner H{L:+g} Dep"], lambda: [H + L > A, H + L < A]),
        864: ([f"İY Korner H{L:+g} Ev", f"İY Korner H{L:+g} Dep"], lambda: [h1 + L > a1, h1 + L < a1]),
        737: (["Korner Tek", "Korner Çift"], lambda: [T % 2 == 1, T % 2 == 0]),
        52: (["Ev çok korner", "Korner eşit", "Dep çok korner"], lambda: _sonuc3(H, A)),
        53: (["İY Ev çok korner", "İY Korner eşit", "İY Dep çok korner"], lambda: _sonuc3(h1, a1)),
    }
    if st in tablo:
        ad_list, maskeler = tablo[st]
        ms = maskeler()
        if len(ms) != n_sonuc:
            return None
        return [_m("korner", m, a) for m, a in zip(ms, ad_list)]
    if st == 56 and n_sonuc == 3:
        def ilk(ctx, taraf):
            me, md = ctx["kp"][0], ctx["kp"][1]
            p0 = float(ctx["pk"][K.T == 0].sum())
            return (1 - p0) * (me if taraf == 1 else md) / (me + md)
        return [_fn("İlk korner Ev", lambda c: ilk(c, 1)), _m("korner", K.T == 0, "Korner olmaz"),
                _fn("İlk korner Dep", lambda c: ilk(c, 2))]
    return None


def kart_pazari(st, sov, n_sonuc, adlar):
    H, A, T, T1 = C.H, C.A, C.T, C.T1
    L = sov
    tablo = {
        658: ([f"Kart {L} Alt", f"Kart {L} Üst"], lambda: _au(T, L)),
        865: ([f"İY Kart {L} Alt", f"İY Kart {L} Üst"], lambda: _au(T1, L)),
        824: (["Ev çok kart", "Kart eşit", "Dep çok kart"], lambda: _sonuc3(H, A)),
    }
    if st in tablo:
        ad_list, maskeler = tablo[st]
        ms = maskeler()
        if len(ms) != n_sonuc:
            return None
        return [_m("kart", m, a) for m, a in zip(ms, ad_list)]
    return None


def korner_aralik(st, a, b):
    x = K.T if st == 67 else K.T1
    on = "Korner" if st == 67 else "İY Korner"
    return [_m("korner", x <= a, f"{on} 0-{a}"), _m("korner", (x > a) & (x <= b), f"{on} {a + 1}-{b}"),
            _m("korner", x > b, f"{on} {b + 1}+")]


# ---------------------------------------------------------------- gol x korner / özel
def _sade(x):
    x = x.replace("ı", "i").replace("İ", "I").lower()
    return re.sub(r"[^a-z0-9ğüşöç]", "", x)


KOMBO_BILESEN = {"gol": ("gol", None), "korner": ("korner", None), "kart": ("kart", None),
                 "sut": ("istat", "Şut"), "isbsut": ("istat", "İsabetli şut")}


def kombo_sonucu(ad, ev, dep):
    """'B.Leverkusen 2+Gol, 6+Korner' / '3+Gol, 9+Korner, 5+Kart' / '30+Şut, 11+İsb.Şut, 3+Gol'.
    Bileşenler bağımsız varsayılır (yaklaşık)."""
    s = ad.strip()
    takim = None
    m = re.match(r"^(.*?)\s*(\d+\+.*)$", s)
    if not m:
        return None
    on, govde = m.group(1).strip(), m.group(2)
    if on:
        if _sade(on) == _sade(ev):
            takim = "ev"
        elif _sade(on) == _sade(dep):
            takim = "dep"
        else:
            return None
    parcalar = []
    for p in [x.strip() for x in govde.split(",")]:
        mm = re.match(r"^(\d+)\+\s*(.+)$", p)
        if not mm:
            return None
        anahtar = _sade(mm.group(2)).replace("ş", "s").replace("ı", "i")
        if anahtar not in KOMBO_BILESEN:
            return None
        parcalar.append((KOMBO_BILESEN[anahtar], int(mm.group(1))))

    def fn(ctx):
        p = 1.0
        for (tur, istat), n in parcalar:
            if tur == "istat":
                d = ctx.get("istat", {}).get(istat)
                if d is None:
                    raise TypeError("istatistik dağılımı yok")
                dag = d["ev" if takim == "ev" else "dep" if takim == "dep" else "toplam"]
                p *= float(dag[n:].sum())
                continue
            izg = {"gol": G, "korner": K, "kart": C}[tur]
            x = izg.H if takim == "ev" else izg.A if takim == "dep" else izg.T
            p *= float(ctx[ANAHTAR[tur]][x >= n].sum())
        return p
    return _fn(ad, fn, True)


def ozel_sonucu(ad):
    """Karşılaşma özel bahisleri içinden modelle hesaplanabilenler."""
    H, A, h1, a1, h2, a2 = G.H, G.A, G.h1, G.a1, G.h2, G.a2
    s = ad.strip()
    m = re.match(r"İki Takım da En Az (\d+) Gol Atar", s)
    if m:
        n = int(m.group(1))
        return _m("gol", (H >= n) & (A >= n), s)
    if s == "Herhangi Bir Yarı Berabere Biter":
        return _m("gol", (h1 == a1) | (h2 == a2), s)
    m = re.match(r"İki Takım da En Az (\d+) Korner Kullanır", s)
    if m:
        n = int(m.group(1))
        return _m("korner", (K.H >= n) & (K.A >= n), s)
    m = re.match(r"İki Takım da En Az (\d+) Kart Görür", s)
    if m:
        n = int(m.group(1))
        return _m("kart", (C.H >= n) & (C.A >= n), s)
    m = re.match(r"İki Takım da Her Yarı (\d+)?\+?\s*Korner Kullanır", s)
    if m:
        n = int(m.group(1) or 1)
        return _m("korner", (K.h1 >= n) & (K.a1 >= n) & (K.h2 >= n) & (K.a2 >= n), s)
    m = re.match(r"00:00-(\d+):00 Dakika Aralığında Gol Olur", s)
    if m:
        t = int(m.group(1))
        return _fn(s, lambda c, t=t: 1 - np.exp(-(c["gp"][0] + c["gp"][1]) * c["gp"][2] * t / 45.0), True)
    m = re.match(r"00:00-(\d+):00 Dk\. Ara\. (\d+)?\+?Korner Kullanılır", s)
    if m:
        t, n = int(m.group(1)), int(m.group(2) or 1)

        def fn(c, t=t, n=n):
            lam = (c["kp"][0] + c["kp"][1]) * c["kp"][2] * t / 45.0
            return 1 - sum(np.exp(-lam) * lam ** i / _fact(i) for i in range(n))
        return _fn(s, fn, True)
    return None


def _fact(i):
    r = 1
    for j in range(2, i + 1):
        r *= j
    return r

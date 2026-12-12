"""Geçmişte benzer oranlarla oynanmış maçlar (football-data.co.uk: 22 Avrupa ligi 2000'den, 16 ek lig 2012'den; ~264 bin maç).

Bir maçın kâr payı ayıklanmış 1-X-2 ve 2.5 Üst olasılıklarına en yakın K geçmiş maç bulunur. Bunların
gerçek sonuç dağılımı (MS, İY/MS, Alt/Üst, KG, skor, korner) çıkarılır ve aynı maçların KENDİ oranlarının
öngördüğü olasılıkla karşılaştırılır: fark, piyasanın bu oran profilinde sistematik olarak yanıldığı yerdir.
"""
import gzip
import json
import math
import os

import numpy as np

DOSYA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "gecmis.json.gz")
_DB = None

# uzaklık ölçeği: 1-X-2 olasılıkları ve 2.5 Üst olasılığı bu kadar farklıysa "1 birim" uzak sayılır
OLCEK = np.array([0.03, 0.03, 0.04])
K_VARSAYILAN = 500
# Geri test (2023 sonrası 4000 maç, benzerler yalnız 2023 öncesinden): MS'te geçmiş düzeltmesi log-kaybı
# iyileştirmedi (kapanış oranları zaten verimli) -> MS'e düzeltme uygulanmaz, yalnız bilgi/onay olarak gösterilir.
# 2.5 Alt/Üst'te küçük iyileşme: N0=300. KG'de benzer maçların gerçek oranı Poisson tahmininden belirgin iyi
# (log-kayıp 0.706 -> 0.684): KG ve skorlarda model ile geçmiş eşit ağırlıkla birleştirilir.
N0 = 300


def yukle(yol=None):
    global _DB
    if _DB is not None and yol is None:
        return _DB
    yol = yol or DOSYA
    if not os.path.exists(yol):
        return None
    with gzip.open(yol, "rt", encoding="utf-8") as f:
        ham = json.load(f)
    s = ham["sutun"]
    db = {k: np.array(v) for k, v in s.items()}
    for k in ("p1", "p0", "p2", "pu", "a1", "a0", "a2", "au_a", "ahp"):
        if k in db:
            db[k] = np.where(db[k] >= 0, db[k] / 10000.0, -9.0)  # -9: yok (hiçbir aralığa düşmez)
    if "ou" not in db:  # eski dosya: hepsinde gerçek Alt/Üst oranı var
        db["ou"] = np.ones(len(db["t"]), dtype=np.int64)
    db["X"] = np.stack([db["p1"], db["p2"], db["pu"]], 1) / OLCEK
    db["ligler"], db["takimlar"], db["olusturma"] = ham["ligler"], ham["takimlar"], ham.get("olusturma", "")
    if ham.get("tablo") and "li" in db:  # türetilmiş oranlar: her maçın (λ ev, λ dep) noktası ve o noktanın olasılıkları
        db["tablo_adlar"] = ham["tablo"]["adlar"]
        db["tablo"] = np.array(ham["tablo"]["d"], dtype=np.float32) / 1000.0
    _kodlar(db)
    db["n"] = len(db["t"])
    _DB = db
    return db


def _kodlar(db):
    """Kombinasyon istatistiği için maç başına sonuç kodları (bincount ile hızlı sayım)."""
    fh, fa, hh, ha = db["fh"], db["fa"], db["hh"], db["ha"]
    r = lambda a, b: np.where(a > b, 0, np.where(a == b, 1, 2))  # noqa: E731
    db["k_ms"] = r(fh, fa)
    db["k_iyv"] = (hh >= 0) & (ha >= 0)
    db["k_iy"] = np.where(db["k_iyv"], r(hh, ha), 3)                      # 3: ilk yarı skoru yok
    db["k_iyms"] = np.where(db["k_iyv"], db["k_iy"] * 3 + db["k_ms"], 9)  # 9: yok
    db["k_t"] = np.minimum(fh + fa, 9)
    db["k_kg"] = (fh > 0) & (fa > 0)
    db["k_iy05"] = db["k_iyv"] & ((hh + ha) > 0)
    db["k_skor"] = np.where((fh <= 5) & (fa <= 5), fh * 6 + fa, 36)


def benzerler(p1, p2, pu, k=K_VARSAYILAN, maske=None, db=None):
    db = db or yukle()
    x = np.array([p1, p2, pu]) / OLCEK
    X = db["X"] if maske is None else db["X"][maske]
    d = np.sqrt(((X - x) ** 2).sum(1))
    k = min(k, len(d))
    idx = np.argpartition(d, k - 1)[:k]
    idx = idx[np.argsort(d[idx])]
    if maske is not None:
        idx = np.flatnonzero(maske)[idx]
    return idx, float(np.sqrt(((db["X"][idx] - x) ** 2).sum(1)).max())


def _wilson(k, n, z=1.645):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    a = z * z / n
    m = (p + a / 2) / (1 + a)
    h = z * math.sqrt(p * (1 - p) / n + a / (4 * n)) / (1 + a)
    return (max(0.0, m - h), min(1.0, m + h))


def istatistik(idx, db=None):
    db = db or yukle()
    n = len(idx)
    fh, fa, hh, ha = db["fh"][idx], db["fa"][idx], db["hh"][idx], db["ha"][idx]

    def oran(maske):
        k = int(maske.sum())
        return {"p": k / n, "k": k, "aralik": _wilson(k, n)}

    ms = {"1": oran(fh > fa), "0": oran(fh == fa), "2": oran(fh < fa)}
    ou = db["ou"][idx] == 1  # 2.5 Üst olasılığı gerçek orandan mı (değilse 1-X-2'den tahmin)
    imp = {"1": float(db["p1"][idx].mean()), "0": float(db["p0"][idx].mean()), "2": float(db["p2"][idx].mean()),
           "u25": float(db["pu"][idx][ou].mean()) if ou.any() else float(db["pu"][idx].mean())}
    gercek_u25 = float(((fh + fa)[ou] > 2.5).mean()) if ou.any() else None
    n_ou = int(ou.sum())
    tot = fh + fa
    au = {f"{c}": oran(tot > c) for c in (0.5, 1.5, 2.5, 3.5, 4.5)}
    kg = oran((fh > 0) & (fa > 0))
    iyv = (hh >= 0) & (ha >= 0)  # ilk yarı skoru olan maçlar
    n_iy = int(iyv.sum())

    def oran_iy(maske):
        k = int((maske & iyv).sum())
        return {"p": k / max(n_iy, 1), "k": k, "aralik": _wilson(k, n_iy)}
    iy = np.where(hh > ha, "1", np.where(hh == ha, "0", "2"))
    msr = np.where(fh > fa, "1", np.where(fh == fa, "0", "2"))
    iyms = {}
    for a in "102":
        for b in "102":
            iyms[f"{a}/{b}"] = oran_iy((iy == a) & (msr == b))
    skor = {}
    for h, a in zip(fh, fa):
        key = f"{h}-{a}" if h <= 5 and a <= 5 else "diğer"
        skor[key] = skor.get(key, 0) + 1
    skor = sorted(({"skor": k, "p": v / n} for k, v in skor.items()), key=lambda x: -x["p"])[:8]
    iy_au = {"0.5": oran_iy((hh + ha) > 0.5), "1.5": oran_iy((hh + ha) > 1.5)}
    ck = (db["ce"][idx] >= 0) & (db["cd"][idx] >= 0)
    korner = None
    if ck.sum() >= 50:
        ct = (db["ce"][idx] + db["cd"][idx])[ck]
        korner = {"n": int(ck.sum()), "ort": float(ct.mean()),
                  **{f"{c}": float((ct > c).mean()) for c in (8.5, 9.5, 10.5)}}
    yk = (db["ye"][idx] >= 0) & (db["yd"][idx] >= 0)
    kart = None
    if yk.sum() >= 50:
        yt = (db["ye"][idx] + db["yd"][idx])[yk]
        kart = {"n": int(yk.sum()), "ort": float(yt.mean()), **{f"{c}": float((yt > c).mean()) for c in (3.5, 4.5)}}
    return {"n": n, "ms": ms, "imp": imp, "au": au, "kg": kg, "iyms": iyms, "skor": skor, "iy_au": iy_au,
            "korner": korner, "kart": kart, "n_iy": n_iy, "n_ou": n_ou, "gercek_u25_ou": gercek_u25}


def duzeltme(gercek, beklenen, n, n0=N0):
    """Piyasanın bu profildeki sistematik sapması, örnek büyüklüğüne göre büzülerek."""
    return (gercek - beklenen) * n / (n + n0)


def ornek_maclar(idx, adet=8, db=None):
    db = db or yukle()
    out = []
    for i in idx[:adet]:
        t = int(db["t"][i])
        out.append({"tarih": f"{t % 100:02d}.{t // 100 % 100:02d}.{t // 10000}", "lig": db["ligler"][db["l"][i]],
                    "ev": db["takimlar"][db["e"][i]], "dep": db["takimlar"][db["d"][i]],
                    "skor": f"{int(db['fh'][i])}-{int(db['fa'][i])}",
                    "iy": f"{db['hh'][i]}-{db['ha'][i]}" if db["hh"][i] >= 0 else "?",
                    "oran": [round(float(1 / max(db["p1"][i], 1e-3)), 2), round(float(1 / max(db["p0"][i], 1e-3)), 2),
                             round(float(1 / max(db["p2"][i], 1e-3)), 2)]})
    return out


def mac_icin(p1, p0, p2, pu, k=K_VARSAYILAN):
    """Analiz için: benzer maçların istatistiği + MS ve 2.5 Üst için piyasa sapması düzeltmesi."""
    db = yukle()
    if db is None:
        return None
    idx, yaricap = benzerler(p1, p2, pu, k)
    st = istatistik(idx, db)
    n = st["n"]
    # piyasa sapması yalnız gerçek Alt/Üst oranı olan benzerlerden
    st["duzeltme"] = {"u25": duzeltme(st["gercek_u25_ou"], st["imp"]["u25"], st["n_ou"]) if st["n_ou"] else 0.0}
    st["yaricap"] = yaricap
    st["ornek"] = ornek_maclar(idx, 8, db)
    st["toplam_mac"] = int(db["n"])
    st["lig_sayisi"] = len(set(db["l"].tolist())) 
    st["ilk_yil"] = int(db["t"].min() // 10000)
    st["taban"] = taban(db)
    st["olusturma"] = db["olusturma"]
    return st


_TABAN = None


def taban(db=None):
    """Bütün veritabanında sonuçların ortalama sıklığı: 'bu maçın farkı' için karşılaştırma tabanı."""
    global _TABAN
    if _TABAN is not None:
        return _TABAN
    db = db or yukle()
    fh, fa, hh, ha = db["fh"], db["fa"], db["hh"], db["ha"]
    T = fh + fa
    iyv = (hh >= 0) & (ha >= 0)
    r = lambda a, b: np.where(a > b, "1", np.where(a == b, "0", "2"))  # noqa: E731
    iy, ms = r(hh[iyv], ha[iyv]), r(fh[iyv], fa[iyv])
    t = {"ms": {k: float((r(fh, fa) == k).mean()) for k in "102"},
         "iyms": {f"{a}/{b}": float(((iy == a) & (ms == b)).mean()) for a in "102" for b in "102"},
         "au": {str(c): float((T > c).mean()) for c in (0.5, 1.5, 2.5, 3.5, 4.5)},
         "kg": float(((fh > 0) & (fa > 0)).mean()),
         "iy_au": {"0.5": float(((hh + ha)[iyv] > 0.5).mean()), "1.5": float(((hh + ha)[iyv] > 1.5).mean())},
         "skor": {}}
    for h in range(6):
        for a in range(6):
            t["skor"][f"{h}-{a}"] = float(((fh == h) & (fa == a)).mean())
    _TABAN = t
    return t


# ---------------------------------------------------------------- oran kombinasyonları (eski "oran tablosu" yöntemi)
# Bu maçın oranlarından biri, ikisi ya da üçü AYNI olan geçmiş maçlar ve sonuçları. Oranlar kâr payı ayıklanmış
# olasılık olarak karşılaştırılır (büroların kâr payı farklı; "1.85" bir büroda başka, Nesine'de başka anlama gelir).
KOMB_TOL = 0.006      # her oran için ± olasılık (≈ oran 1.80'de ±0.02, 3.20'de ±0.07)
KOMB_AH_TOL = 0.02    # Asya handikap: aynı çizgi + ev olasılığı ±2 puan
KOMB_MIN_N = 30
KOMB_EN_COK = 4       # bir kombinasyonda en fazla kaç oran
# değişken -> (veritabanı sütunu, ekrandaki ad)
KOMB_AD = {"1": "MS 1", "X": "MS X", "2": "MS 2", "Ü": "2.5 Üst", "AH": "Asya handikap",
           "1a": "MS 1 açılış", "Xa": "MS X açılış", "2a": "MS 2 açılış", "Üa": "2.5 Üst açılış"}
_KOMB_SUTUN = {"1": "p1", "X": "p0", "2": "p2", "Ü": "pu", "1a": "a1", "Xa": "a0", "2a": "a2", "Üa": "au_a"}


SONUC_ADLAR = (["MS 1", "MS X", "MS 2", "1.5 Üst", "2.5 Üst", "3.5 Üst", "KG Var", "İY 1", "İY X", "İY 2", "İY 0.5 Üst"]
               + [f"İY/MS {a}/{b}" for a in "1X2" for b in "1X2"])


def _komb_sonuc(idx, db):
    n = len(idx)
    ms = np.bincount(db["k_ms"][idx], minlength=3) / n
    t = np.bincount(db["k_t"][idx], minlength=10)
    iyv = db["k_iyv"][idx]
    ni = max(int(iyv.sum()), 1)
    iy = np.bincount(db["k_iy"][idx], minlength=4)[:3] / ni
    iyms = np.bincount(db["k_iyms"][idx], minlength=10)[:9] / ni
    d = [ms[0], ms[1], ms[2], t[2:].sum() / n, t[3:].sum() / n, t[4:].sum() / n, db["k_kg"][idx].mean(),
         iy[0], iy[1], iy[2], db["k_iy05"][idx].sum() / ni] + list(iyms)
    s = {k: round(float(v), 4) for k, v in zip(SONUC_ADLAR, d)}
    sk = np.bincount(db["k_skor"][idx], minlength=37)[:36]
    en = np.argsort(-sk)[:3]
    skor = [{"skor": f"{i // 6}-{i % 6}", "p": round(float(sk[i] / n), 4)} for i in en if sk[i]]
    return s, skor


def _pazar(k):
    """değişkenin pazarı (aynı pazardan iki sonuç ikili kombinasyon yapılmaz)"""
    if k in ("1", "X", "2"):
        return "MS"
    if k in ("1a", "Xa", "2a"):
        return "MSa"
    return k.rsplit("|", 1)[0] if "|" in k else k


def kombinasyonlar(deger, db=None, ornek=2):
    """deger: {"1": p, "X": p, "2": p, "Ü": p|None, "AH": (çizgi, ev olasılığı)|None, "1a"…"Üa": açılış p|None,
    "MST|SOV|i": Nesine'nin diğer pazarlarından adil olasılık (türetilmiş tabloyla karşılaştırılır)}.
    Üretilen: tekliler, BÜTÜN ikililer (aynı pazardan iki sonuç hariç) ve gerçek oranların (1-X-2, 2.5, AH,
    açılışlar) 3'lü ve 4'lü kombinasyonları. Her birinde o oranları aynı olan geçmiş maçların sonuçları."""
    from itertools import combinations
    db = db or yukle()
    if db is None:
        return None
    gercek = [k for k in KOMB_AD if deger.get(k) is not None and (k == "AH" or _KOMB_SUTUN.get(k) in db)]
    if "AH" in gercek and "ahc" not in db:
        gercek.remove("AH")
    tablo_ix = {a: i for i, a in enumerate(db.get("tablo_adlar") or [])}
    turev = [k for k in deger if k in tablo_ix and deger[k] is not None]
    if "92|0|0" in deger:  # çifte şans gerçek 1-X-2'den
        turev += [k for k in ("92|0|0", "92|0|1", "92|0|2") if deger.get(k) is not None]
    KAT = {1: 1.0, 2: 1.5, 3: 2.2, 4: 3.0}
    TUREV_TOL = 0.01

    def _maske(k, kat):
        if k == "AH":
            cizgi, p = deger["AH"]
            return (db["ahc"] == int(round(cizgi * 4))) & (np.abs(db["ahp"] - p) <= KOMB_AH_TOL * kat)
        if k in tablo_ix:
            tm = np.abs(db["tablo"][:, tablo_ix[k]] - deger[k]) <= TUREV_TOL * kat
            return tm[db["li"]]
        if k.startswith("92|"):
            i = int(k[-1])
            v = (db["p1"] + db["p0"], db["p1"] + db["p2"], db["p0"] + db["p2"])[i]
            return np.abs(v - deger[k]) <= KOMB_TOL * 1.5 * kat
        m = np.abs(db[_KOMB_SUTUN[k]] - deger[k]) <= KOMB_TOL * kat
        return m & (db["ou"] == 1) if k == "Ü" else m
    hepsi = gercek + turev
    ix = {r: {k: np.flatnonzero(_maske(k, KAT[r])) for k in (hepsi if r <= 2 else gercek)} for r in KAT}
    adaylar = [(k,) for k in hepsi]
    adaylar += [c for c in combinations(hepsi, 2) if _pazar(c[0]) != _pazar(c[1])]
    for r in (3, 4):
        adaylar += [c for c in combinations(gercek, r)
                    if not ({"1", "X", "2"} <= set(c) or {"1a", "Xa", "2a"} <= set(c))]
    out = []
    for komb in adaylar:
        r = len(komb)
        idx = ix[r][komb[0]]
        for k in komb[1:]:
            if len(idx) < KOMB_MIN_N:
                break
            idx = np.intersect1d(idx, ix[r][k], assume_unique=True)
        if len(idx) < KOMB_MIN_N:
            continue
        s, skor = _komb_sonuc(idx, db)
        x = {"degisken": list(komb), "n": int(len(idx)), "sonuc": s, "skor": skor}
        if r >= 3 or ornek and r == 1:
            son = idx[np.argsort(-db["t"][idx])][:ornek]
            x["ornek"] = ornek_maclar(son, ornek, db)
        out.append(x)
    return out

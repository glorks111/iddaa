"""Geçmiş maç veritabanını derler: football-data.co.uk sezon CSV'lerinden (kapanış oranları + sonuçlar).

    python tools/gecmis_derle.py            # indir (önbellekli) + data/gecmis.json.gz yaz

Her maç için: tarih, lig, takımlar, kâr payı ayıklanmış 1-X-2 ve 2.5 Üst olasılıkları (mümkünse Pinnacle
kapanış, yoksa piyasa ortalaması), İY/MS skorları, korner ve kart sayıları.
"""
import csv
import gzip
import io
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from iddaa_bot.model import marj_ayikla  # noqa: E402

LIGLER = {
    "E0": "İngiltere Premier Lig", "E1": "İngiltere Championship", "E2": "İngiltere League One",
    "E3": "İngiltere League Two", "EC": "İngiltere National League",
    "SC0": "İskoçya Premiership", "SC1": "İskoçya Championship", "SC2": "İskoçya League One", "SC3": "İskoçya League Two",
    "D1": "Almanya Bundesliga", "D2": "Almanya 2. Bundesliga", "I1": "İtalya Serie A", "I2": "İtalya Serie B",
    "SP1": "İspanya La Liga", "SP2": "İspanya La Liga 2", "F1": "Fransa Ligue 1", "F2": "Fransa Ligue 2",
    "N1": "Hollanda Eredivisie", "B1": "Belçika Pro Lig", "P1": "Portekiz Liga", "T1": "Türkiye Süper Lig",
    "G1": "Yunanistan Süper Lig",
}
SEZONLAR = [f"{y % 100:02d}{(y + 1) % 100:02d}" for y in range(2000, 2027)]
# Ek ligler (football-data.co.uk/new): yalnız 1-X-2 kapanış oranı ve maç sonu skoru var (İY skoru, Alt/Üst oranı yok)
EK_LIGLER = {
    "ARG": "Arjantin", "AUT": "Avusturya", "BRA": "Brezilya", "CHN": "Çin", "DNK": "Danimarka", "FIN": "Finlandiya",
    "IRL": "İrlanda", "JPN": "Japonya", "MEX": "Meksika", "NOR": "Norveç", "POL": "Polonya", "ROU": "Romanya",
    "RUS": "Rusya", "SWE": "İsveç", "SWZ": "İsviçre", "USA": "ABD",
}
ONBELLEK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".onbellek", "fd")
CIKTI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "gecmis.json.gz")

MS_SUTUN = [("PSCH", "PSCD", "PSCA"), ("PSH", "PSD", "PSA"), ("AvgCH", "AvgCD", "AvgCA"), ("AvgH", "AvgD", "AvgA"),
            ("BbAvH", "BbAvD", "BbAvA"), ("B365H", "B365D", "B365A"), ("WHH", "WHD", "WHA"), ("IWH", "IWD", "IWA"),
            ("LBH", "LBD", "LBA"), ("GBH", "GBD", "GBA"), ("SBH", "SBD", "SBA")]
EK_MS_SUTUN = [("PSCH", "PSCD", "PSCA"), ("AvgCH", "AvgCD", "AvgCA"), ("B365CH", "B365CD", "B365CA"), ("MaxCH", "MaxCD", "MaxCA")]
# açılış (maçtan ~2 gün önce) oranları: kapanış sütunu varsa açılış/kapanış farkı = oran hareketi
MS_ACILIS = [("PSH", "PSD", "PSA"), ("AvgH", "AvgD", "AvgA"), ("B365H", "B365D", "B365A")]
MS_KAPANIS = [("PSCH", "PSCD", "PSCA"), ("AvgCH", "AvgCD", "AvgCA"), ("B365CH", "B365CD", "B365CA")]
AU_ACILIS = [("P>2.5", "P<2.5"), ("Avg>2.5", "Avg<2.5"), ("B365>2.5", "B365<2.5")]
AU_KAPANIS = [("PC>2.5", "PC<2.5"), ("AvgC>2.5", "AvgC<2.5"), ("B365C>2.5", "B365C<2.5")]
# Asya handikap: (çizgi sütunu, ev oranı, deplasman oranı); kapanış önce
AH_SUTUN = [("AHCh", "PSCAHH", "PSCAHA"), ("AHCh", "AvgCAHH", "AvgCAHA"), ("AHCh", "B365CAHH", "B365CAHA"),
            ("AHh", "PSAHH", "PSAHA"), ("AHh", "AvgAHH", "AvgAHA"), ("AHh", "B365AHH", "B365AHA"),
            ("BbAHh", "BbAvAHH", "BbAvAHA")]
AU_SUTUN = [("PC>2.5", "PC<2.5"), ("P>2.5", "P<2.5"), ("AvgC>2.5", "AvgC<2.5"), ("Avg>2.5", "Avg<2.5"),
            ("BbAv>2.5", "BbAv<2.5"), ("B365>2.5", "B365<2.5")]


def indir(sezon, lig):
    os.makedirs(ONBELLEK, exist_ok=True)
    yol = os.path.join(ONBELLEK, f"{sezon}_{lig}.csv")
    guncel = sezon in ("ek", SEZONLAR[-1], SEZONLAR[-2])
    if os.path.exists(yol) and (not guncel or time.time() - os.path.getmtime(yol) < 86400):
        return open(yol, "rb").read()
    url = (f"https://www.football-data.co.uk/new/{lig}.csv" if sezon == "ek"
           else f"https://www.football-data.co.uk/mmz4281/{sezon}/{lig}.csv")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            veri = r.read()
    except Exception as e:  # noqa: BLE001
        print("  yok:", sezon, lig, e)
        return b""
    open(yol, "wb").write(veri)
    return veri


def sayi(x):
    try:
        v = float(x)
        return v if v > 1.0001 else None
    except (TypeError, ValueError):
        return None


def tam(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return -1


def tarih(s):
    g, a, y = s.split("/")
    y = int(y)
    y = y + 2000 if y < 100 else y
    return y * 10000 + int(a) * 100 + int(g)


def _ekle(sut, tindeks, takimlar, t, lig, ev, dep, ms, au, fh, fa, ek):
    p = marj_ayikla(list(ms))
    for ad in (ev, dep):
        if ad not in tindeks:
            tindeks[ad] = len(takimlar)
            takimlar.append(ad)
    sut["t"].append(t)
    sut["l"].append(lig)
    sut["e"].append(tindeks[ev])
    sut["d"].append(tindeks[dep])
    for k, v in zip(("p1", "p0", "p2"), p):
        sut[k].append(int(round(float(v) * 10000)))
    sut["pu"].append(int(round(float(marj_ayikla(list(au))[0]) * 10000)) if au else -1)
    sut["fh"].append(fh)
    sut["fa"].append(fa)
    for k in ("hh", "ha", "ce", "cd", "ye", "yd", "re", "rd"):
        sut[k].append(ek.get(k, -1))
    # açılış 1-X-2 / 2.5 Üst olasılığı (yalnız kapanış ayrıca varsa; yoksa -1) ve Asya handikap
    msa, aua = ek.get("msa"), ek.get("aua")
    pa = marj_ayikla(list(msa)) if msa else (-1, -1, -1)
    for k, v in zip(("a1", "a0", "a2"), pa):
        sut[k].append(int(round(float(v) * 10000)) if msa else -1)
    sut["au_a"].append(int(round(float(marj_ayikla(list(aua))[0]) * 10000)) if aua else -1)
    ah = ek.get("ah")
    sut["ahc"].append(int(round(ah[0] * 4)) if ah else -99)  # ev sahibi çizgisi ×4 (-0.75 -> -3)
    sut["ahp"].append(int(round(float(marj_ayikla([ah[1], ah[2]])[0]) * 10000)) if ah else -1)


def _ilk_grup(r, gruplar):
    return next((tuple(sayi(r.get(c)) for c in cs) for cs in gruplar if all(sayi(r.get(c)) for c in cs)), None)


def _hareket_ah(r):
    out = {}
    if _ilk_grup(r, MS_KAPANIS):
        out["msa"] = _ilk_grup(r, MS_ACILIS)
    if _ilk_grup(r, AU_KAPANIS):
        out["aua"] = _ilk_grup(r, AU_ACILIS)
    for c, h, a in AH_SUTUN:
        try:
            cizgi = float(r.get(c))
        except (TypeError, ValueError):
            continue
        oh, oa = sayi(r.get(h)), sayi(r.get(a))
        if oh and oa and abs(cizgi * 4 - round(cizgi * 4)) < 1e-6:
            out["ah"] = (cizgi, oh, oa)
            break
    return out


def _pu_tahmin(sut):
    """Alt/Üst oranı olmayan maçlarda 2.5 Üst olasılığını 1-X-2 olasılıklarından tahmin eder (yalnız benzer maç
    aramasındaki uzaklık için; sonuç istatistikleri gerçek skorlardan). Gerçek olanlar 'ou'=1 ile işaretlenir."""
    import numpy as np
    p1, p0, p2, pu = (np.array(sut[k], float) / 10000 for k in ("p1", "p0", "p2", "pu"))
    var = np.array(sut["pu"]) >= 0
    X = np.stack([np.ones_like(p1), p1, p2, p0, p1 * p2, p1 ** 2, p2 ** 2, np.abs(p1 - p2)], 1)
    y = np.log(pu[var] / (1 - pu[var]))
    w, *_ = np.linalg.lstsq(X[var], y, rcond=None)
    tah = 1 / (1 + np.exp(-(X @ w)))
    hata = float(np.sqrt(np.mean((tah[var] - pu[var]) ** 2)))
    sut["ou"] = [1 if v else 0 for v in var]
    sut["pu"] = [int(v) if ok else int(round(float(t) * 10000)) for v, ok, t in zip(sut["pu"], var, tah)]
    print(f"2.5 Üst tahmini: {int((~var).sum())} maç, gerçeklerle hata (RMS) {hata:.3f}")


def main():
    ligler = list(LIGLER) + list(EK_LIGLER)
    lig_adlari = [LIGLER[k] for k in LIGLER] + [f"{v} 1. Lig" for v in EK_LIGLER.values()]
    takimlar, tindeks = [], {}
    sut = {k: [] for k in ("t", "l", "e", "d", "p1", "p0", "p2", "pu", "fh", "fa", "hh", "ha", "ce", "cd", "ye", "yd", "re", "rd",
                           "a1", "a0", "a2", "au_a", "ahc", "ahp")}
    for sezon in SEZONLAR:
        for lig in LIGLER:
            ham = indir(sezon, lig)
            if not ham:
                continue
            metin = ham.decode("utf-8-sig", errors="replace")
            n = 0
            for r in csv.DictReader(io.StringIO(metin)):
                if not r.get("HomeTeam") or r.get("FTHG") in (None, ""):
                    continue
                ms = next((tuple(sayi(r.get(c)) for c in cs) for cs in MS_SUTUN if all(sayi(r.get(c)) for c in cs)), None)
                au = next((tuple(sayi(r.get(c)) for c in cs) for cs in AU_SUTUN if all(sayi(r.get(c)) for c in cs)), None)
                if not ms:
                    continue
                try:
                    t = tarih(r["Date"])
                except (KeyError, ValueError):
                    continue
                ek = {k: tam(r.get(c)) for k, c in (("hh", "HTHG"), ("ha", "HTAG"), ("ce", "HC"), ("cd", "AC"),
                                                    ("ye", "HY"), ("yd", "AY"), ("re", "HR"), ("rd", "AR"))}
                ek.update(_hareket_ah(r))
                _ekle(sut, tindeks, takimlar, t, ligler.index(lig), r["HomeTeam"].strip(), r["AwayTeam"].strip(),
                      ms, au, tam(r["FTHG"]), tam(r["FTAG"]), ek)
                n += 1
            print(sezon, lig, n)
    for lig in EK_LIGLER:
        ham = indir("ek", lig)
        if not ham:
            continue
        n = 0
        for r in csv.DictReader(io.StringIO(ham.decode("utf-8-sig", errors="replace"))):
            if not r.get("Home") or r.get("HG") in (None, ""):
                continue
            ms = next((tuple(sayi(r.get(c)) for c in cs) for cs in EK_MS_SUTUN if all(sayi(r.get(c)) for c in cs)), None)
            if not ms:
                continue
            try:
                t = tarih(r["Date"])
            except (KeyError, ValueError):
                continue
            _ekle(sut, tindeks, takimlar, t, ligler.index(lig), r["Home"].strip(), r["Away"].strip(), ms, None,
                  tam(r["HG"]), tam(r["AG"]), {})
            n += 1
        print("ek", lig, n)
    _pu_tahmin(sut)
    os.makedirs(os.path.dirname(CIKTI), exist_ok=True)
    veri = {"kaynak": "football-data.co.uk", "ligler": lig_adlari, "takimlar": takimlar, "sutun": sut,
            "olusturma": time.strftime("%Y-%m-%d")}
    with gzip.open(CIKTI, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(veri, f, ensure_ascii=False, separators=(",", ":"))
    print("maç:", len(sut["t"]), "dosya:", os.path.getsize(CIKTI), "bayt")


if __name__ == "__main__":
    main()

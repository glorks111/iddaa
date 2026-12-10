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
SEZONLAR = [f"{y % 100:02d}{(y + 1) % 100:02d}" for y in range(2012, 2027)]
ONBELLEK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".onbellek", "fd")
CIKTI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "gecmis.json.gz")

MS_SUTUN = [("PSCH", "PSCD", "PSCA"), ("PSH", "PSD", "PSA"), ("AvgCH", "AvgCD", "AvgCA"), ("AvgH", "AvgD", "AvgA"),
            ("BbAvH", "BbAvD", "BbAvA"), ("B365H", "B365D", "B365A")]
AU_SUTUN = [("PC>2.5", "PC<2.5"), ("P>2.5", "P<2.5"), ("AvgC>2.5", "AvgC<2.5"), ("Avg>2.5", "Avg<2.5"),
            ("BbAv>2.5", "BbAv<2.5"), ("B365>2.5", "B365<2.5")]


def indir(sezon, lig):
    os.makedirs(ONBELLEK, exist_ok=True)
    yol = os.path.join(ONBELLEK, f"{sezon}_{lig}.csv")
    guncel = sezon == SEZONLAR[-1] or sezon == SEZONLAR[-2]
    if os.path.exists(yol) and (not guncel or time.time() - os.path.getmtime(yol) < 86400):
        return open(yol, "rb").read()
    url = f"https://www.football-data.co.uk/mmz4281/{sezon}/{lig}.csv"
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


def main():
    ligler = list(LIGLER)
    takimlar, tindeks = [], {}
    sut = {k: [] for k in ("t", "l", "e", "d", "p1", "p0", "p2", "pu", "fh", "fa", "hh", "ha", "ce", "cd", "ye", "yd", "re", "rd")}
    for sezon in SEZONLAR:
        for lig in ligler:
            ham = indir(sezon, lig)
            if not ham:
                continue
            metin = ham.decode("utf-8-sig", errors="replace")
            n = 0
            for r in csv.DictReader(io.StringIO(metin)):
                if not r.get("HomeTeam") or r.get("FTHG") in (None, "") or r.get("HTHG") in (None, ""):
                    continue
                ms = next((tuple(sayi(r.get(c)) for c in cs) for cs in MS_SUTUN if all(sayi(r.get(c)) for c in cs)), None)
                au = next((tuple(sayi(r.get(c)) for c in cs) for cs in AU_SUTUN if all(sayi(r.get(c)) for c in cs)), None)
                if not ms or not au:
                    continue
                try:
                    t = tarih(r["Date"])
                except (KeyError, ValueError):
                    continue
                p = marj_ayikla(list(ms))
                pu = marj_ayikla(list(au))[0]
                for ad in (r["HomeTeam"].strip(), r["AwayTeam"].strip()):
                    if ad not in tindeks:
                        tindeks[ad] = len(takimlar)
                        takimlar.append(ad)
                sut["t"].append(t)
                sut["l"].append(ligler.index(lig))
                sut["e"].append(tindeks[r["HomeTeam"].strip()])
                sut["d"].append(tindeks[r["AwayTeam"].strip()])
                for k, v in zip(("p1", "p0", "p2"), p):
                    sut[k].append(int(round(float(v) * 10000)))
                sut["pu"].append(int(round(float(pu) * 10000)))
                for k, c in (("fh", "FTHG"), ("fa", "FTAG"), ("hh", "HTHG"), ("ha", "HTAG"), ("ce", "HC"), ("cd", "AC"),
                             ("ye", "HY"), ("yd", "AY"), ("re", "HR"), ("rd", "AR")):
                    sut[k].append(tam(r.get(c)))
                n += 1
            print(sezon, lig, n)
    os.makedirs(os.path.dirname(CIKTI), exist_ok=True)
    veri = {"kaynak": "football-data.co.uk", "ligler": [LIGLER[k] for k in ligler], "takimlar": takimlar, "sutun": sut,
            "olusturma": time.strftime("%Y-%m-%d")}
    with gzip.open(CIKTI, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(veri, f, ensure_ascii=False, separators=(",", ":"))
    print("maç:", len(sut["t"]), "dosya:", os.path.getsize(CIKTI), "bayt")


if __name__ == "__main__":
    main()

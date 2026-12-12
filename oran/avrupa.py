"""Avrupa bahis şirketlerinin güncel oranları (football-data.co.uk fikstür dosyaları).

Bet365, Bet&Win, Betfair, Pinnacle, William Hill, 1xBet... ortalama/maksimum oranları.
Nesine maçlarıyla tarih + takım adı benzerliği ile eşleştirilir.
"""
from __future__ import annotations

import difflib
import io
import re
import unicodedata
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import requests

URLLER = ["https://www.football-data.co.uk/fixtures.csv",
          "https://www.football-data.co.uk/new_league_fixtures.csv"]

_GURULTU = {"fc", "cf", "sc", "afc", "ac", "as", "sk", "fk", "cd", "ud", "sd", "us", "if", "bk",
            "club", "de", "the", "united", "utd", "city", "sporting", "real", "athletic", "1"}


def _temiz(ad: str) -> str:
    ad = unicodedata.normalize("NFKD", str(ad)).encode("ascii", "ignore").decode().lower()
    ad = re.sub(r"[^a-z0-9 ]", " ", ad)
    kelimeler = [k for k in ad.split() if k not in _GURULTU] or ad.split()
    return " ".join(kelimeler)


def benzerlik(a: str, b: str) -> float:
    a, b = _temiz(a), _temiz(b)
    if not a or not b:
        return 0.0
    oran = difflib.SequenceMatcher(None, a, b).ratio()
    # kısaltmalar: "Man. Utd" ~ "Manchester United" -> ilk kelime öneki
    a1, b1 = a.split()[0], b.split()[0]
    if a1[:4] == b1[:4] and len(a1) >= 3:
        oran = max(oran, 0.8)
    if a in b or b in a:
        oran = max(oran, 0.85)
    return oran


def _sayi(df, kol):
    return pd.to_numeric(df[kol], errors="coerce") if kol in df.columns else pd.Series(np.nan, index=df.index)


def cek() -> pd.DataFrame:
    parcalar = []
    for url in URLLER:
        try:
            r = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0 (oran-analiz)"})
            r.raise_for_status()
            df = pd.read_csv(io.StringIO(r.content.decode("utf-8-sig", errors="replace")),
                             on_bad_lines="skip")
        except Exception:
            continue
        df.columns = [str(c).strip() for c in df.columns]
        ev = df["HomeTeam"] if "HomeTeam" in df.columns else df["Home"]
        dep = df["AwayTeam"] if "AwayTeam" in df.columns else df["Away"]
        parcalar.append(pd.DataFrame({
            "tarih": pd.to_datetime(df["Date"], format="%d/%m/%Y", errors="coerce"),
            "ev": ev, "dep": dep,
            "a1": _sayi(df, "AvgH"), "ax": _sayi(df, "AvgD"), "a2": _sayi(df, "AvgA"),
            "a_ust": _sayi(df, "Avg>2.5"), "a_alt": _sayi(df, "Avg<2.5"),
            "b365_1": _sayi(df, "B365H"), "b365_x": _sayi(df, "B365D"), "b365_2": _sayi(df, "B365A"),
            "pin_1": _sayi(df, "PSH"), "pin_x": _sayi(df, "PSD"), "pin_2": _sayi(df, "PSA"),
            "max_1": _sayi(df, "MaxH"), "max_x": _sayi(df, "MaxD"), "max_2": _sayi(df, "MaxA"),
        }))
    if not parcalar:
        return pd.DataFrame()
    return pd.concat(parcalar, ignore_index=True).dropna(subset=["tarih", "a1"])


def _oran_uyumsuz(m: dict, r) -> bool:
    """Yanlış eşleşme koruması: Nesine ve Avrupa adil MS olasılıkları çok farklıysa aynı maç değildir."""
    ms = m["oranlar"].get("1|0")
    if not ms or min(ms) <= 1.0 or pd.isna(r["a1"]) or pd.isna(r["ax"]) or pd.isna(r["a2"]):
        return False
    n = np.array([1 / o for o in ms]); n /= n.sum()
    a = np.array([1 / r["a1"], 1 / r["ax"], 1 / r["a2"]]); a /= a.sum()
    return float(np.abs(n - a).max()) > 0.12


def eslestir(maclar: list[dict], avrupa: pd.DataFrame, esik: float = 0.72) -> int:
    """Nesine maçlarına 'avrupa' alanını ekler. Eşleşen maç sayısını döndürür."""
    if avrupa.empty:
        return 0
    adet = 0
    for m in maclar:
        # Kadın / genç takım maçları football-data fikstüründe yok; erkek A takımıyla karışmasın
        ad = f"{m['ev']} {m['dep']} {m.get('lig', '')}"
        if re.search(r"\(K\)|\bU ?1[5-9]\b|\bU ?2[0-3]\b|Kadın|Gençlik|Rezerv|\(R\)|\bII\b|\bB\)", ad):
            continue
        t = datetime.strptime(m["tarih"], "%d.%m.%Y")
        aday = avrupa[(avrupa["tarih"] >= t - timedelta(days=1)) & (avrupa["tarih"] <= t + timedelta(days=1))]
        en_iyi, en_skor = None, 0.0
        for _, r in aday.iterrows():
            s = (benzerlik(m["ev"], r["ev"]) + benzerlik(m["dep"], r["dep"])) / 2
            if s > en_skor:
                en_iyi, en_skor = r, s
        if en_iyi is not None and en_skor >= esik and not _oran_uyumsuz(m, en_iyi):
            m["avrupa"] = {k: (None if pd.isna(v) else (v.strftime("%d.%m.%Y") if k == "tarih" else v))
                           for k, v in en_iyi.items()}
            m["avrupa"]["benzerlik"] = round(en_skor, 2)
            adet += 1
    return adet

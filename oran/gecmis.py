"""Geçmiş maç + oran arşivi.

Kaynak: football-data.co.uk (Avrupa bahis şirketlerinin açılış/kapanış oranları:
Bet365, Pinnacle, William Hill, Bet&Win, 1xBet, Betfair, piyasa ortalaması/maksimumu).
- Ana ligler (22 lig, 2005/06'dan bugüne): MS 1X2, 2,5 Alt/Üst, Asya handikap, İY skoru.
- Ek ligler (16 ülke): MS 1X2 kapanış oranları, maç sonu skoru (İY yok).

Her satır için oranlar tek bir "Avrupa piyasası" değerine indirgenir: varsa kapanış
ortalaması, yoksa açılış ortalaması, yoksa bulunan bahis şirketlerinin ortalaması.
"""
from __future__ import annotations

import io
import os
import time
from datetime import date

import numpy as np
import pandas as pd
import requests

KOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
ONBELLEK = os.path.join(KOK, "fd")
ARSIV = os.path.join(KOK, "gecmis.pkl")

ANA_LIGLER = {
    "E0": ("ENG", "İngiltere Premier Lig"), "E1": ("ENG", "İngiltere Championship"),
    "E2": ("ENG", "İngiltere League One"), "E3": ("ENG", "İngiltere League Two"),
    "EC": ("ENG", "İngiltere Conference"), "SC0": ("SCO", "İskoçya Premiership"),
    "SC1": ("SCO", "İskoçya Championship"), "SC2": ("SCO", "İskoçya League One"),
    "SC3": ("SCO", "İskoçya League Two"), "D1": ("DE", "Almanya Bundesliga"),
    "D2": ("DE", "Almanya 2. Bundesliga"), "I1": ("IT", "İtalya Serie A"),
    "I2": ("IT", "İtalya Serie B"), "SP1": ("ES", "İspanya La Liga"),
    "SP2": ("ES", "İspanya La Liga 2"), "F1": ("FR", "Fransa Ligue 1"),
    "F2": ("FR", "Fransa Ligue 2"), "N1": ("NL", "Hollanda Eredivisie"),
    "B1": ("BE", "Belçika Pro Lig"), "P1": ("PT", "Portekiz Liga"),
    "T1": ("TR", "Türkiye Süper Lig"), "G1": ("GR", "Yunanistan Süper Lig"),
}
EK_LIGLER = {
    "ARG": "AR", "AUT": "AT", "BRA": "BR", "CHN": "CN", "DNK": "DK", "FIN": "FI",
    "IRL": "IE", "JPN": "JP", "MEX": "MX", "NOR": "NO", "POL": "PL", "ROU": "RO",
    "RUS": "RU", "SWE": "SE", "SWZ": "CH", "USA": "US",
}
ILK_SEZON = 2005

# Öncelik sırası: kapanış ortalaması > Pinnacle kapanış > açılış ortalaması > eski Betbrain ort.
ORAN_1X2 = [("AvgCH", "AvgCD", "AvgCA"), ("PSCH", "PSCD", "PSCA"), ("AvgH", "AvgD", "AvgA"),
            ("BbAvH", "BbAvD", "BbAvA"), ("PSH", "PSD", "PSA"), ("B365H", "B365D", "B365A"),
            ("WHH", "WHD", "WHA"), ("BWH", "BWD", "BWA"), ("IWH", "IWD", "IWA"), ("VCH", "VCD", "VCA")]
ORAN_AU = [("AvgC>2.5", "AvgC<2.5"), ("PC>2.5", "PC<2.5"), ("Avg>2.5", "Avg<2.5"),
           ("BbAv>2.5", "BbAv<2.5"), ("P>2.5", "P<2.5"), ("B365>2.5", "B365<2.5"),
           ("GB>2.5", "GB<2.5")]
ORAN_AH = [("AHCh", "AvgCAHH", "AvgCAHA"), ("AHh", "AvgAHH", "AvgAHA"), ("BbAHh", "BbAvAHH", "BbAvAHA")]

_OTURUM = requests.Session()
_OTURUM.headers["User-Agent"] = "Mozilla/5.0 (oran-analiz)"


def _indir(url: str, dosya: str, tazele: bool) -> bytes | None:
    if os.path.exists(dosya) and not tazele:
        with open(dosya, "rb") as f:
            return f.read()
    for deneme in range(3):
        try:
            r = _OTURUM.get(url, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            if r.content.lstrip()[:15].lower().startswith(b"<!doctype"):
                return None
            os.makedirs(os.path.dirname(dosya), exist_ok=True)
            with open(dosya, "wb") as f:
                f.write(r.content)
            return r.content
        except requests.RequestException:
            time.sleep(2 * (deneme + 1))
    return None


def _oku(icerik: bytes) -> pd.DataFrame:
    metin = icerik.decode("utf-8-sig", errors="replace")
    df = pd.read_csv(io.StringIO(metin), on_bad_lines="skip", low_memory=False)
    df.columns = [str(c).strip() for c in df.columns]
    return df.loc[:, [c for c in df.columns if c and not c.startswith("Unnamed")]]


def _sayi(df: pd.DataFrame, kol: str) -> pd.Series:
    if kol not in df.columns:
        return pd.Series(np.nan, index=df.index)
    return pd.to_numeric(df[kol], errors="coerce")


def _ilk_dolu(df: pd.DataFrame, gruplar) -> list[pd.Series]:
    """Her satır için öncelik sırasındaki ilk tam dolu oran grubunu seçer."""
    n = len(gruplar[0])
    sonuc = [pd.Series(np.nan, index=df.index) for _ in range(n)]
    for grup in gruplar:
        degerler = [_sayi(df, k) for k in grup]
        gecerli = np.ones(len(df), dtype=bool)
        for i, d in enumerate(degerler):
            # ilk eleman AH çizgisi olabilir (negatif/0 geçerli)
            if grup[i].startswith(("AH", "BbAH")) and i == 0:
                gecerli &= d.notna().to_numpy()
            else:
                gecerli &= (d > 1.0).to_numpy()
        bos = sonuc[-1].isna().to_numpy() & gecerli
        for i in range(n):
            sonuc[i] = sonuc[i].where(~bos, degerler[i])
    return sonuc


def _tarih(s: pd.Series) -> pd.Series:
    t = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    t2 = pd.to_datetime(s, format="%d/%m/%y", errors="coerce")
    return t.fillna(t2)


def _normalize_ana(df: pd.DataFrame, kod: str, sezon: int) -> pd.DataFrame:
    ulke, ad = ANA_LIGLER[kod]
    o1, ox, o2 = _ilk_dolu(df, ORAN_1X2)
    ou, oa = _ilk_dolu(df, ORAN_AU)
    ahc, ahh, aha = _ilk_dolu(df, ORAN_AH)
    out = pd.DataFrame({
        "tarih": _tarih(df.get("Date", pd.Series(dtype=str))),
        "ulke": ulke, "lig": ad, "kaynak": "football-data/" + kod, "sezon": sezon,
        "ev": df.get("HomeTeam", df.get("HT")), "dep": df.get("AwayTeam", df.get("AT")),
        "msg_ev": _sayi(df, "FTHG"), "msg_dep": _sayi(df, "FTAG"),
        "iyg_ev": _sayi(df, "HTHG"), "iyg_dep": _sayi(df, "HTAG"),
        "o1": o1, "ox": ox, "o2": o2, "o_ust": ou, "o_alt": oa,
        "ah": ahc, "o_ahev": ahh, "o_ahdep": aha,
        "b365_1": _sayi(df, "B365H"), "b365_x": _sayi(df, "B365D"), "b365_2": _sayi(df, "B365A"),
        "pin_1": _sayi(df, "PSCH").fillna(_sayi(df, "PSH")),
        "pin_x": _sayi(df, "PSCD").fillna(_sayi(df, "PSD")),
        "pin_2": _sayi(df, "PSCA").fillna(_sayi(df, "PSA")),
    })
    if "FTHG" not in df.columns and "HG" in df.columns:
        out["msg_ev"], out["msg_dep"] = _sayi(df, "HG"), _sayi(df, "AG")
    return out


def _normalize_ek(df: pd.DataFrame, kod: str) -> pd.DataFrame:
    o1, ox, o2 = _ilk_dolu(df, ORAN_1X2)
    sezon = pd.to_numeric(df.get("Season", pd.Series(dtype=str)).astype(str).str[:4], errors="coerce")
    return pd.DataFrame({
        "tarih": _tarih(df["Date"]), "ulke": EK_LIGLER[kod],
        "lig": df.get("Country", kod).astype(str) + " " + df.get("League", "").astype(str),
        "kaynak": "football-data/" + kod, "sezon": sezon,
        "ev": df["Home"], "dep": df["Away"],
        "msg_ev": _sayi(df, "HG"), "msg_dep": _sayi(df, "AG"),
        "iyg_ev": np.nan, "iyg_dep": np.nan,
        "o1": o1, "ox": ox, "o2": o2, "o_ust": np.nan, "o_alt": np.nan,
        "ah": np.nan, "o_ahev": np.nan, "o_ahdep": np.nan,
        "b365_1": _sayi(df, "B365CH"), "b365_x": _sayi(df, "B365CD"), "b365_2": _sayi(df, "B365CA"),
        "pin_1": _sayi(df, "PSCH"), "pin_x": _sayi(df, "PSCD"), "pin_2": _sayi(df, "PSCA"),
    })


def guncel_sezon() -> int:
    bugun = date.today()
    return bugun.year if bugun.month >= 7 else bugun.year - 1


def guncelle(tazele_son: bool = True, log=print) -> pd.DataFrame:
    """Tüm arşivi indirir (önbellekli). Sadece içinde bulunulan sezon ve ek ligler yeniden çekilir."""
    parcalar = []
    son = guncel_sezon()
    for sezon in range(ILK_SEZON, son + 1):
        kodsezon = f"{sezon % 100:02d}{(sezon + 1) % 100:02d}"
        for kod in ANA_LIGLER:
            url = f"https://www.football-data.co.uk/mmz4281/{kodsezon}/{kod}.csv"
            dosya = os.path.join(ONBELLEK, kodsezon, kod + ".csv")
            icerik = _indir(url, dosya, tazele=tazele_son and sezon == son)
            if not icerik:
                continue
            try:
                parcalar.append(_normalize_ana(_oku(icerik), kod, sezon))
            except Exception as e:  # bozuk dosya: atla
                log(f"  ! {kod} {kodsezon}: {e}")
        log(f"  {sezon}/{sezon + 1} sezonu tamam")
    for kod in EK_LIGLER:
        icerik = _indir(f"https://www.football-data.co.uk/new/{kod}.csv",
                        os.path.join(ONBELLEK, "new", kod + ".csv"), tazele=tazele_son)
        if icerik:
            parcalar.append(_normalize_ek(_oku(icerik), kod))
    log(f"  ek ligler ({len(EK_LIGLER)} ülke) tamam")
    df = pd.concat(parcalar, ignore_index=True)
    df = df[df["msg_ev"].notna() & df["msg_dep"].notna() & df["o1"].notna() & df["tarih"].notna()]
    df = df.drop_duplicates(subset=["tarih", "ev", "dep"]).sort_values("tarih").reset_index(drop=True)
    os.makedirs(KOK, exist_ok=True)
    df.to_pickle(ARSIV)
    return df


def yukle(log=print) -> pd.DataFrame:
    if os.path.exists(ARSIV):
        return pd.read_pickle(ARSIV)
    log("Geçmiş arşiv yok, indiriliyor (ilk sefer birkaç dakika sürer)...")
    return guncelle(log=log)

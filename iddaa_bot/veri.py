"""Veri çekme: iddaa.com linkinden maç numarasını alır, oranları Nesine'nin tam
bülteninden (bütün pazarlar), pazar adlarını iddaa.com'un pazar tanımından,
güncel iddaa.com oranlarını da iddaa.com bülteninden okur.

Nesine ve iddaa.com aynı resmi bülteni (aynı maç numarası, aynı pazar kodları) kullanır.
"""
import json
import os
import re
import time
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
NESINE_BULTEN = "https://cdnbulten.nesine.com/api/bulten/getprebultenfull"
IDDAA_EVENTS = "https://sportsbookv2.iddaa.com/sportsbook/events?st=1&type=0&version=0"
IDDAA_MARKET_CONFIG = "https://sportsbookv2.iddaa.com/sportsbook/get_market_config"

# Telefon uygulamasında (Pyodide) ağ erişimi bu fonksiyonla yapılır: GETIR(url, referer) -> str
GETIR = None

ONBELLEK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".onbellek")


def mac_no(link_veya_no):
    """iddaa.com / nesine / mackolik linkinden ya da düz sayıdan maç numarasını çıkarır."""
    s = str(link_veya_no).strip()
    if s.isdigit():
        return int(s)
    m = re.search(r"/mac-detay/\d+/(\d+)", s)  # iddaa.com
    if m:
        return int(m.group(1))
    nums = re.findall(r"(?<!\d)(\d{6,8})(?!\d)", s)
    if nums:
        return int(nums[-1])
    raise ValueError(f"Linkten maç numarası çıkarılamadı: {s}")


def _getir(url, ad, max_yas=120, referer=None):
    if GETIR is not None:
        return json.loads(GETIR(url, referer))
    os.makedirs(ONBELLEK, exist_ok=True)
    yol = os.path.join(ONBELLEK, ad)
    if os.path.exists(yol) and time.time() - os.path.getmtime(yol) < max_yas:
        with open(yol, encoding="utf-8") as f:
            return json.load(f)
    h = dict(UA)
    if referer:
        h["Referer"] = referer
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=60) as r:
        veri = r.read()
    with open(yol, "wb") as f:
        f.write(veri)
    return json.loads(veri)


DOSYA = {}  # kayıtlı bülten dosyası ile çalışmak için: {"nesine": yol, "iddaa": yol}


def takim_verisi(no):
    """Nesine istatistik sayfasının yüklediği takım verileri (son maçlar+korner/kart, puan tablosu, rekabet geçmişi).
    Alınamayanlar atlanır; hiçbiri yoksa boş sözlük."""
    from .takim import ADRES, TURLER
    v = {}
    for tur in TURLER:
        if f"takim_{tur}" in DOSYA:
            try:
                v[tur] = _dosyadan(f"takim_{tur}")
            except Exception:  # noqa: BLE001
                pass
            continue
        try:
            v[tur] = _getir(ADRES.format(no=no, tur=tur), f"takim_{no}_{tur}.json", max_yas=3600,
                            referer="https://istatistik.nesine.com/")
        except Exception:  # noqa: BLE001
            pass
    return v


def _dosyadan(ad):
    if ad in DOSYA:
        with open(DOSYA[ad], encoding="utf-8") as f:
            return json.load(f)
    return None


def nesine_bulten():
    if "nesine" in DOSYA:
        return _dosyadan("nesine")
    return _getir(NESINE_BULTEN, "nesine.json", referer="https://www.nesine.com/")


def iddaa_bulten():
    if "iddaa" in DOSYA:
        return _dosyadan("iddaa")
    return _getir(IDDAA_EVENTS, "iddaa_events.json", referer="https://www.iddaa.com/")


def iddaa_pazar_tanimi():
    return _getir(IDDAA_MARKET_CONFIG, "iddaa_market_config.json", max_yas=86400,
                  referer="https://www.iddaa.com/")


def mac_verisi(no):
    """Maçın bütün pazarlarını ortak biçimde döndürür.

    dönüş: {ev, dep, tarih, pazarlar: [{st, sov, ad, oranlar: [{n, ad, oran}]}], iddaa: {...}}
    """
    nes = nesine_bulten()
    olay = next((e for e in nes["sg"]["EA"] if e.get("C") == no), None)
    try:
        tanim = iddaa_pazar_tanimi()["data"]["m"]
    except Exception:
        tanim = {}
    try:
        idd = iddaa_bulten()["data"]["events"]
    except Exception:
        idd = []
    iolay = next((e for e in idd if e.get("i") == no), None)

    if olay is None and iolay is None:
        raise LookupError(f"{no} numaralı maç bültende bulunamadı (maç bitmiş ya da bülten dışı olabilir).")

    def pazar_adi(mt, st, sov):
        ad = tanim.get(f"{mt}_{st}", {}).get("n", f"Pazar {st}")
        if sov not in (None, 0, 0.0, "0"):
            ad = ad.replace("{0}", str(sov)).replace("{h}", f"({sov:+g})" if isinstance(sov, (int, float)) else str(sov))
        return ad.replace(" {0}", "").replace(" {h}", "").replace("{0}", "").replace("{h}", "")

    pazarlar = []
    if olay is not None:
        ev, dep = olay["HN"], olay["AN"]
        tarih = f"{olay['D']} {olay['T']}"
        for m in olay.get("MA", []):
            sov = m.get("SOV")
            sov = float(sov) if sov is not None else 0.0
            pazarlar.append({
                "st": m["MST"], "mt": m["MT"], "sov": sov,
                "ad": pazar_adi(m["MT"], m["MST"], sov),
                "oranlar": [{"n": o["N"], "ad": o.get("ON"), "oran": float(o["O"])} for o in m["OCA"]],
            })
        kaynak = "Nesine tam bülten"
    else:
        ev, dep = iolay["hn"], iolay["an"]
        tarih = time.strftime("%d.%m.%Y %H:%M", time.localtime(iolay["d"]))
        kaynak = "iddaa.com bülten"
        for m in iolay["m"]:
            sov = float(m["sov"]) if m.get("sov") not in (None, "") else 0.0
            pazarlar.append({
                "st": m["st"], "mt": m["t"], "sov": sov,
                "ad": pazar_adi(m["t"], m["st"], sov),
                "oranlar": [{"n": o["no"], "ad": None, "oran": float(o["odd"])} for o in m["o"]],
            })

    iddaa_oranlari = {}
    if iolay is not None:
        for m in iolay["m"]:
            sov = float(m["sov"]) if m.get("sov") not in (None, "") else 0.0
            for o in m["o"]:
                iddaa_oranlari[(m["st"], sov, o["no"])] = float(o["odd"])

    return {"no": no, "ev": ev, "dep": dep, "tarih": tarih, "kaynak": kaynak,
            "canli": bool(iolay and iolay.get("il") and iolay.get("s") == 1),
            "pazarlar": pazarlar, "iddaa_oranlari": iddaa_oranlari}

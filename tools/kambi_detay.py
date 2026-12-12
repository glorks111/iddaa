"""Kambi (Unibet vb.) maç detayı: her maçın tüm ana pazarlarını Nesine pazar koduna çevirir.

    python tools/kambi_detay.py kambi_ham.json kambi_detay.json [saat=40]

kambi_ham.json: listView (bugün+yarın maç listesi). Her futbol maçı için Unibet maç sayfasının yüklediği
betoffer/event/{id}.json okunur (yalnız önümüzdeki `saat` içinde başlayacak maçlar, az sayıda eşzamanlı istek).
Çıktı: {event_id: {"MST|SOV": [adil olasılıklar, Nesine N sırasıyla]}}

Nesine kodları (iddaa pazar tanımı): 1 MS, 88 1.Yarı, 36 2.Yarı, 92 Çifte Şans, 77 1.Yarı Ç.Ş., 89 KG, 720 1.Y KG,
821 2.Y KG, 101 Alt/Üst, 60 1.Y Alt/Üst, 603 Ev A/Ü, 604 Dep A/Ü, 722 Ev 1.Y A/Ü, 723 Dep 1.Y A/Ü, 90 İY/MS,
100 Handikaplı MS. Alt/Üst pazarlarında Nesine sırası Alt, Üst.
"""
import calendar
import json
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = "https://eu-offering-api.kambicdn.com/offering/v2018/ub/betoffer/event/{}.json?lang=en_GB&market=GB"

UC = ["OT_ONE", "OT_CROSS", "OT_TWO"]
CS = ["OT_ONE_OR_CROSS", "OT_ONE_OR_TWO", "OT_CROSS_OR_TWO"]
KG = ["OT_YES", "OT_NO"]
AU = ["OT_UNDER", "OT_OVER"]
IYMS = ["OT_ONE_ONE", "OT_ONE_CROSS", "OT_ONE_TWO", "OT_CROSS_ONE", "OT_CROSS_CROSS", "OT_CROSS_TWO",
        "OT_TWO_ONE", "OT_TWO_CROSS", "OT_TWO_TWO"]


def _tablo(ev, dep):
    """Kambi kriter adı -> (Nesine kodu, sonuç sırası, çizgili mi, olasılık toplamı)"""
    return {
        "Full Time": (1, UC, False, 1), "Half Time": (88, UC, False, 1), "2nd Half": (36, UC, False, 1),
        "Double Chance": (92, CS, False, 2), "Double Chance - 1st Half": (77, CS, False, 2),
        "Both Teams To Score": (89, KG, False, 1), "Both Teams To Score - 1st Half": (720, KG, False, 1),
        "Both Teams To Score - 2nd Half": (821, KG, False, 1),
        "Total Goals": (101, AU, True, 1), "Total Goals - 1st Half": (60, AU, True, 1),
        f"Total Goals by {ev}": (603, AU, True, 1), f"Total Goals by {dep}": (604, AU, True, 1),
        f"Total Goals by {ev} - 1st Half": (722, AU, True, 1), f"Total Goals by {dep} - 1st Half": (723, AU, True, 1),
        "Half Time/Full Time": (90, IYMS, False, 1), "3-Way Handicap": (100, UC, True, 1),
    }


def _sov(cizgi):
    x = cizgi / 1000
    return str(int(x)) if x == int(x) else str(x)


def pazarlar(detay):
    """betoffer/event cevabı -> {"MST|SOV": [adil olasılık...]}"""
    evs = detay.get("events") or []
    if not evs:
        return {}
    tablo = _tablo(evs[0].get("homeName", ""), evs[0].get("awayName", ""))
    out = {}
    for b in detay.get("betOffers") or []:
        t = tablo.get((b.get("criterion") or {}).get("englishLabel"))
        if not t:
            continue
        kod, sira, cizgili, toplam = t
        oc = b.get("outcomes") or []
        cizgi = oc[0].get("line") if (cizgili and oc) else 0
        if cizgili and (cizgi is None or any(o.get("line") != cizgi for o in oc)):
            continue
        tip = {o.get("type"): o for o in oc}
        oranlar = []
        for s in sira:
            o = tip.get(s)
            if not o or (o.get("status") not in (None, "OPEN")) or not o.get("odds") or o["odds"] <= 1000:
                oranlar = None
                break
            oranlar.append(o["odds"] / 1000)
        if not oranlar:
            continue
        ters = [1 / x for x in oranlar]
        s = sum(ters)
        out[f"{kod}|{_sov(cizgi) if cizgili else '0'}"] = [round(x / s * toplam, 4) for x in ters]
    return out


def _getir(eid):
    istek = urllib.request.Request(URL.format(eid), headers={"User-Agent": "Mozilla/5.0",
                                                            "Referer": "https://www.unibet.com/"})
    for deneme in range(3):
        try:
            with urllib.request.urlopen(istek, timeout=30) as r:
                return eid, pazarlar(json.load(r))
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None) == 404:
                return eid, None
            time.sleep(3 * (deneme + 1))
    return eid, None


def main():
    ham_yol, cikti = sys.argv[1], sys.argv[2]
    saat = float(sys.argv[3]) if len(sys.argv) > 3 else 40
    with open(ham_yol, encoding="utf-8") as f:
        ham = json.load(f)
    simdi = time.time()
    idler = []
    for e in ham.get("events") or []:
        ev = e.get("event") or {}
        if any("Esports" in p.get("englishName", "") for p in ev.get("path") or []) or not ev.get("start"):
            continue
        bas = calendar.timegm(time.strptime(ev["start"][:19], "%Y-%m-%dT%H:%M:%S"))
        if ev.get("state") != "STARTED" and simdi < bas < simdi + saat * 3600:
            idler.append(ev["id"])
    out = {}
    with ThreadPoolExecutor(4) as h:
        for eid, pz in h.map(_getir, idler):
            if pz:
                out[str(eid)] = pz
    with open(cikti, "w", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    print("kambi detay:", len(out), "/", len(idler), "maç,", sum(len(x) for x in out.values()), "pazar,",
          os.path.getsize(cikti), "bayt")


if __name__ == "__main__":
    main()

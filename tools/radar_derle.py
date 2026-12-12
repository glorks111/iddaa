"""Şüphe radarı için oran geçmişi: Nesine bülteni ve dünya (football-data.co.uk) oranlarının anlık görüntüleri.

GitHub Actions (dunya.yml) her çalıştığında:
    python tools/radar_derle.py VERI_DIZINI nesine.json fixtures.csv new_league_fixtures.csv

  - VERI_DIZINI/nesine/YYYYMMDD-HHMM.json.gz : futbol maçlarının MS, 2.5 A/Ü, KG ve 9'lu İY/MS oranları
  - VERI_DIZINI/dunya/YYYYMMDD-HHMM.json.gz  : dünya piyasası (Betfair borsası / büro ortalaması) adil olasılıkları
  - VERI_DIZINI/radar.json                   : her yaklaşan maç için İLK görülen ve SON oranlar (uygulama okur)

Amaç: (1) uygulama açılmamış olsa da açılış oranı bilinsin, (2) Nesine ve Avrupa'daki hareket karşılaştırılsın,
(3) birkaç hafta sonra işaretlenen maçların sonuçlarıyla radar sınansın. Görüntüler 60 gün saklanır.
"""
import calendar
import csv
import glob
import gzip
import io
import json
import os
import sys
import time

SAKLAMA_GUN = 60


def nesine_ozet(bulten):
    out = {}
    for e in (bulten.get("sg") or {}).get("EA") or []:
        if e.get("TYPE") != 1 or not e.get("MA"):
            continue
        o = {}
        for m in e["MA"]:
            oca = {x["N"]: x["O"] for x in m.get("OCA") or [] if x.get("O")}
            st = m.get("MST")
            if st == 1 and "ms" not in o:
                o["ms"] = [oca.get(1), oca.get(2), oca.get(3)]
            elif st == 101 and m.get("SOV") == 2.5:
                o["au"] = [oca.get(1), oca.get(2)]
            elif st == 89 and "kg" not in o:
                o["kg"] = [oca.get(1), oca.get(2)]
            elif st == 90 and "iyms" not in o:
                o["iyms"] = [oca.get(i) for i in range(1, 10)]  # 1/1 1/0 1/2 0/1 0/0 0/2 2/1 2/0 2/2
        if "ms" not in o:
            continue
        out[str(e["C"])] = {"ev": e.get("HN"), "dep": e.get("AN"), "gun": e.get("D"), "saat": e.get("T"),
                            "esd": e.get("ESD") or 0, "lig": e.get("LC"), "pazar": len(e["MA"]), "o": o}
    return out


def _f(x):
    try:
        v = float(x)
        return v if v > 1.0001 else None
    except (TypeError, ValueError):
        return None


def _adil(o):
    if not o or any(x is None for x in o):
        return None
    t = sum(1 / x for x in o)
    return [round(1 / x / t, 4) for x in o]


def dunya_ozet(metinler):
    """uygulamadaki dunya.js ile aynı kural: borsa (BFE/PS) ortalamadan 5 puandan fazla sapmıyorsa borsa."""
    out = {}
    for metin in metinler:
        for r in csv.DictReader(io.StringIO(metin.lstrip("﻿"))):
            ev, dep = r.get("HomeTeam") or r.get("Home"), r.get("AwayTeam") or r.get("Away")
            if not ev or not dep or not r.get("Date"):
                continue

            def sec(keskinler, ort):
                pa = _adil([_f(r.get(c)) for c in ort])
                for k in keskinler:
                    pk = _adil([_f(r.get(c)) for c in k])
                    if pk and (not pa or all(abs(a - b) <= 0.05 for a, b in zip(pk, pa))):
                        return pk
                return pa
            ms = sec([("BFEH", "BFED", "BFEA"), ("PSH", "PSD", "PSA")], ("AvgH", "AvgD", "AvgA"))
            if not ms:
                continue
            au = sec([("BFE>2.5", "BFE<2.5"), ("P>2.5", "P<2.5")], ("Avg>2.5", "Avg<2.5"))
            out[f"{r['Date']}|{ev.strip()}|{dep.strip()}"] = {"ms": ms, "au": au}
    return out


def kambi_ozet(ham, simdi=None):
    """Kambi oran servisi (Unibet vb. Avrupa bürolarının ortak altyapısı) -> sade liste.
    Tarih Türkiye saatine göre (UTC+3); e-spor maçları atılır."""
    out = []
    for e in (ham or {}).get("events") or []:
        ev = e.get("event") or {}
        yol = [p.get("englishName", "") for p in ev.get("path") or []]
        if any("Esports" in y for y in yol) or not ev.get("homeName") or not ev.get("start"):
            continue
        # başlamış maçlar atılır: listede canlı oranlarıyla gelirler, maç öncesi karşılaştırmayı bozarlar
        bas = calendar.timegm(time.strptime(ev["start"][:19], "%Y-%m-%dT%H:%M:%S"))
        if ev.get("state") == "STARTED" or bas <= (simdi or time.time()):
            continue
        ms = au = None
        for b in e.get("betOffers") or []:
            etiket = (b.get("criterion") or {}).get("englishLabel")
            oc = b.get("outcomes") or []
            if etiket == "Full Time" and len(oc) == 3:
                ms = [(o.get("odds") or 0) / 1000 for o in oc]
            elif etiket == "Total Goals":
                ust = next((o for o in oc if o.get("line") == 2500 and o.get("type") == "OT_OVER"), None)
                alt = next((o for o in oc if o.get("line") == 2500 and o.get("type") == "OT_UNDER"), None)
                if ust and alt:
                    au = [ust.get("odds", 0) / 1000, alt.get("odds", 0) / 1000]
        p = _adil([x if x > 1.0001 else None for x in ms]) if ms else None
        if not p:
            continue
        t = time.gmtime(bas + 3 * 3600)
        tarih = time.strftime("%d.%m.%Y", t)
        out.append({"tarih": tarih, "saat": time.strftime("%H:%M", t), "ev": ev["homeName"], "dep": ev["awayName"],
                    "lig": " / ".join(yol[1:3]), "ms": p,
                    "au": _adil([x if x > 1.0001 else None for x in au]) if au else None,
                    "anahtar": f"K|{tarih}|{ev['homeName']}|{ev['awayName']}", "id": str(ev.get("id", ""))})
    return out


def _yaz(yol, veri):
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    with gzip.open(yol, "wt", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, separators=(",", ":"))


def _oku(yol):
    try:
        with gzip.open(yol, "rt", encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return None


def radar(dizin, simdi):
    """Son 10 günün görüntülerinden: yaklaşan her maç için ilk ve son görüntü."""
    sinir = time.strftime("%Y%m%d-%H%M", time.gmtime(simdi - 10 * 86400))
    nes, dun = {}, {}
    for tur, hedef in (("nesine", nes), ("dunya", dun)):
        for yol in sorted(glob.glob(os.path.join(dizin, tur, "*.json.gz"))):
            ad = os.path.basename(yol)[:13]
            if ad < sinir:
                continue
            z = calendar.timegm(time.strptime(ad, "%Y%m%d-%H%M"))
            veri = _oku(yol) or {}
            for k, v in veri.items():
                o = v["o"] if tur == "nesine" else v
                if k not in hedef:
                    hedef[k] = {"ilk": {"z": z, "o": o}}
                else:  # ilk görüntüde olmayan pazar sonradan açıldıysa onu açılış say
                    for p, x in o.items():
                        if p not in hedef[k]["ilk"]["o"] and x:
                            hedef[k]["ilk"]["o"][p] = x
                hedef[k]["son"] = {"z": z, "o": o}
                if tur == "nesine":
                    hedef[k]["esd"] = v.get("esd", 0)
    simdi_ms = simdi * 1000
    # Nesine'nin güncel oranını uygulama zaten bültenden alır: yalnız açılış (ilk görüntü) gönderilir
    nes = {k: {"ilk": v["ilk"], "esd": v["esd"]} for k, v in nes.items() if v.get("esd", 0) > simdi_ms - 3 * 3600000}
    return {"olusturma": int(simdi), "nesine": nes, "dunya": dun}


def main():
    dizin, nesine_yol = sys.argv[1], sys.argv[2]
    csvler = sys.argv[3:]
    simdi = time.time()
    ad = time.strftime("%Y%m%d-%H%M", time.gmtime(simdi))
    try:
        with open(nesine_yol, encoding="utf-8") as f:
            n = nesine_ozet(json.load(f))
        if n:
            _yaz(os.path.join(dizin, "nesine", ad + ".json.gz"), n)
        print("nesine maç:", len(n))
    except Exception as e:  # noqa: BLE001
        print("nesine okunamadı:", e)
    metinler = []
    for y in csvler:
        try:
            metinler.append(open(y, encoding="utf-8", errors="replace").read())
        except OSError:
            pass
    d = dunya_ozet(metinler)
    kambi_yol = os.path.join(dizin, "kambi_ham.json")
    if os.path.exists(kambi_yol):
        try:
            with open(kambi_yol, encoding="utf-8") as f:
                k = kambi_ozet(json.load(f), simdi)
            detay = {}
            try:
                with open(os.path.join(dizin, "kambi_detay.json"), encoding="utf-8") as f:
                    detay = json.load(f)
            except (OSError, ValueError):
                pass
            for x in k:  # maç detayındaki tüm pazarlar (kambi_detay.py)
                pz = detay.get(x.pop("id"))
                if pz:
                    x["pz"] = {a: [round(v, 3) for v in b] for a, b in pz.items()}
            print("kambi detaylı maç:", sum(1 for x in k if "pz" in x))
            if k:
                with open(os.path.join(dizin, "avrupa.json"), "w", encoding="utf-8") as f:
                    json.dump({"zaman": int(simdi), "kaynak": "Kambi (Unibet)", "maclar": k}, f, ensure_ascii=False,
                              separators=(",", ":"))
                for x in k:
                    d[x["anahtar"]] = {"ms": x["ms"], "au": x["au"]}
            print("kambi maç:", len(k))
        except Exception as e:  # noqa: BLE001
            print("kambi okunamadı:", e)
        os.remove(kambi_yol)
        if os.path.exists(os.path.join(dizin, "kambi_detay.json")):
            os.remove(os.path.join(dizin, "kambi_detay.json"))
    if d:
        _yaz(os.path.join(dizin, "dunya", ad + ".json.gz"), d)
    print("dünya maç:", len(d))
    # eski görüntüleri sil
    sinir = time.strftime("%Y%m%d-%H%M", time.gmtime(simdi - SAKLAMA_GUN * 86400))
    for yol in glob.glob(os.path.join(dizin, "*", "*.json.gz")):
        if os.path.basename(yol)[:13] < sinir:
            os.remove(yol)
    r = radar(dizin, simdi)
    with open(os.path.join(dizin, "radar.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, separators=(",", ":"))
    print("radar:", len(r["nesine"]), "nesine,", len(r["dunya"]), "dünya maçı;",
          os.path.getsize(os.path.join(dizin, "radar.json")), "bayt")


if __name__ == "__main__":
    main()

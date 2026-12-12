"""Uygulama içi köprü: JS tarafı bültenleri indirip /veri altına yazar, burada analiz edilir."""
import json
import sys
import traceback

sys.path.insert(0, "/app")
from iddaa_bot import veri  # noqa: E402
from iddaa_bot.analiz import analiz_et  # noqa: E402
from iddaa_bot.ozet import ozet_verisi  # noqa: E402
from iddaa_bot.rapor import rapor  # noqa: E402

try:  # geçmiş maç veritabanı motor ısınırken yüklensin, analiz anında beklenmesin
    from iddaa_bot import gecmis as _gecmis
    _gecmis.yukle()
except Exception:  # noqa: BLE001
    pass

URLLER = {"nesine": veri.NESINE_BULTEN, "iddaa": veri.IDDAA_EVENTS, "config": veri.IDDAA_MARKET_CONFIG}


def calistir(link, dosyalar_json):
    dosyalar = json.loads(dosyalar_json)  # {"nesine": yol, "iddaa": yol, "config": yol, "takim_<tür>": yol}
    yollar = {URLLER[k]: v for k, v in dosyalar.items() if k in URLLER}
    takim = {k[6:]: v for k, v in dosyalar.items() if k.startswith("takim_")}

    def getir(url, referer=None):
        if url in yollar:
            return open(yollar[url], encoding="utf-8").read()
        if "apistats.nesine.com" in url and url.rsplit("/", 1)[-1] in takim:
            return open(takim[url.rsplit("/", 1)[-1]], encoding="utf-8").read()
        raise KeyError(url)
    veri.GETIR = getir
    try:  # Nesine'de ilk görülen (açılış) oranlar: oran kombinasyonları için
        veri.ACILIS = json.load(open(dosyalar["acilis"], encoding="utf-8")) if "acilis" in dosyalar else None
    except Exception:  # noqa: BLE001
        veri.ACILIS = None
    try:
        no = veri.mac_no(link)
    except Exception as e:  # noqa: BLE001
        return json.dumps({"hata": str(e)})
    try:
        mac = veri.mac_verisi(no)
    except Exception as e:  # noqa: BLE001
        return json.dumps({"hata": f"{no} numaralı maç bültende yok. Maç başlamış ya da bülten dışı olabilir. ({e})"})
    try:
        a = analiz_et(mac)
        md = rapor(a)
        oz = a.get("_ozet") or ozet_verisi(a)
    except Exception:  # noqa: BLE001
        return json.dumps({"hata": "Analiz sırasında hata:\n" + traceback.format_exc()[-1500:]})
    return json.dumps({"no": no, "baslik": f"{mac['ev']} - {mac['dep']}", "tarih": mac.get("tarih", ""),
                       "md": md, "ozet": oz}, ensure_ascii=False)

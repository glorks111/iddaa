# iddaa oran anomali botu

Bir maçın **bütün** iddaa oranlarını (MS, İY, 2Y, çifte şans, handikap, bütün Alt/Üst baremleri, takım golleri,
İY/MS, skor, İY skoru, KG, tek/çift, gol aralığı, kombine pazarlar, yarı pazarları, korner baremleri / handikap /
aralık / tek-çift, oyuncu golcü pazarları, şut-faul-taç-kale vuruşu-ofsayt-kurtarış baremleri, özel bahisler)
birbiriyle çapraz karşılaştırır, tutarsızlıkları (anomalileri) bulur ve tahmin üretir.

## Android uygulaması (APK)
**İndir:** https://github.com/glorks111/iddaa/releases/download/apk/iddaa-anomali.apk

Ana ekranda Nesine bülteninden günün maçları (lig, saat, MBS, 1-X-2 / 2.5 Alt-Üst / KG oranları siteyle birebir)
listelenir; maça dokununca o anki oranlar yeniden çekilip analiz başlar. Link ile analiz için sağ üstteki 🔗.
Rapor ekranı: beklenen gol/korner, görsel **Beş tahmin** kartları, yakalanan anomaliler (aynı olay farklı fiyat,
cömert fiyatlar, sürprizler, mantık hataları), en altta bütün tablolarla detaylı rapor. Analiz motoru (bu depodaki Python kodu) telefonun içinde Pyodide ile çalışır; internet
yalnızca oranları (Nesine tam bülten + iddaa.com) indirmek için kullanılır. Nesine / iddaa.com uygulamasından
**Paylaş → İddaa Anomali** ile de link gönderilebilir. Son 40 analiz telefonda saklanır.
- Kaynak: `app/` (WebView kabuğu `app/src`, arayüz `app/assets`), derleme `app/build.sh` (gradle'sız:
  javac → d8 → aapt2 → apksigner). `main`'e her push'ta `.github/workflows/apk.yml` derleyip yukarıdaki linke koyar.
- İmza anahtarı repoda değil, Actions önbelleğinde. Önbellek silinirse yeni anahtar üretilir; o zaman eski
  uygulamayı kaldırıp yenisini kurmak gerekir.

## Telefondan kullanım, GitHub üzerinden (link yapıştır → rapor gelsin)
1. Bu sayfayı aç (ana ekrana kısayol olarak ekleyebilirsin):
   **https://github.com/glorks111/iddaa/issues/new?template=analiz.yml**
2. Maç linkini (nesine / iddaa.com / mackolik ya da sadece maç no) yapıştır, **Create / Oluştur**'a bas.
3. 1-2 dakika içinde rapor aynı sayfaya yorum olarak gelir (GitHub bildirimi de düşer). En üstte
   **⭐ Beş tahmin** (MS, İY/MS, Alt/Üst, KG, Skor), altında bütün anomaliler.
- Aynı maçı güncel oranlarla tekrar analiz etmek için o issue'ya `tekrar` yaz; başka maç için yoruma yeni link yapıştır.
- Yalnızca depo sahibi tetikleyebilir (`.github/workflows/analiz.yml`). Maç başladıysa oranlar bültenden kalktığı
  için analiz yapılamaz.

## Bilgisayardan kullanım
```bash
pip install -r requirements.txt
python analiz.py https://www.iddaa.com/program/futbol/mac-detay/1/3365907/tum-oranlar
```
Rapor ekrana basılır ve `raporlar/<maç no>.md` dosyasına yazılır. Maç başladıktan sonra maç öncesi oranlar
bültenden düşer; kayıtlı bültenle yeniden çalıştırmak için `--nesine kayitlar/..json --iddaa kayitlar/..json`.

## Geçmiş maçlarla karşılaştırma
`data/gecmis.json.gz`: football-data.co.uk'tan 22 Avrupa ligi (Türkiye Süper Lig dahil), 2012'den bugüne ~110 bin
maçın kapanış oranları ve İY/MS skorları, korner ve kart sayıları (`python tools/gecmis_derle.py` ile güncellenir).
Her analizde maçın kâr payı ayıklanmış 1-X-2 ve 2.5 Üst olasılıklarına en yakın 500 geçmiş maç bulunur
(`iddaa_bot/gecmis.py`); gerçekleşen sonuçlar beş tahminin yanına konur, model ile geçmişin çeliştiği tahminler
işaretlenir, ikisinin birlikte en yüksek olasılık verdiği seçim "en sağlam seçim" olarak gösterilir.
Geri test (2023 sonrası 4000 maç): uyumlu tahminler MS favoride %52.6, 2.5 A/Ü'de %58.5, KG'de %57.0 tuttu;
çelişkili olanlar %40.8 / %49.5 / %52.1. MS'te geçmiş düzeltmesi olasılığı iyileştirmedi (kapanış oranları verimli).

## Nasıl çalışır
1. **Veri** (`iddaa_bot/veri.py`): Linkten maç numarası alınır. Bütün pazarlar Nesine tam bülteninden (iddaa.com ile aynı
   resmi bülten, aynı maç numarası ve pazar kodları), pazar adları iddaa.com pazar tanımından, güncel iddaa.com fiyatları
   iddaa.com bülteninden okunur.
2. **Kâr payı ayıklama**: Her tam pazarın oranları olasılığa çevrilir, kâr payı "power" yöntemiyle çıkarılır.
3. **Gol modeli** (`model.py`): ev/deplasman × 1. yarı/2. yarı dört Poisson + Dixon-Coles düşük skor düzeltmesi;
   bütün gol pazarlarına birlikte uydurulur. **Korner modeli**: aynı yapıda negatif binom.
4. **Çapraz kontroller** (`analiz.py`):
   - her seçeneğin kendi fiyatı ↔ diğer bütün pazarların birlikte verdiği olasılık (anomali tablosu),
   - farklı pazarlarda satılan *aynı olay* (ör. "1.5 Alt" = "0-1 gol") fiyat farkları,
   - birbirini tamamlayan seçenekler (arbitraj kontrolü), en iyi eşdeğer fiyatlarla pazar toplamları,
   - oyuncu pazarları (gol atar ↔ ilk golü ↔ 2+ ↔ hat-trick ↔ iki yarıda ↔ asist ↔ çifte şans) ortak oyuncu gol beklentisiyle,
   - istatistik baremleri (takım baremleri ↔ toplam baremi) negatif binom toplamıyla,
   - iddaa.com ↔ Nesine fiyat farkları,
   - her pazarın adil değeri o pazar HARİÇ diğer bütün pazarlardan yeniden hesaplanır (leave-one-out).
5. **Kombinasyon taraması** (`tarama.py`): bütün seçenekler ikili, üçlü ve dörtlü olarak taranır
   (tipik maç: ~18 bin ikili, ~1 milyon üçlü, ~46 milyon dörtlü). Olaylar arası ilişkiler modelden bağımsız, kesin
   bulunur: aynı / alt küme (mantık hatası: dar olay daha düşük oran) / tümleyen / parçalama A = B ⊔ C (⊔ D)
   (sentetik oran) / üçlü bölüntü (arbitraj) / kesişim A = B ∩ C (sitenin gizli ilişki fiyatı). Oyuncu ve
   istatistik baremleri için ayrıca mantık kuralları.
6. **Rapor** (`rapor.py`): özet tahmin, beklenen goller/kornerler, en olası skorlar, cömert/cimri fiyatlanmış seçenekler,
   çapraz kontroller, oyuncu ve istatistik sapmaları, tahmin listeleri.

> Model oranların kendisinden türetilir: sitenin bilmediği bilgiyi bilmez. Anomali = sitenin kendi içinde
> tutarsız olduğu yer; kesin sonuç değildir.

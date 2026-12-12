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
**Paylaş → İddaa Anomali** ile de link gönderilebilir. Son 40 analiz **Geçmiş** sekmesinde saklanır
(şimdilik herkese açık; depo değişkeni `GECMIS_PREMIUM=1` ile yalnızca Premium'a açılır).

### Analiz hakkı, reklam, Premium
**Şimdilik KAPALI** (`REKLAM_AKTIF` verilmedikçe): uygulama sınırsız ve reklamsız çalışır, kod hazır bekler.
Açmak için depo değişkeni `REKLAM_AKTIF=1` + AdMob kimlikleri.
- Günde **3 maç reklamsız** (aynı maçın gün içinde yeniden analizi yeni hak harcamaz). Sayaç gece yarısı sıfırlanır.
- Sonrasında sınır yok; **her analizden önce ödüllü reklam** (AdMob). Reklam yüklenemezse analiz yine açılır.
- **Premium** (Google Play aylık abonelik, ürün kimliği `premium_aylik`): sınırsız analiz, reklam yok.
- Kod: `app/src/com/iddaa/anomali/Hak.java` (hak sayacı, Play Billing, AdMob), arayüz `app/assets/uygulama.js`.
- GitHub APK'sında sahibin sınırsız kullanımı için gizli kod var (hak penceresinin başlığına 7 kez dokun); repoda
  yalnızca SHA-256 özeti durur. Play (market) derlemesinde bu özellik yoktur.

### Google Play'e çıkış için yapılacaklar
1. Play Console geliştirici hesabı; uygulamayı oluştur. Uygulama kimliği şimdilik `com.iddaa.anomali`
   (Play'de bir kez yayımlanınca değişmez; değiştirmek için `UYGULAMA_KIMLIGI`).
2. **Para kazanma > Abonelikler**: kimliği `premium_aylik` olan abonelik, aylık temel plan (+ istersen ücretsiz deneme).
   Lisans testçisi olarak kendi Google hesabını ekle (test satın alımları ücretsiz).
3. **AdMob**: uygulama + "Ödüllü" reklam birimi oluştur; GitHub depo değişkenleri `ADMOB_UYGULAMA` (ca-app-pub-…~…) ve
   `ADMOB_ODULLU` (ca-app-pub-…/…). Verilmezse Google'ın test reklamları gösterilir (gelir yok).
4. İsteğe bağlı: `PLAY_ORTAK_ANAHTAR` değişkeni (Play Console > Para kazanma kurulumu > lisans anahtarı) — satın alma
   imzası cihazda doğrulanır.
5. Yükleme anahtarı: `YUKLEME_ANAHTARI` (keystore base64), `YUKLEME_SIFRE`, `YUKLEME_ALIAS` sırları. Verilmezse AAB
   önbellekteki anahtarla imzalanır (önbellek silinebilir; Play için sır şart).
6. Sürümdeki `iddaa-anomali-play.aab` dosyasını Play Console'a yükle; içerik derecelendirmesi, veri güvenliği
   (reklam kimliği kullanılıyor), gizlilik politikası bağlantısı ve reklam beyanını doldur.

### Derleme
- Kaynak: `app/` (WebView kabuğu `app/src`, arayüz `app/assets`). Gradle: önce `./app/hazirla.sh` (Pyodide + Python
  dosyaları `app/uretilen/`), sonra `gradle :app:assembleGithubRelease` (APK) / `gradle :app:bundleMarketRelease` (AAB).
- `main`'e her push'ta `.github/workflows/apk.yml` ikisini de derleyip `apk` sürümüne koyar.
- GitHub APK'sının imza anahtarı Actions önbelleğinde; önbellek silinirse eski uygulamayı kaldırıp yenisini kurmak gerekir.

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
`data/gecmis.json.gz`: football-data.co.uk'tan ~264 bin maç: 22 Avrupa ligi (Türkiye Süper Lig dahil) 2000'den bugüne
(kapanış oranları, İY/MS skorları, korner, kart) ve 16 ek lig (Arjantin, Brezilya, Japonya, ABD...) 2012'den bugüne
(yalnız 1-X-2 oranı ve maç sonu skoru). Alt/Üst oranı olmayan maçlarda 2.5 Üst olasılığı 1-X-2'den tahmin edilir
(yalnız benzer maç aramasında; `ou`=0 işaretli, piyasa sapması düzeltmesine katılmaz). İY istatistikleri yalnız İY
skoru olan maçlardan. `python tools/gecmis_derle.py` ile güncellenir.

"Bu maçın farkı": ortak olasılıklar bütün veritabanının ortalama sonuç sıklığıyla (`gecmis.taban`) karşılaştırılır;
belirgin daha olası / daha az olası sonuçlar gösterilir (en olası sonuç değildir).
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


## Oran kombinasyonları
`gecmis.kombinasyonlar` (analizde "🧮 Oran kombinasyonları"): maçın Nesine oranlarıyla kurulan tekli, BÜTÜN ikili
(aynı pazardan iki sonuç hariç) ve gerçek oranların 3'lü/4'lü kombinasyonları (açık bir maçta ~300-1000); her
birinde o oranları aynı olan eski maçların sonuçları (MS, İY, İY/MS, gol, KG, skor).
- Gerçek eski oranlar: MS 1-X-2, 2.5 Alt/Üst, açılış/kapanış (109 bin maç), Asya handikap (165 bin maç).
- Türetilmiş eski oranlar (`tools/gecmis_derle.py` `_tablo_ata`): 1.5/3.5/4.5 Üst, KG, İY, 2Y, İY/MS, İY ÇŞ, İY ve
  takım baremleri, İY/2Y KG, H(±1). Her eski maça gol modelinin (iki yarı Poisson + Dixon-Coles, f=0.45) gerçek
  1-X-2 ve 2.5 Üst oranına en yakın (λ ev, λ dep) noktası atanır (uyum RMS ~0.5-0.8 puan); o noktanın olasılıkları
  maçın türetilmiş oranıdır. Nesine tarafında kâr payı üs yöntemiyle ayıklanır.
Geri test (2023-07 sonrası 25 bin maç): kombinasyon piyasadan belirgin ayrıldığında (346 durum) sonuç piyasaya
uydu; bu yüzden sapmalar fırsat olarak işaretlenmez.

## Şüphe radarı ve oran verisi
`.github/workflows/dunya.yml` her 2 saatte `veri` dalını günceller (tek commit, 60 gün saklama):
football-data.co.uk yaklaşan maç oranları (`fixtures.csv`, `new_league_fixtures.csv`), Nesine bülteni ve dünya
oranlarının anlık görüntüleri (`nesine/`, `dunya/`) ve `radar.json` (`tools/radar_derle.py`: her maçın sunucuda ilk
görülen oranları, dünya için ilk/son olasılıklar). Ayrıca Unibet sayfalarının yüklediği Kambi oran servisinden
bugün+yarın ~400 maç (60+ ülke) `avrupa.json` olarak eklenir; football-data'da olmayan maçlar bununla eşleşir
(tek büro, marj ~%11, bu yüzden ayrışma eşiği 7 puan). `tools/kambi_detay.py` her maçın detayından MS dışındaki
pazarları da alır (İY, 2Y, çifte şans, KG/İY KG/2Y KG, tüm gol baremleri, İY ve takım baremleri, İY/MS, handikap) ve
Nesine pazar koduyla (`MST|SOV`) eşler; uygulama maç başına ortalama ~15 pazarı Avrupa ile karşılaştırır. Kambi
satırlarında "değer" yalnız ihtimali %20+ sonuçlarda sayılır, handikap ayrışmaya katılmaz (ölçümde sahte sinyaller
uzak ihtimallerde ve handikapta çıktı). Uygulama bunları raw.githubusercontent.com'dan okur.
Şüphe puanı (`supheAnaliz`, uygulama.js): Türk–Avrupa ayrışması (Nesine olasılığı Avrupa'dan 5+ puan yüksek),
yalnız Nesine'de düşüş (Avrupa'da değişmeden), ters İY/MS (1/2, 2/1) düşüşü, birden çok pazarda düşüş, az pazarlı
maç, maça az kalması. Kanıt değildir; görüntüler biriktikçe sonuçlarla sınanacak.

## Oran eşleştirme motoru (eski "Oran analizi" uygulaması, birleştirildi)
Ayrı uygulama olan Oran analizinin (glorks111/idda1) motoru `oran/` paketi olarak bu depoda ve iddaa analizinin parçası:
`.github/workflows/oran.yml` günde 3 kez (TR ~08:17, 14:17, 19:17) bültendeki her maçı eşleştirme motoruyla analiz eder
(eski excel yöntemi: 15 oran seçimi x 4 tolerans, eşleşen eski maçlarda ne geldi + YZ: oranı en benzer 400 maç + fırsat puanı)
ve `veri` dalına `oran/ozet.json` (+ günün Excel'i, Nesine günlük arşivi) yazar. Uygulamada:
- Maç raporundaki kaynak tablosu **beş kaynak** olur: 5. kaynak eşleştirme motoru, "x/y kaynak aynı" sayısına oy verir.
- En sağlam seçim ve beş tahminin altında motorun aynı sonuç için verdiği yüzde ve eşleşen maç sayısı; desteklemiyorsa uyarı.
- "🎯 Oran eşleştirme motoru" bölümü: fırsatlar (iddaa modelinin aynı sonuç için olasılığıyla yan yana), %80+ eşleşmeler,
  oranı en benzer eski maçlar, motorun geri test sonucu, Excel linki.
- Maçlar listesinde **🎯 Fırsat** filtresi.
Elle: `pip install -r oran/requirements.txt && python -m oran tahmin --cikti site` (site/ozet.json).

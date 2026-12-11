# Claude için proje kuralları

- Kullanıcı Türkçe konuşuyor; yanıtlar Türkçe.
- Kullanıcı bir maç linki (iddaa.com, nesine, mackolik) atar → `python analiz.py <link>` çalıştır, raporun önemli
  kısımlarını (özet tahmin, anomaliler, çapraz kontroller, tahminler) yanıtta özetle. Ham tabloyu olduğu gibi yapıştırma.
- Kullanıcının isteği: SADECE MS/Alt-Üst değil, maçın BÜTÜN pazarları ve BÜTÜN baremleri (tek/çift, korner, kart,
  handikap, İY/MS, skor, oyuncu, istatistik...) birbiriyle çapraz karşılaştırılacak; sonunda anomaliler + tahminler.
- Maç başlayınca maç öncesi oranlar bültenden düşer. Linki alınca hemen çalıştır; maç başladıysa `kayitlar/`daki
  kayıtlı bülten varsa onu kullan. Bülteni maç başlamadan `kayitlar/<no>_nesine.json` olarak sakla.
- iddaa.com maç detay sayfası başsız tarayıcıda boş açılıyor; veri bülten JSON'larından alınıyor (veri.py).
  Gizli/tahmini API uç noktası deneme; yalnızca sitelerin kendi sayfalarının yüklediği adresler kullanılır.
- Aşama aşama ilerlenir; her aşamanın sonunda kullanıcı onayı beklenir.
- Dürüstlük: beklenen getirisi pozitif seçenek nadirdir; kesin kazanç iddiasında bulunma.
- Kullanıcı ayrıca her oranın diğer HER oranla ikili, üçlü (ve dörtlü) çapraz taranmasını istiyor (tarama.py);
  "gözle görülmeyen ufak ipuçları" kaçmamalı. Yeni pazar türü görünce modele/taramaya bağla.
- Linkler: iddaa.com (/mac-detay/<spor>/<no>/...) ve nesine (/iddaa/detail/<no>) aynı maç numarasını kullanır.
- Android uygulaması (app/): Gradle derlemesi (önce app/hazirla.sh). APK + Play AAB CI'da `apk` sürümüne gider.
  İş modeli (kullanıcı kararı): günde 3 maç reklamsız, sonrası her analizde ödüllü reklam (sınır yok),
  Premium aylık abonelik (`premium_aylik`) = sınırsız + reklamsız. Geçmiş ekranı geri geldi: şimdilik herkese açık, ileride Premium'a özel olacak (GECMIS_PREMIUM=1).
  Reklam/hak sistemi şimdilik KAPALI (REKLAM_AKTIF=0, kullanıcı AdMob açmadı; kendisi kullanıyor). Kodu silme.

package com.iddaa.anomali;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.util.Base64;
import android.webkit.JavascriptInterface;

import com.android.billingclient.api.AcknowledgePurchaseParams;
import com.android.billingclient.api.BillingClient;
import com.android.billingclient.api.BillingClientStateListener;
import com.android.billingclient.api.BillingFlowParams;
import com.android.billingclient.api.BillingResult;
import com.android.billingclient.api.PendingPurchasesParams;
import com.android.billingclient.api.ProductDetails;
import com.android.billingclient.api.Purchase;
import com.android.billingclient.api.PurchasesUpdatedListener;
import com.android.billingclient.api.QueryProductDetailsParams;
import com.android.billingclient.api.QueryPurchasesParams;
import com.google.android.gms.ads.AdError;
import com.google.android.gms.ads.AdRequest;
import com.google.android.gms.ads.FullScreenContentCallback;
import com.google.android.gms.ads.LoadAdError;
import com.google.android.gms.ads.MobileAds;
import com.google.android.gms.ads.rewarded.RewardedAd;
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback;

import org.json.JSONArray;
import org.json.JSONObject;

import java.security.KeyFactory;
import java.security.MessageDigest;
import java.security.PublicKey;
import java.security.Signature;
import java.security.spec.X509EncodedKeySpec;
import java.text.SimpleDateFormat;
import java.util.Collections;
import java.util.Date;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Analiz hakkı:
 *  - Günde UCRETSIZ_HAK (3) maç reklamsız (aynı maçın gün içinde yeniden analizi yeni hak harcamaz).
 *  - Sonrasında sınır yok ama HER analizden önce bir ödüllü reklam izlenir (reklam hakkı tek kullanımlıktır).
 *  - Sayaç cihazın tarihine göre gece yarısı sıfırlanır.
 *  - Premium (Google Play aylık abonelik, ürün kimliği ABONELIK): sınırsız analiz, reklam yok.
 * Reklam yüklenemezse (dolum yok / internet) kullanıcı cezalandırılmaz: hak yine verilir.
 */
public class Hak implements PurchasesUpdatedListener {
    static final String ABONELIK = "premium_aylik";

    private final MainActivity a;
    private final SharedPreferences sp;
    private final BillingClient bc;
    private volatile ProductDetails abonelik;
    private volatile String magaza = "baglaniyor";  // baglaniyor | hazir | yok
    private volatile String magazaMesaj = "";
    private RewardedAd reklam;
    private boolean reklamYukleniyor;
    private volatile boolean reklamBaslatildi;

    Hak(MainActivity a) {
        this.a = a;
        sp = a.getSharedPreferences("hak", Context.MODE_PRIVATE);
        bc = BillingClient.newBuilder(a)
                .setListener(this)
                .enablePendingPurchases(PendingPurchasesParams.newBuilder().enableOneTimeProducts().build())
                .enableAutoServiceReconnection()
                .build();
        baglan();
        if (BuildConfig.REKLAM_AKTIF && !premiumMu()) reklamBaslat();
    }

    // ------------------------------------------------------------------ günlük sayaç

    private static String bugun() {
        return new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
    }

    /** Bugünün kayıtları; gün değiştiyse sıfırlanır. */
    private synchronized Set<String> kume(String ad) {
        if (!bugun().equals(sp.getString("gun", ""))) {
            sp.edit().putString("gun", bugun()).putStringSet("analiz", new HashSet<>()).apply();
        }
        return new HashSet<>(sp.getStringSet(ad, new HashSet<>()));
    }

    boolean premiumMu() {
        return sp.getBoolean("premium", false) || sp.getBoolean("sinirsiz", false);
    }

    /** "evet" | "reklam" */
    synchronized String karar(String no) {
        if (!BuildConfig.REKLAM_AKTIF || premiumMu()) return "evet";
        Set<String> analiz = kume("analiz");
        if (analiz.contains(no)) return "evet";
        int n = analiz.size();
        if (n < BuildConfig.UCRETSIZ_HAK) return "evet";
        return no.equals(sp.getString("reklamHak", "")) ? "evet" : "reklam";
    }

    // ------------------------------------------------------------------ Google Play abonelik

    private void baglan() {
        try {
            bc.startConnection(new BillingClientStateListener() {
                @Override
                public void onBillingSetupFinished(BillingResult r) {
                    if (r.getResponseCode() != BillingClient.BillingResponseCode.OK) {
                        magazaYok("Google Play ödeme hizmetine bağlanılamadı.");
                        return;
                    }
                    urunAl();
                    abonelikKontrol();
                }

                @Override
                public void onBillingServiceDisconnected() { }
            });
        } catch (Exception e) {
            magazaYok("Google Play ödeme hizmeti bu cihazda yok.");
        }
    }

    private void magazaYok(String mesaj) {
        magaza = "yok";
        magazaMesaj = mesaj;
        bildir(null);
    }

    private void urunAl() {
        QueryProductDetailsParams.Product p = QueryProductDetailsParams.Product.newBuilder()
                .setProductId(ABONELIK).setProductType(BillingClient.ProductType.SUBS).build();
        bc.queryProductDetailsAsync(QueryProductDetailsParams.newBuilder().setProductList(Collections.singletonList(p)).build(),
                (r, sonuc) -> {
                    List<ProductDetails> l = sonuc == null ? null : sonuc.getProductDetailsList();
                    if (r.getResponseCode() != BillingClient.BillingResponseCode.OK || l == null || l.isEmpty()) {
                        magazaYok("Abonelik yalnızca uygulama Google Play'den kurulduğunda alınabilir.");
                        return;
                    }
                    abonelik = l.get(0);
                    magaza = "hazir";
                    magazaMesaj = "";
                    bildir(null);
                });
    }

    /** Etkin abonelik var mı? (iptal/iade/süre bitimi burada düşer) */
    private void abonelikKontrol() {
        bc.queryPurchasesAsync(QueryPurchasesParams.newBuilder().setProductType(BillingClient.ProductType.SUBS).build(),
                (r, liste) -> {
                    if (r.getResponseCode() != BillingClient.BillingResponseCode.OK || liste == null) return;
                    boolean var = false;
                    for (Purchase p : liste) {
                        if (p.getProducts().contains(ABONELIK) && p.getPurchaseState() == Purchase.PurchaseState.PURCHASED
                                && imzaDogru(p.getOriginalJson(), p.getSignature())) {
                            var = true;
                            onayla(p);
                        }
                    }
                    premiumYaz(var, null);
                });
    }

    void yenile() {
        if (bc.isReady()) {
            abonelikKontrol();
            if (abonelik == null) urunAl();
        }
    }

    private void premiumYaz(boolean var, String mesaj) {
        boolean once = sp.getBoolean("premium", false);
        sp.edit().putBoolean("premium", var).apply();
        if (BuildConfig.REKLAM_AKTIF && !var && !premiumMu()) reklamBaslat();
        if (once != var || mesaj != null) bildir(mesaj);
    }

    private void onayla(Purchase p) {
        if (p.isAcknowledged()) return;  // 3 gün içinde onaylanmayan satın alma Google tarafından iade edilir
        bc.acknowledgePurchase(AcknowledgePurchaseParams.newBuilder().setPurchaseToken(p.getPurchaseToken()).build(), r -> { });
    }

    @Override
    public void onPurchasesUpdated(BillingResult r, List<Purchase> liste) {
        int kod = r.getResponseCode();
        if (kod == BillingClient.BillingResponseCode.OK && liste != null) {
            for (Purchase p : liste) {
                if (!p.getProducts().contains(ABONELIK)) continue;
                if (p.getPurchaseState() == Purchase.PurchaseState.PENDING) {
                    bildir("Ödeme onay bekliyor; onaylanınca Premium otomatik açılacak.");
                } else if (p.getPurchaseState() == Purchase.PurchaseState.PURCHASED && imzaDogru(p.getOriginalJson(), p.getSignature())) {
                    onayla(p);
                    premiumYaz(true, "Premium açıldı: sınırsız analiz, reklam yok. Teşekkürler!");
                }
            }
        } else if (kod == BillingClient.BillingResponseCode.USER_CANCELED) {
            bildir("Satın alma iptal edildi.");
        } else if (kod == BillingClient.BillingResponseCode.ITEM_ALREADY_OWNED) {
            abonelikKontrol();
        } else {
            bildir("Satın alma tamamlanamadı (" + r.getDebugMessage() + ").");
        }
    }

    static boolean imzaDogru(String veri, String imza) {
        String anahtar = BuildConfig.PLAY_ORTAK_ANAHTAR;
        if (anahtar == null || anahtar.isEmpty()) return true;
        try {
            PublicKey k = KeyFactory.getInstance("RSA").generatePublic(new X509EncodedKeySpec(Base64.decode(anahtar, Base64.DEFAULT)));
            Signature s = Signature.getInstance("SHA1withRSA");
            s.initVerify(k);
            s.update(veri.getBytes("UTF-8"));
            return s.verify(Base64.decode(imza, Base64.DEFAULT));
        } catch (Exception e) {
            return false;
        }
    }

    // ------------------------------------------------------------------ ödüllü reklam (AdMob)

    private void reklamBaslat() {
        if (!BuildConfig.REKLAM_AKTIF) return;
        if (reklamBaslatildi) {
            a.runOnUiThread(this::reklamYukle);
            return;
        }
        reklamBaslatildi = true;
        new Thread(() -> {
            try {
                MobileAds.initialize(a, d -> a.runOnUiThread(this::reklamYukle));
            } catch (Throwable t) { /* reklam hizmeti yok */ }
        }).start();
    }

    private void reklamYukle() {
        if (premiumMu() || reklam != null || reklamYukleniyor) return;
        reklamYukleniyor = true;
        RewardedAd.load(a, BuildConfig.ODULLU_REKLAM_BIRIMI, new AdRequest.Builder().build(), new RewardedAdLoadCallback() {
            @Override
            public void onAdLoaded(RewardedAd r) {
                reklam = r;
                reklamYukleniyor = false;
            }

            @Override
            public void onAdFailedToLoad(LoadAdError e) {
                reklam = null;
                reklamYukleniyor = false;
            }
        });
    }

    private void reklamSonucu(String no, boolean hak, String mesaj) {
        if (hak) {
            synchronized (this) { sp.edit().putString("reklamHak", no).apply(); }
        }
        String js = "window.reklamSonucu && window.reklamSonucu(" + JSONObject.quote(no) + "," + hak + ","
                + (mesaj == null ? "null" : JSONObject.quote(mesaj)) + ")";
        a.runOnUiThread(() -> { if (a.w != null) a.w.evaluateJavascript(js, null); });
        bildir(null);
    }

    // ------------------------------------------------------------------ sayfaya bildirim

    private void bildir(String mesaj) {
        final String js = "window.hakDegisti && window.hakDegisti(" + JSONObject.quote(durumJson())
                + "," + (mesaj == null ? "null" : JSONObject.quote(mesaj)) + ")";
        a.runOnUiThread(() -> { if (a.w != null) a.w.evaluateJavascript(js, null); });
    }

    synchronized String durumJson() {
        try {
            Set<String> analiz = kume("analiz");
            JSONObject o = new JSONObject();
            o.put("reklamAktif", BuildConfig.REKLAM_AKTIF);
            o.put("gecmisPremium", BuildConfig.GECMIS_PREMIUM);
            o.put("premium", sp.getBoolean("premium", false));
            o.put("sinirsiz", sp.getBoolean("sinirsiz", false));
            o.put("ucretsiz", BuildConfig.UCRETSIZ_HAK);
            o.put("kullanilan", analiz.size());
            o.put("bugun", new JSONArray(analiz));
            o.put("sahipKodu", !BuildConfig.SAHIP_KODU_OZETI.isEmpty());
            o.put("magaza", magaza);
            o.put("mesaj", magazaMesaj);
            ProductDetails pd = abonelik;
            if (pd != null && pd.getSubscriptionOfferDetails() != null && !pd.getSubscriptionOfferDetails().isEmpty()) {
                ProductDetails.SubscriptionOfferDetails teklif = pd.getSubscriptionOfferDetails().get(0);
                List<ProductDetails.PricingPhase> fazlar = teklif.getPricingPhases().getPricingPhaseList();
                ProductDetails.PricingPhase son = fazlar.get(fazlar.size() - 1);  // deneme/indirim sonrası olağan fiyat
                JSONObject ab = new JSONObject();
                ab.put("fiyat", son.getFormattedPrice());
                ab.put("donem", son.getBillingPeriod());
                if (fazlar.size() > 1 && fazlar.get(0).getPriceAmountMicros() == 0) ab.put("deneme", fazlar.get(0).getBillingPeriod());
                o.put("abonelik", ab);
            }
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    // ------------------------------------------------------------------ sayfaya açılan yöntemler (window.Hak)

    @JavascriptInterface
    public String durum() {
        return durumJson();
    }

    @JavascriptInterface
    public String izin(String no) {
        return karar(no);
    }

    /** Başarılı analizden sonra: ücretsiz hak sayılır ya da izlenen reklamın hakkı kullanılır. */
    @JavascriptInterface
    public synchronized void harca(String no) {
        if (!BuildConfig.REKLAM_AKTIF || premiumMu()) return;
        Set<String> analiz = kume("analiz");
        if (analiz.contains(no)) return;
        if (analiz.size() < BuildConfig.UCRETSIZ_HAK) {
            analiz.add(no);
            sp.edit().putStringSet("analiz", analiz).apply();
        } else if (no.equals(sp.getString("reklamHak", ""))) {
            sp.edit().remove("reklamHak").apply();
        }
        bildir(null);
    }

    /** Ödüllü reklamı gösterir; sonuç window.reklamSonucu(no, hakVerildi, mesaj) ile döner. */
    @JavascriptInterface
    public void reklamIzle(String no) {
        a.runOnUiThread(() -> {
            RewardedAd r = reklam;
            if (r == null) {
                // reklam yok: kullanıcıyı bekletme, hakkı ver ve bir sonrakini yükle
                reklamSonucu(no, true, null);
                reklamYukle();
                return;
            }
            reklam = null;
            final boolean[] odul = {false};
            r.setFullScreenContentCallback(new FullScreenContentCallback() {
                @Override
                public void onAdDismissedFullScreenContent() {
                    reklamSonucu(no, odul[0], odul[0] ? null : "Reklam tamamlanmadı; analiz için reklamı sonuna kadar izle.");
                    reklamYukle();
                }

                @Override
                public void onAdFailedToShowFullScreenContent(AdError e) {
                    reklamSonucu(no, true, null);
                    reklamYukle();
                }
            });
            r.show(a, item -> odul[0] = true);
        });
    }

    @JavascriptInterface
    public void abone() {
        a.runOnUiThread(() -> {
            ProductDetails pd = abonelik;
            if (pd == null || pd.getSubscriptionOfferDetails() == null || pd.getSubscriptionOfferDetails().isEmpty()) {
                bildir(magazaMesaj.isEmpty() ? "Abonelik şu an alınamıyor." : magazaMesaj);
                if (bc.isReady()) urunAl();
                return;
            }
            String teklif = pd.getSubscriptionOfferDetails().get(0).getOfferToken();
            BillingFlowParams p = BillingFlowParams.newBuilder()
                    .setProductDetailsParamsList(Collections.singletonList(
                            BillingFlowParams.ProductDetailsParams.newBuilder().setProductDetails(pd).setOfferToken(teklif).build()))
                    .build();
            BillingResult r = bc.launchBillingFlow(a, p);
            if (r.getResponseCode() != BillingClient.BillingResponseCode.OK) {
                bildir("Satın alma başlatılamadı (" + r.getDebugMessage() + ").");
            }
        });
    }

    /** Play Store'daki abonelik yönetimi (iptal vb.). */
    @JavascriptInterface
    public void aboneligiYonet() {
        a.runOnUiThread(() -> {
            try {
                a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(
                        "https://play.google.com/store/account/subscriptions?sku=" + ABONELIK + "&package=" + a.getPackageName())));
            } catch (Exception e) { /* Play yok */ }
        });
    }

    /** Yalnızca GitHub sürümünde: sahibin gizli kodu doğruysa sınırsız kullanım. */
    @JavascriptInterface
    public boolean sahipKodu(String kod) {
        String ozet = BuildConfig.SAHIP_KODU_OZETI;
        if (ozet.isEmpty() || kod == null) return false;
        try {
            byte[] h = MessageDigest.getInstance("SHA-256").digest(kod.trim().getBytes("UTF-8"));
            StringBuilder sb = new StringBuilder();
            for (byte x : h) sb.append(String.format("%02x", x));
            if (!sb.toString().equalsIgnoreCase(ozet)) return false;
            sp.edit().putBoolean("sinirsiz", true).apply();
            bildir("Sınırsız kullanım açıldı.");
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}

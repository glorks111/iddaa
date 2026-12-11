package com.iddaa.anomali;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.HashMap;
import java.util.Map;

/**
 * Tek ekranlı kabuk: arayüz ve analiz motoru (Pyodide üzerinde Python) assets/ içinde.
 * Uygulama sayfası https://appassets.androidplatform.net/ adresinden assets'ten sunulur;
 * Nesine / iddaa.com bülten istekleri burada yerel olarak çekilip sayfaya CORS başlığıyla verilir.
 */
public class MainActivity extends Activity {
    static final String HOST = "appassets.androidplatform.net";
    static final String UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Mobile Safari/537.36";
    WebView w;
    Hak hak;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        int zemin = Color.parseColor("#0f1418");
        // Android 15+ uygulamayı kenardan kenara çizer: sistem çubukları ve klavye kadar iç boşluk bırakılır
        FrameLayout kok = new FrameLayout(this);
        kok.setBackgroundColor(zemin);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
        } else {
            kok.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
        getWindow().setStatusBarColor(Color.TRANSPARENT);
        getWindow().setNavigationBarColor(Color.TRANSPARENT);
        kok.setOnApplyWindowInsetsListener((v, ins) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = ins.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime()
                        | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            }
            v.setPadding(ins.getSystemWindowInsetLeft(), ins.getSystemWindowInsetTop(),
                    ins.getSystemWindowInsetRight(), ins.getSystemWindowInsetBottom());
            return ins.consumeSystemWindowInsets();
        });
        w = new WebView(this);
        w.setBackgroundColor(Color.parseColor("#0f1418"));
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        w.addJavascriptInterface(new Kopru(this), "Native");
        hak = new Hak(this);
        w.addJavascriptInterface(hak, "Hak");
        w.setWebChromeClient(new WebChromeClient());
        w.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String h = u.getHost();
                if (HOST.equals(h)) return varlik(u.getPath());
                if ("cdnbulten.nesine.com".equals(h)) return vekil(u.toString(), "https://www.nesine.com/");
                if ("sportsbookv2.iddaa.com".equals(h)) return vekil(u.toString(), "https://www.iddaa.com/");
                if ("apistats.nesine.com".equals(h)) return vekil(u.toString(), "https://istatistik.nesine.com/");
                if ("www.football-data.co.uk".equals(h) || "football-data.co.uk".equals(h))
                    return vekil(u.toString(), "https://www.football-data.co.uk/");
                return null;
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (HOST.equals(r.getUrl().getHost())) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl()));
                } catch (Exception e) { /* tarayıcı yok */ }
                return true;
            }
        });
        kok.addView(w, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(kok);
        // Android 13+: geri tuşu/hareketi OnBackInvokedCallback ile gelir (Android 16'yı hedefleyen uygulamada
        // onBackPressed hiç çağrılmaz, sistem doğrudan uygulamadan çıkar). Sayfa geri gidebiliyorsa o karar verir.
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::geriIste);
        }
        String link = linkAl(getIntent());
        w.loadUrl("https://" + HOST + "/index.html" + (link == null ? "" : "?link=" + Uri.encode(link)));
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (hak != null) hak.yenile();
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        String link = linkAl(i);
        if (link != null) w.evaluateJavascript("window.disaridanLink && window.disaridanLink(" + JSONObject.quote(link) + ")", null);
    }

    @Override
    public void onBackPressed() {  // Android 12 ve altı
        geriIste();
    }

    void geriIste() {
        w.evaluateJavascript("window.geri ? window.geri() : false", sonuc -> {
            // ana ekrandaysa uygulama kapanmaz, arka plana alınır (Android'in varsayılan davranışı)
            if (!"true".equals(sonuc)) moveTaskToBack(true);
        });
    }

    static String linkAl(Intent i) {
        if (i == null) return null;
        if (Intent.ACTION_SEND.equals(i.getAction())) return i.getStringExtra(Intent.EXTRA_TEXT);
        if (Intent.ACTION_VIEW.equals(i.getAction()) && i.getData() != null) return i.getData().toString();
        return null;
    }

    static String mime(String yol) {
        if (yol.endsWith(".html")) return "text/html";
        if (yol.endsWith(".js") || yol.endsWith(".mjs")) return "application/javascript";
        if (yol.endsWith(".css")) return "text/css";
        if (yol.endsWith(".wasm")) return "application/wasm";
        if (yol.endsWith(".json")) return "application/json";
        if (yol.endsWith(".py") || yol.endsWith(".txt")) return "text/plain";
        if (yol.endsWith(".png")) return "image/png";
        return "application/octet-stream";
    }

    WebResourceResponse varlik(String yol) {
        if (yol == null || yol.equals("/")) yol = "/index.html";
        String ad = yol.substring(1);
        Map<String, String> bas = new HashMap<>();
        bas.put("Access-Control-Allow-Origin", "*");
        bas.put("Cache-Control", "no-cache");
        try {
            InputStream in = getAssets().open(ad);
            String m = mime(ad);
            return new WebResourceResponse(m, m.startsWith("text") || m.endsWith("javascript") || m.endsWith("json") ? "utf-8" : null,
                    200, "OK", bas, in);
        } catch (Exception e) {
            return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", bas,
                    new ByteArrayInputStream(new byte[0]));
        }
    }

    WebResourceResponse vekil(String url, String referer) {
        Map<String, String> bas = new HashMap<>();
        bas.put("Access-Control-Allow-Origin", "*");
        bas.put("Cache-Control", "no-store");
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            c.setConnectTimeout(20000);
            c.setReadTimeout(60000);
            c.setRequestProperty("User-Agent", UA);
            c.setRequestProperty("Referer", referer);
            c.setRequestProperty("Accept", "application/json, text/plain, */*");
            int kod = c.getResponseCode();
            InputStream in = kod >= 400 ? c.getErrorStream() : c.getInputStream();
            if (in == null) in = new ByteArrayInputStream(new byte[0]);
            return new WebResourceResponse("application/json", "utf-8", kod, kod >= 400 ? "Error" : "OK", bas, in);
        } catch (Exception e) {
            return new WebResourceResponse("text/plain", "utf-8", 502, "Bad Gateway", bas,
                    new ByteArrayInputStream(String.valueOf(e).getBytes()));
        }
    }
}

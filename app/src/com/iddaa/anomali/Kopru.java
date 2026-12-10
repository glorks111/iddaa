package com.iddaa.anomali;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.webkit.JavascriptInterface;

/** Sayfaya açılan yerel köprü: pano okuma ve paylaşma. */
public class Kopru {
    private final Activity a;

    Kopru(Activity a) {
        this.a = a;
    }

    @JavascriptInterface
    public String pano() {
        try {
            ClipboardManager cm = (ClipboardManager) a.getSystemService(Context.CLIPBOARD_SERVICE);
            ClipData d = cm.getPrimaryClip();
            if (d == null || d.getItemCount() == 0) return "";
            CharSequence t = d.getItemAt(0).coerceToText(a);
            return t == null ? "" : t.toString();
        } catch (Exception e) {
            return "";
        }
    }

    @JavascriptInterface
    public void paylas(String metin) {
        Intent i = new Intent(Intent.ACTION_SEND);
        i.setType("text/plain");
        i.putExtra(Intent.EXTRA_TEXT, metin);
        a.startActivity(Intent.createChooser(i, "Paylaş"));
    }
}

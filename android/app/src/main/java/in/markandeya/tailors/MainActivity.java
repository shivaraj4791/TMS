package in.markandeya.tailors;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/**
 * Opens the shop's customer page. Remembers the last order the customer opened, so next time the
 * app goes straight to it (no login). Links to phone, WhatsApp and other sites open outside.
 */
public class MainActivity extends Activity {
    private static final String PREFS = "tms";
    private static final String LAST = "last_order_url";
    private WebView web;
    private Uri shop;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        shop = Uri.parse(BuildConfig.SHOP_URL);
        web = new WebView(this);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new Client());
        if (state != null) {
            web.restoreState(state);
        } else {
            web.loadUrl(startUrl());
        }
    }

    private String startUrl() {
        String last = getSharedPreferences(PREFS, MODE_PRIVATE).getString(LAST, null);
        return last != null && isShop(Uri.parse(last)) ? last : BuildConfig.SHOP_URL + "/s";
    }

    private boolean isShop(Uri u) {
        return u.getScheme() != null && u.getScheme().equals(shop.getScheme())
                && u.getHost() != null && u.getHost().equalsIgnoreCase(shop.getHost())
                && u.getPort() == shop.getPort();
    }

    private void openOutside(Uri u) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u));
        } catch (ActivityNotFoundException ignored) {
            // no app for this link
        }
    }

    private class Client extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
            Uri u = req.getUrl();
            if ("tms".equals(u.getScheme())) {
                if ("call".equals(u.getHost()) && !BuildConfig.SHOP_PHONE.isEmpty()) {
                    openOutside(Uri.parse("tel:" + BuildConfig.SHOP_PHONE));
                } else {
                    web.loadUrl(startUrl());
                }
                return true;
            }
            if (isShop(u)) {
                return false;
            }
            openOutside(u);
            return true;
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            Uri u = Uri.parse(url);
            if (isShop(u) && u.getPath() != null && u.getPath().startsWith("/c/")) {
                SharedPreferences.Editor e = getSharedPreferences(PREFS, MODE_PRIVATE).edit();
                e.putString(LAST, url).apply();
            }
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
            if (req.isForMainFrame()) {
                view.loadUrl("file:///android_asset/offline.html");
            }
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }
}

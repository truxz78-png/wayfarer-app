package com.wayfarertravel.app;

import androidx.browser.customtabs.CustomTabColorSchemeParams;
import androidx.browser.customtabs.CustomTabsIntent;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.ViewTreeObserver;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import androidx.activity.OnBackPressedCallback;
import androidx.appcompat.app.AppCompatActivity;

public class MainActivity extends AppCompatActivity {

    private WebView webView;
    private static final String SITE_URL = "https://truxz78-png.github.io/wayfarer-app/";
    private static final String SITE_HOST = "truxz78-png.github.io";
    private volatile boolean ready = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        webView = findViewById(R.id.webview);
        webView.setBackgroundColor(0xFF0E2233); // never a white page while loading

        // Keep the splash screen until the page says it is ready in its
        // language (translate.js calls WfApp.ready()). Safety limit: 4 s.
        final View content = findViewById(android.R.id.content);
        content.getViewTreeObserver().addOnPreDrawListener(new ViewTreeObserver.OnPreDrawListener() {
            @Override
            public boolean onPreDraw() {
                if (ready) {
                    content.getViewTreeObserver().removeOnPreDrawListener(this);
                    return true;
                }
                return false;
            }
        });
        new Handler(Looper.getMainLooper()).postDelayed(this::markReady, 4000);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);

        webView.addJavascriptInterface(new Object() {
            @JavascriptInterface
            public void ready() {
                runOnUiThread(MainActivity.this::markReady);
            }
        }, "WfApp");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return handleUrl(request.getUrl());
            }
        });
        webView.loadUrl(SITE_URL);

        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (webView.canGoBack()) {
                    webView.goBack();
                } else {
                    setEnabled(false);
                    getOnBackPressedDispatcher().onBackPressed();
                }
            }
        });
    }

    private void markReady() {
        if (ready) return;
        ready = true;
        View content = findViewById(android.R.id.content);
        if (content != null) content.invalidate();
    }

    private boolean handleUrl(Uri uri) {
        String scheme = uri.getScheme();

        if ("https".equals(scheme) || "http".equals(scheme)) {
            if (SITE_HOST.equals(uri.getHost())) {
                return false; // nuestro sitio: se queda dentro de la app
            }
            openPartner(uri);
            return true;
        }

        if ("intent".equals(scheme)) {
            try {
                Intent intent = Intent.parseUri(uri.toString(), Intent.URI_INTENT_SCHEME);
                intent.addCategory(Intent.CATEGORY_BROWSABLE);
                intent.setComponent(null);
                intent.setSelector(null);
                if (!openExternal(intent)) {
                    intent.setPackage(null); // sin la app, que lo abra el navegador
                    if (!openExternal(intent)) {
                        String fallback = intent.getStringExtra("browser_fallback_url");
                        if (fallback != null) {
                            openExternal(new Intent(Intent.ACTION_VIEW, Uri.parse(fallback)));
                        }
                    }
                }
            } catch (Exception ignored) {
            }
            return true;
        }

        openExternal(new Intent(Intent.ACTION_VIEW, uri)); // tel:, mailto:, etc.
        return true;
    }

    private void openPartner(Uri uri) {
        try {
            CustomTabColorSchemeParams colors = new CustomTabColorSchemeParams.Builder()
                    .setToolbarColor(0xFF0E2233).build();
            CustomTabsIntent tab = new CustomTabsIntent.Builder()
                    .setDefaultColorSchemeParams(colors)
                    .setShowTitle(true)
                    .build();
            tab.launchUrl(this, uri);
        } catch (Exception e) {
            openExternal(new Intent(Intent.ACTION_VIEW, uri));
        }
    }

    private boolean openExternal(Intent intent) {
        try {
            startActivity(intent);
            return true;
        } catch (ActivityNotFoundException e) {
            return false;
        }
    }
}

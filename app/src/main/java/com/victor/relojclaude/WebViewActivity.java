package com.victor.relojclaude;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebSettings;

public class WebViewActivity extends Activity {

    private WebView wv;
    private boolean pageReady = false;

    /** Referencia a la activity viva, para que WakeService actualice el overlay. */
    private static WebViewActivity ACTUAL;

    /** Ejecuta JS en el overlay si la activity esta delante (desde cualquier hilo). */
    static void ejecutar(final String code) {
        final WebViewActivity a = ACTUAL;
        if (a != null) a.js(code);
    }

    void js(final String code) {
        final WebView w = wv;
        if (w == null) return;
        w.post(new Runnable() { public void run() {
            try { w.evaluateJavascript(code, null); } catch (Exception e) { }
        }});
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        wv = new WebView(this);
        // Depuracion remota (chrome://inspect y CDP por ADB) para verificar en el reloj real
        WebView.setWebContentsDebuggingEnabled(true);
        // GPU PowerVR antigua (MT8167): render por software para evitar pantalla negra
        wv.setLayerType(View.LAYER_TYPE_SOFTWARE, null);
        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setTextZoom(100);
        wv.setBackgroundColor(0xFF07090D);
        wv.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView view, String url) {
                pageReady = true;
                quizaOkClaude();
            }
        });
        // Puente nativo para futuras acciones (controlar el PC, luces, etc.)
        wv.addJavascriptInterface(new ClaudeBridge(this), "Claude");
        wv.loadUrl("file:///android_asset/reloj.html");

        setContentView(wv);
        hideSystemUi();
        ACTUAL = this;
    }

    @Override protected void onResume() { super.onResume(); ACTUAL = this; }
    @Override protected void onPause() { super.onPause(); if (ACTUAL == this) ACTUAL = null; }
    @Override protected void onDestroy() { super.onDestroy(); if (ACTUAL == this) ACTUAL = null; }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        hideSystemUi();
        quizaOkClaude();
    }

    /** Si venimos de "OK Claude", abrimos la pantalla de escucha (sin recrear nada). */
    private void quizaOkClaude() {
        if (!pageReady || wv == null) return;
        Intent it = getIntent();
        if (it != null && it.getBooleanExtra("okclaude", false)) {
            it.removeExtra("okclaude");   // que no se repita al volver a enfocar
            wv.evaluateJavascript("if(window.okClaude)okClaude();", null);
        }
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideSystemUi();
    }

    private void hideSystemUi() {
        View d = getWindow().getDecorView();
        d.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                        | View.SYSTEM_UI_FLAG_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                        | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }

    @Override
    public void onBackPressed() {
        if (wv != null && wv.canGoBack()) {
            wv.goBack();
        } else {
            super.onBackPressed();
        }
    }
}

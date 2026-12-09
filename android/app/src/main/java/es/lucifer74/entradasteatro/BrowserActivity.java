package es.lucifer74.entradasteatro;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.Intent;
import android.graphics.Color;
import android.media.AudioManager;
import android.media.ToneGenerator;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.Locale;

/** Navegador de la app: entra en la función y se para en el plano de butacas (recarga si aún no hay venta). */
public class BrowserActivity extends Activity {
    private static final long TICK_MS = 300, RECARGA_MS = 4000;

    private WebView web;
    private TextView estado;
    private Button parar;
    private final Handler h = new Handler(Looper.getMainLooper());
    private String script;
    private boolean auto, listo, cargando;
    private long t0, ultimaCarga;
    private int recargas;

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        script = leerAsset("auto.js");

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        LinearLayout barra = new LinearLayout(this);
        barra.setBackgroundColor(Color.parseColor(MainActivity.GRANATE));
        estado = new TextView(this);
        estado.setTextColor(Color.WHITE);
        estado.setTextSize(14);
        estado.setPadding(dp(10), dp(8), dp(10), dp(8));
        barra.addView(estado, new LinearLayout.LayoutParams(0, -2, 1));
        parar = new Button(this);
        parar.setAllCaps(false);
        parar.setOnClickListener(v -> { if (auto && !listo) detener("⏸ Automático parado: sigue tú"); else finish(); });
        barra.addView(parar, new LinearLayout.LayoutParams(-2, -2));
        col.addView(barra, new LinearLayout.LayoutParams(-1, -2));

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setSupportMultipleWindows(false);             // los enlaces que abren pestaña nueva se abren aquí
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setBuiltInZoomControls(true);                 // para ampliar el plano de butacas con los dedos
        s.setDisplayZoomControls(false);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);
        web.addJavascriptInterface(new Puente(), "TEATRO");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                String sc = r.getUrl().getScheme();
                return !("https".equals(sc) || "http".equals(sc));  // ignora intent:// y similares
            }
            @Override
            public void onPageStarted(WebView v, String url, android.graphics.Bitmap f) { cargando = true; }
            @Override
            public void onPageFinished(WebView v, String url) { cargando = false; ultimaCarga = SystemClock.elapsedRealtime(); }
        });
        col.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(col);
        abrir(getIntent());
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        abrir(i);
    }

    private void abrir(Intent i) {
        String url = i.getStringExtra("url");
        boolean a = i.getBooleanExtra("auto", true);
        if (url == null && i.getData() != null) url = i.getData().toString();  // enlace abierto desde Telegram
        if (url == null) { url = Prefs.HOME; a = false; }
        if (i.getBooleanExtra("desdeAviso", false)) despertar();
        if (a) {
            android.content.SharedPreferences.Editor ed = Prefs.get(this).edit().putString("ultimo", url);
            if (url.equals(Prefs.s(this, "aviso_url"))) ed.putBoolean("aviso_usado", true);
            ed.apply();
            ((NotificationManager) getSystemService(NOTIFICATION_SERVICE)).cancel(AvisoListener.ID_NOTIF);
        }
        auto = a; listo = false; recargas = 0; t0 = SystemClock.elapsedRealtime();
        poner(auto ? "🤖 Abriendo la función…" : "Taquilla del IVC", false);
        web.loadUrl(url);
        h.removeCallbacks(tick);
        if (auto) h.postDelayed(tick, TICK_MS);
    }

    /** Ha entrado sola con el aviso: enciende la pantalla y se ve encima de la pantalla de bloqueo. */
    private void despertar() {
        try {
            if (Build.VERSION.SDK_INT >= 27) {
                setShowWhenLocked(true);
                setTurnScreenOn(true);
                android.app.KeyguardManager km = (android.app.KeyguardManager) getSystemService(KEYGUARD_SERVICE);
                if (km != null) km.requestDismissKeyguard(this, null);  // te pide la huella / el PIN para desbloquear
            } else {
                getWindow().addFlags(WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED
                        | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON | WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD);
            }
        } catch (Exception ignored) { }
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (!auto || listo) return;
            web.evaluateJavascript(script + "({})", r -> reaccionar(r == null ? "" : r.replace("\"", "")));
            h.postDelayed(this, TICK_MS);
        }
    };

    private void recargar() {
        long ahora = SystemClock.elapsedRealtime();
        if (!cargando && ahora - ultimaCarga > RECARGA_MS) { cargando = true; recargas++; web.reload(); }
    }

    private void reaccionar(String r) {
        switch (r) {
            case "sinventa":
                poner("⏳ Aún no se puede comprar: recargo cada 4 s" + (recargas > 0 ? " (" + recargas + ")" : ""), false);
                recargar();
                break;
            case "agotado":
                poner("🔴 Agotado ahora mismo: recargo cada 4 s por si se libera alguna butaca"
                        + (recargas > 0 ? " (" + recargas + ")" : ""), false);
                recargar();
                break;
            case "siguiente": case "dia": poner("👆 Entrando en la sesión…", false); break;
            default: break;
        }
    }

    private void poner(String s, boolean ok) {
        estado.setText(s);
        estado.setBackgroundColor(ok ? Color.parseColor("#1E8E3E") : Color.TRANSPARENT);
        parar.setText(auto && !listo ? "Parar" : "Cerrar");
    }

    private void detener(String s) {
        auto = false;
        h.removeCallbacks(tick);
        poner(s, false);
    }

    /** Lo llama el script desde la página. */
    private class Puente {
        @JavascriptInterface public void listo(int libres) {
            h.post(() -> {
                if (listo) return;
                listo = true;
                h.removeCallbacks(tick);
                String seg = String.format(Locale.ROOT, "%.1f", (SystemClock.elapsedRealtime() - t0) / 1000.0);
                poner("✅ Plano abierto en " + seg + " s · " + libres + " libres. ELIGE TUS BUTACAS Y PAGA", true);
                avisar();
            });
        }
    }

    private void avisar() {
        try {
            Vibrator v = (Vibrator) getSystemService(VIBRATOR_SERVICE);
            long[] p = {0, 300, 150, 300, 150, 300};
            if (v != null) {
                if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createWaveform(p, -1));
                else v.vibrate(p, -1);
            }
        } catch (Exception ignored) { }
        try {
            ToneGenerator tg = new ToneGenerator(AudioManager.STREAM_NOTIFICATION, 100);
            tg.startTone(ToneGenerator.TONE_PROP_BEEP2, 600);
            h.postDelayed(tg::release, 1000);
        } catch (Exception ignored) { }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();  // la sesión de la taquilla queda guardada
    }

    @Override
    protected void onDestroy() {
        h.removeCallbacksAndMessages(null);
        web.destroy();
        super.onDestroy();
    }

    private String leerAsset(String n) {
        try (InputStream in = getAssets().open(n)) {
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int k;
            while ((k = in.read(buf)) > 0) o.write(buf, 0, k);
            return o.toString("UTF-8");
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    private int dp(int v) { return (int) (v * getResources().getDisplayMetrics().density + 0.5f); }
}

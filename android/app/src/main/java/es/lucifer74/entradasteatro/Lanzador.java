package es.lucifer74.entradasteatro;

import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.TextView;

/**
 * Abre la app SOLA cuando llega el aviso, sin tener que pulsar «ENTRAR A COMPRAR».
 *
 * Desde Android 10 una app no puede abrirse sola desde segundo plano salvo que tenga el permiso
 * «Mostrar sobre otras apps». Con ese permiso, se pone un momento arriba un cartel «EntradasTeatro: entrando…»
 * (Android 15 exige que se vea una ventana de la app) y se abre la función. Sin el permiso, la notificación
 * va a pantalla completa (se abre sola con la pantalla apagada o bloqueada) y queda el botón como reserva.
 */
final class Lanzador {
    private static final Handler H = new Handler(Looper.getMainLooper());

    /** ¿Puede abrirse sola desde segundo plano? */
    static boolean puedeAbrirse(Context c) {
        return Build.VERSION.SDK_INT < 29 || Settings.canDrawOverlays(c);
    }

    /** ¿Puede la notificación abrirse a pantalla completa? (Android 14+ lo deja elegir al usuario) */
    static boolean pantallaCompleta(Context c) {
        if (Build.VERSION.SDK_INT < 34) return true;
        try { return c.getSystemService(NotificationManager.class).canUseFullScreenIntent(); }
        catch (Exception e) { return false; }
    }

    /** Pantalla de Ajustes para dar el permiso «Mostrar sobre otras apps» a la app. */
    static Intent ajustesSuperponer(Context c) {
        return new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, android.net.Uri.parse("package:" + c.getPackageName()))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    }

    /** Pantalla de Ajustes para las notificaciones a pantalla completa (Android 14+). */
    static Intent ajustesPantallaCompleta(Context c) {
        return new Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, android.net.Uri.parse("package:" + c.getPackageName()))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    }

    /** Abre la app con el enlace. Devuelve false si Android no lo permite (falta el permiso). */
    static boolean abrir(Context c, Intent i, String cartel) {
        if (!puedeAbrirse(c)) return false;
        Context app = c.getApplicationContext();
        H.post(() -> {
            TextView v = null;
            WindowManager wm = (WindowManager) app.getSystemService(Context.WINDOW_SERVICE);
            if (Build.VERSION.SDK_INT >= 29) {
                try {
                    v = new TextView(app);
                    v.setText(cartel);
                    v.setTextColor(Color.WHITE);
                    v.setTextSize(15);
                    v.setBackgroundColor(Color.parseColor("#7A1027"));
                    int p = (int) (10 * app.getResources().getDisplayMetrics().density);
                    v.setPadding(p * 2, p, p * 2, p);
                    WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                            WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
                            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                                    | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                            PixelFormat.TRANSLUCENT);
                    lp.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
                    lp.y = p * 4;
                    wm.addView(v, lp);
                } catch (Exception e) { v = null; }
            }
            final TextView aviso = v;
            // Se abre cuando el cartel ya se ve (Android 15 lo necesita para dejar abrir la app).
            H.postDelayed(() -> {
                try { app.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); } catch (Exception ignored) { }
            }, aviso != null ? 250 : 0);
            if (aviso != null) H.postDelayed(() -> { try { wm.removeView(aviso); } catch (Exception ignored) { } }, 4000);
        });
        return true;
    }

    private Lanzador() {}
}

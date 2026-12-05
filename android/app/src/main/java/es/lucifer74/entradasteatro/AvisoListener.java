package es.lucifer74.entradasteatro;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.Parcelable;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Lee las notificaciones de Telegram en el móvil. Cuando llega el aviso «¡YA A LA VENTA!», «¡VUELVE A HABER
 * ENTRADAS!» o «ÚLTIMAS ENTRADAS» del bot del teatro, copia el enlace «Comprar» en la app y muestra una
 * notificación con el botón «ENTRAR A COMPRAR». No guarda ningún otro mensaje.
 */
public class AvisoListener extends NotificationListenerService {
    static final String CANAL = "avisos";
    static final int ID_NOTIF = 75;
    static final Pattern AVISO = Pattern.compile("YA A LA VENTA|VUELVE A HABER ENTRADAS|[UÚ]LTIMAS ENTRADAS",
            Pattern.CASE_INSENSITIVE);
    static final Pattern NOMBRE = Pattern.compile("🎭\\s*([^\\n]+)");
    static final Pattern CUANDO = Pattern.compile("📅\\s*([^\\n]+)");
    private static final long DUPLICADO_MS = 3 * 3600 * 1000L;

    /** Si Android desconecta el lector de avisos (ahorro de energía, actualización…), se vuelve a conectar. */
    @Override
    public void onListenerDisconnected() {
        super.onListenerDisconnected();
        try { requestRebind(new ComponentName(this, AvisoListener.class)); } catch (Exception ignored) { }
    }

    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        if (sbn == null || getPackageName().equals(sbn.getPackageName())) return;
        boolean telegram = sbn.getPackageName().contains("telegram") || sbn.getPackageName().contains("challegram");
        if (telegram) Prefs.get(this).edit().putLong("visto_ts", System.currentTimeMillis()).apply();
        String texto = textos(sbn.getNotification());
        String url = Prefs.buscarUrl(texto);
        if (!AVISO.matcher(texto).find() || url == null) return;

        Matcher n = NOMBRE.matcher(texto);
        String nombre = n.find() ? n.group(1).trim() : funcion(url);
        Matcher c = CUANDO.matcher(texto);
        String cuando = c.find() ? c.group(1).trim() : "";
        long ahora = System.currentTimeMillis();
        if (url.equals(Prefs.s(this, "aviso_url")) && ahora - Prefs.get(this).getLong("aviso_ts", 0) < DUPLICADO_MS) return;

        Prefs.get(this).edit()
                .putString("aviso_url", url)
                .putString("aviso_funcion", nombre)
                .putString("aviso_cuando", cuando)
                .putLong("aviso_ts", ahora)
                .putBoolean("aviso_usado", false)
                .putString("ultimo", url)
                .apply();
        notificar(this, url, nombre, cuando);
    }

    /** Junta todo el texto de la notificación (Telegram usa el estilo de mensajes). */
    private static String textos(Notification n) {
        if (n == null || n.extras == null) return "";
        Bundle e = n.extras;
        StringBuilder sb = new StringBuilder();
        for (String k : new String[]{Notification.EXTRA_TITLE, Notification.EXTRA_TEXT, Notification.EXTRA_BIG_TEXT}) {
            CharSequence c = e.getCharSequence(k);
            if (c != null) sb.append(c).append('\n');
        }
        CharSequence[] lineas = e.getCharSequenceArray(Notification.EXTRA_TEXT_LINES);
        if (lineas != null) for (CharSequence c : lineas) sb.append(c).append('\n');
        Parcelable[] msgs = e.getParcelableArray(Notification.EXTRA_MESSAGES);
        if (msgs != null) for (Parcelable p : msgs) {
            if (p instanceof Bundle) {
                CharSequence c = ((Bundle) p).getCharSequence("text");
                if (c != null) sb.append(c).append('\n');
            }
        }
        return sb.toString();
    }

    /** Nombre de la función sacado del enlace (…/entradas/numeradas/crematorio/4481081 -> Crematorio). */
    static String funcion(String url) {
        if (url.contains("/busqueda")) return "Función nueva (en espera)";
        String s = url.replaceAll("\\?.*$", "").replaceAll("^.*/entradas/(numeradas/)?", "");
        s = s.replaceAll("/.*$", "").replaceAll("-\\d+$", "");
        StringBuilder sb = new StringBuilder();
        for (String p : s.split("-")) {
            if (p.isEmpty()) continue;
            if (sb.length() > 0) sb.append(' ');
            sb.append(Character.toUpperCase(p.charAt(0))).append(p.substring(1));
        }
        return sb.length() == 0 ? "Función" : sb.toString();
    }

    static void crearCanal(Context c) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationChannel ch = new NotificationChannel(CANAL, "Enlace de compra", NotificationManager.IMPORTANCE_HIGH);
        ch.setDescription("Aviso cuando EntradasTeatro recoge el enlace de una función");
        ch.enableVibration(true);
        c.getSystemService(NotificationManager.class).createNotificationChannel(ch);
    }

    /** Notificación con el botón «ENTRAR A COMPRAR» (abre el plano de butacas de la función). */
    static void notificar(Context c, String url, String nombre, String cuando) {
        crearCanal(c);
        int fl = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);

        Intent entrar = new Intent(c, BrowserActivity.class)
                .putExtra("url", url).putExtra("auto", true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent piEntrar = PendingIntent.getActivity(c, 1, entrar, fl);
        PendingIntent piApp = PendingIntent.getActivity(c, 2,
                new Intent(c, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP), fl);

        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, CANAL) : new Notification.Builder(c);
        b.setSmallIcon(R.drawable.ic_launcher)
                .setContentTitle("🎟️ Enlace copiado en EntradasTeatro")
                .setContentText(nombre + (cuando.isEmpty() ? "" : " · " + cuando))
                .setContentIntent(piApp)
                .setAutoCancel(true)
                .setCategory(Notification.CATEGORY_EVENT)
                .addAction(new Notification.Action.Builder(null, "ENTRAR A COMPRAR", piEntrar).build());
        if (Build.VERSION.SDK_INT < 26) b.setPriority(Notification.PRIORITY_HIGH).setDefaults(Notification.DEFAULT_ALL);
        try {
            c.getSystemService(NotificationManager.class).notify(ID_NOTIF, b.build());
        } catch (SecurityException ignored) { /* sin permiso de notificaciones: el enlace queda igualmente en la app */ }
    }
}

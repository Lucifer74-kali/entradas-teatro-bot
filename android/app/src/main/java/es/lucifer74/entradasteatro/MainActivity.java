package es.lucifer74.entradasteatro;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

/** Pantalla principal: avisos de Telegram, enlace de la función y botón para entrar a comprar. */
public class MainActivity extends Activity {
    static final String GRANATE = "#7A1027";

    private EditText enlace;
    private TextView estadoAvisos, avisoInfo, estadoBateria, estadoSola;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        int pad = dp(16);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(pad, pad, pad, pad);

        TextView t = new TextView(this);
        t.setText("Entradas Teatre Principal");
        t.setTextSize(22);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setTextColor(Color.parseColor(GRANATE));
        col.addView(t);
        col.addView(texto("Teatre Principal de Castelló · taquilla online del IVC.\n"
                + "Recoge sola el enlace del aviso «¡YA A LA VENTA!» de Telegram. Entra sola a comprar, sin pulsar nada: "
                + "entra en la función y se para en el plano de butacas (si aún no se puede comprar o está agotado, "
                + "recarga sola cada 4 s). Las butacas y el pago los haces tú."));

        col.addView(titulo("Avisos de Telegram"));
        col.addView(texto("Permite que EntradasTeatro lea las notificaciones para recoger el enlace del aviso "
                + "«¡YA A LA VENTA!». Solo mira los avisos del bot del teatro; no guarda ningún otro mensaje."));
        estadoAvisos = texto("");
        col.addView(estadoAvisos);
        Button permiso = boton("Permitir leer los avisos de Telegram", "#555555");
        permiso.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)));
        col.addView(permiso);
        estadoBateria = texto("");
        col.addView(estadoBateria);
        Button bateria = boton("Funcionar siempre (sin ahorro de batería)", "#555555");
        bateria.setOnClickListener(v -> pedirSinAhorro());
        col.addView(bateria);

        col.addView(titulo("Entrar sola al llegar el aviso"));
        col.addView(texto("Para que EntradasTeatro se abra sola y entre a comprar en cuanto llega el aviso, Android pide "
                + "el permiso «Mostrar sobre otras apps». Busca EntradasTeatro en la lista y actívalo."));
        estadoSola = texto("");
        col.addView(estadoSola);
        Button sola = boton("Permitir que se abra sola", "#555555");
        sola.setOnClickListener(v -> pedirAbrirseSola());
        col.addView(sola);

        col.addView(titulo("1 · Tu cuenta de la taquilla (opcional)"));
        col.addView(texto("Si tienes cuenta en la taquilla del IVC, inicia sesión aquí una vez: queda guardada en la "
                + "app y pagas más rápido. También puedes ver qué funciones hay a la venta."));
        Button login = boton("Abrir la taquilla del Teatre Principal", "#555555");
        login.setOnClickListener(v -> abrir(Prefs.HOME, false));
        col.addView(login);

        col.addView(titulo("2 · Función"));
        col.addView(texto("El enlace del aviso se pone aquí solo y la app entra sola a comprar. Si quieres entrar "
                + "otra vez, o pegar un enlace a mano, usa el botón."));
        avisoInfo = texto("");
        avisoInfo.setTypeface(Typeface.DEFAULT_BOLD);
        col.addView(avisoInfo);
        enlace = new EditText(this);
        enlace.setHint("Enlace «Comprar» del aviso");
        enlace.setSingleLine(true);
        enlace.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        enlace.setText(Prefs.s(this, "ultimo"));
        col.addView(enlace);
        Button pegar = boton("Pegar enlace", "#555555");
        pegar.setOnClickListener(v -> pegar());
        col.addView(pegar);

        Button entrar = boton("ENTRAR A COMPRAR", GRANATE);
        entrar.setTextSize(18);
        entrar.setOnClickListener(v -> {
            String u = Prefs.buscarUrl(enlace.getText().toString());
            if (u == null) { Toast.makeText(this, "Pega el enlace «Comprar» del aviso", Toast.LENGTH_LONG).show(); return; }
            abrir(u, true);
        });
        col.addView(entrar);
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1);
        AvisoListener.crearCanal(this);

        ScrollView sv = new ScrollView(this);
        sv.addView(col);
        setContentView(sv);
        recibir(getIntent());
    }

    @Override
    protected void onResume() {
        super.onResume();
        String lista = Settings.Secure.getString(getContentResolver(), "enabled_notification_listeners");
        boolean on = lista != null && lista.contains(getPackageName());
        long visto = Prefs.get(this).getLong("visto_ts", 0);
        String extra = visto > 0 ? " Última notificación de Telegram recibida: "
                + android.text.format.DateFormat.format("dd/MM HH:mm", visto) + "." : "";
        estadoAvisos.setText(on ? "✅ Activado: el enlace del aviso se copiará solo." + extra
                : "⚠️ Desactivado: pulsa el botón y activa EntradasTeatro en la lista.");
        estadoAvisos.setTextColor(Color.parseColor(on ? "#1E8E3E" : "#B3261E"));
        boolean sinAhorro = sinAhorroBateria();
        estadoBateria.setText(sinAhorro ? "✅ Funciona las 24 h: Android no la duerme para ahorrar batería."
                : "⚠️ Android puede dormir la app para ahorrar batería y perder avisos: pulsa el botón y elige «Permitir».");
        estadoBateria.setTextColor(Color.parseColor(sinAhorro ? "#1E8E3E" : "#B3261E"));
        boolean sola = Lanzador.puedeAbrirse(this);
        estadoSola.setText(sola ? "✅ Activado: al llegar el aviso entra sola a comprar."
                : "⚠️ Sin el permiso no puede abrirse sola: te llegará el aviso a pantalla completa"
                + (Lanzador.pantallaCompleta(this) ? "" : " (o solo la notificación)") + " y tendrás que tocarlo.");
        estadoSola.setTextColor(Color.parseColor(sola ? "#1E8E3E" : "#B3261E"));
        String url = Prefs.s(this, "aviso_url");
        if (!url.isEmpty()) {
            boolean usado = Prefs.get(this).getBoolean("aviso_usado", false);
            if (!usado) enlace.setText(url);
            String nombre = Prefs.s(this, "aviso_funcion");
            String cuando = Prefs.s(this, "aviso_cuando");
            avisoInfo.setText((usado ? "Último aviso: " : "📩 Enlace del aviso: ")
                    + (nombre.isEmpty() ? AvisoListener.funcion(url) : nombre)
                    + (cuando.isEmpty() ? "" : " · " + cuando));
        }
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        recibir(i);
    }

    /** Enlace compartido desde Telegram (botón Compartir). */
    private void recibir(Intent i) {
        if (i == null || !Intent.ACTION_SEND.equals(i.getAction())) return;
        String u = Prefs.buscarUrl(i.getStringExtra(Intent.EXTRA_TEXT));
        if (u != null) abrir(u, true);
        else Toast.makeText(this, "No hay ningún enlace de la taquilla en lo compartido", Toast.LENGTH_LONG).show();
    }

    private void pegar() {
        ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        ClipData c = cm == null ? null : cm.getPrimaryClip();
        if (c != null && c.getItemCount() > 0 && c.getItemAt(0).getText() != null) {
            String u = Prefs.buscarUrl(c.getItemAt(0).getText().toString());
            if (u != null) { enlace.setText(u); return; }
        }
        Toast.makeText(this, "No hay ningún enlace de la taquilla copiado", Toast.LENGTH_SHORT).show();
    }

    private void abrir(String url, boolean auto) {
        if (auto) Prefs.get(this).edit().putString("ultimo", url).apply();
        Intent i = new Intent(this, BrowserActivity.class);
        i.putExtra("url", url);
        i.putExtra("auto", auto);
        startActivity(i);
    }

    private boolean sinAhorroBateria() {
        android.os.PowerManager pm = (android.os.PowerManager) getSystemService(POWER_SERVICE);
        return pm == null || pm.isIgnoringBatteryOptimizations(getPackageName());
    }

    /** Pide a Android que no duerma la app (así lee los avisos de Telegram a cualquier hora). */
    /** Lleva a Ajustes para dar el permiso «Mostrar sobre otras apps» (y, en Android 14+, pantalla completa). */
    private void pedirAbrirseSola() {
        if (!Lanzador.puedeAbrirse(this)) {
            try { startActivity(Lanzador.ajustesSuperponer(this)); return; }
            catch (Exception e) { startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION)); return; }
        }
        if (!Lanzador.pantallaCompleta(this)) {
            try { startActivity(Lanzador.ajustesPantallaCompleta(this)); return; } catch (Exception ignored) { }
        }
        Toast.makeText(this, "Ya está: entra sola al llegar el aviso", Toast.LENGTH_SHORT).show();
    }

    private void pedirSinAhorro() {
        if (sinAhorroBateria()) { Toast.makeText(this, "Ya está: funciona las 24 h", Toast.LENGTH_SHORT).show(); return; }
        try {
            startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                    android.net.Uri.parse("package:" + getPackageName())));
        } catch (Exception e) {
            startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
        }
    }

    private TextView titulo(String s) {
        TextView v = texto(s);
        v.setTypeface(Typeface.DEFAULT_BOLD);
        v.setTextSize(17);
        v.setPadding(0, dp(18), 0, dp(4));
        return v;
    }

    private TextView texto(String s) {
        TextView v = new TextView(this);
        v.setText(s);
        v.setTextSize(15);
        return v;
    }

    private Button boton(String s, String color) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextColor(Color.WHITE);
        b.setBackgroundColor(Color.parseColor(color));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = dp(8);
        b.setLayoutParams(lp);
        b.setGravity(Gravity.CENTER);
        return b;
    }

    private int dp(int v) { return (int) (v * getResources().getDisplayMetrics().density + 0.5f); }
}

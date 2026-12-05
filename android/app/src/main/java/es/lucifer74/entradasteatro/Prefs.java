package es.lucifer74.entradasteatro;

import android.content.Context;
import android.content.SharedPreferences;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Datos guardados SOLO en el móvil (almacenamiento privado de la app, sin copias de seguridad). */
final class Prefs {
    /** Funciones del Teatre Principal de Castelló a la venta en la taquilla online del IVC. */
    static final String HOME = "https://taquilla.ivc.gva.es/es/busqueda?palabra=Teatro+Principal+de+Castellon";

    /** Enlace «Comprar» de los avisos del bot: plano de butacas (…/entradas/numeradas/función/sesión), fecha, o
     *  la búsqueda con #ya=… del aviso previo (la app espera a que salga la función nueva y entra sola). */
    static final Pattern URL = Pattern.compile("https://taquilla\\.ivc\\.gva\\.es/[a-z]{2}/(?:entradas/|busqueda\\?)[^\\s<>\"']+");

    static String buscarUrl(String s) {
        if (s == null) return null;
        Matcher m = URL.matcher(s);
        return m.find() ? m.group() : null;
    }

    static SharedPreferences get(Context c) {
        return c.getSharedPreferences("teatro", Context.MODE_PRIVATE);
    }

    static String s(Context c, String k) { return get(c).getString(k, ""); }

    private Prefs() {}
}

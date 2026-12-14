#!/usr/bin/env python3
"""
Bot de Telegram «EntradasTeatro Lucifer»: avisa cuando salen a la venta entradas para las funciones
del Teatre Principal de Castelló (programación del Institut Valencià de Cultura, IVC).

Fuentes que vigila:
  1. Programación del Teatre Principal en ivc.gva.es -> funciones anunciadas y fichas de los abonos
     (ahí el IVC publica cuándo abre la venta de entradas sueltas y de abonos nuevos).
  2. Taquilla online del IVC (taquilla.ivc.gva.es) -> funciones que ya se pueden comprar, sus
     sesiones, el enlace directo al plano de butacas y cuántas butacas quedan libres.

Avisos que manda:
  🎭 Nueva función en la programación
  📢 Fecha de venta publicada (entradas sueltas / abonos nuevos)
  ⏰ Recordatorio (la víspera a las 20:00 y aviso REMINDER_MINUTES antes; sin hora, la víspera a las 23:00)
  🟢 ¡YA A LA VENTA!  -> con el enlace «Comprar» directo al plano de butacas de esa función
  ⚠️ Últimas entradas
  🔴 Agotado
  🔁 ¡VUELVE A HABER ENTRADAS!  -> con el enlace «Comprar»
  🔄 Programación: información actualizada (función nueva o quitada, cambio de fechas o de fechas de venta)

Uso:
  python teatro_bot.py                 # una pasada (lo que hace GitHub Actions)
  python teatro_bot.py --loop 60       # en bucle cada 60 s (para tu PC/servidor)
  python teatro_bot.py --dry-run       # imprime los avisos en vez de enviarlos
  python teatro_bot.py --test          # manda un mensaje de prueba a Telegram
  python teatro_bot.py --get-chat-id   # te dice tu chat_id (escríbele antes al bot)
  python teatro_bot.py --status        # manda un resumen de la programación y las ventas
  python teatro_bot.py --reenviar      # vuelve a mandar el aviso «¡YA A LA VENTA!» (para probar la app)

Variables de entorno:
  TELEGRAM_BOT_TOKEN   token que te da @BotFather
  TELEGRAM_OWNER_ID    chat_id del propietario: el bot es privado y SOLO le escribe a él
                       (por defecto 854134820; ya no se añade a quien pulse «Iniciar»)
  TELEGRAM_CHAT_ID     (antiguo) se ignora salvo que coincida con el propietario
  REMINDER_MINUTES     minutos de antelación del recordatorio cuando se sabe la hora (por defecto 60)
  POCAS_ENTRADAS       aviso de «últimas entradas» por debajo de este número de butacas (por defecto 20)
  STATE_FILE           fichero de estado (por defecto state.json junto al script)
"""

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

PROG_URL = "https://ivc.gva.es/es/escena/programacion-escena/teatre-principal-de-castello"
TAQUILLA = "https://taquilla.ivc.gva.es"
BUSQUEDA_URL = TAQUILLA + "/es/busqueda?palabra=Teatro+Principal+de+Castellon"
LUGAR_RE = re.compile(r"PRINCIPAL\s+DE\s+CASTELL", re.I)
TEATRO = "Teatre Principal de Castelló"

TZ = ZoneInfo("Europe/Madrid")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "es-ES,es;q=0.9",
}
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
# Meses en castellano y en valenciano (la web del IVC publica en los dos idiomas)
MES_NUM = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
    "gener": 1, "febrer": 2, "març": 3, "marc": 3, "maig": 5, "juny": 6, "juliol": 7, "agost": 8,
    "setembre": 9, "novembre": 11, "desembre": 12,
}

SCRIPT_DIR = Path(__file__).resolve().parent
STATE_FILE = Path(os.environ.get("STATE_FILE", SCRIPT_DIR / "state.json"))
# Caché local (no se sube al repositorio): cuándo se revisó cada cosa por última vez.
CACHE_FILE = Path(os.environ.get("CACHE_FILE", SCRIPT_DIR / ".cache.json"))
REMINDER_MINUTES = int(os.environ.get("REMINDER_MINUTES", "60"))
POCAS = int(os.environ.get("POCAS_ENTRADAS", "20"))
CADA_BUTACAS_MIN = 5     # cada cuántos minutos se cuentan las butacas libres de cada función
CADA_FICHAS_MIN = 0      # las fichas de la programación (fechas de venta) se leen en cada pasada (cada minuto)
ESPERA_MAX_MIN = 2       # si un recordatorio toca dentro de 2 min, la pasada espera al minuto exacto
# Si la ficha no dice a qué hora abre la venta («horario habitual»), el aviso «¡YA A LA VENTA!» previo sale la
# víspera a las HORA_SIN_HORA (23:00: una hora antes de las 00:00, lo más pronto que puede abrir la venta online)
# y no se manda si ya son las FIN_SIN_HORA del día de la venta o si la venta ya ha abierto.
HORA_SIN_HORA = 23
FIN_SIN_HORA = 14


# --------------------------------------------------------------------------- utilidades

def log(*a):
    print(datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def fetch(url, retries=3):
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            if r.status_code == 200:
                return r.text
            last = f"HTTP {r.status_code}"
            if r.status_code == 404:
                return None
        except requests.RequestException as e:
            last = str(e)
        time.sleep(3 * (i + 1))
    log(f"No se pudo descargar {url}: {last}")
    return None


def texto(fragmento):
    """HTML -> texto plano con saltos de línea."""
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", fragmento, flags=re.S | re.I)
    t = re.sub(r"<br\s*/?>|</p>|</div>|</h\d>|</li>", "\n", t, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\s*\n\s*", "\n", t).strip()


def limpio(s):
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()


def esc(s):
    return html.escape(str(s or ""), quote=False)


def a_es(url):
    """Enlaces de la taquilla siempre en castellano."""
    return re.sub(r"^(https://taquilla\.ivc\.gva\.es)/va/", r"\1/es/", (url or "").strip())


def fmt_dia(dt):
    d = dt.astimezone(TZ)
    return f"{DIAS[d.weekday()]} {d.day} {MESES[d.month - 1]}"


def fmt_dt(dt):
    return f"{fmt_dia(dt)} a las {dt.astimezone(TZ):%H:%M} h"


def parse_iso(s):
    try:
        return datetime.fromisoformat(s) if s else None
    except ValueError:
        return None


def euros(s):
    s = limpio(s).replace("€", "").strip()
    return f"{s.replace('.', ',')} €" if s else ""


# --------------------------------------------------------------------------- programación (ivc.gva.es)

def get_programa():
    """Funciones de la programación del Teatre Principal: [{id, titulo, fecha_txt, url, compra}]."""
    page = fetch(PROG_URL)
    if not page:
        raise RuntimeError("No se pudo leer la programación del IVC")
    out = []
    for m in re.finditer(r'<div class="minificha[^"]*">(.*?)<div\s+class="enlaces-redes', page, re.S):
        b = m.group(1)
        a = re.search(r'<h2>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', b, re.S)
        if not a:
            continue
        f = re.search(r'<p class="fecha">(.*?)</p>', b, re.S)
        v = re.search(r'class="boton-venta[^"]*"\s+href="([^"]+)"', b)
        url = a.group(1).strip()
        out.append({
            "id": url.rstrip("/").rsplit("/", 1)[-1],
            "titulo": limpio(re.sub(r"<[^>]+>", "", a.group(2))),
            "fecha_txt": limpio(re.sub(r"<[^>]+>", "", f.group(1))).split("·")[0].strip() if f else "",
            "url": url,
            "compra": a_es(v.group(1)) if v else None,
        })
    if not out:
        raise RuntimeError("La programación del IVC no tiene funciones: puede que la web haya cambiado")
    return out


def fecha_de(dia, mes, ref):
    """Día y mes (sin año) -> fecha; si ya pasó hace más de 2 meses, es del año que viene."""
    n = MES_NUM.get(mes.lower())
    if not n:
        return None
    try:
        d = datetime(ref.year, n, int(dia), tzinfo=TZ)
    except ValueError:
        return None
    if d < ref - timedelta(days=60):
        d = d.replace(year=d.year + 1)
    return d


def ventas_en_ficha(titulo, txt, ref):
    """Busca en la ficha de un abono/función cuándo abre la venta.

    Ejemplo (Abono de invierno 27):  NUEVOS ABONOS: 22 de diciembre: De 9.30 h a 14.00 h ...
                                     ENTRADAS SUELTAS / ABONO  A partir del 23 de diciembre: Horario habitual
    """
    ventas = []
    mes = r"([a-zçéèíóú]+)"
    etiquetas = (
        ("sueltas", "entradas sueltas",
         r"ENTRADAS\s+SUELTAS|ENTRADES\s+SOLTES|VENTA\s+DE\s+ENTRADAS|VENDA\s+D.ENTRADES|ENTRADAS\s+A\s+LA\s+VENTA|"
         r"ENTRADES\s+A\s+LA\s+VENDA|(?:PUESTA|SALIDA)\s+A\s+LA\s+VENTA|POSADA\s+A\s+LA\s+VENDA|"
         r"A\s+LA\s+VENTA\s+(?:A\s+PARTIR|DESDE|EL\s+\d)|A\s+LA\s+VENDA\s+(?:A\s+PARTIR|DES|EL\s+\d)"),
        ("anticipada", "entradas (venta anticipada)",
         r"VENTA\s+ANTICIPADA|VENDA\s+ANTICIPADA|PREVENTA|PREVENDA"),
        ("abonos", "abonos nuevos", r"NUEVOS\s+ABONOS|NOUS\s+ABONA(?:TS|MENTS)"),
        ("renovacion", "renovación de abonos", r"RENOVACI[ÓO]N\s+DE\s+ABONOS|RENOVACI[ÓO]\s+D.ABONA(?:TS|MENTS)"),
    )
    for tipo, nombre, etiqueta in etiquetas:
        m = re.search(etiqueta, txt, re.I)
        if not m:
            continue
        trozo = txt[m.end():m.end() + 320]
        # Corta en la siguiente etiqueta en mayúsculas (CAMBIOS:, HORARIO..., etc.)
        corte = re.search(r"\n[A-ZÁÉÍÓÚÇ' ]{6,}:?\n", trozo)
        if corte and corte.start() > 5:
            trozo = trozo[:corte.start()]
        # Si distingue taquilla física e internet («En la taquilla del teatro… / A través de internet…»),
        # lo que cuenta es la venta online: se usa solo esa línea.
        online = [l for l in trozo.split("\n")
                  if re.search(r"internet|online|en\s+l[ií]nia|en\s+l[ií]nea|taquilla\.ivc", l, re.I)]
        if online:
            trozo = online[0]
        d = re.search(r"(?:a\s+partir\s+del?|desde\s+el|des\s+del?|del?)?\s*(\d{1,2})(?:\s+(?:al|y|i|a)\s+\d{1,2})?\s+de\s+"
                      + mes, trozo, re.I)
        if not d:
            continue
        dia = fecha_de(d.group(1), d.group(2), ref)
        if not dia:
            continue
        h = re.search(r"(?:a\s+las|de|desde\s+las|des\s+de\s+les|a\s+les)\s+(\d{1,2})[.:](\d{2})\s*h", trozo, re.I)
        hora_ok = bool(h)
        inicio = dia.replace(hour=int(h.group(1)), minute=int(h.group(2))) if h else dia
        ventas.append({
            "tipo": tipo,
            "label": nombre,
            "de": titulo,
            "inicio": inicio,
            "hora": hora_ok,
        })
    return ventas


def get_fechas_venta(programa, ref):
    """Fechas de venta publicadas en las fichas de TODOS los espectáculos de la programación.

    También se leen las fichas de los que ya tienen botón «Comprar»: el IVC lo pone a veces antes de que abra la
    venta online (p. ej. abre antes la taquilla física) y, si no se leyeran, se perdería el aviso de 1 hora antes.
    En esas fichas solo cuentan las fechas próximas, para no confundir una venta antigua con una del año que viene.
    """
    ventas = []
    for p in programa:
        page = fetch(p["url"])
        if not page:
            continue
        i = page.find("<h1")
        j = page.find("© Institut", i)
        txt = texto(page[i:j if j > i else i + 15000]) if i >= 0 else ""
        for v in ventas_en_ficha(p["titulo"], txt, ref):
            if p["compra"] and not (ref - timedelta(days=1) <= v["inicio"] <= ref + timedelta(days=45)):
                continue
            v["url"] = p["url"]
            v["id"] = p["id"]
            ventas.append(v)
    return ventas


# --------------------------------------------------------------------------- taquilla (taquilla.ivc.gva.es)

def get_en_venta(programa):
    """Funciones del Teatre Principal que ya se pueden comprar en la taquilla online.

    Devuelve {clave: {clave, titulo, fecha (date), url_fecha}} con clave = "slug|AAAA-MM-DD".
    """
    out = {}
    page = fetch(BUSQUEDA_URL)
    if page:
        trozos = re.split(r'(?=<div class="col s12" data-fecha=")', page)
        for b in trozos[1:]:
            fecha = re.match(r'<div class="col s12" data-fecha="(\d{4}-\d{2}-\d{2})"', b)
            lugar = re.search(r"Lugar:.*?<span[^>]*>(.*?)</span>", b, re.S)
            if not fecha or not lugar or not LUGAR_RE.search(lugar.group(1)):
                continue
            enl = re.search(r'href="\s*(https://taquilla\.ivc\.gva\.es/\w\w/entradas/([^/"\s]+)/(\d{4}-\d{2}-\d{2}))\s*"', b)
            tit = re.search(r'<h2 class="titulo[^"]*">(.*?)</h2>', b, re.S)
            if not enl:
                continue
            clave = f"{enl.group(2)}|{enl.group(3)}"
            out[clave] = {"clave": clave, "slug": enl.group(2), "titulo": limpio(tit.group(1)) if tit else enl.group(2),
                          "fecha": enl.group(3), "url_fecha": a_es(enl.group(1))}
    # Los botones «Comprar» de la programación también cuentan (por si la búsqueda falla).
    titulos = {}
    for p in programa:
        m = re.match(r"https://taquilla\.ivc\.gva\.es/es/entradas/([^/]+)/(\d{4}-\d{2}-\d{2})", p["compra"] or "")
        if not m:
            continue
        clave = f"{m.group(1)}|{m.group(2)}"
        titulos[clave] = p["titulo"]
        out.setdefault(clave, {"clave": clave, "slug": m.group(1), "titulo": p["titulo"], "fecha": m.group(2),
                               "url_fecha": p["compra"]})
    for clave, t in titulos.items():
        out[clave]["titulo"] = t  # el título de la programación lleva tildes
    return out


def get_sesiones(funcion):
    """Sesiones de una función: [{id, hora, inicio, compra, desde}] (compra = plano de butacas)."""
    page = fetch(funcion["url_fecha"])
    if not page:
        return []
    i = page.find('id="sesiones"')
    if i < 0:
        return []
    seg = page[i:page.find("<footer", i) if page.find("<footer", i) > 0 else i + 40000]
    out = []
    for b in re.split(r'<div class="row sesion">', seg)[1:]:
        hora = re.search(r'class="calendario_reserva[^"]*">\s*<span>\s*(\d{1,2}:\d{2})', b)
        sig = re.search(r'href="(https://taquilla\.ivc\.gva\.es/[^"]+)"[^>]*>\s*Siguiente', b)
        desde = re.search(r"Desde:(?:&nbsp;|\s)*</span>\s*<span[^>]*>([^<]*)</span>", b)
        if not sig:
            continue
        compra = a_es(sig.group(1))
        y, mo, d = map(int, funcion["fecha"].split("-"))
        hh, mm = map(int, hora.group(1).split(":")) if hora else (0, 0)
        out.append({
            "id": compra.rstrip("/").rsplit("/", 1)[-1],
            "hora": bool(hora),
            "inicio": datetime(y, mo, d, hh, mm, tzinfo=TZ),
            "compra": compra,
            "desde": euros(desde.group(1)) if desde else "",
        })
    return out


def butacas_libres(url):
    """Butacas libres en el plano de una sesión numerada (None si no se puede saber)."""
    if "/numeradas/" not in url:
        return None
    page = fetch(url)
    if not page or 'class="butaca' not in page:
        return None
    return len(re.findall(r'class="butaca\b[^"]*\bseleccionable\b', page))


def categoria(libres):
    if libres is None:
        return "?"
    if libres == 0:
        return "agotado"
    return "pocas" if libres <= POCAS else "libre"


# --------------------------------------------------------------------------- telegram

# Bot PRIVADO: los avisos solo van al chat del propietario. Aunque otra persona encuentre el bot y
# pulse «Iniciar», nunca recibe nada (el bot no contesta a nadie). Se puede cambiar con TELEGRAM_OWNER_ID.
PROPIETARIO = os.environ.get("TELEGRAM_OWNER_ID", "").strip() or "854134820"


def chat_ids():
    otros = [c.strip() for c in os.environ.get("TELEGRAM_CHAT_ID", "").split(",")
             if c.strip() and c.strip() != PROPIETARIO]
    if otros:
        log(f"Bot privado: se ignoran {len(otros)} chat_id que no son del propietario")
    return [PROPIETARIO]


def send(text, dry_run=False):
    if dry_run:
        print("\n----- AVISO -----\n" + re.sub(r"<[^>]+>", "", text) + "\n-----------------")
        return True
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    ids = chat_ids()
    if not token or not ids:
        log("Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID")
        return False
    ok = True
    for cid in ids:
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              json={"chat_id": cid, "text": text, "parse_mode": "HTML",
                                    "disable_web_page_preview": True}, timeout=30)
            if not r.ok:
                ok = False
                log("Error de Telegram:", r.status_code, r.text[:300])
        except requests.RequestException as e:
            ok = False
            log("Error de Telegram:", e)
    return ok


def cabecera(titulo, inicio, hora=True, desde=""):
    cuando = fmt_dt(inicio) if hora else fmt_dia(inicio)
    lineas = [f"🎭 <b>{esc(titulo)}</b>", f"🏛️ {TEATRO}", f"📅 {cuando}"]
    if desde:
        lineas.append(f"💶 Desde {esc(desde)}")
    return "\n".join(lineas)


def linea_libres(libres):
    if libres is None:
        return ""
    if libres == 0:
        return "\n🔴 Agotado ahora mismo"
    return f"\n🪑 Quedan {libres} butaca{'s' if libres != 1 else ''} libre{'s' if libres != 1 else ''}"


def aviso_venta(f, s, libres, titulo="¡YA A LA VENTA!", extra=""):
    return (f"🟢 <b>{titulo}</b>\n{extra}"
            f"{cabecera(f['titulo'], s['inicio'], s['hora'], s['desde'])}{linea_libres(libres)}\n\n"
            f"🎟️ Comprar: {s['compra']}")


def linea_venta(v):
    cuando = fmt_dt(v["inicio"]) if v["hora"] else f"{fmt_dia(v['inicio'])} (hora no indicada: horario habitual)"
    return f"• Venta de {v['label']}: desde el {cuando}"


def enlace_espera(slugs):
    """Enlace de la taquilla para el aviso previo: la búsqueda de funciones del Teatre Principal y, tras #ya=,
    las funciones que ya estaban a la venta. EntradasTeatro recarga esa página y entra sola en la primera
    función que NO esté en la lista (la que acaba de salir a la venta) hasta su plano de butacas."""
    return f"{BUSQUEDA_URL}#ya={'.'.join(sorted(slugs))}"


def ventana_previa(v):
    """(cuándo sale el aviso previo, hasta cuándo tiene sentido mandarlo, hasta cuándo se anotan las funciones
    que ya están a la venta)."""
    if v["hora"]:
        aviso_at = v["inicio"] - timedelta(minutes=REMINDER_MINUTES)
        return aviso_at, v["inicio"], aviso_at
    dia = v["inicio"].astimezone(TZ)
    vispera = (dia - timedelta(days=1)).replace(hour=20, minute=0, second=0, microsecond=0)
    return ((dia - timedelta(days=1)).replace(hour=HORA_SIN_HORA, minute=0, second=0, microsecond=0),
            dia.replace(hour=FIN_SIN_HORA, minute=0, second=0, microsecond=0), vispera)


def clave_venta(v):
    """Clave de una venta: tipo + hora de apertura + espectáculo (cada espectáculo tiene su propio aviso)."""
    return f"{v['tipo']}|{v['inicio'].isoformat()}|{v.get('id', '')}"


def clave_antigua(v):
    """Clave de antes (sin espectáculo), para no repetir avisos que ya se mandaron con ella."""
    return f"{v['tipo']}|{v['inicio'].isoformat()}"


def enlace_propio(v, en_venta, now):
    """Si el espectáculo de la venta ya aparece en la taquilla online (aunque aún no se pueda comprar), el enlace
    directo al plano de butacas de su próxima sesión: la app lo abre y recarga hasta que salgan las butacas."""
    pid = v.get("id") or ""
    mejor = None
    for f in en_venta.values():
        if not (pid == f["slug"] or pid.startswith(f["slug"] + "-")):
            continue
        for s in f.get("sesiones") or []:
            if s["inicio"] and s["inicio"] > now and (not mejor or not mejor["inicio"] or s["inicio"] < mejor["inicio"]):
                mejor = s
        if not mejor and f["fecha"] >= now.astimezone(TZ).date().isoformat():
            mejor = {"inicio": None, "compra": f["url_fecha"]}
    return mejor["compra"] if mejor else None


def aviso_previo(v, slugs, now, url=None):
    """Aviso «¡YA A LA VENTA!» antes de que abra: la app lo recoge y espera recargando a que salga la función."""
    if v["hora"]:
        mins = max(1, round((v["inicio"] - now).total_seconds() / 60))
        abre, cuando = f"⏰ Abre en {mins} min", fmt_dt(v["inicio"])
    else:
        dia = "mañana" if now.astimezone(TZ).date() < v["inicio"].astimezone(TZ).date() else "hoy"
        abre, cuando = f"⏰ Abre {dia} (hora no indicada: horario habitual)", fmt_dia(v["inicio"])
    url = url or enlace_espera(slugs)
    return (f"🟢 <b>¡YA A LA VENTA! · {esc(v['label'])}</b>\n{abre}\n\n"
            f"🎭 <b>{esc(v['de'])}</b>\n🏛️ {TEATRO}\n📅 {cuando}\n\n"
            f"EntradasTeatro entra sola al recibir este aviso: espera recargando y, en cuanto la función salga a la "
            f"venta, entra sola hasta el plano de butacas. Las butacas y el pago los eliges tú.\n\n"
            f"🎟️ Comprar: <a href=\"{html.escape(url)}\">{esc(url)}</a>")


# --------------------------------------------------------------------------- estado

def load_json(path):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def toca(cache, clave, minutos, now):
    t = parse_iso(cache.get(clave))
    if t and now - t < timedelta(minutes=minutos):
        return False
    cache[clave] = now.isoformat()
    return True


# --------------------------------------------------------------------------- lista de próximos eventos
# Cuando cambia la información de los próximos eventos (uno nuevo, uno que desaparece de la web, otra fecha u
# hora del evento o de su venta), el bot manda «🔄 … información actualizada» con lo que ha cambiado y la lista
# completa. Para no avisar por un fallo puntual de la web, el cambio tiene que verse en dos lecturas seguidas.
# Las líneas de venta dejan de contar cuando la venta ya ha abierto (de eso ya avisa «¡YA A LA VENTA!»).

def _fecha_lista(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00")) if s else None
    except ValueError:
        return None
    return d.replace(tzinfo=timezone.utc) if d and not d.tzinfo else d


def entrada_lista(nombre, fecha, lineas):
    """Un evento de la lista: nombre, fecha (para quitarlo cuando pase) y líneas [(texto, caduca)].
    El texto ya va escapado y sin etiquetas; «caduca» es cuándo deja de contar la línea (None = nunca)."""
    return {"n": nombre, "f": fecha.isoformat() if fecha else "",
            "l": [[t, c.isoformat() if c else ""] for t, c in lineas]}


def lista_viva(lista, now):
    """{id: (fecha, nombre, líneas vigentes)} sin los eventos ya pasados ni las líneas caducadas."""
    out = {}
    for k, e in (lista or {}).items():
        f = _fecha_lista(e.get("f"))
        if f and f <= now:
            continue
        vivas = []
        for t, c in e.get("l", []):
            fc = _fecha_lista(c)
            if not c or (fc and fc > now):
                vivas.append(t)
        out[k] = (e.get("f") or "9999", e.get("n") or k, tuple(vivas))
    return out


def mensaje_lista(antes, ahora, titulo):
    def orden(claves, d):
        return sorted(claves, key=lambda k: (d[k][0], d[k][1]))

    nuevos = [k for k in ahora if k not in antes]
    cambiados = [k for k in ahora if k in antes and ahora[k][1:] != antes[k][1:]]
    quitados = [k for k in antes if k not in ahora]
    lineas = [f"🔄 <b>{titulo}: información actualizada</b>", ""]
    for k in orden(nuevos, ahora):
        lineas.append(f"🆕 <b>{esc(ahora[k][1])}</b>")
        lineas += [f"   {t}" for t in ahora[k][2]]
    for k in orden(cambiados, ahora):
        _, n, ls = ahora[k]
        _, n0, ls0 = antes[k]
        lineas.append(f"✏️ <b>{esc(n)}</b>" + (f" (antes «{esc(n0)}»)" if n0 != n else ""))
        lineas += [f"   ➖ <s>{t}</s>" for t in ls0 if t not in ls]
        lineas += [f"   ➕ {t}" for t in ls if t not in ls0]
    for k in orden(quitados, antes):
        lineas.append(f"🗑️ <b>{esc(antes[k][1])}</b>: ya no aparece en la web")
    lineas += ["", f"📋 <b>{titulo} (lista completa)</b>"]
    for k in orden(ahora, ahora):
        lineas.append(f"• <b>{esc(ahora[k][1])}</b>")
        lineas += [f"   {t}" for t in ahora[k][2]]
    return "\n".join(lineas)


def cambios_lista(state, actual, now, titulo):
    """Mensaje con los cambios en la lista de próximos eventos, o None si no hay (o aún no se han confirmado)."""
    if "lista" not in state:
        state["lista"] = actual    # primera vez: se guarda sin avisar
        return None
    antes, ahora = lista_viva(state["lista"], now), lista_viva(actual, now)
    if antes == ahora:
        state.pop("lista_pend", None)
        return None
    firma = hashlib.sha1(json.dumps(sorted(ahora.items()), ensure_ascii=False).encode()).hexdigest()[:12]
    if state.get("lista_pend") != firma:
        state["lista_pend"] = firma   # se confirma en la próxima lectura
        return None
    return mensaje_lista(antes, ahora, titulo)


def guardar_lista(state, actual):
    state["lista"] = actual
    state.pop("lista_pend", None)


def trozos(text, limite=3900):
    """Telegram no admite mensajes de más de 4096 caracteres: se parten por líneas (cada línea cierra sus etiquetas)."""
    out, actual = [], ""
    for linea in text.split("\n"):
        if actual and len(actual) + len(linea) + 1 > limite:
            out.append(actual)
            actual = linea
        else:
            actual = f"{actual}\n{linea}" if actual else linea
    if actual:
        out.append(actual)
    return out


def enviar_largo(text, dry_run=False):
    ok = True
    for t in trozos(text):
        ok &= send(t, dry_run=dry_run)
        time.sleep(0.5)
    return ok

def fin_fecha_txt(txt):
    """Último día que aparece en «del 15 al 22 diciembre de 2026» / «09 enero de 2027» (a las 23:59)."""
    fechas = re.findall(r"(\d{1,2})\s+(?:de\s+)?([a-zçéèíóú]+)\s+(?:de\s+)?(\d{4})", txt or "", re.I)
    if not fechas:
        return None
    d, mes, y = fechas[-1]
    n = MES_NUM.get(mes.lower())
    try:
        return datetime(int(y), n, int(d), 23, 59, tzinfo=TZ) if n else None
    except ValueError:
        return None


def lista_programa(programa, ventas):
    """Foto de la programación para el aviso «🔄 información actualizada»."""
    out = {}
    for p in programa:
        lineas = [(esc(f"📅 {p['fecha_txt']}"), None)]
        for v in sorted((v for v in ventas if v.get("id") == p["id"]), key=lambda x: (x["inicio"], x["label"])):
            cuando = fmt_dt(v["inicio"]) if v["hora"] else f"{fmt_dia(v['inicio'])} (horario habitual)"
            lineas.append((esc(f"🗓️ Venta de {v['label']}: {cuando}"), v["inicio"]))
        out[p["id"]] = entrada_lista(p["titulo"], fin_fecha_txt(p["fecha_txt"]), lineas)
    return out


# --------------------------------------------------------------------------- lógica principal

def recoger(now, cache, state, forzar=False):
    """Lee la web y devuelve (programa, ventas_publicadas, funciones_en_venta con sus sesiones)."""
    programa = get_programa()
    en_venta = get_en_venta(programa)
    hoy = now.astimezone(TZ).date().isoformat()
    guardadas = state.get("sesiones_conocidas", {})
    # Las funciones ya conocidas se siguen vigilando aunque desaparezcan de la búsqueda (p. ej. al agotarse),
    # para poder avisar si vuelven a quedar entradas.
    for clave, g in guardadas.items():
        if clave not in en_venta and isinstance(g, dict) and g.get("f", {}).get("fecha", "") >= hoy:
            en_venta[clave] = dict(g["f"])
    for f in en_venta.values():
        f["sesiones"] = []
        if f["fecha"] < hoy:
            continue
        conocidas = (guardadas.get(f["clave"]) or {}).get("s") if isinstance(guardadas.get(f["clave"]), dict) else None
        # Las sesiones de una función ya conocida se releen cada CADA_BUTACAS_MIN minutos.
        if forzar or not conocidas or toca(cache, "ses|" + f["clave"], CADA_BUTACAS_MIN, now):
            f["sesiones"] = get_sesiones(f) or [dict(x, inicio=parse_iso(x["inicio"])) for x in (conocidas or [])]
        else:
            f["sesiones"] = [dict(x, inicio=parse_iso(x["inicio"])) for x in conocidas]
    ventas = []
    if forzar or toca(cache, "fichas", CADA_FICHAS_MIN, now):
        ventas = get_fechas_venta(programa, now.astimezone(TZ))
        cache["ventas"] = [dict(v, inicio=v["inicio"].isoformat()) for v in ventas]
    else:
        ventas = [dict(v, inicio=parse_iso(v["inicio"])) for v in cache.get("ventas", [])]
    return programa, ventas, en_venta


def check(dry_run=False, now=None):
    now = now or datetime.now(timezone.utc)
    state = load_json(STATE_FILE)
    cache = load_json(CACHE_FILE)
    first_run = not state.get("initialized")
    notified = set(state.get("notified", []))
    cats = dict(state.get("cats", {}))           # sesión -> libre / pocas / agotado / ?
    vistas = set(state.get("programa", []))      # funciones de la programación ya vistas
    conocidas = dict(state.get("sesiones_conocidas", {}))
    messages, pendientes = [], []

    programa, ventas, en_venta = recoger(now, cache, state, forzar=first_run)
    log(f"{len(programa)} funciones en la programación, {len(en_venta)} a la venta, {len(ventas)} fechas de venta")

    # 1) Funciones nuevas en la programación (si ya se pueden comprar, el aviso es el de «a la venta»)
    for p in programa:
        if p["id"] in vistas:
            continue
        vistas.add(p["id"])
        if not p["compra"]:
            messages.append(f"🎭 <b>Nueva función en la programación</b>\n\n<b>{esc(p['titulo'])}</b>\n"
                            f"🏛️ {TEATRO}\n📅 {esc(p['fecha_txt'])}\n\nAún no está a la venta: te aviso en cuanto salga.\n"
                            f"🔗 {p['url']}")

    # 2) Fechas de venta publicadas (un aviso por ficha) y recordatorios
    def ya_avisado(pref, v):
        return pref + clave_venta(v) in notified or pref + clave_antigua(v) in notified

    nuevas = {}
    for v in ventas:
        base = clave_venta(v)
        if not ya_avisado("ann|", v):
            notified.add("ann|" + base)
            if v["inicio"] > now - timedelta(hours=12):
                nuevas.setdefault(v["url"], []).append(v)
    for url, vs in nuevas.items():
        vs = sorted(vs, key=lambda x: x["inicio"])
        lineas = "\n".join(linea_venta(v) for v in vs)
        avisos = []
        for v in vs:
            aviso_at = ventana_previa(v)[0].astimezone(TZ)
            antes = "1 hora antes" if v["hora"] else "la víspera, 1 hora antes de las 00:00"
            avisos.append(f"• {esc(v['label']).capitalize()}: {fmt_dt(aviso_at)} ({antes})")
        messages.append(f"📢 <b>Fecha de venta publicada</b>\n\n<b>{esc(vs[0]['de'])}</b>\n🏛️ {TEATRO}\n\n"
                        f"{lineas}\n\n⏰ <b>Aviso «¡YA A LA VENTA!» con el enlace de compra:</b>\n"
                        + "\n".join(avisos) +
                        f"\n\nY en cuanto se pueda comprar cada función, te mando su enlace «Comprar» directo.\n🔗 {url}")
    hoy_tz = now.astimezone(TZ).date().isoformat()
    a_la_venta = {f["slug"] for f in en_venta.values() if f["fecha"] >= hoy_tz}
    ya_antes = {k: s for k, s in state.get("ya_antes", {}).items()
                if (parse_iso(k.split("|")[1]) or now) > now - timedelta(days=2)}
    for v in ventas:
        base = clave_venta(v)
        aviso_at, limite, corte = ventana_previa(v)
        if base not in ya_antes and clave_antigua(v) in ya_antes:
            ya_antes[base] = ya_antes[clave_antigua(v)]
        # Funciones que ya estaban a la venta antes de que abra esta (se anotan hasta el momento del aviso o,
        # sin hora, hasta la víspera a las 20:00): las nuevas que aparezcan después son las de esta venta.
        if now < corte or base not in ya_antes:
            ya_antes[base] = sorted(a_la_venta)
        propio = enlace_propio(v, en_venta, now)
        # Víspera a las 20:00
        vispera = (v["inicio"].astimezone(TZ) - timedelta(days=1)).replace(hour=20, minute=0, second=0, microsecond=0)
        dia_previo = "esta noche" if aviso_at.astimezone(TZ).date() == vispera.date() else "mañana"
        cuando_previo = f"{dia_previo} a las {aviso_at.astimezone(TZ):%H:%M} h"
        if v["hora"]:
            cuando_previo += " (1 hora antes)" if REMINDER_MINUTES == 60 else f" ({REMINDER_MINUTES} min antes)"
        else:
            cuando_previo += " (1 hora antes de las 00:00, por si abre a medianoche)"
        if not ya_avisado("vis|", v) and vispera <= now < v["inicio"]:
            notified.add("vis|" + base)
            # Si la venta es hoy mismo (p. ej. se publicó tarde), no tiene sentido el aviso de «mañana».
            if now.astimezone(TZ).date() < v["inicio"].astimezone(TZ).date():
                messages.append(f"⏰ <b>Mañana abre la venta de {esc(v['label'])}</b>\n\n<b>{esc(v['de'])}</b>\n🏛️ {TEATRO}\n\n"
                                f"{linea_venta(v)}\n\nTen EntradasTeatro abierta: {cuando_previo} te llega el aviso "
                                f"«¡YA A LA VENTA!» con el enlace para que la app espere y entre sola en cuanto salga la función.")
        # Aviso «¡YA A LA VENTA!» previo: REMINDER_MINUTES antes o, sin hora, la víspera a las HORA_SIN_HORA
        # Si el espectáculo ya sale en la taquilla (aunque no se pueda comprar), el aviso lleva su enlace directo y
        # se manda sí o sí; si no, se da por abierta la venta cuando aparece en la taquilla una función nueva.
        k_rem = "rem|" + base
        if REMINDER_MINUTES > 0 and not ya_avisado("rem|", v) and now < limite:
            if not propio and a_la_venta - set(ya_antes[base]):
                notified.add(k_rem)   # ya ha abierto: el aviso con el plano de butacas ya ha salido
            elif aviso_at <= now:
                notified.add(k_rem)
                messages.append(aviso_previo(v, ya_antes[base], now, propio))
            elif aviso_at <= now + timedelta(minutes=ESPERA_MAX_MIN):
                pendientes.append((aviso_at, k_rem, v, list(ya_antes[base]), propio))

    # 3) Funciones a la venta: aviso con el enlace de compra y cambios de disponibilidad
    hoy = now.astimezone(TZ).date().isoformat()
    for f in sorted(en_venta.values(), key=lambda x: x["fecha"]):
        if f["fecha"] < hoy or not f["sesiones"]:
            continue
        conocidas[f["clave"]] = {"f": {k: f[k] for k in ("clave", "slug", "titulo", "fecha", "url_fecha")},
                                 "s": [dict(s, inicio=s["inicio"].isoformat()) for s in f["sesiones"]]}
        for s in f["sesiones"]:
            if s["inicio"] < now:
                continue
            k = f"{f['slug']}|{s['id']}"
            nueva = "open|" + k not in notified
            antes = cats.get(k)
            libres = None
            if nueva or toca(cache, "but|" + k, CADA_BUTACAS_MIN, now):
                libres = butacas_libres(s["compra"])
                cat = categoria(libres)
            else:
                cat = antes or "?"
            if nueva:
                notified.add("open|" + k)
                if cat == "agotado":
                    messages.append(f"🔴 <b>Agotado</b>\n\n{cabecera(f['titulo'], s['inicio'], s['hora'], s['desde'])}\n\n"
                                    f"Ya está agotado en la taquilla online. Te aviso si vuelven a quedar entradas.\n"
                                    f"🔗 {s['compra']}")
                else:
                    messages.append(aviso_venta(f, s, libres))
            elif cat != "?" and antes and cat != antes:
                if cat == "agotado":
                    messages.append(f"🔴 <b>Agotado</b>\n\n{cabecera(f['titulo'], s['inicio'], s['hora'], s['desde'])}\n\n"
                                    f"Te aviso si vuelven a quedar entradas.")
                elif antes == "agotado":
                    messages.append(aviso_venta(f, s, libres, "¡VUELVE A HABER ENTRADAS!"))
                elif cat == "pocas" and "pocas|" + k not in notified:
                    notified.add("pocas|" + k)
                    messages.append(aviso_venta(f, s, libres, "⚠️ ÚLTIMAS ENTRADAS"))
            if cat != "?":
                cats[k] = cat

    # Limpieza: funciones ya pasadas
    vivas = {f"{f['slug']}|{s['id']}" for f in en_venta.values() for s in f["sesiones"]}
    cats = {k: v for k, v in cats.items() if k in vivas}
    conocidas = {k: v for k, v in conocidas.items() if k in en_venta and en_venta[k]["fecha"] >= hoy}

    # 4) Cambios en la programación (lista de próximas funciones)
    actual = lista_programa(programa, ventas)
    msg_lista = None if first_run else cambios_lista(state, actual, now, f"Programación del {TEATRO}")

    if first_run:
        guardar_lista(state, actual)
        # Primera ejecución: no inundar con todo lo existente; mandar un resumen.
        messages = [build_status(programa, ventas, en_venta, now,
                                 intro="✅ <b>Bot de entradas del Teatre Principal de Castelló activado</b>\n"
                                       "Te avisaré cuando salgan entradas a la venta, con el enlace «Comprar».\n")]

    sent_ok = True
    for msg in messages:
        sent_ok &= send(msg, dry_run=dry_run)
        time.sleep(1)
    if msg_lista and enviar_largo(msg_lista, dry_run=dry_run):
        guardar_lista(state, actual)
        messages.append(msg_lista)

    for aviso_at, clave, v, slugs, propio in sorted(pendientes, key=lambda x: x[0]):
        falta = (aviso_at - datetime.now(timezone.utc)).total_seconds()
        if falta > 0 and not dry_run:
            time.sleep(falta)
        msg = aviso_previo(v, slugs, datetime.now(timezone.utc) if not dry_run else aviso_at, propio)
        if send(msg, dry_run=dry_run):
            notified.add(clave)
            messages.append(msg)

    if sent_ok or dry_run:
        state.update({
            "initialized": True,
            "notified": sorted(notified)[-3000:],
            "cats": cats,
            "programa": sorted(vistas)[-500:],
            "sesiones_conocidas": conocidas,
            "ya_antes": ya_antes,
        })
    state.pop("chat_ids", None)   # ya no se guardan destinatarios: el bot solo escribe al propietario
    hb = parse_iso(state.get("heartbeat"))
    if not hb or now - hb > timedelta(days=7):
        state["heartbeat"] = now.isoformat()   # actividad semanal para que GitHub no pare la tarea
    if not dry_run:
        save_json(STATE_FILE, state)
    save_json(CACHE_FILE, cache)
    log(f"{len(messages)} aviso(s) {'impresos' if dry_run else 'enviados'}")
    return messages


def build_status(programa, ventas, en_venta, now, intro=""):
    lines = [intro] if intro else []
    lines.append(f"📅 <b>Programación del {TEATRO}</b>\n")
    hoy = now.astimezone(TZ).date().isoformat()
    por_titulo = {}
    for f in en_venta.values():
        if f["fecha"] >= hoy:
            por_titulo.setdefault(limpio(f["titulo"]).upper(), []).append(f)
    for p in programa:
        lines.append(f"🎭 <b>{esc(p['titulo'])}</b> · {esc(p['fecha_txt'])}")
        funciones = por_titulo.pop(p["titulo"].upper(), [])
        if not funciones and p["compra"]:
            funciones = [f for f in en_venta.values() if f["url_fecha"] == p["compra"]]
        hay = False
        for f in sorted(funciones, key=lambda x: x["fecha"]):
            for s in f["sesiones"]:
                if s["inicio"] < now:
                    continue
                hay = True
                lib = butacas_libres(s["compra"])
                estado = ("🔴 agotado" if lib == 0 else f"✅ a la venta · {lib} libres" if lib is not None
                          else "✅ a la venta")
                lines.append(f"• {fmt_dt(s['inicio'])}: {estado}\n  🎟️ {s['compra']}")
        if not hay:
            ficha = [v for v in ventas if v["de"] == p["titulo"]]
            if ficha:
                lines.extend(linea_venta(v) for v in ficha)
            else:
                lines.append("• Aún no está a la venta online")
        lines.append("")
    return "\n".join(lines).strip()


# --------------------------------------------------------------------------- CLI

def get_chat_id():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        sys.exit("Define TELEGRAM_BOT_TOKEN primero.")
    r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=30).json()
    chats = {}
    for u in r.get("result", []):
        msg = u.get("message") or u.get("channel_post") or {}
        c = msg.get("chat") or {}
        if c:
            chats[c["id"]] = c.get("title") or c.get("first_name") or c.get("username")
    if not chats:
        print("No hay mensajes. Abre tu bot en Telegram, pulsa Iniciar / escribe 'hola' y vuelve a ejecutar.")
    for cid, name in chats.items():
        print(f"chat_id = {cid}   ({name})")


def status(dry_run=False):
    now = datetime.now(timezone.utc)
    programa, ventas, en_venta = recoger(now, {}, {}, forzar=True)
    return send(build_status(programa, ventas, en_venta, now), dry_run=dry_run)


def reenviar(dry_run=False):
    """Vuelve a mandar el aviso «¡YA A LA VENTA!» de la próxima función con butacas libres."""
    now = datetime.now(timezone.utc)
    programa = get_programa()
    candidatos = []
    for f in sorted(get_en_venta(programa).values(), key=lambda x: x["fecha"]):
        if f["fecha"] < now.astimezone(TZ).date().isoformat():
            continue
        for s in get_sesiones(f):
            if s["inicio"] > now:
                candidatos.append((f, s))
    for f, s in candidatos:
        libres = butacas_libres(s["compra"])
        if libres != 0:
            return send(aviso_venta(f, s, libres, extra="🔁 Reenvío del aviso para probar EntradasTeatro\n"),
                        dry_run=dry_run)
    if candidatos:
        f, s = candidatos[0]
        return send(aviso_venta(f, s, 0, extra="🔁 Reenvío del aviso para probar EntradasTeatro\n"), dry_run=dry_run)
    log("No hay ninguna función a la venta ahora mismo")
    return False


def main():
    p = argparse.ArgumentParser(description="Avisos de entradas del Teatre Principal de Castelló")
    p.add_argument("--dry-run", action="store_true", help="imprime los avisos en vez de enviarlos")
    p.add_argument("--loop", type=int, metavar="SEGUNDOS", help="repetir cada N segundos")
    p.add_argument("--test", action="store_true", help="enviar mensaje de prueba")
    p.add_argument("--get-chat-id", action="store_true", help="mostrar tu chat_id")
    p.add_argument("--status", action="store_true", help="enviar resumen de la programación")
    p.add_argument("--reenviar", action="store_true", help="volver a mandar el aviso «¡YA A LA VENTA!»")
    a = p.parse_args()

    if a.get_chat_id:
        return get_chat_id()
    if a.test:
        ok = send("👋 Prueba del bot de entradas del Teatre Principal de Castelló: ¡funciona!", dry_run=a.dry_run)
        sys.exit(0 if ok else 1)
    if a.status:
        sys.exit(0 if status(a.dry_run) else 1)
    if a.reenviar:
        sys.exit(0 if reenviar(a.dry_run) else 1)

    if a.loop:
        while True:
            try:
                check(dry_run=a.dry_run)
            except Exception as e:  # noqa: BLE001 - en bucle nunca nos paramos
                log("Error:", e)
            time.sleep(a.loop)
    else:
        check(dry_run=a.dry_run)


if __name__ == "__main__":
    main()

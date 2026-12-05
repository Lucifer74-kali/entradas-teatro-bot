// EntradasTeatro para Windows · vigilante de Telegram Web (ventana «Telegram» de la app).
// Mantiene abierto el chat del bot del teatro y, cuando llega el aviso «¡YA A LA VENTA!», «¡VUELVE A HABER
// ENTRADAS!» o «ÚLTIMAS ENTRADAS», pasa el enlace «Comprar» a la app. No lee otros chats.
(function () {
  if (window.__entradasTeatro) return;
  window.__entradasTeatro = true;
  const BOT = window.__teatroBot || "";                 // @usuario del bot (opcional, se pone en la app)
  const TITULO = /Teatro|Teatre/i;                      // nombre del chat del bot, p. ej. «EntradasTeatro Lucifer»
  const AVISO = /YA A LA VENTA|VUELVE A HABER ENTRADAS|[UÚ]LTIMAS ENTRADAS/i;
  const ENLACE = /https:\/\/taquilla\.ivc\.gva\.es\/[a-z]{2}\/(?:entradas\/|busqueda\?)[^\s<>"']+/i;
  const VALIDO_MS = 3 * 3600 * 1000;
  let ultimoMid = null, ultimoEstado = "", fueraDesde = 0;

  function enviar(m) { try { window.chrome.webview.postMessage(m); } catch (e) { /* aún cargando */ } }
  function estado(s) { if (s !== ultimoEstado) { ultimoEstado = s; enviar("tg:" + s); } }

  function chatAbierto() {
    const t = document.querySelector(".chat-info .peer-title, .top .peer-title");
    return !!(t && TITULO.test(t.textContent || ""));
  }

  function abrirChatBot() {
    const item = Array.prototype.find.call(document.querySelectorAll("#column-left a.chatlist-chat"),
      (a) => TITULO.test((a.querySelector(".peer-title") || {}).textContent || ""));
    if (item) item.click(); else if (BOT) location.hash = BOT;
  }

  function leerAviso(b) {
    const ts = parseInt(b.getAttribute("data-timestamp") || "0", 10) * 1000;
    if (!ts || Date.now() - ts > VALIDO_MS) return null;
    const msg = b.querySelector(".message") || b;
    const crudo = msg.innerText || "";
    const texto = crudo.replace(/\s+/g, " ");
    if (!AVISO.test(texto)) return null;
    let enlace = null;
    for (const a of msg.querySelectorAll("a[href]")) { const r = (a.href || "").match(ENLACE); if (r) { enlace = r[0]; break; } }
    if (!enlace) { const r = texto.match(ENLACE); enlace = r && r[0]; }
    if (!enlace) return null;
    const nom = crudo.match(/🎭\s*([^\n]+)/);
    const cuando = crudo.match(/📅\s*([^\n]+)/);
    return { enlace, ts, funcion: nom ? nom[1].trim() : "", cuando: cuando ? cuando[1].trim() : "",
             mid: b.getAttribute("data-peer-id") + ":" + b.getAttribute("data-mid") };
  }

  function revisar() {
    if (!document.querySelector("#column-left")) { estado("login"); return; }   // falta iniciar sesión (QR)
    if (!chatAbierto()) {
      estado("buscando");
      if (!fueraDesde) fueraDesde = Date.now();
      if (Date.now() - fueraDesde > 8000) { fueraDesde = Date.now(); abrirChatBot(); }
      return;
    }
    fueraDesde = 0;
    estado("ok");
    const bs = document.querySelectorAll(".bubble[data-mid][data-timestamp]");
    for (let i = bs.length - 1; i >= 0; i--) {
      const av = leerAviso(bs[i]);
      if (!av) continue;
      if (av.mid !== ultimoMid) { ultimoMid = av.mid; enviar("aviso:" + JSON.stringify(av)); }
      return;
    }
  }

  function arrancar() {
    new MutationObserver(() => { clearTimeout(revisar.t); revisar.t = setTimeout(revisar, 300); })
      .observe(document.documentElement, { childList: true, subtree: true });
    setInterval(revisar, 3000);
    revisar();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", arrancar); else arrancar();
})();

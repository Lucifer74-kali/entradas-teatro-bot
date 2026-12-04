// EntradasTeatro · automático de la taquilla online del IVC (taquilla.ivc.gva.es).
// Lo usan la app Android y la de Windows: se ejecuta cada ~300 ms en la página y devuelve en qué paso está.
// Pasos: rechaza las cookies no necesarias, entra en la sesión de la función y se para en el PLANO DE BUTACAS.
// Las butacas y el pago los eliges tú.
// Respuestas: cargando · siguiente · dia · agotado · sinventa · listo
(function (cfg) {
  var T = window.TEATRO || {};
  function visible(el) { return !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length)); }
  function txt(el) { return ((el && (el.innerText || el.textContent)) || "").replace(/\s+/g, " ").trim(); }

  if (document.readyState === "loading") return "cargando";

  // Cookies: solo las necesarias.
  var rech = document.querySelector('button[data-value="rechazar-todas"]');
  if (visible(rech)) { try { rech.click(); } catch (e) { } }

  // 1) Plano de butacas de la sesión
  var butacas = document.querySelectorAll(".butaca");
  if (butacas.length) {
    var libres = document.querySelectorAll(".butaca.seleccionable").length;
    if (!libres) return "agotado";
    if (!window.__teatroListo) {
      window.__teatroListo = true;
      try { (document.querySelector(".elija-butacas") || butacas[0]).scrollIntoView({ block: "start" }); } catch (e) { }
      if (T.listo) T.listo(libres);
    }
    return "listo";
  }

  // 2) Página de la fecha: botón «Siguiente» de la sesión (si hay varias sesiones ese día, la primera)
  var enlaces = document.querySelectorAll("a[href]");
  for (var i = 0; i < enlaces.length; i++) {
    var a = enlaces[i];
    if (/^(Siguiente|Següent)$/i.test(txt(a)) && /\/entradas\//.test(a.href)) {
      if (!window.__teatroSig) { window.__teatroSig = true; location.href = a.href; }
      return "siguiente";
    }
  }

  // 3) Calendario sin sesión elegida: primer día disponible
  var dia = document.querySelector("td.activo_dia, td.selecc_dia");
  if (dia && !window.__teatroDia) { window.__teatroDia = true; dia.click(); return "dia"; }

  // 4) Aún no se puede comprar (o la página no ha cargado bien): la app recarga
  return "sinventa";
})

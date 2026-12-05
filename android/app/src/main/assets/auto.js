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

  // 0) Aviso previo («¡YA A LA VENTA!» 1 hora antes): búsqueda de funciones del Teatre Principal con
  //    #ya=función1.función2… (las que ya estaban a la venta). Se espera recargando y, en cuanto aparece una
  //    función que no está en la lista, se entra en ella (la de fecha más próxima) y se sigue hasta el plano.
  var ya = (location.hash.match(/[#&]ya=([^&]*)/) || [])[1];
  if (ya !== undefined && /\/busqueda/.test(location.pathname)) {
    var conocidas = ya ? decodeURIComponent(ya).split(".") : [];
    var bloques = document.querySelectorAll("div[data-fecha]"), nuevas = [];
    for (var j = 0; j < bloques.length; j++) {
      if (!/PRINCIPAL\s+DE\s+CASTELL/i.test(txt(bloques[j]))) continue;
      var ens = bloques[j].querySelectorAll('a[href*="/entradas/"]');
      for (var k = 0; k < ens.length; k++) {
        var mm = ens[k].href.match(/\/entradas\/(?:numeradas\/)?([^\/?#]+)\/(\d{4}-\d{2}-\d{2})/);
        if (mm && conocidas.indexOf(mm[1]) < 0) { nuevas.push({ f: mm[2], href: ens[k].href }); break; }
      }
    }
    if (nuevas.length) {
      nuevas.sort(function (a, b) { return a.f < b.f ? -1 : a.f > b.f ? 1 : 0; });
      if (!window.__teatroNueva) { window.__teatroNueva = true; location.href = nuevas[0].href; }
      return "siguiente";
    }
    return "sinventa";  // aún no ha salido: la app recarga
  }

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

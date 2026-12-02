/* Estadísticas anónimas de oposición.com
   Sin cookies, sin guardar nada en el navegador y sin identificadores:
   solo se cuenta qué página se ve o qué se pulsa, el dominio de procedencia
   y el tipo de dispositivo. No se registra la IP. */
(function () {
  "use strict";
  var URL_RPC = "https://mzmoxmghedaejybsylcy.supabase.co/rest/v1/rpc/oposicion_evento";
  var CLAVE = "sb_publishable_ocWt34XzDC2vkUI0StcIzA_GZNbkkpL";
  var h = location.hostname;
  if (!/(^|\.)xn--oposicin-13a\.com$|oposición\.com$/.test(h)) return; // solo en la web real

  function dispositivo() {
    var w = Math.min(screen.width || innerWidth, innerWidth || 9999);
    if (w < 700) return "movil";
    if (w < 1100 && matchMedia("(pointer: coarse)").matches) return "tableta";
    return "ordenador";
  }
  function enviar(tipo, cuerpo, extra) {
    try {
      fetch(URL_RPC, {
        method: "POST", keepalive: true,
        headers: { "Content-Type": "application/json", apikey: CLAVE },
        body: JSON.stringify({ p_tipo: tipo, p_cuerpo: cuerpo || null, p_pagina: location.pathname, p_origen: extra || null, p_dispositivo: dispositivo() })
      }).catch(function () {});
    } catch (e) { /* nada */ }
  }
  window.oposicionMedir = enviar;

  // Visita
  var origen = "";
  try {
    if (document.referrer) {
      var r = new URL(document.referrer).hostname.replace(/^www\./, "");
      origen = r === h.replace(/^www\./, "") ? "interno" : r;
    }
  } catch (e) { origen = ""; }
  if (/[?&]utm_source=telegram|t\.me/.test(location.search + " " + origen)) origen = "t.me";
  enviar("vista", null, origen);

  // Clics
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest("a, button");
    if (!a) return;
    var href = a.getAttribute("href") || "";
    var ficha = a.closest(".ficha");
    if (/amazon\.[a-z.]+\/dp\/B0HT6R97CM|psicotecnicosdesdecero\.com/.test(href) || (ficha && ficha.classList.contains("ficha--anuncio") && href === "#libro")) {
      var donde = a.closest(".ficha--anuncio") ? "anuncio-listado" : a.closest("#libro") ? "seccion-libro" : a.closest(".psico") ? "pagina-cuerpo" : a.closest(".menu") ? "menu" : "otro";
      enviar("clic_libro", donde);
    } else if (/preparatejusticia\.com/.test(href)) {
      enviar("clic_academia", a.closest(".ficha") ? "ficha" : "pagina");
    } else if (/t\.me\//.test(href)) {
      enviar("clic_telegram");
    } else if (a.classList.contains("ficha__boe-link") || (ficha && /\.pdf|\/pdf/i.test(href))) {
      (ficha && ficha.dataset.cats ? ficha.dataset.cats.split(",") : ["?"]).forEach(function (c) { enviar("clic_boletin", c); });
    } else if (a.classList.contains("cuerpo") && a.dataset.cuerpo) {
      enviar("clic_cuerpo", a.dataset.cuerpo);
    } else if (a.classList.contains("ficha__compartir")) {
      enviar("compartir", ficha && ficha.dataset.cats ? ficha.dataset.cats.split(",")[0] : null);
    } else if (a.closest("#calendario") || a.classList.contains("cierres__ics")) {
      enviar("calendario");
    } else if (a.classList.contains("chip") && a.dataset.cat) {
      setTimeout(function () { if (a.getAttribute("aria-pressed") === "true") enviar("filtro_cuerpo", a.dataset.cat); }, 0);
    }
  }, true);

  // Filtro por cuerpo (desplegable del buscador)
  document.addEventListener("change", function (ev) {
    var t = ev.target;
    if (t && t.id === "f-cuerpo" && t.value && t.value !== "__varios") enviar("filtro_cuerpo", t.value);
  }, true);
})();

(() => {
  "use strict";
  const CFG = window.OPOSICION_CONFIG || {};
  // En el móvil, menos de golpe: lo que hay debajo (cuerpos, avisos, libro) tiene que quedar a mano
  const POR_PAGINA = window.matchMedia("(max-width: 760px)").matches ? 12 : 30;

  const CATEGORIAS = {
    "policia-local": { nombre: "Policía Local", icono: "🚓" },
    "policia-nacional": { nombre: "Policía Nacional", icono: "🛡️" },
    "guardia-civil": { nombre: "Guardia Civil", icono: "🟢" },
    "policia-autonomica": { nombre: "Policía autonómica", icono: "🚔" },
    "bomberos": { nombre: "Bomberos", icono: "🚒" },
    "fuerzas-armadas": { nombre: "Fuerzas Armadas", icono: "🎖️" },
    "prisiones": { nombre: "Prisiones", icono: "🔐" },
    "vigilancia-aduanera": { nombre: "Vigilancia Aduanera", icono: "⚓" },
    "forestales": { nombre: "Agentes forestales", icono: "🌲" },
    "emergencias": { nombre: "Emergencias y movilidad", icono: "🚨" },
    "justicia": { nombre: "Justicia", icono: "⚖️" }
  };
  // Otras palabras con las que la gente busca cada cuerpo
  const ALIAS = {
    "policia-local": "municipal guardia urbana", "policia-nacional": "cnp cuerpo escala basica ejecutiva",
    "guardia-civil": "cabos guardias benemerita", "policia-autonomica": "mossos esquadra mosso ertzaintza ertzaina foral canaria",
    "bomberos": "bombera incendios", "fuerzas-armadas": "ejercito militar soldado tropa marineria armada",
    "prisiones": "funcionario instituciones penitenciarias ayudante carcel", "vigilancia-aduanera": "sva aduanas agente",
    "forestales": "medioambiental rural guarda", "emergencias": "112 proteccion civil socorrista",
    "justicia": "auxilio judicial tramitacion gestion procesal administrativa juzgado funcionario"
  };
  const TURNOS = { libre: "Turno libre", promocion: "Promoción interna" };
  const CCAA = ["Andalucía", "Aragón", "Canarias", "Cantabria", "Castilla y León", "Castilla-La Mancha", "Cataluña",
    "Ceuta", "Comunidad de Madrid", "Comunidad Foral de Navarra", "Comunitat Valenciana", "Extremadura", "Galicia",
    "Illes Balears", "La Rioja", "Melilla", "País Vasco", "Principado de Asturias", "Región de Murcia"];

  const $ = (s, el = document) => el.querySelector(s);
  const el = {
    q: $("#q"), cuerpo: $("#f-cuerpo"), estados: $("#f-estado"), ccaa: $("#f-ccaa"),
    fecha: $("#f-fecha"), turno: $("#f-turno"), orden: $("#f-orden"), buscar: $("#buscar"),
    toggleMas: $("#toggle-mas"), toggleTexto: $("#toggle-mas-texto"), masFiltros: $("#mas-filtros"), nMas: $("#n-mas"),
    limpiarFiltros: $("#limpiar-filtros"), activos: $("#activos"),
    lista: $("#resultados"), mas: $("#mas"), contador: $("#contador"), tpl: $("#tpl-ficha")
  };
  const filtro = { id: "", estado: "", dias: "" };  // estado vacío: abiertas y por abrir

  let datos = [];
  let ultimas = {};
  let filtradas = [];
  let mostradas = 0;
  const catsActivas = new Set();

  // ---------- utilidades ----------
  const norm = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const hoy = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
  const fechaLocal = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); };
  const fmt = (iso) => fechaLocal(iso).toLocaleDateString("es-ES", { day: "numeric", month: "short", year: "numeric" });
  const diasHasta = (iso) => Math.round((fechaLocal(iso) - hoy()) / 86400000);


  const plazasDe = (c) => c.plazas || 0;
  // Con un turno elegido, las plazas de ese turno: sumar las demás engaña
  const plazasTurno = (c, v) => (c.reparto && c.reparto[v]) || (Object.keys(c.turno || {}).length > 1 && v !== "todos" ? 0 : plazasDe(c));
  const fmtCorta = (iso) => fechaLocal(iso).toLocaleDateString("es-ES", { day: "numeric", month: "short" });

  function pintarCierres() {
    const cuerpo = (window.OPOSICION_PRESET || {}).cuerpo;
    const prox = datos.filter((c) => paraLibre(c) && c._estado.clave === "abierta" && (!cuerpo || c.categorias.includes(cuerpo))).sort((a, b) => a.plazo.fin.localeCompare(b.plazo.fin)).slice(0, 10);
    const cont = $("#cierres"); const lista = $("#cierres-lista");
    if (!cont || !prox.length) return;
    lista.innerHTML = "";
    for (const c of prox) {
      const a = document.createElement("a");
      a.className = "cierre" + (c._estado.pronto ? " cierre--pronto" : "");
      a.href = c.url; a.target = "_blank"; a.rel = "noopener";
      const n = c._estado.n;
      a.innerHTML = `<span class="cierre__fecha"></span><span class="cierre__org"></span><span class="cierre__meta"></span>`;
      a.querySelector(".cierre__fecha").textContent = n === 0 ? "Hoy" : n === 1 ? "Mañana" : fmtCorta(c.plazo.fin);
      a.querySelector(".cierre__org").textContent = c.organismo;
      const p = plazasTurno(c, "libre");
      a.querySelector(".cierre__meta").textContent = `${c.categorias.map((k) => CATEGORIAS[k]?.icono || "").join(" ")} ${p ? p + (p === 1 ? " plaza" : " plazas") : (CATEGORIAS[c.categorias[0]]?.nombre || "")}`;
      lista.appendChild(a);
    }
    cont.hidden = false;
  }

  // ---------- compartir ----------
  async function copiar(texto) {
    try { await navigator.clipboard.writeText(texto); return true; } catch { /* sigue */ }
    const t = document.createElement("textarea");
    t.value = texto; t.setAttribute("readonly", ""); t.style.position = "fixed"; t.style.opacity = "0";
    document.body.appendChild(t); t.select();
    let ok = false; try { ok = document.execCommand("copy"); } catch { ok = false; }
    t.remove(); return ok;
  }
  function aviso(msg) {
    let a = document.getElementById("aviso-flotante");
    if (!a) { a = document.createElement("div"); a.id = "aviso-flotante"; a.className = "aviso-flotante"; a.setAttribute("role", "status"); document.body.appendChild(a); }
    a.textContent = msg; a.classList.add("visible");
    clearTimeout(a._t); a._t = setTimeout(() => a.classList.remove("visible"), 2200);
  }
  function cerrarCompartir() { document.querySelectorAll(".compartir-menu").forEach((m) => m.remove()); }
  async function abrirCompartir(boton, c) {
    const texto = `${c.organismo}: ${c.resumen || "convocatoria"}${c.plazo ? ` · plazo hasta el ${fmt(c.plazo.fin)} (estimado)` : ""}`;
    const url = `${location.origin}/#id=${encodeURIComponent(c.id)}`;
    const completo = `${texto}\n${url}\nVía oposición.com`;
    // En móvil, la hoja nativa de compartir
    if (navigator.share && matchMedia("(pointer: coarse)").matches) {
      try { await navigator.share({ title: "oposición.com", text: texto, url }); return; } catch (e) { if (e && e.name === "AbortError") return; }
    }
    if (boton.nextElementSibling && boton.nextElementSibling.classList.contains("compartir-menu")) { cerrarCompartir(); return; }
    cerrarCompartir();
    const enc = encodeURIComponent;
    const menu = document.createElement("div");
    menu.className = "compartir-menu"; menu.setAttribute("role", "menu");
    const opciones = [
      ["🔗 Copiar enlace", async () => { aviso((await copiar(completo)) ? "Enlace copiado" : "No se ha podido copiar"); }],
      ["💬 WhatsApp", `https://wa.me/?text=${enc(completo)}`],
      ["✈️ Telegram", `https://t.me/share/url?url=${enc(url)}&text=${enc(texto + " · vía oposición.com")}`],
      ["𝕏 X (Twitter)", `https://twitter.com/intent/tweet?text=${enc(texto + " · vía oposición.com")}&url=${enc(url)}`],
      ["✉️ Correo", `mailto:?subject=${enc("Convocatoria: " + c.organismo)}&body=${enc(completo)}`],
    ];
    for (const [etq, acc] of opciones) {
      const el = typeof acc === "string" ? document.createElement("a") : document.createElement("button");
      el.className = "compartir-menu__op"; el.setAttribute("role", "menuitem"); el.textContent = etq;
      if (typeof acc === "string") { el.href = acc; el.target = "_blank"; el.rel = "noopener"; el.addEventListener("click", cerrarCompartir); }
      else { el.type = "button"; el.addEventListener("click", async () => { await acc(); cerrarCompartir(); }); }
      menu.appendChild(el);
    }
    boton.insertAdjacentElement("afterend", menu);
    menu.querySelector(".compartir-menu__op").focus();
  }
  document.addEventListener("click", (e) => { if (!e.target.closest(".compartir-menu, .ficha__compartir")) cerrarCompartir(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") cerrarCompartir(); });

  function estadoDe(c) {
    if (c.pendiente) return { clave: "porabrir", texto: c.local ? "Bases publicadas · plazo por abrir" : "Plazo: mira las bases" };
    if (!c.plazo) return { clave: "sinplazo", texto: "" };
    const n = diasHasta(c.plazo.fin);
    if (n < 0) return { clave: "cerrada", texto: "Plazo vencido", n };
    if (n === 0) return { clave: "abierta", pronto: true, texto: "Último día (estimado)", n };
    if (n <= 5) return { clave: "abierta", pronto: true, texto: `Cierra en ${n} día${n === 1 ? "" : "s"}`, n };
    return { clave: "abierta", texto: `Abierta · quedan ${n} días`, n };
  }

  // ---------- estado en la URL ----------
  function leerHash() {
    const p = new URLSearchParams(location.hash.slice(1));
    el.q.value = p.get("q") || "";
    filtro.estado = p.get("estado") || "";
    filtro.id = p.get("id") || "";
    el.ccaa.value = p.get("ccaa") || "";
    filtro.dias = p.get("dias") || "";
    el.turno.value = ["promocion", "todos"].includes(p.get("turno")) ? p.get("turno") : "libre";
    el.orden.value = p.get("orden") || "recientes";
    catsActivas.clear();
    (p.get("cuerpo") || "").split(",").filter(Boolean).forEach((c) => { if (CATEGORIAS[c]) catsActivas.add(c); });
    if (!location.hash.includes("=") && window.OPOSICION_PRESET && window.OPOSICION_PRESET.cuerpo) catsActivas.add(window.OPOSICION_PRESET.cuerpo);
  }
  function escribirHash() {
    const p = new URLSearchParams();
    if (filtro.id) p.set("id", filtro.id);
    if (el.q.value.trim()) p.set("q", el.q.value.trim());
    if (catsActivas.size) p.set("cuerpo", [...catsActivas].join(","));
    if (filtro.estado) p.set("estado", filtro.estado);
    if (el.ccaa.value) p.set("ccaa", el.ccaa.value);
    if (filtro.dias) p.set("dias", filtro.dias);
    if (el.turno.value !== "libre") p.set("turno", el.turno.value);
    if (el.orden.value !== "recientes") p.set("orden", el.orden.value);
    const h = p.toString();
    history.replaceState(null, "", location.pathname + location.search + (h ? "#" + h : ""));
  }

  // ---------- filtros ----------
  // Palabras de la búsqueda: sin artículos ni preposiciones y en singular, para que
  // «bomberos de Alicante» o «agentes» encuentren lo mismo que «bombero» o «agente».
  const VACIAS = new Set("a al con de del e el en la las lo los o para por u y oposicion oposiciones convocatoria convocatorias plaza plazas".split(" "));
  const simplificar = (s) => norm(s).replace(/[^a-z0-9]+/g, " ").trim();
  const palabras = (s) => simplificar(s).split(" ").filter((t) => t && !VACIAS.has(t)).map((t) => (t.length > 4 ? t.replace(/s$/, "") : t));

  function pintarCuerpos() {
    for (const [clave, c] of Object.entries(CATEGORIAS)) el.cuerpo.add(new Option(c.nombre, clave));
  }
  function sincronizarCuerpo() {
    // El desplegable elige un cuerpo; un enlace antiguo con varios se respeta y se muestra como «Varios».
    const viejo = el.cuerpo.querySelector('option[value="__varios"]');
    if (viejo) viejo.remove();
    if (catsActivas.size > 1) { el.cuerpo.add(new Option("Varios cuerpos", "__varios")); el.cuerpo.value = "__varios"; }
    else el.cuerpo.value = catsActivas.size ? [...catsActivas][0] : "";
  }

  const pasaEstado = (e, v) => {
    switch (v) {
      case "abierta": return e.clave === "abierta";
      case "pronto": return !!e.pronto;
      case "cerrada": return e.clave === "cerrada";
      case "sinplazo": return e.clave === "sinplazo" || e.clave === "porabrir";
      case "todas": return true;
      default: return e.clave === "abierta" || e.clave === "porabrir";
    }
  };

  const turnoConocido = (c) => Object.keys(c.turno || {}).some((k) => TURNOS[k]);

  // Quien aún no trabaja ahí solo puede presentarse por turno libre: es lo que se enseña de entrada.
  // Si el boletín no dice el turno, se enseña también («Turno: ver bases»).
  const pasaTurno = (c, v) => v === "todos" || !turnoConocido(c) || v in c.turno;
  const paraLibre = (c) => pasaTurno(c, "libre");

  // Filtra con todo salvo la dimensión indicada (para que los contadores enseñen qué pasaría al pulsar)
  function filtrar(excepto, estado = filtro.estado, turno = el.turno.value) {
    const q = palabras(el.q.value);
    const lim = filtro.dias ? new Date(hoy() - Number(filtro.dias) * 86400000) : null;
    if (filtro.id) return datos.filter((c) => c.id === filtro.id);
    return datos.filter((c) => {
      if (c.sustituida) return false;  // ya está el anuncio del BOE
      if (excepto !== "cat" && catsActivas.size && !c.categorias.some((x) => catsActivas.has(x))) return false;
      if (!pasaTurno(c, turno)) return false;
      if (el.ccaa.value && c.ccaa !== el.ccaa.value && c.ambito !== "Estatal") return false;
      if (lim && fechaLocal(c.fecha) < lim) return false;
      if (excepto !== "estado" && !pasaEstado(c._estado, estado)) return false;
      return q.every((t) => c._texto.includes(" " + t));
    });
  }

  function pintarControles() {
    // Plazo, con cuántas quedarían al elegir cada opción
    const base = filtrar("estado");
    el.estados.querySelectorAll(".opcion").forEach((b) => {
      const v = b.dataset.estado;
      b.setAttribute("aria-checked", v === filtro.estado ? "true" : "false");
      b.querySelector(".opcion__n").textContent = base.filter((c) => pasaEstado(c._estado, v)).length;
    });
    // Desplegable de cuerpo con el número de convocatorias de cada uno
    const cuenta = {};
    for (const c of filtrar("cat")) for (const k of c.categorias) cuenta[k] = (cuenta[k] || 0) + 1;
    [...el.cuerpo.options].forEach((o) => {
      if (!CATEGORIAS[o.value]) return;
      const n = cuenta[o.value] || 0;
      o.textContent = `${CATEGORIAS[o.value].nombre} (${n})`;
    });
    sincronizarCuerpo();
    el.fecha.querySelectorAll(".opcion").forEach((b) => b.setAttribute("aria-checked", b.dataset.dias === filtro.dias ? "true" : "false"));
    // Número de filtros activos del panel
    const nMas = [filtro.estado, filtro.dias].filter(Boolean).length;
    el.nMas.hidden = !nMas; el.nMas.textContent = nMas;
    pintarActivos();
  }

  function pintarActivos() {
    const pills = [];
    const add = (texto, quitar) => pills.push({ texto, quitar });
    if (filtro.id) add("Convocatoria enlazada", () => { filtro.id = ""; });
    if (el.q.value.trim()) add(`«${el.q.value.trim()}»`, () => { el.q.value = ""; });
    const etqEstado = { abierta: "Plazo abierto", pronto: "Cierran pronto", cerrada: "Vencidas", sinplazo: "Sin plazo", todas: "También vencidas" };
    if (etqEstado[filtro.estado]) add(etqEstado[filtro.estado], () => { filtro.estado = ""; });
    for (const k of catsActivas) add(`${CATEGORIAS[k].icono} ${CATEGORIAS[k].nombre}`, () => catsActivas.delete(k));
    if (el.ccaa.value) add(el.ccaa.value, () => { el.ccaa.value = ""; });
    if (filtro.dias) add(`Últimos ${filtro.dias} días`, () => { filtro.dias = ""; });
    if (el.turno.value === "promocion") add(TURNOS.promocion, () => { el.turno.value = "libre"; });
    el.activos.innerHTML = "";
    for (const p of pills) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "activo"; b.setAttribute("aria-label", `Quitar filtro ${p.texto}`);
      b.innerHTML = `<span></span><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`;
      b.firstChild.textContent = p.texto;
      b.addEventListener("click", () => { p.quitar(); aplicar(); });
      el.activos.appendChild(b);
    }
    if (pills.length > 1 || filtro.id) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "enlace activos__limpiar"; b.textContent = filtro.id ? "Ver todas las convocatorias" : "Quitar todos";
      b.addEventListener("click", limpiar);
      el.activos.appendChild(b);
    }
  }

  function limpiar() {
    el.q.value = ""; el.ccaa.value = ""; el.orden.value = "recientes";
    filtro.estado = ""; filtro.dias = ""; el.turno.value = "libre"; filtro.id = ""; catsActivas.clear();
    aplicar();
  }

  function aplicar() {
    filtradas = filtrar();
    if (el.orden.value === "cierre") {
      filtradas.sort((a, b) => {
        const fa = a._estado.clave === "abierta" ? a.plazo.fin : "9999";
        const fb = b._estado.clave === "abierta" ? b.plazo.fin : "9999";
        return fa.localeCompare(fb) || b.fecha.localeCompare(a.fecha);
      });
    }
    // Primero las que dicen el turno elegido; al final, las que no lo dicen
    if (!filtro.id && el.turno.value !== "todos") filtradas.sort((a, b) => turnoConocido(b) - turnoConocido(a));
    pintarControles();
    escribirHash();
    el.lista.classList.remove("resultados--entra");
    void el.lista.offsetWidth;
    el.lista.classList.add("resultados--entra");
    el.lista.innerHTML = "";
    mostradas = 0;
    pintarMas();
  }

  // ---------- fichas ----------
  function ficha(c) {
    const n = el.tpl.content.firstElementChild.cloneNode(true);
    const e = c._estado;
    const etq = n.querySelector(".ficha__etiquetas");
    for (const k of c.categorias) {
      const s = document.createElement("span");
      s.className = `etq etq--cat etq--${k}`;
      s.textContent = `${CATEGORIAS[k]?.icono || ""} ${CATEGORIAS[k]?.nombre || k}`;
      etq.appendChild(s);
    }
    const turnos = Object.keys(c.turno || {});
    for (const k of turnos) {
      if (!TURNOS[k]) continue;
      const t = document.createElement("span");
      t.className = `etq etq--tipo etq--turno-${k}`;
      const nt = turnos.length > 1 && c.reparto && c.reparto[k];
      t.textContent = TURNOS[k] + (nt ? `: ${nt}` : "");
      etq.appendChild(t);
    }
    if (!turnoConocido(c)) {
      const t = document.createElement("span");
      t.className = "etq etq--tipo"; t.textContent = "Turno: ver bases";
      etq.appendChild(t);
    }
    if (e.texto) {
      const s = document.createElement("span");
      s.className = `etq etq--estado etq--${e.pronto ? "pronto" : e.clave}`;
      s.textContent = e.texto;
      etq.appendChild(s);
    }
    if (diasHasta(c.fecha) >= -3) {
      const s = document.createElement("span");
      s.className = "etq etq--nueva";
      s.textContent = "Nueva";
      etq.appendChild(s);
    }

    n.querySelector(".ficha__titulo").textContent = c.organismo;
    const vt = el.turno.value;
    const varios = turnos.length > 1;
    const suyas = varios && vt in c.turno ? plazasTurno(c, vt) : 0;
    const np = suyas || plazasDe(c);
    if (np) {
      const b = document.createElement("span");
      b.className = "ficha__plazas";
      b.innerHTML = `<strong>${np}</strong> ${np === 1 ? "plaza" : "plazas"}${!varios ? "" : suyas ? (vt === "libre" ? (np === 1 ? " libre" : " libres") : " de promoción") : " en total"}`;
      n.querySelector(".ficha__cabeza").appendChild(b);
    }
    const lugar = [c.provincia, c.ccaa && c.ccaa !== c.provincia ? c.ccaa : "", c.ambito === "Estatal" ? "Ámbito estatal" : ""].filter(Boolean).join(" · ");
    n.querySelector(".ficha__lugar").textContent = lugar;
    const res = n.querySelector(".ficha__resumen");
    if (c.resumen) res.textContent = c.resumen; else res.remove();

    const dl = n.querySelector(".ficha__datos");
    const add = (k, v) => { if (!v) return; const dt = document.createElement("dt"); dt.textContent = k; const dd = document.createElement("dd"); dd.textContent = v; dl.append(dt, dd); };
    add("Publicado", `${fmt(c.fecha)} · ${c.boletin}`);
    if (c.plazo) add("Plazo", `${c.plazo.dias} días ${c.plazo.tipo === "habiles" ? "hábiles" : "naturales"} · hasta el ${fmt(c.plazo.fin)} (estimado)`);
    else if (c.pendiente) add("Plazo", c.local ? "Aún no hemos visto el anuncio que lo abre. Suele salir en el BOE; confírmalo en las bases" : "Consulta el plazo en el boletín");
    if (c.cambio) {
      add("Cambios", `El ${fmt(c.cambio.fecha)} salió una corrección o un cambio en las bases, que puede afectar al plazo. `);
      const a = document.createElement("a");
      a.href = c.cambio.url; a.target = "_blank"; a.rel = "noopener"; a.textContent = `Ver en el ${c.cambio.boletin}`;
      dl.lastElementChild.append(a);
    }
    if (c.bases) add("Bases", c.bases.replace(/^Bases de la convocatoria en:\s*/i, "").replace(/\s+/g, " "));
    n.querySelector(".ficha__boe").textContent = `${c.titulo} (${c.id})`;

    n.querySelector(".ficha__boe-link").href = c.url;
    n.querySelector(".ficha__boe-link").textContent = `Ver en el ${c.boletin || "BOE"}`;

    n.dataset.cats = c.categorias.join(",");
    if (c.categorias.includes("justicia")) {
      const ac = document.createElement("a");
      ac.className = "ficha__academia"; ac.href = "https://preparatejusticia.com/"; ac.target = "_blank"; ac.rel = "noopener sponsored";
      ac.innerHTML = `<span class="ficha__academia-etq">Academia recomendada · Publicidad</span><strong>Prepárate Justicia</strong><span>Preparación de las oposiciones de Justicia →</span>`;
      n.querySelector(".ficha__acciones").before(ac);
    }
    n.querySelector(".ficha__compartir").addEventListener("click", (ev) => abrirCompartir(ev.currentTarget, c));
    return n;
  }

  function anuncio() {
    const li = document.createElement("li");
    li.className = "ficha ficha--anuncio"; li.setAttribute("aria-label", "Publicidad");
    li.innerHTML = `<a class="anuncio__foto" href="https://www.amazon.es/dp/B0HT6R97CM" target="_blank" rel="noopener sponsored"><img src="https://psicotecnicosdesdecero.com/assets/portada-ed2027.webp" alt="Cubierta del libro de psicotécnicos" loading="lazy"></a>
      <div class="anuncio__texto"><p class="publi">Publicidad</p><p class="portada__antetitulo">Prepara el psicotécnico</p>
      <h3>Oposiciones Psicotécnicos. De cero a nivel examen… y más allá</h3>
      <p>Muchas de estas oposiciones tienen prueba psicotécnica. Empieza desde cero, con explicaciones paso a paso.</p>
      <div class="ficha__acciones"><a class="boton boton--peq" href="https://www.amazon.es/dp/B0HT6R97CM" target="_blank" rel="noopener sponsored">Ver en Amazon</a>
      <a class="enlace" href="https://psicotecnicosdesdecero.com/simulacro" target="_blank" rel="noopener">Simulacro gratis</a></div></div>`;
    return li;
  }

  // Cuántas quedan fuera por ser solo de promoción interna
  const soloPromo = () => (el.turno.value === "libre" && !filtro.id ? filtrar(null, filtro.estado, "todos").length - filtradas.length : 0);

  function pintarVacio() {
    const li = document.createElement("li");
    li.className = "vacio";
    const p = (html) => { const x = document.createElement("p"); x.innerHTML = html; li.appendChild(x); return x; };
    const boton = (texto, alPulsar) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "boton boton--peq"; b.textContent = texto;
      b.addEventListener("click", alPulsar); li.appendChild(b);
    };
    el.lista.innerHTML = "";
    el.lista.appendChild(li);
    if (!datos.length) { p("<strong>No se han podido cargar las convocatorias.</strong>"); p("Recarga la página o prueba dentro de unos minutos."); return; }
    if (filtro.id) {
      p("<strong>Esta convocatoria ya no está en el buscador.</strong>");
      boton("Ver todas las convocatorias", limpiar); return;
    }
    const q = palabras(el.q.value);
    // «guardia civil» escrito a mano vale lo mismo que elegir el cuerpo en la lista
    const escrito = !q.length ? "" : Object.keys(CATEGORIAS).find((k) => {
      const t = " " + simplificar(`${CATEGORIAS[k].nombre} ${ALIAS[k]}`);
      return q.every((x) => t.includes(" " + x));
    }) || "";
    const cuerpo = catsActivas.size === 1 ? [...catsActivas][0] : catsActivas.size ? "" : escrito;
    const soloCuerpo = cuerpo && (!q.length || escrito === cuerpo) && !el.ccaa.value && !filtro.dias && el.turno.value !== "promocion";
    p(`<strong>${soloCuerpo ? `Ahora mismo no hay ninguna de ${CATEGORIAS[cuerpo].nombre} con el plazo abierto${soloPromo() ? " por turno libre" : ""}.` : "No hay ninguna abierta con esta búsqueda."}</strong>`);
    const u = ultimas[cuerpo];
    const enSuPagina = cuerpo && (window.OPOSICION_PRESET || {}).cuerpo === cuerpo;  // ahí ya sale en la portada
    if (u && soloCuerpo && !enSuPagina) {
      const x = p(""); x.textContent = u.texto + " ";
      const a = document.createElement("a");
      a.href = u.url; a.target = "_blank"; a.rel = "noopener"; a.textContent = "Ver la fuente oficial";
      x.appendChild(a);
    }
    const vencidas = filtro.estado === "cerrada" || filtro.estado === "todas" ? 0 : filtrar(null, "cerrada").length;
    p('Si te apuntas al <a href="https://t.me/oposicioncom" target="_blank" rel="noopener">canal de Telegram</a>, verás las nuevas de lunes a viernes.');
    if (vencidas) boton(vencidas === 1 ? "Ver una con el plazo vencido" : `Ver ${vencidas} con el plazo vencido`, () => { filtro.estado = "cerrada"; aplicar(); });
    else boton(soloCuerpo ? "Ver las de todos los cuerpos" : "Quitar los filtros", limpiar);
  }

  function pintarFallos(fallos) {
    const x = $("#fallos");
    if (!x || !fallos.length) return;
    const lista = fallos.map((f) => `${f.boletin} (${f.ccaa})${f.desde ? `, desde el ${fmt(f.desde)}` : ""}`).join("; ");
    x.textContent = `Ahora mismo no podemos leer estos boletines: ${lista}. Las convocatorias de esas comunidades que salen en el BOE sí aparecen.`;
    x.hidden = false;
  }

  function pintarMas() {
    const frag = document.createDocumentFragment();
    const fin = Math.min(filtradas.length, mostradas + POR_PAGINA);
    const separar = !filtro.id && el.turno.value !== "todos";
    for (let i = mostradas; i < fin; i++) {
      if (separar && !turnoConocido(filtradas[i]) && (i === 0 || turnoConocido(filtradas[i - 1]))) {
        const h = document.createElement("li");
        h.className = "separador";
        h.innerHTML = "<strong>El anuncio no dice el turno</strong> Compruébalo en las bases antes de presentarte.";
        frag.appendChild(h);
      }
      frag.appendChild(ficha(filtradas[i]));
      if (CFG.anuncioCada && (i + 1) % CFG.anuncioCada === 0 && i + 1 < filtradas.length) frag.appendChild(anuncio());
    }
    mostradas = fin;
    el.lista.appendChild(frag);
    el.mas.hidden = mostradas >= filtradas.length;
    if (!filtradas.length) pintarVacio();
    el.contador.innerHTML = `<strong>${filtradas.length.toLocaleString("es-ES")}</strong> ${filtradas.length === 1 ? "convocatoria" : "convocatorias"}`;
    const nAb = filtradas.filter((c) => c._estado.clave === "abierta").length;
    if (nAb && nAb < filtradas.length) el.contador.append(`, ${nAb} con el plazo abierto`);
    const np = soloPromo();
    if (np) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "enlace"; b.textContent = `Ver ${np} más de promoción interna`;
      b.addEventListener("click", () => { el.turno.value = "todos"; aplicar(); });
      el.contador.append(" ", b);
    }
  }

  // ---------- cifras ----------
  function cifras(meta) {
    const poner = (sel, v) => { const x = $(sel); if (x) x.textContent = v; };
    const abiertasL = datos.filter((c) => c._estado.clave === "abierta");
    poner("#c-abiertas", abiertasL.length.toLocaleString("es-ES"));
    poner("#c-libre", abiertasL.filter((c) => c.turno && "libre" in c.turno).length.toLocaleString("es-ES"));
    poner("#c-total", abiertasL.reduce((s, c) => s + plazasDe(c), 0).toLocaleString("es-ES"));
    document.querySelectorAll(".cuerpo[data-cuerpo]").forEach((a) => {
      const k = a.dataset.cuerpo;
      const n = abiertasL.filter((c) => paraLibre(c) && c.categorias.includes(k)).length;
      const x = a.querySelector(".cuerpo__n");
      x.textContent = n; x.title = `${n} con el plazo abierto`; a.classList.toggle("cuerpo--vacio", !n);
    });
    pintarRegiones(abiertasL);
    if (meta.actualizado) {
      const d = new Date(meta.actualizado);
      poner("#actualizado", `Última revisión de los boletines: ${d.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" })} a las ${d.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" })}. Los revisamos una vez al día.`);
    } else {
      poner("#actualizado", "Preparando la primera carga de datos…");
    }
  }
  function pintarRegiones(abiertasL) {
    document.querySelectorAll(".regiones").forEach((cont) => {
      cont.innerHTML = "";
      for (const r of CCAA) {
        const n = abiertasL.filter((c) => paraLibre(c) && c.ccaa === r && c.ambito !== "Estatal").length;
        const a = document.createElement("a");
        a.className = "region" + (n ? "" : " region--vacia");
        a.href = "#" + new URLSearchParams({ ccaa: r }).toString();
        a.innerHTML = `<span></span><b></b>`;
        a.firstChild.innerHTML = `<span class="oculto">Oposiciones en </span>${r}`;
        a.lastChild.textContent = n;
        a.title = `${n} con plazo abierto`;
        a.addEventListener("click", (e) => {
          if (!$("#resultados")) return;  // páginas sin buscador: sigue el enlace
          e.preventDefault();
          limpiar(); el.ccaa.value = r;
          aplicar(); irAResultados();
        });
        cont.appendChild(a);
      }
    });
  }
  function irAResultados(suave = true) {
    const c = $("#cabecera-res");
    if (c) c.scrollIntoView({ behavior: suave ? "smooth" : "auto", block: "start" });
  }
  // ---------- arranque ----------
  async function iniciar() {
    CCAA.forEach((c) => el.ccaa.add(new Option(c, c)));
    pintarCuerpos();
    leerHash();
    let meta = {};
    try {
      const r = await fetch("data/web.json", { cache: "no-cache" });
      meta = await r.json();
      datos = (meta.convocatorias || []).map((c) => ({
        ...c,
        _estado: estadoDe(c),
        _texto: " " + simplificar([c.organismo, c.titulo, c.resumen, c.provincia, c.ccaa, c.epigrafe,
          c.categorias.map((k) => `${CATEGORIAS[k]?.nombre} ${ALIAS[k] || ""}`).join(" "), c.id].join(" "))
      }));
      ultimas = meta.ultimas || {};
    } catch {
      const x = $("#actualizado"); if (x) x.textContent = "No se han podido cargar los datos. Recarga la página.";
    }
    cifras(meta);
    pintarCierres();
    pintarFallos(meta.fallos || []);
    aplicar();
    if (filtro.id) irAResultados(false);  // quien llega de Telegram o de un enlace compartido ve su ficha

    let t;
    el.q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(aplicar, 160); });
    el.q.addEventListener("keydown", (e) => { if (e.key === "Enter") irAResultados(); });
    el.cuerpo.addEventListener("change", () => {
      if (el.cuerpo.value === "__varios") return;
      catsActivas.clear(); if (el.cuerpo.value) catsActivas.add(el.cuerpo.value); aplicar();
    });
    [el.ccaa, el.turno, el.orden].forEach((x) => x.addEventListener("change", aplicar));
    el.buscar.addEventListener("click", () => { aplicar(); irAResultados(); });
    const radios = (cont, alElegir) => cont.addEventListener("click", (e) => { const b = e.target.closest(".opcion"); if (!b) return; alElegir(b); aplicar(); });
    radios(el.estados, (b) => { filtro.estado = b.dataset.estado; });
    radios(el.fecha, (b) => { filtro.dias = b.dataset.dias; });
    const abrirPanel = (abrir) => {
      el.masFiltros.hidden = !abrir; el.toggleMas.setAttribute("aria-expanded", abrir);
      el.toggleTexto.textContent = abrir ? "Menos filtros" : "Más filtros";
    };
    el.toggleMas.addEventListener("click", () => abrirPanel(el.masFiltros.hidden));
    el.limpiarFiltros.addEventListener("click", limpiar);
    if (filtro.estado || filtro.dias) abrirPanel(true);
    el.mas.addEventListener("click", pintarMas);
    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && !/input|textarea|select/i.test(document.activeElement.tagName)) { e.preventDefault(); el.q.focus(); }
    });
    window.addEventListener("hashchange", () => { if (!location.hash.includes("=")) return; leerHash(); aplicar(); if (filtro.id) irAResultados(false); });
  }
  iniciar();
})();

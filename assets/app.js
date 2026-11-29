(() => {
  "use strict";
  const CFG = window.OPOSICION_CONFIG || {};
  const POR_PAGINA = 30;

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
  const TIPOS = {
    convocatoria: "Convocatoria", oep: "Oferta de empleo", listas: "Listas de admitidos",
    fechas: "Fechas y tribunal", resultados: "Resultados", correccion: "Corrección", otros: "Otra publicación"
  };
  const CCAA = ["Andalucía", "Aragón", "Canarias", "Cantabria", "Castilla y León", "Castilla-La Mancha", "Cataluña",
    "Ceuta", "Comunidad de Madrid", "Comunidad Foral de Navarra", "Comunitat Valenciana", "Extremadura", "Galicia",
    "Illes Balears", "La Rioja", "Melilla", "País Vasco", "Principado de Asturias", "Región de Murcia"];

  const $ = (s, el = document) => el.querySelector(s);
  const el = {
    q: $("#q"), cat: $("#f-cat"), estados: $("#f-estado"), tipo: $("#f-tipo"), ccaa: $("#f-ccaa"),
    fecha: $("#f-fecha"), orden: $("#f-orden"),
    toggleMas: $("#toggle-mas"), masFiltros: $("#mas-filtros"), nMas: $("#n-mas"), activos: $("#activos"),
    lista: $("#resultados"), mas: $("#mas"), contador: $("#contador"), tpl: $("#tpl-ficha")
  };
  const filtro = { id: "", estado: "", dias: "" };

  let datos = [];
  let filtradas = [];
  let mostradas = 0;
  const catsActivas = new Set();

  // ---------- utilidades ----------
  const norm = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const hoy = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
  const fechaLocal = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(y, m - 1, d); };
  const fmt = (iso) => fechaLocal(iso).toLocaleDateString("es-ES", { day: "numeric", month: "short", year: "numeric" });
  const diasHasta = (iso) => Math.round((fechaLocal(iso) - hoy()) / 86400000);


  const NUMS = { un: 1, una: 1, uno: 1, dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6, siete: 7, ocho: 8, nueve: 9, diez: 10, once: 11, doce: 12, trece: 13, catorce: 14, quince: 15, "dieciséis": 16, diecisiete: 17, dieciocho: 18, diecinueve: 19, veinte: 20, veinticinco: 25, treinta: 30 };
  function plazasDe(c) {
    const m = (c.resumen || "").toLowerCase().match(/^\s*(\d{1,4}|[a-záéíóúñ]+)\s+(plazas?|puestos?)\b/);
    if (!m) return 0;
    return /^\d+$/.test(m[1]) ? Number(m[1]) : (NUMS[m[1]] || 0);
  }
  const fmtCorta = (iso) => fechaLocal(iso).toLocaleDateString("es-ES", { day: "numeric", month: "short" });

  function descargarIcs(c) {
    const fin = c.plazo.fin.replaceAll("-", "");
    const sig = new Date(fechaLocal(c.plazo.fin).getTime() + 86400000);
    const finSig = `${sig.getFullYear()}${String(sig.getMonth() + 1).padStart(2, "0")}${String(sig.getDate()).padStart(2, "0")}`;
    const e = (t) => String(t).replace(/[\\;,]/g, (x) => "\\" + x).replace(/\n/g, "\\n");
    const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//oposicion.com//recordatorio//ES", "BEGIN:VEVENT",
      `UID:${c.id}@oposicion.com`, `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, "").slice(0, 15)}Z`,
      `DTSTART;VALUE=DATE:${fin}`, `DTEND;VALUE=DATE:${finSig}`,
      `SUMMARY:${e("Cierre (estimado): " + c.organismo)}`,
      `DESCRIPTION:${e((c.resumen || "") + ". Plazo estimado: confirma en las bases. " + c.url)}`,
      "BEGIN:VALARM", "TRIGGER:-P3D", "ACTION:DISPLAY", `DESCRIPTION:${e("Quedan 3 días: " + c.organismo)}`, "END:VALARM",
      "END:VEVENT", "END:VCALENDAR"].join("\r\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([ics], { type: "text/calendar" }));
    a.download = `plazo-${c.id}.ics`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  function pintarCierres() {
    const prox = datos.filter((c) => c._estado.clave === "abierta").sort((a, b) => a.plazo.fin.localeCompare(b.plazo.fin)).slice(0, 10);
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
      const p = plazasDe(c);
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
    const texto = `${c.organismo}: ${c.resumen || TIPOS[c.tipo]}${c.plazo ? ` · plazo hasta el ${fmt(c.plazo.fin)} (estimado)` : ""}`;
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
    el.tipo.value = p.get("tipo") || "";
    el.ccaa.value = p.get("ccaa") || "";
    filtro.dias = p.get("dias") || "";
    el.orden.value = p.get("orden") || "recientes";
    catsActivas.clear();
    (p.get("cuerpo") || "").split(",").filter(Boolean).forEach((c) => catsActivas.add(c));
    if (!location.hash && window.OPOSICION_PRESET && window.OPOSICION_PRESET.cuerpo) catsActivas.add(window.OPOSICION_PRESET.cuerpo);
  }
  function escribirHash() {
    const p = new URLSearchParams();
    if (filtro.id) p.set("id", filtro.id);
    if (el.q.value.trim()) p.set("q", el.q.value.trim());
    if (catsActivas.size) p.set("cuerpo", [...catsActivas].join(","));
    if (filtro.estado) p.set("estado", filtro.estado);
    if (el.tipo.value) p.set("tipo", el.tipo.value);
    if (el.ccaa.value) p.set("ccaa", el.ccaa.value);
    if (filtro.dias) p.set("dias", filtro.dias);
    if (el.orden.value !== "recientes") p.set("orden", el.orden.value);
    const h = p.toString();
    history.replaceState(null, "", location.pathname + location.search + (h ? "#" + h : ""));
  }

  // ---------- filtros ----------
  function pintarChips(contenedor, activas, alCambiar) {
    contenedor.innerHTML = "";
    for (const [clave, c] of Object.entries(CATEGORIAS)) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip";
      b.dataset.cat = clave;
      b.setAttribute("aria-pressed", activas.has(clave) ? "true" : "false");
      b.innerHTML = `<span class="chip__icono" aria-hidden="true">${c.icono}</span><span class="chip__nombre">${c.nombre}</span><span class="chip__n"></span><span class="chip__check" aria-hidden="true"></span>`;
      b.addEventListener("click", () => {
        activas.has(clave) ? activas.delete(clave) : activas.add(clave);
        b.setAttribute("aria-pressed", activas.has(clave) ? "true" : "false");
        alCambiar && alCambiar();
      });
      contenedor.appendChild(b);
    }
  }

  const pasaEstado = (e, v) => {
    switch (v) {
      case "abierta": return e.clave === "abierta";
      case "pronto": return !!e.pronto;
      case "cerrada": return e.clave === "cerrada";
      case "sinplazo": return e.clave === "sinplazo";
      default: return true;
    }
  };

  // Filtra con todo salvo la dimensión indicada (para que los contadores enseñen qué pasaría al pulsar)
  function filtrar(excepto) {
    const q = norm(el.q.value).split(/\s+/).filter(Boolean);
    const lim = filtro.dias ? new Date(hoy() - Number(filtro.dias) * 86400000) : null;
    if (filtro.id) return datos.filter((c) => c.id === filtro.id);
    return datos.filter((c) => {
      if (excepto !== "cat" && catsActivas.size && !c.categorias.some((x) => catsActivas.has(x))) return false;
      if (el.tipo.value && c.tipo !== el.tipo.value) return false;
      if (el.ccaa.value && c.ccaa !== el.ccaa.value && c.ambito !== "Estatal") return false;
      if (lim && fechaLocal(c.fecha) < lim) return false;
      if (excepto !== "estado" && !pasaEstado(c._estado, filtro.estado)) return false;
      return q.every((t) => c._texto.includes(t));
    });
  }

  function pintarControles() {
    // Pestañas de estado con contador
    const base = filtrar("estado");
    el.estados.querySelectorAll(".estado").forEach((b) => {
      const v = b.dataset.estado;
      b.setAttribute("aria-selected", v === filtro.estado ? "true" : "false");
      b.querySelector(".estado__n").textContent = base.filter((c) => pasaEstado(c._estado, v)).length;
    });
    // Chips de cuerpo con contador y apagados si no hay nada
    const baseCat = filtrar("cat");
    const cuenta = {};
    for (const c of baseCat) for (const k of c.categorias) cuenta[k] = (cuenta[k] || 0) + 1;
    el.cat.querySelectorAll(".chip").forEach((b) => {
      const n = cuenta[b.dataset.cat] || 0;
      b.querySelector(".chip__n").textContent = n;
      b.setAttribute("aria-pressed", catsActivas.has(b.dataset.cat) ? "true" : "false");
      b.classList.toggle("chip--vacio", !n && !catsActivas.has(b.dataset.cat));
    });
    el.fecha.querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", b.dataset.dias === filtro.dias ? "true" : "false"));
    // Insignia de «Más filtros»
    const nMas = [el.ccaa.value, el.tipo.value, filtro.dias].filter(Boolean).length;
    el.nMas.hidden = !nMas; el.nMas.textContent = nMas;
    pintarActivos();
  }

  function pintarActivos() {
    const pills = [];
    const add = (texto, quitar) => pills.push({ texto, quitar });
    if (filtro.id) add("Convocatoria enlazada", () => { filtro.id = ""; });
    if (el.q.value.trim()) add(`«${el.q.value.trim()}»`, () => { el.q.value = ""; });
    const etqEstado = { abierta: "Plazo abierto", pronto: "Cierran pronto", cerrada: "Vencidas", sinplazo: "Trámites" };
    if (filtro.estado) add(etqEstado[filtro.estado], () => { filtro.estado = ""; });
    for (const k of catsActivas) add(`${CATEGORIAS[k].icono} ${CATEGORIAS[k].nombre}`, () => catsActivas.delete(k));
    if (el.ccaa.value) add(el.ccaa.value, () => { el.ccaa.value = ""; });
    if (el.tipo.value) add(TIPOS[el.tipo.value], () => { el.tipo.value = ""; });
    if (filtro.dias) add(`Últimos ${filtro.dias} días`, () => { filtro.dias = ""; });
    el.activos.innerHTML = "";
    for (const p of pills) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "activo"; b.setAttribute("aria-label", `Quitar filtro ${p.texto}`);
      b.innerHTML = `<span></span><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`;
      b.firstChild.textContent = p.texto;
      b.addEventListener("click", () => { p.quitar(); aplicar(); });
      el.activos.appendChild(b);
    }
    if (pills.length > 1) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "enlace activos__limpiar"; b.textContent = "Quitar todos";
      b.addEventListener("click", limpiar);
      el.activos.appendChild(b);
    }
  }

  function limpiar() {
    el.q.value = ""; el.tipo.value = ""; el.ccaa.value = ""; el.orden.value = "recientes";
    filtro.estado = ""; filtro.dias = ""; filtro.id = ""; catsActivas.clear();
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
    const t = document.createElement("span");
    t.className = `etq etq--tipo etq--${c.tipo}`;
    t.textContent = TIPOS[c.tipo] || c.tipo;
    etq.appendChild(t);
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
    const np = plazasDe(c);
    if (np) {
      const b = document.createElement("span");
      b.className = "ficha__plazas";
      b.innerHTML = `<strong>${np}</strong> ${np === 1 ? "plaza" : "plazas"}`;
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
    if (c.bases) add("Bases", c.bases.replace(/^Bases de la convocatoria en:\s*/i, "").replace(/\s+/g, " "));
    n.querySelector(".ficha__boe").textContent = `${c.titulo} (${c.id})`;

    n.querySelector(".ficha__boe-link").href = c.url;
    n.querySelector(".ficha__boe-link").textContent = `Ver en el ${c.boletin || "BOE"}`;
    const pdf = n.querySelector(".ficha__pdf");
    if (c.pdf) pdf.href = c.pdf; else pdf.remove();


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
      <h3>Oposiciones Psicotécnicos. De cero a nivel examen</h3>
      <p>Casi todas estas oposiciones tienen prueba psicotécnica. Empieza desde cero y llega al nivel del examen con explicaciones paso a paso.</p>
      <div class="ficha__acciones"><a class="boton boton--peq" href="https://www.amazon.es/dp/B0HT6R97CM" target="_blank" rel="noopener sponsored">Ver en Amazon</a>
      <a class="enlace" href="#libro">Saber más</a></div></div>`;
    return li;
  }

  function pintarMas() {
    const frag = document.createDocumentFragment();
    const fin = Math.min(filtradas.length, mostradas + POR_PAGINA);
    for (let i = mostradas; i < fin; i++) {
      frag.appendChild(ficha(filtradas[i]));
      if (CFG.anuncioCada && (i + 1) % CFG.anuncioCada === 0 && i + 1 < filtradas.length) frag.appendChild(anuncio());
    }
    mostradas = fin;
    el.lista.appendChild(frag);
    el.mas.hidden = mostradas >= filtradas.length;
    if (!filtradas.length) {
      el.lista.innerHTML = `<li class="vacio"><div class="vacio__icono" aria-hidden="true">🔎</div><strong>No hay convocatorias con estos filtros.</strong><p>Prueba a quitar alguno de los filtros de arriba o a buscar otra palabra.</p>${datos.length ? '<button type="button" class="boton boton--peq" id="vacio-limpiar">Ver todas</button>' : "<p>Los datos se están cargando por primera vez; vuelve en unos minutos.</p>"}</li>`;
      el.lista.querySelector("#vacio-limpiar")?.addEventListener("click", limpiar);
    }
    el.contador.innerHTML = `<strong>${filtradas.length.toLocaleString("es-ES")}</strong> ${filtradas.length === 1 ? "publicación" : "publicaciones"}`;
  }

  // ---------- cifras ----------
  function cifras(meta) {
    const poner = (sel, v) => { const x = $(sel); if (x) x.textContent = v; };
    const abiertasL = datos.filter((c) => c._estado.clave === "abierta");
    poner("#c-abiertas", abiertasL.length.toLocaleString("es-ES"));
    poner("#c-semana", datos.filter((c) => diasHasta(c.fecha) >= -7).length.toLocaleString("es-ES"));
    poner("#c-total", abiertasL.reduce((s, c) => s + plazasDe(c), 0).toLocaleString("es-ES"));
    document.querySelectorAll(".cuerpo[data-cuerpo]").forEach((a) => {
      const k = a.dataset.cuerpo;
      const n = abiertasL.filter((c) => c.categorias.includes(k)).length;
      a.querySelector(".cuerpo__n").textContent = n ? `${n} con plazo abierto` : "Ver convocatorias";
    });
    if (meta.actualizado) {
      const d = new Date(meta.actualizado);
      poner("#actualizado", `Última revisión de los boletines: ${d.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" })} a las ${d.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" })}. Revisamos los boletines periódicamente.`);
    } else {
      poner("#actualizado", "Preparando la primera carga de datos…");
    }
  }
  function proxima() {
    const d = new Date();
    for (let i = 1; i <= 7; i++) { const x = new Date(d.getTime() + i * 86400000); if (x.getDay() === 1 || x.getDay() === 4) return x.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" }); }
    return "";
  }

  // ---------- arranque ----------
  async function iniciar() {
    CCAA.forEach((c) => el.ccaa.add(new Option(c, c)));
    leerHash();
    pintarChips(el.cat, catsActivas, aplicar);
    let meta = {};
    try {
      const r = await fetch("data/convocatorias.json", { cache: "no-cache" });
      meta = await r.json();
      datos = (meta.convocatorias || []).map((c) => ({
        ...c,
        _estado: estadoDe(c),
        _texto: norm([c.organismo, c.titulo, c.resumen, c.provincia, c.ccaa, c.bases, c.epigrafe,
          c.categorias.map((k) => CATEGORIAS[k]?.nombre).join(" "), TIPOS[c.tipo], c.id].join(" "))
      }));
    } catch {
      const x = $("#actualizado"); if (x) x.textContent = "No se han podido cargar los datos. Recarga la página.";
    }
    cifras(meta);
    pintarCierres();
    aplicar();

    let t;
    el.q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(aplicar, 160); });
    [el.tipo, el.ccaa, el.orden].forEach((x) => x.addEventListener("change", aplicar));
    el.estados.addEventListener("click", (e) => { const b = e.target.closest(".estado"); if (!b) return; filtro.estado = b.dataset.estado; aplicar(); });
    el.estados.addEventListener("keydown", (e) => {
      if (!["ArrowRight", "ArrowLeft"].includes(e.key)) return;
      const tabs = [...el.estados.querySelectorAll(".estado")]; const i = tabs.indexOf(document.activeElement);
      const sig = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length]; sig.focus(); sig.click();
    });
    el.fecha.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; filtro.dias = b.dataset.dias; aplicar(); });
    el.toggleMas.addEventListener("click", () => {
      const abrir = el.masFiltros.hidden; el.masFiltros.hidden = !abrir; el.toggleMas.setAttribute("aria-expanded", abrir);
    });
    if (el.ccaa.value || el.tipo.value || filtro.dias) { el.masFiltros.hidden = false; el.toggleMas.setAttribute("aria-expanded", "true"); }
    el.mas.addEventListener("click", pintarMas);
    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && !/input|textarea|select/i.test(document.activeElement.tagName)) { e.preventDefault(); el.q.focus(); }
    });
    window.addEventListener("hashchange", () => { leerHash(); aplicar(); });
  }
  iniciar();
})();

(() => {
  "use strict";
  const CFG = window.OPOSICION_CONFIG || {};
  const POR_PAGINA = 30;

  const CATEGORIAS = {
    "policia-local": { nombre: "Policía Local", icono: "🚓" },
    "policia-nacional": { nombre: "Policía Nacional", icono: "🛡️" },
    "guardia-civil": { nombre: "Guardia Civil", icono: "🇪🇸" },
    "policia-autonomica": { nombre: "Policía autonómica", icono: "🚔" },
    "bomberos": { nombre: "Bomberos", icono: "🚒" },
    "fuerzas-armadas": { nombre: "Fuerzas Armadas", icono: "🎖️" },
    "prisiones": { nombre: "Prisiones", icono: "🔐" },
    "vigilancia-aduanera": { nombre: "Vigilancia Aduanera", icono: "⚓" },
    "forestales": { nombre: "Agentes forestales", icono: "🌲" },
    "emergencias": { nombre: "Emergencias y movilidad", icono: "🚨" }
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
    q: $("#q"), cat: $("#f-cat"), estado: $("#f-estado"), tipo: $("#f-tipo"), ccaa: $("#f-ccaa"),
    fecha: $("#f-fecha"), orden: $("#f-orden"), siguiendo: $("#f-siguiendo"), limpiar: $("#limpiar"),
    lista: $("#resultados"), mas: $("#mas"), contador: $("#contador"), tpl: $("#tpl-ficha")
  };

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

  const almacen = {
    leer() { try { return JSON.parse(localStorage.getItem("op_siguiendo") || "[]"); } catch { return []; } },
    guardar(v) { try { localStorage.setItem("op_siguiendo", JSON.stringify(v)); } catch { /* sin almacenamiento */ } }
  };
  let siguiendo = new Set(almacen.leer());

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
    el.estado.value = p.get("estado") || "";
    el.tipo.value = p.get("tipo") || "";
    el.ccaa.value = p.get("ccaa") || "";
    el.fecha.value = p.get("dias") || "";
    el.orden.value = p.get("orden") || "recientes";
    el.siguiendo.checked = p.get("sigo") === "1";
    catsActivas.clear();
    (p.get("cuerpo") || "").split(",").filter(Boolean).forEach((c) => catsActivas.add(c));
  }
  function escribirHash() {
    const p = new URLSearchParams();
    if (el.q.value.trim()) p.set("q", el.q.value.trim());
    if (catsActivas.size) p.set("cuerpo", [...catsActivas].join(","));
    if (el.estado.value) p.set("estado", el.estado.value);
    if (el.tipo.value) p.set("tipo", el.tipo.value);
    if (el.ccaa.value) p.set("ccaa", el.ccaa.value);
    if (el.fecha.value) p.set("dias", el.fecha.value);
    if (el.orden.value !== "recientes") p.set("orden", el.orden.value);
    if (el.siguiendo.checked) p.set("sigo", "1");
    const h = p.toString();
    history.replaceState(null, "", h ? "#" + h : location.pathname + location.search);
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
      b.innerHTML = `<span aria-hidden="true">${c.icono}</span> ${c.nombre}<span class="chip__n"></span>`;
      b.addEventListener("click", () => {
        activas.has(clave) ? activas.delete(clave) : activas.add(clave);
        b.setAttribute("aria-pressed", activas.has(clave) ? "true" : "false");
        alCambiar && alCambiar();
      });
      contenedor.appendChild(b);
    }
  }

  function aplicar() {
    const q = norm(el.q.value).split(/\s+/).filter(Boolean);
    const lim = el.fecha.value ? new Date(hoy() - Number(el.fecha.value) * 86400000) : null;
    filtradas = datos.filter((c) => {
      if (catsActivas.size && !c.categorias.some((x) => catsActivas.has(x))) return false;
      if (el.tipo.value && c.tipo !== el.tipo.value) return false;
      if (el.ccaa.value && c.ccaa !== el.ccaa.value && !(c.ambito === "Estatal")) return false;
      if (lim && fechaLocal(c.fecha) < lim) return false;
      if (el.siguiendo.checked && !siguiendo.has(c.id)) return false;
      const e = c._estado;
      switch (el.estado.value) {
        case "abierta": if (e.clave !== "abierta") return false; break;
        case "pronto": if (!e.pronto) return false; break;
        case "cerrada": if (e.clave !== "cerrada") return false; break;
        case "sinplazo": if (e.clave !== "sinplazo") return false; break;
      }
      return q.every((t) => c._texto.includes(t));
    });
    if (el.orden.value === "cierre") {
      filtradas.sort((a, b) => {
        const fa = a._estado.clave === "abierta" ? a.plazo.fin : "9999";
        const fb = b._estado.clave === "abierta" ? b.plazo.fin : "9999";
        return fa.localeCompare(fb) || b.fecha.localeCompare(a.fecha);
      });
    }
    // Recuento por cuerpo con el resto de filtros
    const cuenta = {};
    for (const c of filtradas) for (const k of c.categorias) cuenta[k] = (cuenta[k] || 0) + 1;
    el.cat.querySelectorAll(".chip").forEach((b) => { b.querySelector(".chip__n").textContent = cuenta[b.dataset.cat] ? ` ${cuenta[b.dataset.cat]}` : ""; });

    escribirHash();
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
    const pdf = n.querySelector(".ficha__pdf");
    if (c.pdf) pdf.href = c.pdf; else pdf.remove();

    const seg = n.querySelector(".ficha__seguir");
    const pintarSeg = () => { const on = siguiendo.has(c.id); seg.textContent = on ? "★" : "☆"; seg.setAttribute("aria-pressed", on); seg.title = on ? "Dejar de seguir" : "Seguir esta convocatoria"; seg.classList.toggle("activo", on); };
    pintarSeg();
    seg.addEventListener("click", () => { siguiendo.has(c.id) ? siguiendo.delete(c.id) : siguiendo.add(c.id); almacen.guardar([...siguiendo]); pintarSeg(); });

    n.querySelector(".ficha__compartir").addEventListener("click", async (ev) => {
      const texto = `${c.organismo}: ${c.resumen || TIPOS[c.tipo]}${c.plazo ? ` · plazo hasta el ${fmt(c.plazo.fin)} (estimado)` : ""}`;
      const url = c.url;
      try {
        if (navigator.share) await navigator.share({ title: "oposición.com", text: texto, url });
        else { await navigator.clipboard.writeText(`${texto}\n${url}`); ev.target.textContent = "¡Copiado!"; setTimeout(() => (ev.target.textContent = "Compartir"), 1800); }
      } catch { /* cancelado */ }
    });
    return n;
  }

  function anuncio() {
    const li = document.createElement("li");
    li.className = "ficha ficha--anuncio";
    li.innerHTML = `<p class="portada__antetitulo">Prepara el psicotécnico</p>
      <h3>«Psicotécnicos · De cero a nivel examen»</h3>
      <p>Casi todas estas oposiciones tienen prueba psicotécnica. Empieza desde cero y llega al nivel del examen con explicaciones paso a paso.</p>
      <div class="ficha__acciones"><a class="boton boton--peq" href="https://www.amazon.es/dp/B0HT6R97CM" target="_blank" rel="noopener sponsored">Ver en Amazon</a>
      <a class="enlace" href="#libro">Saber más</a></div>`;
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
      el.lista.innerHTML = `<li class="vacio"><strong>No hay resultados con estos filtros.</strong><br>Prueba a quitar alguno o a buscar otra palabra.${datos.length ? "" : "<br>Los datos se están cargando por primera vez; vuelve en unos minutos."}</li>`;
    }
    el.contador.textContent = `${filtradas.length.toLocaleString("es-ES")} ${filtradas.length === 1 ? "publicación" : "publicaciones"}`;
  }

  // ---------- cifras ----------
  function cifras(meta) {
    const abiertas = datos.filter((c) => c._estado.clave === "abierta").length;
    const semana = datos.filter((c) => diasHasta(c.fecha) >= -7).length;
    $("#c-abiertas").textContent = abiertas.toLocaleString("es-ES");
    $("#c-semana").textContent = semana.toLocaleString("es-ES");
    $("#c-total").textContent = datos.length.toLocaleString("es-ES");
    const act = $("#actualizado");
    if (meta.actualizado) {
      const d = new Date(meta.actualizado);
      act.textContent = `Última revisión del BOE: ${d.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" })} a las ${d.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" })}. Próxima: ${proxima()}.`;
    } else {
      act.textContent = "Preparando la primera carga de datos…";
    }
  }
  function proxima() {
    const d = new Date();
    for (let i = 1; i <= 7; i++) { const x = new Date(d.getTime() + i * 86400000); if (x.getDay() === 1 || x.getDay() === 4) return x.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" }); }
    return "";
  }

  // ---------- avisos ----------
  function prepararAvisos() {
    const catsAviso = new Set();
    pintarChips($("#a-cat"), catsAviso);
    const sel = $("#a-ccaa");
    CCAA.forEach((c) => sel.add(new Option(c, c)));

    const tg = $("#b-telegram");
    if (CFG.telegramUrl) tg.href = CFG.telegramUrl;
    else { tg.remove(); $("#telegram-pronto").hidden = false; }

    const form = $("#form-avisos");
    const estado = $("#a-estado");
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      estado.className = "form-avisos__estado";
      const email = $("#a-email").value.trim();
      if ($("#a-web").value) return; // bot
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { estado.textContent = "Revisa el correo: parece que no está bien escrito."; estado.classList.add("error"); return; }
      if (!$("#a-acepto").checked) { estado.textContent = "Necesitamos que aceptes la política de privacidad."; estado.classList.add("error"); return; }
      const boton = form.querySelector("button[type=submit]");
      boton.disabled = true; estado.textContent = "Guardando…";
      try {
        const r = await fetch(`${CFG.supabaseUrl}/rest/v1/rpc/oposicion_alta`, {
          method: "POST",
          headers: { "Content-Type": "application/json", apikey: CFG.supabaseAnon, Authorization: `Bearer ${CFG.supabaseAnon}` },
          body: JSON.stringify({ p_email: email, p_categorias: [...catsAviso], p_ccaa: sel.value ? [sel.value] : [] })
        });
        if (!r.ok || (await r.json()) !== true) throw new Error();
        estado.textContent = "¡Listo! Te escribiremos cuando salgan convocatorias que encajen contigo.";
        estado.classList.add("ok");
        form.reset(); catsAviso.clear(); $("#a-cat").querySelectorAll(".chip").forEach((b) => b.setAttribute("aria-pressed", "false"));
      } catch {
        estado.textContent = "No hemos podido guardar tu alta. Inténtalo de nuevo en un momento.";
        estado.classList.add("error");
      } finally { boton.disabled = false; }
    });
  }

  // ---------- arranque ----------
  async function iniciar() {
    CCAA.forEach((c) => el.ccaa.add(new Option(c, c)));
    leerHash();
    pintarChips(el.cat, catsActivas, aplicar);
    prepararAvisos();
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
      $("#actualizado").textContent = "No se han podido cargar los datos. Recarga la página.";
    }
    cifras(meta);
    aplicar();

    let t;
    el.q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(aplicar, 160); });
    [el.estado, el.tipo, el.ccaa, el.fecha, el.orden, el.siguiendo].forEach((x) => x.addEventListener("change", aplicar));
    el.mas.addEventListener("click", pintarMas);
    el.limpiar.addEventListener("click", () => {
      el.q.value = ""; el.estado.value = ""; el.tipo.value = ""; el.ccaa.value = ""; el.fecha.value = ""; el.orden.value = "recientes"; el.siguiendo.checked = false;
      catsActivas.clear(); el.cat.querySelectorAll(".chip").forEach((b) => b.setAttribute("aria-pressed", "false"));
      aplicar();
    });
    window.addEventListener("hashchange", () => { leerHash(); el.cat.querySelectorAll(".chip").forEach((b) => b.setAttribute("aria-pressed", catsActivas.has(b.dataset.cat))); aplicar(); });
  }
  iniciar();
})();

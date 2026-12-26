#!/usr/bin/env python3
"""
Genera, a partir de index.html y data/convocatorias.json:
  - data/web.json, las fichas revisadas que lee el buscador (ver web.py);
  - una página por cuerpo (/policia-local/, /bomberos/...) con datos clave,
    requisitos y pruebas orientativos y el buscador ya filtrado;
  - data/plazos.ics (cierres de plazo; ya no se enlaza en la web, se mantiene por si alguien está suscrito);
  - sitemap.xml.
Solo usa la biblioteca estándar.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
from collections import Counter
from pathlib import Path

import web

RAIZ = Path(__file__).resolve().parent.parent
SITIO = "https://xn--oposicin-13a.com"
LIBRO = "https://www.amazon.es/dp/B0HT6R97CM"
PORTADA = "https://psicotecnicosdesdecero.com/assets/portada-ed2027.webp"

CUERPOS = {
    "policia-local": {
        "nombre": "Policía Local", "icono": "🚓",
        "intro": "Los cuerpos de Policía Local dependen de cada ayuntamiento, pero las reglas del proceso las marca la ley de coordinación de policías locales de cada comunidad autónoma. Por eso hay convocatorias casi todas las semanas en algún municipio de España.",
        "requisitos": ["Nacionalidad española y edad mínima de 18 años.", "Titulación de Bachiller o equivalente en la mayoría de comunidades (grupo C1).", "Permisos de conducir (habitualmente B y, en muchas comunidades, A2).", "En algunas comunidades, estatura mínima y compromiso de portar armas."],
        "pruebas": ["Pruebas físicas", "Conocimientos (test y/o temas)", "Psicotécnicas: aptitudes y personalidad", "Entrevista y reconocimiento médico", "Curso selectivo en la academia autonómica"],
        "psico": True,
    },
    "policia-nacional": {
        "nombre": "Policía Nacional", "icono": "🛡️",
        "intro": "La Dirección General de la Policía convoca cada año el acceso a la Escala Básica (agente). Es una convocatoria estatal única, con miles de plazas y un proceso muy estandarizado.",
        "requisitos": ["Nacionalidad española y edad mínima de 18 años.", "Titulación de Bachiller o equivalente (grupo C1).", "Permiso de conducir de clase B.", "Inglés o francés de nivel A2, acreditado (lo pidió la convocatoria de 2026).", "Revisa en la convocatoria los requisitos físicos y médicos vigentes."],
        "pruebas": ["Conocimientos (test)", "Psicotécnicas: aptitudes y personalidad", "Pruebas físicas", "Entrevista personal", "Reconocimiento médico"],
        "psico": True,
    },
    "guardia-civil": {
        "nombre": "Guardia Civil", "icono": "🟢",
        "intro": "El Ministerio del Interior convoca el ingreso en los centros docentes de formación de la Escala de Cabos y Guardias. Suele publicarse una convocatoria al año en el BOE.",
        "requisitos": ["Nacionalidad española y edad mínima de 18 años.", "Titulación de ESO o equivalente.", "Permiso de conducir de clase B.", "Consulta en las bases los límites de edad y requisitos médicos de cada año."],
        "pruebas": ["Conocimientos (test), ortografía e idioma extranjero", "Psicotécnicas", "Pruebas físicas", "Entrevista personal y reconocimiento médico"],
        "psico": True,
    },
    "policia-autonomica": {
        "nombre": "Policía autonómica", "icono": "🚔",
        "intro": "Mossos d'Esquadra, Ertzaintza, Policía Foral de Navarra o Policía Canaria: cada cuerpo autonómico tiene su propia normativa y sus propias convocatorias.",
        "requisitos": ["Nacionalidad española y edad mínima de 18 años.", "Titulación que fije cada comunidad (normalmente Bachiller o equivalente).", "En varias comunidades, conocimiento del idioma cooficial.", "Permisos de conducir según la convocatoria."],
        "pruebas": ["Conocimientos", "Pruebas físicas", "Psicotécnicas y de personalidad", "Entrevista y reconocimiento médico"],
        "psico": True,
    },
    "bomberos": {
        "nombre": "Bomberos", "icono": "🚒",
        "intro": "Convocan plazas de bombero ayuntamientos, diputaciones, cabildos, consells y consorcios de emergencias. Hay también bomberos forestales y aeroportuarios.",
        "requisitos": ["Nacionalidad española y edad mínima de 18 años.", "Titulación de Bachiller o técnico en muchas convocatorias (a veces ESO).", "Permiso de conducir de clase C (y en ocasiones C+E).", "Aptitud médica y física según las bases."],
        "pruebas": ["Pruebas físicas exigentes (natación, carrera, trepa…)", "Conocimientos teóricos y callejero", "Pruebas prácticas", "Psicotécnicas en muchas convocatorias", "Reconocimiento médico"],
        "psico": True,
    },
    "fuerzas-armadas": {
        "nombre": "Fuerzas Armadas", "icono": "🎖️",
        "intro": "El Ministerio de Defensa convoca plazas de tropa y marinería, suboficiales y oficiales, así como el acceso a los centros docentes militares.",
        "requisitos": ["Nacionalidad española (o de los países previstos para tropa y marinería).", "Límites de edad según la escala.", "Titulación según la escala a la que se accede.", "Aptitud médica y física."],
        "pruebas": ["Psicotécnicas: aptitudes y personalidad", "Pruebas físicas", "Reconocimiento médico", "Valoración de méritos en algunas escalas"],
        "psico": True,
    },
    "prisiones": {
        "nombre": "Prisiones", "icono": "🔐",
        "intro": "El Cuerpo de Ayudantes de Instituciones Penitenciarias se convoca desde el Ministerio del Interior, normalmente con una oferta anual numerosa.",
        "requisitos": ["Nacionalidad española; la edad mínima la fijan las bases.", "Para Ayudantes, título de Bachiller o Técnico, o equivalente (grupo C1). Los cuerpos superiores piden titulación universitaria.", "No haber sido separado del servicio público."],
        "pruebas": ["Cuestionario de conocimientos", "Supuestos prácticos", "Reconocimiento médico", "Periodo de prácticas"],
        "psico": False,
    },
    "vigilancia-aduanera": {
        "nombre": "Vigilancia Aduanera", "icono": "⚓",
        "intro": "La Agencia Tributaria convoca las plazas del Servicio de Vigilancia Aduanera (agentes, marítimos, investigación…).",
        "requisitos": ["Nacionalidad española.", "Para Agentes, título de Bachiller o Técnico (grupo C1). Los cuerpos Ejecutivo y Superior piden titulación universitaria.", "Permiso de conducir de clase B.", "Requisitos específicos para la especialidad marítima."],
        "pruebas": ["Conocimientos (test)", "Pruebas físicas", "Psicotécnicas: aptitudes y personalidad", "Supuesto práctico", "Reconocimiento médico"],
        "psico": True,
    },
    "forestales": {
        "nombre": "Agentes forestales", "icono": "🌲",
        "intro": "Agentes forestales, medioambientales o rurales: los convocan las comunidades autónomas y algunos cabildos y diputaciones.",
        "requisitos": ["Nacionalidad española y edad mínima de 18 años.", "Titulación según la comunidad (técnico o Bachiller, habitualmente).", "Permiso de conducir B."],
        "pruebas": ["Conocimientos (medio natural, legislación)", "Pruebas físicas", "Supuestos prácticos", "Reconocimiento médico"],
        "psico": False,
    },
    "emergencias": {
        "nombre": "Emergencias y movilidad", "icono": "🚨",
        "intro": "Agentes de movilidad, protección civil, operadores del 112, técnicos de emergencias o socorristas: plazas muy variadas convocadas sobre todo por administraciones locales y autonómicas.",
        "requisitos": ["Nacionalidad española y edad mínima de 18 años.", "Titulación según la plaza.", "Permisos de conducir según la plaza."],
        "pruebas": ["Conocimientos", "Pruebas prácticas o físicas según la plaza", "Psicotécnicas en algunas convocatorias"],
        "psico": True,
    },
    "auxiliar-administrativo": {
        "nombre": "Auxiliar administrativo", "icono": "🗂️",
        "intro": "Auxiliar administrativo con psicotécnico en el examen, como el Cuerpo General Auxiliar de la Administración del Estado. Solo recogemos las convocatorias en las que el boletín dice que hay preguntas psicotécnicas.",
        "requisitos": ["Nacionalidad española o de otro país de la Unión Europea, en los términos de cada convocatoria.", "16 años cumplidos.", "Título de Graduado en ESO o equivalente (grupo C2)."],
        "pruebas": ["Test de temario y preguntas psicotécnicas (en el Estado, 30 de cada en la primera parte)", "Ofimática"],
        "psico": True,
        "academia": "cortes",
    },
    "justicia": {
        "nombre": "Justicia", "icono": "⚖️",
        "intro": "Cuerpos generales de la Administración de Justicia: Gestión Procesal y Administrativa, Tramitación Procesal y Administrativa y Auxilio Judicial. Las convoca el Ministerio y, en algunas comunidades, se oferta por ámbitos territoriales.",
        "requisitos": ["Nacionalidad española y 16 años cumplidos.", "Titulación: grado universitario (Gestión), Bachiller o equivalente (Tramitación), ESO o equivalente (Auxilio).", "No haber sido separado del servicio ni estar inhabilitado."],
        "pruebas": ["Examen tipo test de temario", "Supuesto práctico", "Prueba escrita (Gestión)", "Prueba de ofimática (Tramitación)"],
        "psico": False,
        "academia": "justicia",
    },
}

ACADEMIAS = {"justicia": '''<div class="tarjeta academia">
            <div class="academia__logo" aria-hidden="true">⚖️</div>
            <div>
              <p class="publi">Academia recomendada · Publicidad</p>
              <h3>Prepárate Justicia</h3>
              <p>Academia online de Tramitación Procesal y Auxilio Judicial: clases en directo que quedan grabadas, temario, tests y supuestos prácticos semanales y tutorías.</p>
              <a class="boton boton--peq" href="https://preparatejusticia.com/" target="_blank" rel="noopener sponsored">Conocer la academia</a>
            </div>
          </div>''',
    "cortes": '''<div class="tarjeta academia">
            <div class="academia__logo" aria-hidden="true">🏛️</div>
            <div>
              <p class="publi">Academia recomendada · Publicidad</p>
              <h3>Academia Las Cortes</h3>
              <p>Administrativo y Auxiliar Administrativo: clases de normativa, informática y psicotécnicos, en directo o en diferido, con tutorías semanales y test.</p>
              <a class="boton boton--peq" href="https://academialascortes.com/" target="_blank" rel="noopener sponsored">Conocer la academia</a>
            </div>
          </div>'''}

# Última convocatoria de los cuerpos que solo convocan una o dos veces al año. Se
# enseña mientras no haya ninguna abierta, para que quien los busca no se encuentre
# una página vacía. Si en los datos aparece una posterior, manda la de los datos.
# Comprobado el 26-12-2026; actualízalo cuando salga la siguiente.
ULTIMAS = {
    "policia-nacional": {"fecha": "2026-07-10", "url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-15055",
        "texto": "La última convocatoria de la Escala Básica salió en el BOE el 10 de julio de 2026, con 2.704 plazas. Se convoca una vez al año."},
    "guardia-civil": {"fecha": "2026-05-08", "url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-9982",
        "texto": "La última convocatoria de Cabos y Guardias salió en el BOE el 8 de mayo de 2026, con 3.240 plazas. Se convoca una vez al año; la de 2025 salió también en mayo."},
    "policia-autonomica": {"fecha": "2026-10-29", "url": "https://www.euskadi.eus/bopv2/datos/2026/10/2604557a.pdf",
        "texto": "Las últimas que conocemos son la de la Ertzaintza y policías locales vascas (29 de octubre de 2026, 593 plazas) y la de Mossos d'Esquadra (8 de junio de 2026, 1.587 plazas)."},
    "fuerzas-armadas": {"fecha": "2026-01-08", "url": "https://reclutamiento.defensa.gob.es/",
        "texto": "Tropa y marinería tuvo dos ciclos en 2026: el primero abrió en enero y el segundo, con 4.523 plazas, en junio. La convocatoria de ese año salió en el BOE el 8 de enero."},
    "vigilancia-aduanera": {"fecha": "2025-12-31", "url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2025-27143",
        "texto": "La última convocatoria de Agentes salió en el BOE el 31 de diciembre de 2025."},
    "justicia": {"fecha": "2025-12-30", "url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2025-27053",
        "texto": "La última convocatoria de Gestión, Tramitación y Auxilio salió en el BOE el 30 de diciembre de 2025, con 2.305 plazas. La anterior fue el 19 de diciembre de 2024, así que conviene estar atento en estas fechas."},
    "auxiliar-administrativo": {"fecha": "2026-11-26", "url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-24839",
        "texto": "La última convocatoria de Auxiliar Administrativo del Estado salió en el BOE el 26 de noviembre de 2026, con 1.450 plazas de turno libre."},
    "prisiones": {"fecha": "2026-06-18", "url": "https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-13226",
        "texto": "La última convocatoria de Ayudantes de Instituciones Penitenciarias salió en el BOE el 18 de junio de 2026, con 1.050 plazas."},
}

ESC = html.escape


def ultima(slug: str, convs: list[dict]) -> dict | None:
    """La última convocatoria conocida del cuerpo: la anotada o, si es posterior, la de los datos."""
    fija = ULTIMAS.get(slug)
    mias = [c for c in convs if slug in c["categorias"]]
    c = max(mias, key=lambda c: c["fecha"], default=None)
    if c and slug != "prisiones" and (not fija or c["fecha"] > fija["fecha"]) and not (slug == "fuerzas-armadas" and "eservista" in c["resumen"]):
        return {"texto": f"La última que recogimos es la de {c['organismo']}, publicada el {fmt(c['fecha'])}.", "url": c["url"]}
    return {"texto": fija["texto"], "url": fija["url"]} if fija else None


def desde_txt(convs: list[dict]) -> str:
    """«septiembre de 2026»: desde cuándo hay datos (como mucho, un año)."""
    d = dt.date.fromisoformat(min((c["fecha"] for c in convs), default=hoy().isoformat()))
    return f"{MESES[d.month - 1]} de {d.year}"


def hoy() -> dt.date:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).date()


def abierta(c: dict, d: dt.date) -> bool:
    return bool(c.get("plazo")) and c["plazo"]["fin"] >= d.isoformat()


def plazas(c: dict) -> int:
    return c.get("plazas") or 0


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def fmt(iso: str) -> str:
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    d = dt.date.fromisoformat(iso)
    return f"{d.day} {meses[d.month - 1]} {d.year}"


def tabla_html(convs: list[dict], d: dt.date, mostrar_cuerpo: bool = True) -> str:
    filas = []
    for c in sorted((c for c in convs if abierta(c, d)), key=lambda c: c["plazo"]["fin"]):
        p = plazas(c)
        cuerpo = ", ".join(CUERPOS.get(k, {}).get("nombre", k) for k in c["categorias"])
        lugar = ", ".join(x for x in (c.get("provincia"), c.get("ccaa")) if x) or "Ámbito estatal"
        filas.append(
            "<tr>"
            f"<td><a href=\"{ESC(c['url'])}\" rel=\"noopener\">{ESC(c['organismo'])}</a><br><small>{ESC(c.get('resumen') or '')}</small></td>"
            + (f"<td>{ESC(cuerpo)}</td>" if mostrar_cuerpo else "")
            + f"<td>{ESC(lugar)}</td><td>{p or '—'}</td><td>{fmt(c['plazo']['fin'])}</td>"
            "</tr>")
    if not filas:
        return "<p>Ahora mismo no hay convocatorias con el plazo abierto.</p>"
    cab = "<th>Convocatoria</th>" + ("<th>Cuerpo</th>" if mostrar_cuerpo else "") + "<th>Lugar</th><th>Plazas</th><th>Fin de plazo (estimado)</th>"
    return f'<div class="tabla-envoltorio"><table class="tabla"><thead><tr>{cab}</tr></thead><tbody>{"".join(filas)}</tbody></table></div>'


def pagina_cuerpo(base: str, slug: str, info: dict, convs: list[dict], d: dt.date) -> str:
    mias = [c for c in convs if slug in c["categorias"]]
    abiertas = [c for c in mias if abierta(c, d)]
    proximo = min((c["plazo"]["fin"] for c in abiertas), default=None)
    hace_un_ano = (d - dt.timedelta(days=365)).isoformat()
    ult12 = [c for c in mias if c["fecha"] >= hace_un_ano and not c.get("sustituida")]
    n_plazas = sum(plazas(c) for c in abiertas)
    ccaa = Counter(c["ccaa"] for c in ult12 if c.get("ccaa")).most_common(6)
    anio = d.year
    nombre = info["nombre"]
    titulo = f"Oposiciones {nombre} {anio}: convocatorias abiertas, plazos y requisitos | oposición.com"
    abiertas_txt = f"{len(abiertas)} con el plazo abierto ahora" if abiertas else "avisos en cuanto se abra el plazo"
    desc = (f"Convocatorias de {nombre} en el BOE y los boletines autonómicos: {abiertas_txt}, plazos de solicitud, "
            f"enlace a las bases, requisitos y pruebas. Se actualiza a diario.")
    ult = ultima(slug, convs)
    ult_html = f'{ESC(ult["texto"])} <a href="{ESC(ult["url"])}" target="_blank" rel="noopener">Ver la fuente oficial</a>' if ult else ""
    url = f"{SITIO}/{slug}/"

    s = base
    s = re.sub(r"<title>.*?</title>", f"<title>{ESC(titulo)}</title>", s, flags=re.S)
    s = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{ESC(desc)}">', s)
    s = s.replace(f'<link rel="canonical" href="{SITIO}/">', f'<link rel="canonical" href="{url}">')
    s = s.replace(f'<meta property="og:url" content="{SITIO}/">', f'<meta property="og:url" content="{url}">')
    s = re.sub(r'<meta property="og:title" content="[^"]*">', f'<meta property="og:title" content="Oposiciones {ESC(nombre)} {anio} · oposición.com">', s)
    s = s.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  <base href="/">', 1)
    s = s.replace('href="#', f'href="/{slug}/#')
    s = s.replace('<script src="assets/config.js"></script>',
                  f'<script>window.OPOSICION_PRESET = {{ cuerpo: "{slug}" }};</script>\n  <script src="assets/config.js"></script>')

    # Portada propia del cuerpo
    a = s.index('<section class="portada">')
    b = s.index("</section>", a) + len("</section>")
    stats = [
        (str(len(abiertas)), "con plazo abierto"),
        (f"{n_plazas:,}".replace(",", ".") if n_plazas else "–", "plazas en periodo de solicitud"),
        (fmt(proximo) if proximo else "–", "próximo cierre"),
    ]
    if abiertas:
        cifras_html = f"""<div class="cifras">{"".join(f'<div class="cifra"><strong>{ESC(v)}</strong><span>{ESC(t)}</span></div>' for v, t in stats)}</div>"""
    else:
        cifras_html = f"""<div class="sin-plazo"><p><strong>Ahora mismo no hay ninguna con el plazo abierto.</strong> {ult_html}</p>
          <p><a class="boton boton--telegram boton--peq" href="https://t.me/oposicioncom" target="_blank" rel="noopener">Canal de Telegram con las convocatorias nuevas</a></p></div>"""
    ccaa_html = "".join(f'<a class="ccaa-chip" href="/#ccaa={ESC(n)}&cuerpo={slug}">{ESC(n)} <b>{k}</b></a>' for n, k in ccaa)
    portada = f'''<section class="portada portada--cuerpo">
      <div class="envoltorio">
        <nav class="migas" aria-label="Estás en"><a href="/">Inicio</a> › <span>{ESC(nombre)}</span></nav>
        <p class="portada__antetitulo">{info["icono"]} Oposiciones {ESC(nombre)} {anio}</p>
        <h1>Convocatorias de {ESC(nombre)}</h1>
        <p class="portada__sub">{ESC(info["intro"])}</p>
        {cifras_html}
        {f'<p class="actualizado">{len(ult12)} {"convocatoria recogida" if len(ult12) == 1 else "convocatorias recogidas"} desde {desde_txt(convs)}</p>' if ult12 else ""}
        {f'<div class="ccaa-top"><span>Comunidades con más convocatorias:</span>{ccaa_html}</div>' if ccaa_html else ""}
      </div>
    </section>'''
    s = s[:a] + portada + s[b:]

    # Requisitos, pruebas y psicotécnico, antes del bloque del libro
    psico = ""
    if info["psico"]:
        psico = f'''<div class="tarjeta psico">
            <img src="{PORTADA}" alt="Cubierta del libro de psicotécnicos" loading="lazy" width="90" height="127">
            <div>
              <p class="publi">Publicidad · Libro del autor de oposición.com</p>
              <h3>Esta oposición suele incluir psicotécnico</h3>
              <p>Se puede entrenar. «Oposiciones Psicotécnicos. De cero a nivel examen… y más allá» te lleva paso a paso hasta el nivel del examen. Mira en las bases qué pruebas entran en tu convocatoria.</p>
              <a class="boton boton--peq" href="{LIBRO}" target="_blank" rel="noopener sponsored">Ver el libro en Amazon</a>
              <a class="boton boton--peq boton--secundario" href="https://psicotecnicosdesdecero.com/simulacro" target="_blank" rel="noopener">Hacer un simulacro gratis</a>
            </div>
          </div>'''
    info_html = f'''<section class="envoltorio info-cuerpo" id="requisitos">
      <h2>Requisitos y pruebas habituales de {ESC(nombre)}</h2>
      <p class="info-cuerpo__nota">Información orientativa y general. Los requisitos y pruebas concretos los fija cada convocatoria: consulta siempre sus bases.</p>
      <div class="info-cuerpo__rejilla">
        <div class="tarjeta"><h3>Requisitos frecuentes</h3><ul>{"".join(f"<li>{ESC(r)}</li>" for r in info["requisitos"])}</ul></div>
        <div class="tarjeta"><h3>Fases del proceso</h3><ol>{"".join(f"<li>{ESC(p)}</li>" for p in info["pruebas"])}</ol></div>
      </div>
      {psico}
      {ACADEMIAS.get(info.get("academia"), "")}
      <h2 id="listado">Convocatorias de {ESC(nombre)} con plazo abierto</h2>
      <p class="info-cuerpo__nota">El fin de plazo es una estimación: confírmalo en las bases.</p>
      {tabla_html(mias, d, mostrar_cuerpo=False)}
      {f'<p class="info-cuerpo__nota">{ult_html}</p>' if ult_html and (not abiertas or slug == "prisiones") else ""}
    </section>

    '''
    i = s.index('<section class="libro" id="libro">')
    s = s[:i] + info_html + s[i:]
    return s


def pagina_listado(base: str, convs: list[dict], d: dt.date) -> str:
    abiertas = [c for c in convs if abierta(c, d)]
    titulo = f"Convocatorias de oposiciones con plazo abierto: Policía, Guardia Civil, Bomberos ({d.year}) | oposición.com"
    desc = f"Listado de las {len(abiertas)} convocatorias de cuerpos de seguridad y emergencias con plazo de solicitud abierto, ordenadas por fecha de cierre, con enlace al boletín oficial."
    cuerpo_html = f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><base href="/">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{ESC(titulo)}</title><meta name="description" content="{ESC(desc)}">
<link rel="canonical" href="{SITIO}/convocatorias-abiertas/"><link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="assets/styles.css"></head><body>
<header class="cabecera"><div class="envoltorio cabecera__fila"><a class="marca" href="/"><img class="marca__icono" src="assets/favicon.svg" alt="" width="34" height="34"><span class="marca__texto">oposición<span>.com</span></span></a><nav class="menu"><a href="/#buscador">Buscador</a><a href="/acerca.html">Qué es</a></nav></div></header>
<main class="pagina pagina--ancha">
<nav class="migas migas--oscuro"><a href="/">Inicio</a> › Convocatorias abiertas</nav>
<h1>Convocatorias con plazo abierto</h1>
<p>{len(abiertas)} convocatorias de Policía Local, Policía Nacional, Guardia Civil, policías autonómicas, Bomberos, Fuerzas Armadas y otros cuerpos con el plazo de solicitud abierto, ordenadas de la que cierra antes a la que cierra después. Última actualización: {fmt(d.isoformat())}. Para filtrar por cuerpo o comunidad, usa el <a href="/#buscador">buscador</a>.</p>
{tabla_html(convs, d)}
<p class="info-cuerpo__nota">Servicio informativo automático. Los plazos son estimaciones y pueden contener errores: consulta siempre las bases y el boletín oficial. El seguimiento de cada proceso es responsabilidad del aspirante.</p>
</main><script src="/assets/medir.js" defer></script></body></html>
'''
    return cuerpo_html


def miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _pct(n: int, total: int) -> str:
    return (f"{(100 * n / total):.1f}".replace(".", ",") + " %") if total else "–"


def _ranking(pares: list[tuple[str, int]], total: int, unidad: str) -> str:
    if not pares:
        return "<p>Todavía no hay datos suficientes.</p>"
    filas = "".join(
        f'<li><span class="ranking__nombre">{ESC(n)}</span>'
        f'<span class="ranking__barra"><i style="width:{max(4, round(100 * k / pares[0][1]))}%"></i></span>'
        f'<span class="ranking__n">{miles(k)} {unidad} · {_pct(k, total)}</span></li>'
        for n, k in pares)
    return f'<ol class="ranking">{filas}</ol>'


def pagina_guia(convs: list[dict], d: dt.date) -> str:
    anio = d.year
    del_anio = [c for c in convs if c["fecha"][:4] == str(anio) and not c.get("sustituida")]
    total = len(del_anio)
    total_plazas = sum(plazas(c) for c in del_anio)
    abiertas_hoy = sum(1 for c in convs if abierta(c, d))
    por_cuerpo, plazas_cuerpo, por_org, por_ccaa = Counter(), Counter(), Counter(), Counter()
    for c in del_anio:
        for k in c["categorias"]:
            nombre = CUERPOS.get(k, {}).get("nombre", k)
            por_cuerpo[nombre] += 1
            plazas_cuerpo[nombre] += plazas(c)
        por_org[c["organismo"]] += 1
        por_ccaa["Ámbito estatal" if c.get("ambito") == "Estatal" or not c.get("ccaa") else c["ccaa"]] += 1
    top_plazas = [(n, k) for n, k in plazas_cuerpo.most_common(5) if k]
    plantilla = (Path(__file__).with_name("guia.html")).read_text("utf-8")
    valores = {
        "ANIO": str(anio), "DESDE": desde_txt(del_anio), "SITIO": SITIO, "HOY_ISO": d.isoformat(), "HOY": fmt(d.isoformat()),
        "TOTAL": miles(total), "PLAZAS": miles(total_plazas), "ABIERTAS": miles(abiertas_hoy),
        "R_CUERPO": _ranking(por_cuerpo.most_common(5), total, "conv."),
        "R_PLAZAS": _ranking(top_plazas, total_plazas, "plazas"),
        "R_ORG": _ranking(por_org.most_common(5), total, "conv."),
        "R_CCAA": _ranking(por_ccaa.most_common(5), total, "conv."),
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda m: valores[m.group(1)], plantilla)


def ics(convs: list[dict], d: dt.date) -> str:
    ahora = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//oposicion.com//plazos//ES", "CALSCALE:GREGORIAN",
              "X-WR-CALNAME:Plazos de oposiciones · oposición.com", "X-WR-TIMEZONE:Europe/Madrid", "REFRESH-INTERVAL;VALUE=DURATION:P1D"]

    def esc(t: str) -> str:
        return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    for c in convs:
        if not c.get("plazo") or c["plazo"]["fin"] < (d - dt.timedelta(days=30)).isoformat():
            continue
        fin = dt.date.fromisoformat(c["plazo"]["fin"])
        cats = ", ".join(CUERPOS.get(k, {}).get("nombre", k) for k in c["categorias"])
        lineas += ["BEGIN:VEVENT", f"UID:{c['id']}@oposicion.com", f"DTSTAMP:{ahora}",
                   f"DTSTART;VALUE=DATE:{fin:%Y%m%d}", f"DTEND;VALUE=DATE:{fin + dt.timedelta(days=1):%Y%m%d}",
                   f"SUMMARY:{esc('Cierre (estimado): ' + c['organismo'] + ' · ' + cats)}",
                   f"DESCRIPTION:{esc((c.get('resumen') or '') + '. Plazo estimado: confirma en las bases. ' + c['url'])}",
                   f"URL:{c['url']}", "TRANSP:TRANSPARENT",
                   "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Cierra el plazo en 3 días", "TRIGGER:-P3D", "END:VALARM", "END:VEVENT"]
    lineas.append("END:VCALENDAR")
    # Plegado de líneas a 75 octetos (RFC 5545)
    out = []
    for l in lineas:
        b = l.encode("utf-8")
        while len(b) > 74:
            corte = 74
            while (b[corte] & 0xC0) == 0x80:
                corte -= 1
            out.append(b[:corte].decode("utf-8"))
            b = b" " + b[corte:]
        out.append(b.decode("utf-8"))
    return "\r\n".join(out) + "\r\n"


def main() -> None:
    d = hoy()
    base = (RAIZ / "index.html").read_text("utf-8")
    # El índice de arriba es solo para la portada; las páginas de cada cuerpo conservan el de abajo.
    if '<section class="envoltorio cuerpos cuerpos--arriba"' in base:
        a = base.index('<section class="envoltorio cuerpos cuerpos--arriba"')
        b = base.index("</section>", a) + len("</section>")
        indice = base[base.index("<h2", a):b - len("</section>")].rstrip()
        base = base[:a] + base[b:].lstrip()
        marca = '<section class="envoltorio cuerpos" id="cuerpos">'
        base = base.replace(marca, marca + "\n      " + indice.replace("O elige tu cuerpo", "Todos los cuerpos"), 1)
    convs = json.loads((RAIZ / "data" / "convocatorias.json").read_text("utf-8")).get("convocatorias", [])
    convs = web.preparar(convs, d)
    datos = json.loads((RAIZ / "data" / "convocatorias.json").read_text("utf-8"))
    f_fuentes = RAIZ / "data" / "fuentes.json"
    fuentes = json.loads(f_fuentes.read_text("utf-8")) if f_fuentes.exists() else {}
    (RAIZ / "data" / "web.json").write_text(json.dumps({
        "actualizado": datos.get("actualizado"),
        "fallos": web.fuentes_con_fallo(fuentes, d),
        "ultimas": {s: u for s in CUERPOS if (u := ultima(s, convs))},
        "convocatorias": [web.para_navegador(c) for c in convs],
    }, ensure_ascii=False, separators=(",", ":")), "utf-8")
    generadas = []
    for slug, info in CUERPOS.items():
        carpeta = RAIZ / slug
        carpeta.mkdir(exist_ok=True)
        (carpeta / "index.html").write_text(pagina_cuerpo(base, slug, info, convs, d), "utf-8")
        generadas.append(slug)
    (RAIZ / "data" / "plazos.ics").write_text(ics(convs, d), "utf-8")
    (RAIZ / "convocatorias-abiertas").mkdir(exist_ok=True)
    (RAIZ / "convocatorias-abiertas" / "index.html").write_text(pagina_listado(base, convs, d), "utf-8")
    generadas.append("convocatorias-abiertas")
    (RAIZ / "guia").mkdir(exist_ok=True)
    (RAIZ / "guia" / "index.html").write_text(pagina_guia(convs, d), "utf-8")
    generadas.append("guia")
    urls = [f"{SITIO}/", f"{SITIO}/acerca.html", f"{SITIO}/academias.html"] + [f"{SITIO}/{s}/" for s in generadas]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"  <url><loc>{u}</loc><lastmod>{d.isoformat()}</lastmod><changefreq>weekly</changefreq></url>" for u in urls]
    sm.append("</urlset>")
    (RAIZ / "sitemap.xml").write_text("\n".join(sm) + "\n", "utf-8")
    (RAIZ / "data" / "paginas.txt").write_text("\n".join(generadas) + "\n", "utf-8")
    print(f"Generadas {len(generadas)} páginas, web.json, plazos.ics y sitemap.xml")


if __name__ == "__main__":
    main()

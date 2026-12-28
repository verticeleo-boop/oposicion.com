"""Boletines oficiales de las comunidades autónomas.

Cada fuente devuelve publicaciones con el mismo formato que las del BOE.
Si una fuente falla (web caída, cambio de formato…), se anota en el
registro y se sigue con las demás: nunca rompe la actualización.

Fuentes comprobadas (noviembre de 2026):
  BOC (Canarias)       RSS de la sección II · Oposiciones y concursos
  BOJA (Andalucía)     Atom 2.2 Oposiciones y 5.2 Otros anuncios
  BOCM (Madrid)        sumario XML diario (incluye la Administración Local)
  BOCYL (Castilla y León) RSS del boletín completo (un resumen por día)
  BORM (Murcia)        RSS de la Comunidad Autónoma y de la Administración Local
  BOA (Aragón)         RSS del buscador por fecha
  DOG (Galicia)        RSS de Oposiciones y concursos y de Administración local
  DOE (Extremadura)    RSS de Autoridades y personal y de Anuncios
  BOPV (País Vasco)    RSS del último boletín
  DOGV (C. Valenciana) API JSON del portal (sumario por fecha)
  DOGC (Cataluña)      API del portal (sumario por número, hacia atrás)
  DOCM (Castilla-La Mancha) sumario HTML por fecha
  BOIB (Illes Balears) RSS de números + sección II en HTML
  BOC (Cantabria)      calendario + boletín HTML
  BOR (La Rioja)       sumario del portal (getBors)
  BOPA (Asturias)      sumario HTML por fecha
  BON (Navarra)        índice de boletines + sumario HTML
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import re
import time
import xml.etree.ElementTree as ET

FUENTES = [
    {"clave": "boc", "org": "Gobierno de Canarias", "boletin": "BOC", "ccaa": "Canarias", "modo": "rss",
     "urls": ["https://www.gobiernodecanarias.org/boc/feeds/capitulo/autoridades_personal_oposiciones.rss",
              "https://www.gobiernodecanarias.org/boc/feeds/capitulo/otros_anuncios.rss"]},
    {"clave": "boja", "org": "Junta de Andalucía", "boletin": "BOJA", "ccaa": "Andalucía", "modo": "rss",
     "urls": ["https://www.juntadeandalucia.es/boja/distribucion/s53.xml",
              "https://www.juntadeandalucia.es/boja/distribucion/s57.xml"]},
    {"clave": "bocm", "org": "Comunidad de Madrid", "boletin": "BOCM", "ccaa": "Comunidad de Madrid", "provincia": "Madrid", "modo": "bocm",
     "urls": ["https://www.bocm.es/sumarios.rss"]},
    {"clave": "bocyl", "org": "Junta de Castilla y León", "boletin": "BOCYL", "ccaa": "Castilla y León", "modo": "bocyl",
     "urls": ["https://bocyl.jcyl.es/rss.do"]},
    {"clave": "borm", "org": "Región de Murcia", "boletin": "BORM", "ccaa": "Región de Murcia", "provincia": "Murcia", "modo": "rss",
     "urls": ["https://www.borm.es/rss/1.xml", "https://www.borm.es/rss/8.xml"]},
    {"clave": "boa", "org": "Gobierno de Aragón", "boletin": "BOA", "ccaa": "Aragón", "modo": "boa",
     "urls": ["https://www.boa.aragon.es/cgi-bin/EBOA/BRSCGI?CMD=RSSLST&DOCS=1-300&BASE=BOLE&SEC=BOARSS&SEPARADOR=&PUBL-C={fecha}"]},
    {"clave": "dog", "org": "Xunta de Galicia", "boletin": "DOG", "ccaa": "Galicia", "modo": "rss", "org_de": "br",
     "urls": ["https://www.xunta.gal/diario-oficial-galicia/rss/Seccion7_es.rss",
              "https://www.xunta.gal/diario-oficial-galicia/rss/Seccion11_es.rss"]},
    {"clave": "doe", "org": "Junta de Extremadura", "boletin": "DOE", "ccaa": "Extremadura", "modo": "rss", "org_de": "punto",
     "urls": ["https://doe.juntaex.es/rss/rss.php?seccion=2", "https://doe.juntaex.es/rss/rss.php?seccion=5"]},
    {"clave": "bopv", "org": "Gobierno Vasco", "boletin": "BOPV", "ccaa": "País Vasco", "modo": "rss",
     "urls": ["https://www.euskadi.eus/bopv2/datos/Ultimo.xml"]},
    {"clave": "dogv", "org": "Generalitat Valenciana", "boletin": "DOGV", "ccaa": "Comunitat Valenciana", "modo": "dogv",
     "urls": ["https://dogv.gva.es/dogv-portal/dogv?date={fecha}&lang=es_es"]},
    {"clave": "dogc", "org": "Generalitat de Catalunya", "boletin": "DOGC", "ccaa": "Cataluña", "modo": "dogc",
     "urls": ["https://portaldogc.gencat.cat/eadop-rest/api/dogc/"]},
    {"clave": "docm", "org": "Junta de Comunidades de Castilla-La Mancha", "boletin": "DOCM", "ccaa": "Castilla-La Mancha", "modo": "docm",
     "urls": ["https://docm.jccm.es/docm/cambiarBoletin.do?fecha={fecha}"]},
    {"clave": "boib", "org": "Govern de les Illes Balears", "boletin": "BOIB", "ccaa": "Illes Balears", "provincia": "Illes Balears", "modo": "boib",
     "urls": ["https://www.caib.es/eboibfront/indexrss.do?lang=es"]},
    {"clave": "bocant", "org": "Gobierno de Cantabria", "boletin": "BOC Cantabria", "ccaa": "Cantabria", "provincia": "Cantabria", "modo": "bocant",
     "urls": ["https://boc.cantabria.es/boces/"]},
    {"clave": "bor", "org": "Gobierno de La Rioja", "boletin": "BOR", "ccaa": "La Rioja", "provincia": "La Rioja", "modo": "bor",
     "urls": ["https://web.larioja.org/apps/ckan-client/public/bor/getBors"]},
    {"clave": "bopa", "org": "Principado de Asturias", "boletin": "BOPA", "ccaa": "Principado de Asturias", "provincia": "Asturias", "modo": "bopa",
     "urls": ["https://miprincipado.asturias.es/bopa/ultimos-boletines?p_r_p_summaryDate={fecha}&p_r_p_summaryLastBopa=false"]},
    {"clave": "bon", "org": "Gobierno de Navarra", "boletin": "BON", "ccaa": "Comunidad Foral de Navarra", "provincia": "Navarra", "modo": "bon",
     "urls": ["https://bon.navarra.es/es/indice-boletines"]},
]

MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                      "septiembre", "octubre", "noviembre", "diciembre"], 1)}

# Debe parecer un proceso selectivo, no una subvención o un contrato.
PROCESO = re.compile(
    r"convoca|bases|proceso selectivo|pruebas selectivas|oposicion|concurso|plaza|admitid|excluid|tribunal|"
    r"aprobad|nombramiento|nombra|bolsa|oferta de empleo|oferta publica de empleo|lista|calificacion|ejercicio|"
    r"funcionari|interin|provision|seleccion|aspirantes"
)
RUIDO = re.compile(
    r"subvencion|licitacion|contrato|adjudicacion del contrato|fiestas|convenio colectivo|ordenanza|presupuesto|"
    r"expropiacion|informacion publica|sancion|ayudas? |premio|beca|vehiculo|uniformidad|vestuario|suministro"
)
ORG_TXT = re.compile(
    r"((?:Excmo\.?\s+)?(?:Ayuntamiento|Ajuntament|Concello|Cabildo(?: Insular)?|Diputaci[oó]n(?: Provincial)?|"
    r"Consell(?: Insular)?|Mancomunidad|Comarca|Consorcio|Consejer[ií]a|Agencia|Instituto|Servicio)"
    r"\s+(?:de|del|d')\s*[A-ZÁÉÍÓÚÑÜ][^,.;:()\n]{1,70})"
)
ETQ = re.compile(r"<[^>]+>")


def _texto(s: str | None) -> str:
    s = html.unescape(ETQ.sub(" ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def _fecha(s: str | None, defecto: dt.date) -> dt.date:
    s = (s or "").strip()
    for formato in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z"):
        try:
            return dt.datetime.strptime(s, formato).date()
        except ValueError:
            pass
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return dt.date(*map(int, m.groups()))
    m = re.match(r"(\d{2})/(\d{2})/(\d{2})$", s)  # BOA: mm/dd/aa
    if m:
        return dt.date(2000 + int(m.group(3)), int(m.group(1)), int(m.group(2)))
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return defecto


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _rescatar(texto: str) -> list:
    """Feed mal formado: lee cada anuncio por separado y descarta solo los ilegibles."""
    raices = []
    trozos = re.findall(r"<(item|entry)\b[^>]*>(.*?)</\1>", texto, re.S)
    for etiqueta, dentro in trozos:
        dentro = re.sub(r"&(?!#?\w+;)", "&amp;", dentro)
        dentro = re.sub(r"<(/?)\w+:(\w+)", r"<\1\2", dentro)  # prefijos sin declarar
        try:
            raices.append(ET.fromstring(f"<{etiqueta}>{dentro}</{etiqueta}>"))
        except ET.ParseError:
            continue
    if not raices:
        raise ValueError("el feed no se puede leer")
    if len(raices) < len(trozos):
        print(f"[aviso] feed mal formado: {len(trozos) - len(raices)} de {len(trozos)} anuncios ilegibles")
    return raices


def _feed(raw: bytes) -> list[dict]:
    """Lee RSS 2.0 o Atom y devuelve [{titulo, enlace, desc, fecha_txt}]."""
    texto = raw.decode("utf-8", "replace") if b"ISO-8859-1" not in raw[:120] else raw.decode("latin-1")
    texto = re.sub(r"^<\?xml[^>]*\?>", "", texto.strip())
    # Caracteres de control y «&» sueltos: no son XML válido y tumbaban el boletín entero (BOC, 12-2026)
    texto = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", texto)
    try:
        raices = [ET.fromstring(texto)]
    except ET.ParseError:
        raices = _rescatar(texto)
    out = []
    for el in (e for raiz in raices for e in raiz.iter()):
        n = _local(el.tag)
        if n not in ("item", "entry"):
            continue
        d = {"titulo": "", "enlace": "", "desc": "", "fecha_txt": ""}
        for h in el:
            hn = _local(h.tag)
            if hn == "title":
                d["titulo"] = "".join(h.itertext())
            elif hn == "link":
                d["enlace"] = (h.text or h.get("href") or "").strip()
            elif hn in ("description", "content", "summary"):
                d["desc"] = h.text if (h.text and h.text.strip()) else ET.tostring(h, encoding="unicode")
            elif hn in ("pubDate", "updated", "published", "date"):
                d["fecha_txt"] = (h.text or "").strip()
        out.append(d)
    return out


def _organismo(texto: str, defecto: str = "") -> str:
    m = ORG_TXT.search(texto)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip(" -–")
    return defecto


def _titulo_caso(s: str) -> str:
    t = s.strip().title()
    for p in (" De ", " Del ", " La ", " Las ", " Los ", " Y ", " E ", " El "):
        t = t.replace(p, p.lower())
    return t


def _publicacion(A, fuente: dict, titulo: str, enlace: str, extra: str, fecha: dt.date, organismo: str = "") -> dict | None:
    titulo = _texto(titulo)
    extra = _texto(extra)
    blob_n = A.norm(" ".join([titulo, extra]))
    cats = A.clasificar(blob_n)
    if not cats or not PROCESO.search(blob_n) or RUIDO.search(A.norm(titulo)):
        return None
    tipo = A.tipo_de(A.norm(titulo))
    org = organismo or _organismo(titulo + " " + extra, "")
    org = re.sub(r"\s*\([^)]*\)\s*$", "", org).strip()
    if not org:
        org = fuente.get("org") or fuente["ccaa"]
    prov = fuente.get("provincia", "")
    if not prov:
        on = A.norm(org + " " + titulo + " " + extra)
        for clave in sorted(A.PROVINCIAS, key=len, reverse=True):
            p, c = A.PROVINCIAS[clave]
            if c == fuente["ccaa"] and re.search(r"\b" + re.escape(clave) + r"\b", on):
                prov = p
                break
    on = A.norm(org)
    ambito = "Local" if re.search(r"ayuntamiento|ajuntament|concello|cabildo|diputacion|consell insular|mancomunidad|comarca", on) else "Autonómico"
    plazo = A.plazo_de(titulo + " " + extra, fecha) if tipo in ("convocatoria", "otros", "correccion") else None
    ident = fuente["boletin"] + "-" + hashlib.sha1(enlace.encode()).hexdigest()[:12]
    return {
        "id": ident,
        "fecha": fecha.isoformat(),
        "boletin": fuente["boletin"],
        "organismo": org,
        "departamento": fuente["ccaa"],
        "epigrafe": "",
        "titulo": titulo,
        "resumen": A.resumen_de(titulo + ". " + extra, []),
        "categorias": cats,
        "tipo": tipo,
        "ambito": ambito,
        "ccaa": fuente["ccaa"],
        "provincia": prov,
        "plazo": plazo,
        "turno": A.turnos_del_titulo(titulo + ".\n" + extra),
        "bases": "",
        "url": enlace,
        "pdf": enlace if enlace.lower().endswith(".pdf") or "/pdf" in enlace.lower() else "",
    }


# ------------------------------------------------------------------ modos

def _modo_rss(A, f, hoy, dias):
    out = []
    for url in f["urls"]:
        for it in _feed(A.http(url, accept="application/rss+xml, application/atom+xml, application/xml")):
            fecha = _fecha(it["fecha_txt"], hoy)
            if (hoy - fecha).days > dias:
                continue
            desc = it["desc"]
            org = ""
            m = re.search(r"Organismo:\s*</strong>\s*([^<]+)", desc)  # BOJA
            if m:
                org = _texto(m.group(1))
            m = re.search(r"<h5>(.*?)</h5>", html.unescape(desc), re.S)  # BOC
            if m:
                org = _texto(m.group(1)).split(" - ")[-1]
            if f["clave"] == "borm" and _texto(desc) and len(_texto(desc)) < 60 and "8.xml" in url:
                org = "Ayuntamiento de " + _texto(desc)
            if _texto(it["titulo"]).lower().startswith("sumario"):
                continue
            if f.get("org_de") == "br":  # DOG: «b) Administración local </br> Concello de …»
                partes = re.split(r"<\s*/?\s*br\s*/?\s*>", html.unescape(desc or ""))
                if len(partes) > 1:
                    org = _texto(partes[-1])
            elif f.get("org_de") == "punto":  # DOE: «CONSEJERÍA DE … . Concurso…»
                cab = _texto(desc).split(". ", 1)[0]
                if cab and cab.upper() == cab and len(cab) < 160:
                    org = _titulo_caso(cab)
            p = _publicacion(A, f, it["titulo"], it["enlace"], desc, fecha, org)
            if p:
                out.append(p)
    return out


def _modo_bocyl(A, f, hoy, dias):
    out = []
    for it in _feed(A.http(f["urls"][0], accept="application/rss+xml")):
        fecha = _fecha(it["titulo"], hoy)
        if (hoy - fecha).days > dias:
            continue
        cuerpo = html.unescape(it["desc"])
        for li in re.findall(r"<li[^>]*>(.*?)</li>", cuerpo, re.S):
            enlace = (re.search(r'href="([^"]+)"', li) or [None, ""])[1]
            ps = [_texto(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", li, re.S)]
            if not enlace or len(ps) < 2:
                continue
            cab, titulo = ps[0], " ".join(ps[1:])
            org = _titulo_caso(cab.split(" - ", 1)[-1]) if " - " in cab else ""
            p = _publicacion(A, f, titulo, enlace, cab, fecha, org)
            if p:
                out.append(p)
    return out


def _modo_bocm(A, f, hoy, dias):
    out = []
    for it in _feed(A.http(f["urls"][0], accept="application/rss+xml")):
        m = re.search(r"BOCM-(\d{4})(\d{2})(\d{2})/(\d+)", it["enlace"])
        if not m:
            continue
        fecha = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if (hoy - fecha).days > dias:
            continue
        y, mo, d, num = m.groups()
        url = f"https://www.bocm.es/boletin/CM_Boletin_BOCM/{y}/{mo}/{d}/BOCM-{y}{mo}{d}{num}.xml"
        raiz = ET.fromstring(A.http(url, accept="application/xml"))
        for org_el in raiz.iter("organismo"):
            org = _titulo_caso(org_el.get("nombre", ""))
            for disp in org_el.iter("disposicion"):
                titulo = (disp.findtext("titulo") or "").strip()
                enlace = (disp.findtext("url_html") or "").strip()
                if not enlace:
                    continue
                p = _publicacion(A, f, titulo, enlace, org, fecha, org)
                if p:
                    p["pdf"] = (disp.findtext("url_pdf") or "").strip()
                    out.append(p)
    return out


def _modo_boa(A, f, hoy, dias):
    out = []
    for k in range((dias if dias > 10 else min(dias, 7)) + 1):
        fecha = hoy - dt.timedelta(days=k)
        if fecha.weekday() >= 5:
            continue
        url = f["urls"][0].format(fecha=f"{fecha:%Y%m%d}")
        try:
            items = _feed(A.http(url, accept="application/rss+xml"))
        except ET.ParseError:
            continue
        for it in items:
            enlace = it["enlace"]
            if enlace.startswith("/"):
                enlace = "https://www.boa.aragon.es" + enlace
            titulo = re.sub(r"^BOA \d\d/\d\d/\d\d\s*-\s*", "", it["titulo"])
            p = _publicacion(A, f, titulo, enlace, "", fecha)
            if p:
                out.append(p)
    return out


def _dias_habiles(hoy, dias, tope=10):
    for k in range((dias if dias > 10 else min(dias, tope)) + 1):  # más de 10: recupera días perdidos
        f = hoy - dt.timedelta(days=k)
        if f.weekday() < 5:
            yield f


def _fecha_es(texto: str) -> dt.date | None:
    m = re.search(r"(\d{1,2}) de ([a-záéíóú]+) de (\d{4})", texto.lower())
    if m and m.group(2) in MESES:
        return dt.date(int(m.group(3)), MESES[m.group(2)], int(m.group(1)))
    return None


def _modo_dogv(A, f, hoy, dias):
    import json
    out = []
    for fecha in _dias_habiles(hoy, dias):
        try:
            datos = json.loads(A.http(f["urls"][0].format(fecha=fecha.isoformat())))
        except Exception:  # noqa: BLE001  (día sin boletín)
            continue
        for d in datos.get("disposiciones") or []:
            pdf = d.get("urlPdf") or ""
            enlace = "https://dogv.gva.es/datos" + pdf if pdf else ""
            if not enlace:
                continue
            extra = " ".join(filter(None, [(d.get("seccion") or {}).get("descripcion", ""), (d.get("subseccion") or {}).get("descripcion", "")]))
            p = _publicacion(A, f, d.get("titulo", ""), enlace, extra, _fecha(d.get("fechaPublicacion"), fecha), d.get("organismo", ""))
            if p:
                out.append(p)
    return out


def _dogc_docs(nodo, org=""):
    titulo = nodo.get("title", "")
    if titulo and not re.match(r"(Ayuntamientos|Consejos Comarcales|Diputaciones|Entidades)", titulo):
        org = titulo
    for d in nodo.get("document") or []:
        yield org, d
    for hijo in (nodo.get("header") or []) + (nodo.get("subheader") or []):
        yield from _dogc_docs(hijo, org)


def _post_compatible(url: str, datos: bytes, cab: dict) -> bytes:
    """POST con un contexto TLS que acepta el intercambio de claves RSA que usa
    el servidor del DOGC (Python lo excluye por defecto). El certificado se sigue
    verificando."""
    import ssl
    import urllib.request
    ctx = ssl.create_default_context()
    ctx.set_ciphers("DEFAULT")
    ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0)
    ultimo = None
    for i in range(2):
        try:
            req = urllib.request.Request(url, data=datos, headers={"User-Agent": "oposicion.com (+https://oposición.com)",
                                                                 "Accept": "application/json", **cab})
            with urllib.request.urlopen(req, timeout=40, context=ctx) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            ultimo = e
            time.sleep(2)
    raise RuntimeError(f"No se pudo descargar {url}: {ultimo}")


def _modo_dogc(A, f, hoy, dias):
    import json
    base = f["urls"][0]
    cab = {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "Referer": "https://dogc.gencat.cat/"}
    def post(url, data=None, headers=None):
        return _post_compatible(url, data, headers or {})
    ult = json.loads(post(base + "summaryLastPublishedDOGC", data=b"language=es", headers=cab))
    num = int(ult["sumaris"][0]["numDOGC"])
    out = []
    for _ in range(dias + 1):
        try:
            s = json.loads(post(base + "summaryDOGC", data=f"numDOGC={num}&language=es".encode(), headers=cab))["sumaris"][0]
        except Exception:  # noqa: BLE001
            break
        fecha = _fecha(s.get("dateDOGC"), hoy)
        if (hoy - fecha).days > dias:
            break
        for sec in s.get("section") or []:
            for org, d in _dogc_docs({"header": sec.get("header") or []}):
                enlace = d.get("linkDownloadDocumentPDF") or ""
                if enlace:
                    p = _publicacion(A, f, d.get("title", ""), enlace, sec.get("title", ""), fecha, org if org != sec.get("title") else "")
                    if p:
                        out.append(p)
        if not s.get("previousNumDOGC"):
            break
        num = int(s["previousNumDOGC"])
    return out


def _modo_docm(A, f, hoy, dias):
    out = []
    for fecha in _dias_habiles(hoy, dias):
        try:
            t = A.http(f["urls"][0].format(fecha=f"{fecha:%Y%m%d}"), accept="text/html").decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        org = ""
        for m in re.finditer(r'<h4 class\s*=\s*"tituloOrganismo">(.*?)</h4>|<p class\s*=\s*"sumario">(.*?)</p>', t, re.S):
            if m.group(1) is not None:
                org = _texto(m.group(1))
                continue
            bloque = m.group(2)
            enl = re.search(r'href="([^"]+)"', bloque)
            if not enl:
                continue
            enlace = "https://docm.jccm.es/docm/" + html.unescape(enl.group(1)).lstrip("./")
            fe = re.search(r"ruta=(\d{4})/(\d{2})/(\d{2})/", enlace)
            fpub = dt.date(*map(int, fe.groups())) if fe else fecha
            p = _publicacion(A, f, bloque, enlace, "", fpub, org)
            if p:
                out.append(p)
    return out


def _modo_boib(A, f, hoy, dias):
    out = []
    for it in _feed(A.http(f["urls"][0], accept="application/rss+xml"))[:12]:
        fecha = _fecha(it["fecha_txt"], hoy)
        if (hoy - fecha).days > dias:
            continue
        portada = A.http(it["enlace"], accept="text/html").decode("utf-8", "replace")
        sec = re.search(r'href="(/eboibfront/es/\d{4}/\d+/seccion-ii-[^"]+)"', portada)
        if not sec:
            continue
        t = A.http("https://www.caib.es" + sec.group(1), accept="text/html").decode("utf-8", "replace")
        for caja in re.findall(r'<div class="caja">(.*?)</ul>\s*</div>', t, re.S):
            h = re.search(r'<h3 class="organisme">(.*?)</h3>', caja, re.S)
            org = ""
            if h:
                fuerte = re.search(r"<strong>(.*?)</strong>", h.group(1), re.S)
                org = _titulo_caso(_texto(fuerte.group(1) if fuerte else h.group(1)))
            for li in re.findall(r"<li>\s*<p>(.*?)</p>(.*?)</ul>", caja, re.S):
                enl = re.search(r'href="(https://www\.caib\.es/eboibfront/es/[^"]+)"\s+class="html"', li[1]) or \
                      re.search(r'class="html"[^>]*href="([^"]+)"|href="([^"]+)"[^>]*>\s*Versión HTML', li[1])
                enlace = next((g for g in (enl.groups() if enl else []) if g), "")
                if not enlace:
                    enlace = it["enlace"]
                p = _publicacion(A, f, li[0], enlace, "", fecha, org)
                if p:
                    out.append(p)
    return out


def _modo_bocant(A, f, hoy, dias):
    out = []
    base = f["urls"][0]
    try:
        cal = A.http(base, accept="text/html", intentos=1).decode("latin-1")
    except Exception:  # noqa: BLE001  (algunas redes solo responden por http)
        base = base.replace("https://", "http://")
        cal = A.http(base, accept="text/html", intentos=1).decode("latin-1")
    ids = sorted({int(x) for x in re.findall(r"verBoletin\.do\?idBolOrd=(\d+)", cal)}, reverse=True)[:dias + 1]
    for ident in ids:
        t = A.http(f"{base}verBoletin.do?idBolOrd={ident}", accept="text/html").decode("latin-1")
        fecha = _fecha_es(_texto(re.search(r"Oficial de Cantabria:\s*([^<,]+)", t).group(1)) if re.search(r"Oficial de Cantabria:\s*([^<,]+)", t) else "") or hoy
        if (hoy - fecha).days > dias:
            continue
        org = ""
        for m in re.finditer(r'<span class="spanH4">(.*?)</span>|<p>((?:(?!<p>).)*?)</p>\s*<div class="enlacesDoc">\s*<div class="tipoPDFanuncio">\s*<a href="(verAnuncioAction\.do\?idAnuBlob=\d+)"', t, re.S):
            if m.group(1) is not None:
                org = _texto(m.group(1))
                continue
            enlace = "https://boc.cantabria.es/boces/" + m.group(3)
            p = _publicacion(A, f, m.group(2), enlace, "", fecha, org)
            if p:
                out.append(p)
    return out


def _modo_bor(A, f, hoy, dias):
    import json
    import urllib.parse
    out = []
    for fecha in _dias_habiles(hoy, dias):
        cuerpo = urllib.parse.urlencode({"date": fecha.strftime("%a %b %d %Y 00:00:00 GMT+0000"), "numero": "", "getDetalleBOR": "true"}).encode()
        try:
            datos = json.loads(A.http(f["urls"][0], data=cuerpo, headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                                                                              "X-Requested-With": "XMLHttpRequest"}))
        except Exception:  # noqa: BLE001
            continue
        t = (datos.get("data") or {}).get("bor") or ""
        if "anuncio_text" not in t:
            continue
        org = ""
        for m in re.finditer(r'<div class="organo"><h5>(.*?)</h5>|<li class="anuncio_text">\s*<a href="([^"]+)"[^>]*>(.*?)</a>', t, re.S):
            if m.group(1) is not None:
                org = _titulo_caso(_texto(m.group(1)))
                continue
            enlace = re.sub(r"\s+", "", m.group(2))
            p = _publicacion(A, f, m.group(3), enlace, "", fecha, org)
            if p:
                out.append(p)
    return out


def _modo_bopa(A, f, hoy, dias):
    out = []
    for fecha in _dias_habiles(hoy, dias, tope=4):
        try:
            t = A.http(f["urls"][0].format(fecha=f"{fecha:%d}%2F{fecha:%m}%2F{fecha:%Y}"), accept="text/html", intentos=1).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        i = t.find('id="bopa-boletin"')
        if i < 0:
            continue
        t = t[i:]
        h5 = org = ""
        for m in re.finditer(r"<h5>(.*?)</h5>|<h6[^>]*>(.*?)</h6>|<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", t, re.S):
            if m.group(1) is not None:
                h5, org = _texto(m.group(1)), ""
                continue
            if m.group(2) is not None:
                org = _texto(m.group(2))
                if h5.upper() == "AYUNTAMIENTOS" and org.upper().startswith(("DE ", "DEL ")):
                    org = "Ayuntamiento " + org
                org = _titulo_caso(org)
                continue
            pdf = re.search(r'href="(/bopa/\d{4}/\d{2}/\d{2}/[^"]+\.pdf)"', m.group(4))
            if not pdf:
                continue
            p = _publicacion(A, f, m.group(3), "https://miprincipado.asturias.es" + pdf.group(1), h5, fecha, org)
            if p:
                out.append(p)
    return out


def _modo_bon(A, f, hoy, dias):
    out = []
    indice = A.http(f["urls"][0], accept="text/html").decode("utf-8", "replace")
    for url, etiqueta in re.findall(r'href="(https://bon\.navarra\.es/es/boletin/-/sumario/\d{4}/\d+)"[^>]*>(.*?)</a>', indice, re.S):
        fecha = _fecha_es(_texto(etiqueta))
        if not fecha or (hoy - fecha).days > dias:
            continue
        t = A.http(url, accept="text/html").decode("utf-8", "replace")
        ambito = org = ""
        for m in re.finditer(r'<p class="hd r-hn3 b-ambito">(.*?)</p>|<p class="hd r-hn6 b-denominacion">(.*?)</p>|'
                             r'<p class="hd r-hn4 b-seccion">(.*?)</p>|<a href="(https://bon\.navarra\.es/es/anuncio/-/texto/[^"]+)"[^>]*>(.*?)</a>', t, re.S):
            if m.group(1) is not None:
                ambito, org = _texto(m.group(1)), ""
            elif m.group(3) is not None:
                org = ""
            elif m.group(2) is not None:
                nombre = _texto(m.group(2))
                if ambito.startswith("2") and not re.match(r"(CONCEJO|MANCOMUNIDAD|CONSORCIO|AGRUPACI|JUNTA|VALLE|COMUNIDAD)", nombre.upper()):
                    nombre = "Ayuntamiento de " + nombre.title()
                org = _titulo_caso(nombre) if nombre.isupper() else nombre
            else:
                p = _publicacion(A, f, m.group(5), m.group(4), "", fecha, org)
                if p:
                    out.append(p)
    return out


MODOS = {"rss": _modo_rss, "bocyl": _modo_bocyl, "bocm": _modo_bocm, "boa": _modo_boa,
         "dogv": _modo_dogv, "dogc": _modo_dogc, "docm": _modo_docm, "boib": _modo_boib,
         "bocant": _modo_bocant, "bor": _modo_bor, "bopa": _modo_bopa, "bon": _modo_bon}


class _Agotado(BaseException):
    """Una fuente ha consumido su tiempo máximo (no la capturan los «except Exception»)."""


class _Limitado:
    """Envuelve el módulo principal: un solo reintento y tiempo máximo por boletín,
    para que un boletín lento o caído no retrase toda la actualización."""

    def __init__(self, A, segundos: float):
        self._A, self._fin = A, time.monotonic() + segundos
        self.bien, self.fallos = 0, []

    def __getattr__(self, nombre):
        return getattr(self._A, nombre)

    def http(self, url, **k):
        if time.monotonic() > self._fin:
            raise _Agotado("tiempo máximo agotado")
        k.setdefault("intentos", 2)
        try:
            r = self._A.http(url, **k)
        except Exception as e:
            if getattr(e, "code", None) != 404:  # 404: ese día no hubo boletín
                self.fallos.append(str(e)[:160])
            raise
        self.bien += 1
        return r


def dias_de(previo: dict, hoy: dt.date, dias: int) -> int:
    """Una fuente que vuelve tras una avería se lee desde el último día que funcionó."""
    if not previo.get("ultimo_ok") or not dias:
        return dias
    return min(max(dias, (hoy - dt.date.fromisoformat(previo["ultimo_ok"][:10])).days + 1), 45)


def recorrer(A, hoy: dt.date, dias: int, previas: dict | None = None) -> tuple[list[dict], dict]:
    """Devuelve (publicaciones, estado por fuente)."""
    todas, estado = [], {}
    for f in FUENTES:
        inicio = time.monotonic()
        try:
            atras = dias_de((previas or {}).get(f["clave"], {}), hoy, dias)
            lim = _Limitado(A, 150 if atras <= 10 else 400)
            pubs = MODOS[f["modo"]](lim, f, hoy, atras)
            if lim.fallos and not lim.bien:  # varios modos saltan los días que no se pueden leer
                raise RuntimeError(lim.fallos[-1])
            vistos = set()
            pubs = [p for p in pubs if not (p["id"] in vistos or vistos.add(p["id"]))]
            todas += pubs
            estado[f["clave"]] = {"ok": True, "n": len(pubs)}
            if lim.fallos:
                estado[f["clave"]]["parcial"] = len(lim.fallos)
                print(f"  [aviso] {f['boletin']}: {len(lim.fallos)} páginas sin leer; se reintentan en la próxima ejecución")
            print(f"  {f['boletin']:6} ({f['ccaa']}): {len(pubs)} publicaciones relevantes")
        except (Exception, _Agotado) as e:  # noqa: BLE001
            estado[f["clave"]] = {"ok": False, "error": str(e)[:200]}
            print(f"  {f['boletin']:6} ({f['ccaa']}): ERROR {e}")
        print(f"         ({time.monotonic() - inicio:.0f} s)")
    return todas, estado

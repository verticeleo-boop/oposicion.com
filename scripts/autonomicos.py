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
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import re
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
]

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
    try:
        return dt.datetime.strptime(s, "%a, %d %b %Y %H:%M:%S %z").date()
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


def _feed(raw: bytes) -> list[dict]:
    """Lee RSS 2.0 o Atom y devuelve [{titulo, enlace, desc, fecha_txt}]."""
    texto = raw.decode("utf-8", "replace") if b"ISO-8859-1" not in raw[:120] else raw.decode("latin-1")
    texto = re.sub(r"^<\?xml[^>]*\?>", "", texto.strip())
    raiz = ET.fromstring(texto)
    out = []
    for el in raiz.iter():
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
    for k in range(min(dias, 7) + 1):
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


MODOS = {"rss": _modo_rss, "bocyl": _modo_bocyl, "bocm": _modo_bocm, "boa": _modo_boa}


def recorrer(A, hoy: dt.date, dias: int) -> tuple[list[dict], dict]:
    """Devuelve (publicaciones, estado por fuente)."""
    todas, estado = [], {}
    for f in FUENTES:
        try:
            pubs = MODOS[f["modo"]](A, f, hoy, dias)
            vistos = set()
            pubs = [p for p in pubs if not (p["id"] in vistos or vistos.add(p["id"]))]
            todas += pubs
            estado[f["clave"]] = {"ok": True, "n": len(pubs)}
            print(f"  {f['boletin']:6} ({f['ccaa']}): {len(pubs)} publicaciones relevantes")
        except Exception as e:  # noqa: BLE001
            estado[f["clave"]] = {"ok": False, "error": str(e)[:200]}
            print(f"  {f['boletin']:6} ({f['ccaa']}): ERROR {e}")
    return todas, estado

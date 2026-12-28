#!/usr/bin/env python3
"""
Recopilador de convocatorias de oposiciones de seguridad y emergencias
para oposición.com.

Fuente: API de datos abiertos del BOE (sumario diario, sección II.B
"Oposiciones y concursos"). De cada disposición se lee el XML completo para
saber qué plaza es, dónde se publicaron las bases (BOP, BOC, boletín
autonómico...) y cuál es el plazo de solicitudes.

Solo usa la biblioteca estándar de Python.

Variables de entorno opcionales:
  DIAS_ATRAS            días a revisar (por defecto 10; 75 si no hay datos)
  TELEGRAM_BOT_TOKEN    token del bot de Telegram
  TELEGRAM_CHAT_ID      @canal o id del chat donde publicar
  OPOSICION_CLAVE       clave para leer los suscriptores de Supabase
  SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import smtplib
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, format_datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "data"
F_CONV = DATOS / "convocatorias.json"
F_VISTOS = DATOS / "vistos.json"
F_FEED = DATOS / "feed.xml"
F_FUENTES = DATOS / "fuentes.json"

SITIO = "https://xn--oposicin-13a.com"
SITIO_VISIBLE = "oposición.com"
SUPABASE_URL = "https://mzmoxmghedaejybsylcy.supabase.co"
SUPABASE_ANON = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im16bW94bWdoZWRhZWp5YnN5bGN5Iiwicm9sZSI6"
    "ImFub24iLCJpYXQiOjE3NzM5MTAyMDMsImV4cCI6MjA4OTQ4NjIwM30.bKS-7ImARGmAIgAIFm2tcSer0x5jHvK0jc0U_leYOxA"
)
UA = "oposicion.com-bot/1.0 (+https://xn--oposicin-13a.com)"
CONSERVAR_DIAS = 400
# Súbelo cuando se añada un cuerpo nuevo: fuerza a releer los últimos 105 días
# del BOE (sin avisar por Telegram de lo antiguo).
VERSION_CLASIFICACION = 4
LIBRO_URL = "https://www.amazon.es/dp/B0HT6R97CM"

# --------------------------------------------------------------------------
# Utilidades de texto
# --------------------------------------------------------------------------

def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.lower()).strip()


NUMEROS = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13,
    "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18,
    "diecinueve": 19, "veinte": 20, "veintiun": 21, "veintiuno": 21, "veintiuna": 21,
    "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25,
    "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50,
}
CENTENAS = {"cien": 100, "ciento": 100, "doscient": 200, "trescient": 300, "cuatrocient": 400, "quinient": 500,
            "seiscient": 600, "setecient": 700, "ochocient": 800, "novecient": 900}
DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90}


def _con_tildes(p: str) -> str:
    """El mismo patrón vale para el texto original («Veintidós») y para el normalizado."""
    return p.replace("tidos", "tid[oó]s").replace("titres", "titr[eé]s").replace("iseis", "is[eé]is").replace("tiun", "ti[uú]n")


_SUELTOS = _con_tildes("|".join(sorted((k for k in NUMEROS if k not in DECENAS), key=len, reverse=True)))
_HASTA_99 = rf"(?:(?:{'|'.join(DECENAS)})(?:\s+y\s+(?:un[oa]?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve))?|{_SUELTOS})"
_CIEN = r"(?:ciento|cien|(?:doscient|trescient|cuatrocient|quinient|seiscient|setecient|ochocient|novecient)[oa]s)"
# Una sola captura: «2.704», «126», «noventa y tres», «ciento veintidós»
NUM_RE = rf"(\d{{1,3}}(?:\.\d{{3}})+|\d{{1,4}}|{_CIEN}(?:\s+{_HASTA_99})?|{_HASTA_99})"


def a_numero(t: str) -> int | None:
    t = norm(t)
    t = t.replace(".", "") if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t) else t  # 1.050 -> 1050
    if t.isdigit():
        return int(t)
    total = 0
    for p in t.split():
        if p == "y":
            continue
        n = NUMEROS.get(p) or DECENAS.get(p) or CENTENAS.get(p) or CENTENAS.get(re.sub(r"[oa]s$", "", p))
        if not n:
            return None
        total += n
    return total or None

# --------------------------------------------------------------------------
# Clasificación
# --------------------------------------------------------------------------

CATEGORIAS = [
    ("guardia-civil", r"guardia civil"),
    ("policia-nacional", r"policia nacional|cuerpo nacional de policia|direccion general de la policia|escala basica de policia"),
    ("policia-autonomica", r"mossos d.esquadra|ertzaintza|policia foral|policia canaria|policia autonomica|policia de la generalitat|policia autonomica"),
    ("policia-local", r"policia local|policia municipal|guardia urbana|vigilante municipal|auxiliar(es)? de policia|agente(s)? de (la )?policia|subinspector(es)? de policia|oficial(es)? de (la )?policia|inspector(es)? de (la )?policia local|polizia|policia portuaria"),
    ("bomberos", r"bomber|extincion de incendios|prevencion y extincion|salvamento y extincion|cabo de incendios|sargento de incendios|\bspeis?\b|\bsepei\b"),
    ("forestales", r"agente(s)? forestal|agente(s)? medioambiental|agente(s)? de medio ambiente|agente(s)? rural|guarda(s)? (forestal|rural|de campo|de caza|mayor)|guarderia forestal|agentes de proteccion de la naturaleza|celadores? forestal"),
    ("fuerzas-armadas", r"fuerzas armadas|tropa y marineria|militar(es)? de complemento|militar(es)? de tropa|guardia real|ejercito de tierra|ejercito del aire|infanteria de marina|escala de suboficiales|academia general militar|reservista|cuerpo de musicas militares|ensenanza militar|centros docentes militares"),
    ("prisiones", r"instituciones penitenciarias|ayudantes? de instituciones|cuerpo de ayudantes de ip"),
    ("vigilancia-aduanera", r"vigilancia aduanera"),
    ("justicia", r"gestion procesal|tramitacion procesal|auxilio judicial|cuerpos? generales? de la administracion de justicia|letrados de la administracion de justicia|medicos forenses|instituto nacional de toxicologia|cuerpo de gestion procesal|cuerpo de tramitacion|cuerpo de auxilio"),
    ("emergencias", r"agente(s)? de movilidad|proteccion civil|tecnico(s)? de emergencias|operador(es)? de (sala|emergencias|112)|\b112\b|socorrista|salvamento maritimo|salvamento acuatico|vigilante(s)? de seguridad|guardas? de seguridad|agente(s)? de seguridad"),
]
CAT_RE = [(c, re.compile(p)) for c, p in CATEGORIAS]

# Títulos de ministerios/órganos estatales: solo descargamos el XML si
# el título o el epígrafe ya suenan a cuerpos de seguridad.
PISTA_TITULO = re.compile(
    r"polic|bomber|guardia|incendio|seguridad|emergencia|militar|armad|ejercito|tropa|"
    r"penitenciari|aduaner|forestal|medioambiental|medio ambiente|rural|movilidad|"
    r"proteccion civil|mossos|ertzain|vigilan|salvamento|socorr|agente|procesal|judicial|forense|toxicologia"
)
# Departamentos donde el título es genérico ("referente a la convocatoria
# para proveer varias plazas") y hay que leer siempre el texto.
DEP_SIEMPRE = re.compile(r"administracion local|comunidad|comunitat|generalitat|junta de|gobierno de|principado|region de|xunta|illes balears|ciudad de (ceuta|melilla)|canarias|pais vasco|cataluna|euskadi")
DEP_NUNCA = re.compile(r"universidad|poder judicial|tribunal constitucional|tribunal de cuentas|consejo de estado|banco de espana|cortes generales|congreso|senado|defensor del pueblo")

TIPOS = [
    ("correccion", r"correccion de error|se corrigen error|se corrige error|rectifica|enmiendas? de error|se precisa el contenido"),
    ("listas", r"admitid|excluid"),
    ("resultados", r"aprobad|nombra|superad|calificacion|adjudica|resuelve|seleccionad|declara desiert|relacion definitiva|propuesta de"),
    ("fechas", r"tribunal|fecha|lugar de celebracion|sorteo|calendario|primer ejercicio|realizacion de"),
    ("oep", r"oferta de empleo publico|oferta publica de empleo"),
    ("convocatoria", r"convoca|convocatoria|bases|proceso selectivo|pruebas selectivas|proveer"),
]
TIPO_RE = [(t, re.compile(p)) for t, p in TIPOS]

PROVINCIAS = {
    "a coruna": ("A Coruña", "Galicia"), "la coruna": ("A Coruña", "Galicia"), "coruna": ("A Coruña", "Galicia"),
    "alava": ("Araba/Álava", "País Vasco"), "araba": ("Araba/Álava", "País Vasco"),
    "albacete": ("Albacete", "Castilla-La Mancha"), "alicante": ("Alicante", "Comunitat Valenciana"),
    "alacant": ("Alicante", "Comunitat Valenciana"), "almeria": ("Almería", "Andalucía"),
    "asturias": ("Asturias", "Principado de Asturias"), "avila": ("Ávila", "Castilla y León"),
    "badajoz": ("Badajoz", "Extremadura"), "barcelona": ("Barcelona", "Cataluña"),
    "bizkaia": ("Bizkaia", "País Vasco"), "vizcaya": ("Bizkaia", "País Vasco"),
    "burgos": ("Burgos", "Castilla y León"), "caceres": ("Cáceres", "Extremadura"),
    "cadiz": ("Cádiz", "Andalucía"), "cantabria": ("Cantabria", "Cantabria"),
    "castellon": ("Castellón", "Comunitat Valenciana"), "castello": ("Castellón", "Comunitat Valenciana"),
    "ciudad real": ("Ciudad Real", "Castilla-La Mancha"), "cordoba": ("Córdoba", "Andalucía"),
    "cuenca": ("Cuenca", "Castilla-La Mancha"), "gipuzkoa": ("Gipuzkoa", "País Vasco"),
    "guipuzcoa": ("Gipuzkoa", "País Vasco"), "girona": ("Girona", "Cataluña"), "gerona": ("Girona", "Cataluña"),
    "granada": ("Granada", "Andalucía"), "guadalajara": ("Guadalajara", "Castilla-La Mancha"),
    "huelva": ("Huelva", "Andalucía"), "huesca": ("Huesca", "Aragón"),
    "illes balears": ("Illes Balears", "Illes Balears"), "islas baleares": ("Illes Balears", "Illes Balears"),
    "baleares": ("Illes Balears", "Illes Balears"), "mallorca": ("Illes Balears", "Illes Balears"),
    "menorca": ("Illes Balears", "Illes Balears"), "eivissa": ("Illes Balears", "Illes Balears"), "ibiza": ("Illes Balears", "Illes Balears"),
    "jaen": ("Jaén", "Andalucía"), "la rioja": ("La Rioja", "La Rioja"),
    "las palmas": ("Las Palmas", "Canarias"), "gran canaria": ("Las Palmas", "Canarias"),
    "lanzarote": ("Las Palmas", "Canarias"), "fuerteventura": ("Las Palmas", "Canarias"),
    "leon": ("León", "Castilla y León"), "lleida": ("Lleida", "Cataluña"), "lerida": ("Lleida", "Cataluña"),
    "lugo": ("Lugo", "Galicia"), "madrid": ("Madrid", "Comunidad de Madrid"), "malaga": ("Málaga", "Andalucía"),
    "murcia": ("Murcia", "Región de Murcia"), "navarra": ("Navarra", "Comunidad Foral de Navarra"),
    "ourense": ("Ourense", "Galicia"), "orense": ("Ourense", "Galicia"), "palencia": ("Palencia", "Castilla y León"),
    "pontevedra": ("Pontevedra", "Galicia"), "salamanca": ("Salamanca", "Castilla y León"),
    "santa cruz de tenerife": ("Santa Cruz de Tenerife", "Canarias"), "tenerife": ("Santa Cruz de Tenerife", "Canarias"),
    "la palma": ("Santa Cruz de Tenerife", "Canarias"), "la gomera": ("Santa Cruz de Tenerife", "Canarias"),
    "el hierro": ("Santa Cruz de Tenerife", "Canarias"),
    "segovia": ("Segovia", "Castilla y León"), "sevilla": ("Sevilla", "Andalucía"), "soria": ("Soria", "Castilla y León"),
    "tarragona": ("Tarragona", "Cataluña"), "teruel": ("Teruel", "Aragón"), "toledo": ("Toledo", "Castilla-La Mancha"),
    "valencia": ("Valencia", "Comunitat Valenciana"), "valladolid": ("Valladolid", "Castilla y León"),
    "zamora": ("Zamora", "Castilla y León"), "zaragoza": ("Zaragoza", "Aragón"),
    "ceuta": ("Ceuta", "Ceuta"), "melilla": ("Melilla", "Melilla"),
}
CCAA_DEP = [
    (r"andaluc", "Andalucía"), (r"aragon", "Aragón"), (r"asturias", "Principado de Asturias"),
    (r"illes balears|islas baleares", "Illes Balears"), (r"canarias", "Canarias"), (r"cantabria", "Cantabria"),
    (r"castilla-la mancha|castilla la mancha", "Castilla-La Mancha"), (r"castilla y leon", "Castilla y León"),
    (r"cataluna|catalunya|generalitat de catalunya", "Cataluña"), (r"valenciana", "Comunitat Valenciana"),
    (r"extremadura", "Extremadura"), (r"galicia|xunta", "Galicia"), (r"comunidad de madrid", "Comunidad de Madrid"),
    (r"murcia", "Región de Murcia"), (r"navarra", "Comunidad Foral de Navarra"), (r"pais vasco|euskadi", "País Vasco"),
    (r"la rioja", "La Rioja"), (r"ceuta", "Ceuta"), (r"melilla", "Melilla"),
]

FESTIVOS = {(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)}


def viernes_santo(anio: int) -> dt.date:
    """Dos días antes del Domingo de Pascua (algoritmo de Butcher)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    mes, dia = divmod(h + m - 7 * n + 114, 31)
    return dt.date(anio, mes, dia + 1) - dt.timedelta(days=2)


def es_habil(d: dt.date) -> bool:
    return d.weekday() < 5 and (d.month, d.day) not in FESTIVOS and d != viernes_santo(d.year)


def fin_de_plazo(pub: dt.date, dias: int, tipo: str) -> dt.date:
    """Estimación del último día (Ley 39/2015, art. 30)."""
    if tipo == "habiles":
        d, n = pub, 0
        while n < dias:
            d += dt.timedelta(days=1)
            if es_habil(d):
                n += 1
        return d
    d = pub + dt.timedelta(days=dias)
    while not es_habil(d):
        d += dt.timedelta(days=1)
    return d


PLAZO_RE = re.compile(
    r"plazo (?:de (?:presentacion|admision|entrega)(?: de (?:las )?(?:solicitudes|instancias|solicitudes de participacion))?|para (?:presentar|la presentacion de) (?:las )?(?:solicitudes|instancias))"
    r"[^.]{0,140}?\b" + NUM_RE + r"\s+dias\s+(habiles|naturales)"
)
PLAZO_RE2 = re.compile(r"\b" + NUM_RE + r"\s+dias\s+(habiles|naturales)[^.]{0,120}?(?:solicitudes|instancias)")
PLAZAS_RE = re.compile(r"\b" + NUM_RE + r"\s+(plazas?|puestos?)\s+(?:de|del)\s+([^.;:,]{3,120})", re.I)
ORG_RE = re.compile(
    r",\s+(?:del|de la|de los|de las|de l')\s+((?:Ayuntamiento|Ajuntament|Concello|Diputación|Diputació|Cabildo|Consell|Mancomunidad|Mancomunitat|Consorcio|Consorci|Comarca|Junta|Agrupación|Área Metropolitana|Entidad|Organismo|Instituto|Patronato|Gerencia|Ciudad)[^,]*?)(?:,|\s+referente|\s+por la|\s+sobre|\s+de convocatoria|\.$)"
)


def lista(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]

# --------------------------------------------------------------------------
# Red
# --------------------------------------------------------------------------

def http(url: str, accept: str = "application/json", intentos: int = 3, data: bytes | None = None, headers: dict | None = None) -> bytes:
    h = {"User-Agent": UA, "Accept": accept}
    if headers:
        h.update(headers)
    ultimo = None
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, data=data, headers=h)
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            ultimo = e
        except Exception as e:  # noqa: BLE001
            ultimo = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"No se pudo descargar {url}: {ultimo}")


def sumario(fecha: dt.date) -> dict | None:
    url = f"https://www.boe.es/datosabiertos/api/boe/sumario/{fecha:%Y%m%d}"
    try:
        return json.loads(http(url))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None  # domingo o día sin BOE
        raise

# --------------------------------------------------------------------------
# Análisis de una disposición
# --------------------------------------------------------------------------

def leer_xml(xml_bytes: bytes) -> dict:
    root = ET.fromstring(xml_bytes)
    notas = [(" ".join(n.itertext())).strip() for n in root.iter("nota")]
    materias = [(" ".join(n.itertext())).strip() for n in root.iter("materia")]
    texto_el = root.find("texto")
    parrafos = []
    if texto_el is not None:
        for p in texto_el.iter("p"):
            t = " ".join(p.itertext()).strip()
            if t:
                parrafos.append(t)
    return {"notas": [n for n in notas if n], "materias": materias, "texto": "\n".join(parrafos)}


def clasificar(blob_n: str) -> list[str]:
    cats = [c for c, rx in CAT_RE if rx.search(blob_n)]
    # "agente de policía" sin más contexto en un documento de la Policía Nacional
    if "policia-nacional" in cats and "policia-local" in cats and "policia local" not in blob_n and "policia municipal" not in blob_n:
        cats.remove("policia-local")
    # Las convocatorias de reservistas y militares citan a la Policía Nacional en los requisitos
    if "policia-nacional" in cats and "fuerzas-armadas" in cats and "escala basica" not in blob_n:
        cats.remove("policia-nacional")
    return cats


def tipo_de(titulo_n: str) -> str:
    for t, rx in TIPO_RE:
        if rx.search(titulo_n):
            return t
    return "otros"


def ubicar(dep: str, titulo: str, notas: list[str]) -> tuple[str, str, str]:
    """Devuelve (ambito, ccaa, provincia)."""
    dep_n = norm(dep)
    if "administracion local" in dep_n:
        cand = []
        m = re.search(r"\(([^)]+)\)", titulo)
        if m:
            cand.append(m.group(1))
        m = ORG_RE.search(titulo)
        if m:
            cand.append(m.group(1))
        for n in notas:
            m = re.search(r"provincia de ([^»,]+)", n, re.I)
            if m:
                cand.append(m.group(1))
            m = re.search(r"«Boletín Oficial de ([^»]+)»", n)
            if m:
                cand.append(m.group(1))
        for c in cand:
            cn = norm(c)
            for clave in sorted(PROVINCIAS, key=len, reverse=True):
                if re.search(r"\b" + re.escape(clave) + r"\b", cn):
                    prov, ccaa = PROVINCIAS[clave]
                    return "Local", ccaa, prov
            for rx, ccaa in CCAA_DEP:
                if re.search(rx, cn):
                    return "Local", ccaa, ""
        return "Local", "", ""
    for rx, ccaa in CCAA_DEP:
        if re.search(rx, dep_n):
            return "Autonómico", ccaa, ""
    return "Estatal", "", ""


def organismo_de(dep: str, titulo: str) -> str:
    m = ORG_RE.search(titulo)
    if m:
        return re.sub(r"\s*\([^)]*\)\s*$", "", m.group(1).strip())
    return dep.strip().title().replace(" De ", " de ").replace(" Del ", " del ").replace(" La ", " la ").replace(" Y ", " y ").replace(" Las ", " las ").replace(" Los ", " los ")


def resumen_de(texto: str, notas: list[str]) -> str:
    frases = []
    for m in PLAZAS_RE.finditer(texto):
        frase = re.sub(r"\s+", " ", f"{m.group(1)} {m.group(2)} de {m.group(3).strip()}")
        frases.append(frase[0].upper() + frase[1:])
    utiles = [f for f in frases if clasificar(norm(f))]
    if utiles:
        extra = len(utiles) - 1
        return utiles[0] + (f" (y {extra} más)" if extra > 0 else "")
    otras = [re.sub(r"\s+", " ", n) for n in notas if not n.lower().startswith("bases")]
    utiles = [n for n in otras if clasificar(norm(n))]
    if utiles:
        return utiles[0]
    return frases[0] if frases else (otras[0] if otras else "")


def plazo_de(texto: str, pub: dt.date) -> dict | None:
    tn = norm(texto)
    m = PLAZO_RE.search(tn) or PLAZO_RE2.search(tn)
    if not m:
        return None
    dias = a_numero(m.group(1))
    if not dias or dias > 90:
        return None
    tipo = m.group(2)
    fin = fin_de_plazo(pub, dias, tipo)
    return {"dias": dias, "tipo": tipo, "fin": fin.isoformat(), "estimado": True}


TURNOS = [
    ("libre", r"tur?no libre|acceso libre|turno de acceso libre|oposicion libre|turno ordinario"),
    ("promocion", r"promocion interna"),
    ("movilidad", r"turno de movilidad|por movilidad|en movilidad|sistema de movilidad|movilidad (?:horizontal|interadministrativa|vertical|entre)|reserv\w* (?:a|para) (?:la )?movilidad"),
]
TURNO_RE = [(k, re.compile(p)) for k, p in TURNOS]
_TURNO_ALT = "|".join(p for _, p in TURNOS)
TURNO_TERM = re.compile("(" + _TURNO_ALT + ")")
NUM_PLAZAS = re.compile(r"\b" + NUM_RE + r"\s+(?:plazas?|puestos?)\b")
NUM_ANTES_TURNO = re.compile(r"\b" + NUM_RE + r"\s+(?:plazas?\s+)?(?:(?:por|en|para|de|mediante)\s+(?:el\s+)?(?:turno\s+(?:de\s+)?)?)?$")
TURNO_NUM_DESPUES = re.compile(r"(" + _TURNO_ALT + r")[^.;\d]{0,40}?(?:\(\s*" + NUM_RE + r"\s*\)|" + NUM_RE + r"\s+(?:plazas?|puestos?)\b)")


def _clave_turno(t: str) -> str:
    return next(k for k, rx in TURNO_RE if rx.search(t))


def turnos_de(texto: str) -> dict:
    """Turnos de acceso de las plazas que nos interesan: {"libre": 3, "movilidad": None...}.

    Solo mira las frases que hablan de un cuerpo de los nuestros, para que el
    «turno libre» de unas plazas de administrativo no se atribuya a la policía.
    El número es None cuando el texto dice el turno pero no cuántas plazas.
    """
    frases = [f for f in re.split(r"(?<=[.;])\s+|\n", norm(texto)) if f]
    utiles = [f for f in frases if clasificar(f)] or frases[:1]
    turnos: dict = {}
    for f in utiles:
        for k, rx in TURNO_RE:
            if rx.search(f):
                turnos.setdefault(k, None)
        for m in TURNO_TERM.finditer(f):
            # el «N plazas» más cercano antes del turno, sin cruzar otro turno
            previo = f[max(0, m.start() - 250):m.start()]
            previo = TURNO_TERM.split(previo)[-1]
            pegado = NUM_ANTES_TURNO.search(previo)  # «cuatro por turno libre y tres por movilidad»
            cifras = list(NUM_PLAZAS.finditer(previo))
            n = a_numero(pegado.group(1)) if pegado else a_numero(cifras[-1].group(1)) if cifras else None
            if n:
                turnos[_clave_turno(m.group(1))] = n
        for m in TURNO_NUM_DESPUES.finditer(f):
            n = a_numero(m.group(2) or m.group(3))
            k = _clave_turno(m.group(1))
            if n and turnos.get(k) is None:
                turnos[k] = n
    return turnos


def turnos_del_titulo(titulo: str) -> dict:
    """En los boletines autonómicos el título es un solo anuncio: vale el turno aunque
    vaya en otra frase («…una plaza de Subinspector. Promoción interna.»)."""
    t = turnos_de(titulo)
    for k, rx in TURNO_RE:
        if k not in t and rx.search(norm(titulo)):
            t[k] = None
    return t


PUESTO_RE = re.compile(r"^" + NUM_RE + r"\s+(?:plazas?|puestos?)\s+de\s+([^,.;:]{3,120})", re.I)


def puestos_de(texto: str) -> list[dict]:
    """Reparto de los anuncios de las entidades locales, que van a frase por puesto:
    «Noventa y tres plazas de Bombero/a, pertenecientes a…, en turno libre.»
    Solo los puestos de nuestros cuerpos: [{"n": 93, "puesto": …, "turno": {"libre": 93}, "cats": […]}]."""
    out = []
    for frase in re.split(r"(?<=[.;:])\s+|\n", texto):
        frase = re.sub(r"\s+", " ", frase).strip()
        m = PUESTO_RE.match(frase)
        cats = clasificar(norm(frase)) if m else []
        n = a_numero(m.group(1)) if m else None
        if not cats or not n:
            continue
        claves = [k for k, rx in TURNO_RE if rx.search(norm(frase))]
        turno = {claves[0]: n} if len(claves) == 1 else turnos_de(frase)
        out.append({"n": n, "puesto": m.group(2).strip(), "turno": turno, "cats": cats})
    return out


def analizar(item: dict, dep: str, epigrafe: str, fecha: dt.date, detalle: dict) -> dict | None:
    titulo = item.get("titulo", "").strip()
    blob = " ".join([titulo, epigrafe, dep, " ".join(detalle["notas"]), detalle["texto"][:3000]])
    cats = clasificar(norm(blob))
    if not cats:
        return None
    titulo_n = norm(titulo)
    tipo = tipo_de(titulo_n)
    turno = turnos_de(titulo + ".\n" + detalle["texto"][:6000])
    puestos = puestos_de(detalle["texto"][:12000]) if "administracion local" in norm(dep) else []
    if puestos:
        cats = [c for c, _ in CAT_RE if any(c in p["cats"] for p in puestos)]
        turno = {}
        for p in puestos:
            for k, v in p["turno"].items():
                turno[k] = (turno.get(k) or 0) + v if v else turno.get(k)
    ambito, ccaa, prov = ubicar(dep, titulo, detalle["notas"])
    bases = next((n for n in detalle["notas"] if n.lower().startswith("bases")), "")
    plazo = plazo_de(detalle["texto"], fecha) if tipo in ("convocatoria", "otros", "correccion") else None
    pdf = item.get("url_pdf")
    if isinstance(pdf, dict):
        pdf = pdf.get("texto")
    return {
        "id": item["identificador"],
        "fecha": fecha.isoformat(),
        "boletin": "BOE",
        "organismo": organismo_de(dep, titulo),
        "departamento": dep.strip(),
        "epigrafe": epigrafe.strip(),
        "titulo": titulo,
        "resumen": resumen_de(detalle["texto"], detalle["notas"]),
        "categorias": cats,
        "tipo": tipo,
        "ambito": ambito,
        "ccaa": ccaa,
        "provincia": prov,
        "plazo": plazo,
        "turno": turno,
        "puestos": [{k: p[k] for k in ("n", "puesto", "turno")} for p in puestos],
        "bases": bases,
        "url": item.get("url_html") or f"https://www.boe.es/diario_boe/txt.php?id={item['identificador']}",
        "pdf": pdf or "",
    }

# --------------------------------------------------------------------------
# Recorrido de días
# --------------------------------------------------------------------------

def recorrer(desde: dt.date, hasta: dt.date, vistos: dict, releer: bool = False) -> list[dict]:
    nuevos = []
    d = desde
    while d <= hasta:
        try:
            s = sumario(d)
        except Exception as e:  # noqa: BLE001
            print(f"[aviso] {d}: {e}", file=sys.stderr)
            s = None
        if s:
            n_items = n_xml = 0
            for diario in lista(s.get("data", {}).get("sumario", {}).get("diario")):
                for sec in lista(diario.get("seccion")):
                    if sec.get("codigo") != "2B":
                        continue
                    for dep in lista(sec.get("departamento")):
                        dep_nombre = dep.get("nombre", "")
                        dep_n = norm(dep_nombre)
                        bloques = [(ep.get("nombre", ""), lista(ep.get("item"))) for ep in lista(dep.get("epigrafe"))]
                        bloques.append(("", lista(dep.get("item"))))
                        for ep_nombre, items in bloques:
                            for it in items:
                                ident = it.get("identificador")
                                if not ident or (ident in vistos and not releer):
                                    continue
                                n_items += 1
                                vistos[ident] = d.isoformat()
                                if DEP_NUNCA.search(dep_n):
                                    continue
                                pista = norm(it.get("titulo", "") + " " + ep_nombre)
                                if not (DEP_SIEMPRE.search(dep_n) or PISTA_TITULO.search(pista)):
                                    continue
                                try:
                                    detalle = leer_xml(http(it.get("url_xml") or f"https://www.boe.es/diario_boe/xml.php?id={ident}", accept="application/xml"))
                                    n_xml += 1
                                except Exception as e:  # noqa: BLE001
                                    print(f"[aviso] {ident}: {e}", file=sys.stderr)
                                    vistos.pop(ident, None)
                                    continue
                                r = analizar(it, dep_nombre, ep_nombre, d, detalle)
                                if r:
                                    nuevos.append(r)
                                    print(f"  + {ident} {r['categorias']} {r['tipo']} {r['organismo']}")
                                time.sleep(0.15)
            print(f"{d}: {n_items} disposiciones nuevas en II.B, {n_xml} leídas")
        d += dt.timedelta(days=1)
        time.sleep(0.3)
    return nuevos

# --------------------------------------------------------------------------
# Salidas: JSON, RSS, Telegram, correo
# --------------------------------------------------------------------------

ETIQUETAS = {
    "policia-local": "Policía Local", "policia-nacional": "Policía Nacional", "guardia-civil": "Guardia Civil",
    "policia-autonomica": "Policía autonómica", "bomberos": "Bomberos", "forestales": "Agentes forestales",
    "fuerzas-armadas": "Fuerzas Armadas", "prisiones": "Prisiones", "vigilancia-aduanera": "Vigilancia Aduanera",
    "emergencias": "Emergencias y movilidad", "justicia": "Justicia"}
TIPOS_ETQ = {"convocatoria": "Convocatoria", "oep": "Oferta de empleo", "listas": "Listas de admitidos",
             "resultados": "Resultados", "fechas": "Fechas y tribunal", "correccion": "Corrección", "otros": "Otros"}


# Lo que se publica en la web y en el feed: convocatorias nuevas de turno libre o
# promoción interna. Misma regla que assets/app.js (esPublicable) y scripts/paginas.py.
NO_PUBLICABLE = re.compile(
    r"modifica|amplia|nuevo plazo|reapertura|reabre|suspen|anula|desist|deja sin efecto|rectifica|aplaza|subsana|"
    r"correccion de error|enmienda|provision de (los |el )?puestos?|puestos? de trabajo|libre designacion|concurso de traslados|"
    r"comision de servicios|concurso de meritos|concurso especifico|concurso general|oferta de empleo|oferta publica|"
    r"correccion|tribunal|listas? (provisional|definitiva)|admitid|excluid|aprobados|nombramiento|nombra a|calificacion|resultado|relacion (provisional|definitiva)|relacion de aspirantes|fecha (de|del) (celebracion|realizacion|examen)|toma de posesion|\bcese\b"
)


# El nombre del organismo no decide el cuerpo: un consorcio de bomberos también convoca
# técnicos de recursos humanos. Manda el puesto: si es de otra profesión, no se publica.
PUESTO_AJENO = re.compile(
    r"agente civic|gestion economic|administrativ|conserje|ordenanza|limpieza|informatic|telefonist|"
    r"archiver|economista|arquitect|tesorer|recursos humanos|juridic|abogad|enfermer|periodist|delineant|contab|"
    r"riesgos laborales|sistemas? de informacion|trabajador\w* social|bibliotec"
)
PUESTO_OPERATIVO = re.compile(
    r"agente|polic|guard|vigilant|\bcabos?\b|caporal|sargent|oficial|inspector|intendent|comisari|superintendent|\bjef|subjef|"
    r"mando|dotacion|alguacil|aguacil|conductor|auxiliar|operador|bomber|^tecnic\w*(/a)?$"
)


def puesto_ajeno(c: dict) -> bool:
    if c.get("puestos"):  # leídas puesto a puesto
        return all(PUESTO_AJENO.search(norm(p["puesto"])) for p in c["puestos"])
    n, puesto = _plazas_y_puesto(c.get("resumen", ""))
    p = norm(puesto)
    if "prisiones" in c["categorias"] and c.get("ambito") == "Estatal":  # aquí sí hay juristas y enfermeros
        return False
    if PUESTO_AJENO.search(p):
        return True
    local = "administracion local" in norm(c.get("departamento", ""))  # el BOE nombra ahí el puesto exacto
    return local and n is not None and not clasificar(p) and not PUESTO_OPERATIVO.search(p)


def para_web(c: dict) -> bool:
    if puesto_ajeno(c):
        return False
    if c.get("tipo") != "convocatoria" or NO_PUBLICABLE.search(norm(c.get("titulo", "") + " " + c.get("resumen", ""))):
        return False
    turno = c.get("turno") or {}
    if turno:
        return bool({"libre", "promocion"} & set(turno))
    # Sin turno detectado: solo si el anuncio habla de plazas.
    return bool(re.search(r"\bplazas?\b", norm(c.get("titulo", "") + " " + c.get("resumen", ""))))


def guardar_feed(convs: list[dict]) -> None:
    ahora = format_datetime(dt.datetime.now(dt.timezone.utc))
    items = []
    for c in [c for c in convs if para_web(c)][:60]:
        cats = ", ".join(ETIQUETAS.get(x, x) for x in c["categorias"])
        desc = f"{cats}. {c['resumen']}".strip()
        if c.get("plazo"):
            desc += f" Plazo estimado hasta el {c['plazo']['fin']}."
        if c.get("bases"):
            desc += f" {c['bases']}."
        fecha = format_datetime(dt.datetime.fromisoformat(c["fecha"]).replace(hour=7, tzinfo=dt.timezone.utc))
        items.append(
            "<item>"
            f"<title>{html.escape(c['organismo'] + ' · ' + cats)}</title>"
            f"<link>{html.escape(c['url'])}</link>"
            f"<guid isPermaLink=\"false\">{c['id']}</guid>"
            f"<pubDate>{fecha}</pubDate>"
            f"<description>{html.escape(desc)}</description>"
            "</item>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
        f"<title>{SITIO_VISIBLE} · Convocatorias de seguridad y emergencias</title>"
        f"<link>{SITIO}/</link>"
        "<description>Últimas convocatorias de Policía, Guardia Civil, Bomberos y otros cuerpos publicadas en el BOE y en los boletines autonómicos.</description>"
        "<language>es-es</language>"
        f"<lastBuildDate>{ahora}</lastBuildDate>" + "".join(items) + "</channel></rss>\n"
    )
    F_FEED.write_text(xml, encoding="utf-8")


ICONOS = {
    "policia-local": "🚓", "policia-nacional": "🛡️", "guardia-civil": "🟢", "policia-autonomica": "🚔",
    "bomberos": "🚒", "forestales": "🌲", "fuerzas-armadas": "🎖️", "prisiones": "🔐",
    "vigilancia-aduanera": "⚓", "emergencias": "🚨", "justicia": "⚖️"}
HASHTAGS = {
    "policia-local": "#PolicíaLocal", "policia-nacional": "#PolicíaNacional", "guardia-civil": "#GuardiaCivil",
    "policia-autonomica": "#PolicíaAutonómica", "bomberos": "#Bomberos", "forestales": "#AgentesForestales",
    "fuerzas-armadas": "#FuerzasArmadas", "prisiones": "#Prisiones", "vigilancia-aduanera": "#VigilanciaAduanera",
    "emergencias": "#Emergencias", "justicia": "#Justicia"}
PIE_AVISO = ("<i>🤖 Aviso automático de oposición.com, con fines informativos. Puede contener errores u omisiones: "
             "comprueba siempre plazos y requisitos en las bases y el boletín oficial. "
             "El seguimiento de cada proceso es responsabilidad del aspirante.</i>")


def texto_aviso(c: dict) -> str:
    cats = c["categorias"]
    iconos = " ".join(ICONOS.get(x, "📌") for x in cats)
    nombres = " · ".join(ETIQUETAS.get(x, x) for x in cats).upper()
    lineas = [f"{iconos} <b>{html.escape(nombres)}</b>",
              f"<i>{html.escape(TIPOS_ETQ.get(c['tipo'], ''))}</i>", ""]
    lugar = f" ({html.escape(c['provincia'])})" if c.get("provincia") else (f" ({html.escape(c['ccaa'])})" if c.get("ccaa") else "")
    lineas.append(f"🏛 <b>{html.escape(c['organismo'])}</b>{lugar}")
    if c.get("resumen"):
        lineas.append(f"📋 {html.escape(c['resumen'][:220])}")
    if c.get("plazo"):
        fin = dt.date.fromisoformat(c["plazo"]["fin"]).strftime("%d/%m/%Y")
        tipo_dias = "hábiles" if c["plazo"]["tipo"] == "habiles" else "naturales"
        lineas.append(f"⏳ Plazo: {c['plazo']['dias']} días {tipo_dias} · fin estimado {fin}")
    if c.get("bases"):
        bases = re.sub(r"\s+", " ", c["bases"])
        lineas.append(f"📄 {html.escape(bases)}")
    lineas.append(f"🔗 <a href=\"{SITIO}/?utm_source=telegram#id={urllib.parse.quote(c['id'])}\">Ver convocatoria, bases y boletín en oposición.com</a>")
    etiquetas = " ".join(HASHTAGS[x] for x in cats if x in HASHTAGS)
    if c.get("ccaa"):
        etiquetas += " #" + re.sub(r"[^\wáéíóúñü]", "", c["ccaa"].title().replace(" ", ""), flags=re.I)
    lineas += ["", etiquetas, "", PIE_AVISO]
    return "\n".join(lineas)


# --- Resumen diario del canal de Telegram ----------------------------------
# El canal solo anuncia convocatorias NUEVAS (apertura de plazo). Todo lo demás
# (listas, tribunales, fechas, correcciones, modificaciones de bases, ofertas de
# empleo público, provisión de puestos) sigue en la web, pero no en el canal.

# Cuerpos que salen en el canal. Quita los que no quieras anunciar.
CATS_TELEGRAM = set(ETIQUETAS)
# Trámites de un proceso ya convocado o que no son una convocatoria nueva.
TG_NO_NUEVA = re.compile(
    r"modifica|amplia|nuevo plazo|reapertura|reabre|suspen|anula|desist|deja sin efecto|rectifica|aplaza|subsana|"
    r"provision de (los |el )?puestos?|puestos? de trabajo|libre designacion|concurso de traslados|"
    r"comision de servicios|concurso de meritos|concurso especifico|concurso general|oferta de empleo|oferta publica"
)
# Puestos de esos organismos que no son de escala operativa.
TG_NO_OPERATIVO = re.compile(
    r"servicios generales|administrativ|conserje|ordenanza|limpieza|informatic|agente civico|telefonist|"
    r"gestion economic|tesorer|mantenimiento|archiv|psicolog|medico|enfermer|jurista|economista|arquitect|ingenier"
)
# Entidades locales: su convocatoria solo abre plazo cuando sale el extracto en
# el BOE (RD 896/1991, art. 6). Lo que publica antes el boletín autonómico o
# provincial son las bases, así que en el canal esperamos al BOE y evitamos
# anunciar dos veces la misma plaza.
TG_LOCAL = re.compile(r"ayuntamiento|ajuntament|concello|udala|cabildo|diputacion|diputacio|consell|consorci|mancomun|comarca|patronato|organismo autonomo")
DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
TG_MAX = 3900  # Telegram admite 4096 caracteres por mensaje; dejamos margen.


def para_telegram(c: dict) -> bool:
    if c.get("tipo") != "convocatoria" or not (set(c["categorias"]) & CATS_TELEGRAM):
        return False
    if not para_web(c):  # misma regla que la web: solo convocatorias nuevas con plazas
        return False
    titulo_n, resumen_n = norm(c.get("titulo", "")), norm(c.get("resumen", ""))
    if TG_NO_NUEVA.search(titulo_n + " " + resumen_n):
        return False
    if TG_NO_OPERATIVO.search(resumen_n or titulo_n):
        return False
    if c.get("boletin") != "BOE" and (c.get("ambito") == "Local" or TG_LOCAL.search(norm(c.get("organismo", "")))):
        return False
    return True


def _plazas_y_puesto(resumen: str) -> tuple[int | None, str]:
    """«Tres plazas de Agente de la Policía Local (y 1 más)» -> (3, "Agente de la Policía Local")."""
    r = re.sub(r"\s*\(y \d+ más\)$", "", resumen or "").strip()
    m = re.match(NUM_RE + r"\s+(?:plazas?|puestos?)\s+de\s+(.+)", r, re.I)
    if not m:
        return None, r
    puesto = m.group(2).strip().rstrip(".")
    puesto = re.split(r",\s*(?:pertenecientes?|encuadrad|de la escala|escala|subescala|grupo|clase|vacantes?)", puesto, maxsplit=1)[0]
    return a_numero(m.group(1)), puesto[:1].upper() + puesto[1:]


def _texto_turno(turno: dict | None, total: int | None) -> str:
    nombres = {"libre": "turno libre", "promocion": "promoción interna", "movilidad": "movilidad"}
    if not turno:
        return "Turno: ver bases"
    if len(turno) == 1:
        k = next(iter(turno))
        return nombres[k][0].upper() + nombres[k][1:]
    if all(turno.values()):
        cortos = {"libre": "libre", "promocion": "promoción interna", "movilidad": "movilidad"}
        return " + ".join(f"{n} {cortos[k]}" for k, n in turno.items())
    return " y ".join(nombres[k] for k in turno).capitalize()


def _organismo_corto(org: str) -> str:
    return re.sub(r"^Ayuntamiento de ", "Ayto. de ", org.strip())


def _de_puestos(c: dict) -> tuple[int, str] | None:
    """Plazas (sin contar movilidad) y puesto de los anuncios leídos puesto a puesto."""
    utiles = [p for p in c.get("puestos") or [] if set(p["turno"]) != {"movilidad"}]
    if not utiles:
        return None
    nombres = list(dict.fromkeys(p["puesto"] for p in utiles))
    otros = f" (y {len(nombres) - 1} más)" if len(nombres) > 1 else ""
    return sum(sum(v or 0 for k, v in p["turno"].items() if k != "movilidad") or p["n"] for p in utiles), nombres[0] + otros


def linea_telegram(c: dict) -> str:
    cat = next((x for x in c["categorias"] if x in CATS_TELEGRAM), c["categorias"][0])
    icono = ICONOS.get(cat, "📌")
    lugar = c.get("provincia") or ""
    org = _organismo_corto(c["organismo"])
    cab = f"{icono} <b>{html.escape(org)}</b>"
    if lugar and norm(lugar) not in norm(org):
        cab += f" ({html.escape(lugar)})"
    cab += f" · {html.escape(ETIQUETAS.get(cat, cat))}"
    n, puesto = _plazas_y_puesto(c.get("resumen", ""))
    turno = c.get("turno") or {}
    n, puesto = _de_puestos(c) or (n, puesto)
    if n is None and turno and all(turno.values()):
        n = sum(turno.values())
    partes = []
    if n:
        partes.append(f"{n} {'plaza' if n == 1 else 'plazas'}" + (f" de {html.escape(puesto)}" if puesto else ""))
    elif puesto:
        partes.append(html.escape(puesto[:90]))
    partes.append(html.escape(_texto_turno(turno, n)))
    if c.get("plazo"):
        partes.append("hasta el " + dt.date.fromisoformat(c["plazo"]["fin"]).strftime("%d/%m") + "*")
    enlace = f"{SITIO}/?utm_source=telegram#id={urllib.parse.quote(c['id'])}"
    partes.append(f"<a href=\"{enlace}\">Ver</a>")
    return cab + "\n" + " · ".join(partes)


def resumen_telegram(nuevas: list[dict], hoy: dt.date) -> list[str]:
    """Mensajes (normalmente uno) con las convocatorias nuevas agrupadas por comunidad."""
    vistas, elegidas = set(), []
    for c in nuevas:
        if not para_telegram(c):
            continue
        n, _ = _plazas_y_puesto(c.get("resumen", ""))
        clave = (norm(c["organismo"]), tuple(sorted(c["categorias"])), n)
        if clave in vistas:
            continue
        vistas.add(clave)
        elegidas.append(c)
    if not elegidas:
        return []
    grupos: dict[str, list[dict]] = {}
    for c in elegidas:
        g = "Toda España" if c.get("ambito") == "Estatal" or not c.get("ccaa") else c["ccaa"]
        grupos.setdefault(g, []).append(c)
    orden = sorted(grupos, key=lambda g: (g != "Toda España", norm(g)))
    plazas = sum(((_de_puestos(c) or _plazas_y_puesto(c.get("resumen", "")))[0] or 0) for c in elegidas)
    fecha = f"{DIAS_SEMANA[hoy.weekday()]} {hoy.day} de {MESES[hoy.month - 1]}"
    cifras = f"{len(elegidas)} {'convocatoria' if len(elegidas) == 1 else 'convocatorias'}"
    if plazas:
        cifras += f" · {plazas} {'plaza' if plazas == 1 else 'plazas'}"
    cabecera = f"📋 <b>Nuevas convocatorias · {fecha}</b>\n{cifras}"
    hay_plazo = any(c.get("plazo") for c in elegidas)
    pie = (f"🔎 Todas las vigentes, con filtros, en <a href=\"{SITIO}/?utm_source=telegram\">{SITIO_VISIBLE}</a>\n"
           "<i>" + ("* Fin de plazo estimado. " if hay_plazo else "") +
           "Aviso automático con fines informativos: puede contener errores u omisiones. "
           "Comprueba siempre plazos y requisitos en las bases y el boletín oficial. "
           "El seguimiento de cada proceso es responsabilidad del aspirante.</i>")
    mensajes, actual = [], cabecera
    for g in orden:
        bloque = f"\n\n<b>{html.escape(g)}</b>\n" + "\n\n".join(linea_telegram(c) for c in grupos[g])
        if len(actual) + len(bloque) > TG_MAX:
            mensajes.append(actual)
            actual = f"📋 <b>Nuevas convocatorias · {fecha}</b> (continuación)"
        actual += bloque
    if len(actual) + len(pie) + 2 > TG_MAX:
        mensajes.append(actual)
        actual = ""
    mensajes.append((actual + "\n\n" + pie).strip())
    return mensajes


# --- Publicidad del libro: un viernes sí y otro no -------------------------
F_TELEGRAM = DATOS / "telegram.json"
LIBRO_WEB = "https://psicotecnicosdesdecero.com"
TEXTO_LIBRO = (
    "📢 <b>Publicidad</b>\n\n"
    "📘 <b>«Psicotécnicos · De cero a nivel examen»</b>\n\n"
    "¿Tu oposición tiene prueba psicotécnica? Este libro te lleva desde cero hasta el nivel de examen, "
    "con explicaciones paso a paso y ejercicios tipo examen.\n\n"
    "✅ Sirve para el psicotécnico de cualquier oposición\n\n"
    f"👉 Descúbrelo en <a href=\"{LIBRO_WEB}/?utm_source=telegram\">psicotecnicosdesdecero.com</a>"
)


def toca_publicidad(hoy: dt.date, ultima: str | None) -> bool:
    """Viernes, y al menos 13 días desde la última vez (así sale cada dos viernes)."""
    if hoy.weekday() != 4:
        return False
    return not ultima or (hoy - dt.date.fromisoformat(ultima)).days >= 13


def publicidad_libro(hoy: dt.date) -> None:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    estado = json.loads(F_TELEGRAM.read_text("utf-8")) if F_TELEGRAM.exists() else {}
    if not token or not chat or not toca_publicidad(hoy, estado.get("publicidad_libro")):
        return
    data = urllib.parse.urlencode({"chat_id": chat, "text": TEXTO_LIBRO, "parse_mode": "HTML",
                                   "link_preview_options": json.dumps({"url": LIBRO_WEB + "/?utm_source=telegram", "prefer_large_media": True})}).encode()
    try:
        http(f"https://api.telegram.org/bot{token}/sendMessage", data=data, intentos=2)
    except Exception as e:  # noqa: BLE001
        print(f"[aviso] Telegram (publicidad del libro): {e}", file=sys.stderr)
        return
    estado["publicidad_libro"] = hoy.isoformat()
    F_TELEGRAM.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Telegram: publicidad del libro enviada.")


def dejar_pendientes(nuevas: list[dict]) -> None:
    """Guarda lo nuevo para el siguiente resumen del canal. Lo usa la ejecución que
    salta al subir cambios: no publica, pero tampoco debe perder lo que encuentre."""
    estado = json.loads(F_TELEGRAM.read_text("utf-8")) if F_TELEGRAM.exists() else {}
    pendientes = estado.get("pendientes", [])
    ids = {c["id"] for c in pendientes}
    otras = [c for c in nuevas if para_telegram(c) and c["id"] not in ids]
    if otras:
        estado["pendientes"] = pendientes + otras
        F_TELEGRAM.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Telegram: {len(otras)} convocatoria(s) nuevas quedan para el próximo resumen.")


def telegram(nuevas: list[dict], hoy: dt.date) -> None:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram sin configurar; se omite.")
        return
    # El canal publica de lunes a viernes. Lo que sale el sábado o el domingo
    # (el BOE también publica en sábado) espera al resumen del lunes, para que
    # el último mensaje del viernes se quede arriba todo el fin de semana.
    estado = json.loads(F_TELEGRAM.read_text("utf-8")) if F_TELEGRAM.exists() else {}
    pendientes = estado.get("pendientes", [])
    if hoy.weekday() >= 5:
        ids = {c["id"] for c in pendientes}
        pendientes += [c for c in nuevas if para_telegram(c) and c["id"] not in ids]
        estado["pendientes"] = pendientes
        F_TELEGRAM.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Telegram: fin de semana, {len(pendientes)} convocatoria(s) guardadas para el lunes.")
        return
    if pendientes:
        ids = {c["id"] for c in nuevas}
        nuevas = [c for c in pendientes if c["id"] not in ids] + nuevas
    mensajes = resumen_telegram(nuevas, hoy)
    if pendientes:
        estado.pop("pendientes", None)
        F_TELEGRAM.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    if not mensajes:
        print("Telegram: hoy no hay convocatorias nuevas; no se publica nada.")
        return
    for texto in mensajes:
        data = urllib.parse.urlencode({"chat_id": chat, "text": texto, "parse_mode": "HTML",
                                       "disable_web_page_preview": "true"}).encode()
        try:
            http(f"https://api.telegram.org/bot{token}/sendMessage", data=data, intentos=2)
        except Exception as e:  # noqa: BLE001
            print(f"[aviso] Telegram: {e}", file=sys.stderr)
        time.sleep(1.2)
    print(f"Telegram: resumen enviado en {len(mensajes)} mensaje(s).")


def correo(nuevas: list[dict]) -> None:
    clave = os.environ.get("OPOSICION_CLAVE")
    host = os.environ.get("SMTP_HOST")
    if not clave or not host:
        print("Correo sin configurar; se omite.")
        return
    enviables = [c for c in nuevas if c["tipo"] in ("convocatoria", "oep")]
    if not enviables:
        print("Correo: no hay convocatorias nuevas.")
        return
    try:
        cuerpo = json.dumps({"p_clave": clave}).encode()
        subs = json.loads(http(f"{SUPABASE_URL}/rest/v1/rpc/oposicion_destinatarios", data=cuerpo,
                               headers={"apikey": SUPABASE_ANON, "Authorization": f"Bearer {SUPABASE_ANON}",
                                        "Content-Type": "application/json"}))
    except Exception as e:  # noqa: BLE001
        print(f"[aviso] No se pudieron leer los suscriptores: {e}", file=sys.stderr)
        return
    port = int(os.environ.get("SMTP_PORT", "465"))
    user, pwd = os.environ.get("SMTP_USER", ""), os.environ.get("SMTP_PASSWORD", "")
    remitente = os.environ.get("SMTP_FROM") or user
    ctx = ssl.create_default_context()
    srv = smtplib.SMTP_SSL(host, port, context=ctx) if port == 465 else smtplib.SMTP(host, port)
    if port != 465:
        srv.starttls(context=ctx)
    if user:
        srv.login(user, pwd)
    enviados = 0
    for s in subs:
        cats, ccaa = set(s.get("categorias") or []), set(s.get("ccaa") or [])
        mias = [c for c in enviables
                if (not cats or cats & set(c["categorias"]))
                and (not ccaa or c["ambito"] == "Estatal" or c.get("ccaa") in ccaa)]
        if not mias:
            continue
        baja = f"{SITIO}/baja.html?t={s['token']}"
        bloques = "".join(
            f"<div style='border:1px solid #e3e8ef;border-radius:10px;padding:14px 16px;margin:0 0 12px'>"
            f"{texto_aviso(c).replace(chr(10), '<br>')}</div>" for c in mias[:30])
        html_body = (
            "<div style='font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:620px;margin:auto;color:#14213d'>"
            f"<h2 style='margin:0 0 6px'>Nuevas convocatorias en {SITIO_VISIBLE}</h2>"
            f"<p style='color:#5b6b82;margin:0 0 18px'>{len(mias)} publicación(es) que encajan con tus avisos.</p>"
            f"{bloques}"
            f"<p style='background:#fff6e5;border-radius:10px;padding:12px 14px'>¿Te examinas de psicotécnicos? "
            f"<a href='{LIBRO_URL}'>«Psicotécnicos · De cero a nivel examen»</a>, explicaciones paso a paso y ejercicios de examen.</p>"
            "<p style='font-size:12px;color:#8a97a8'>Los plazos son estimaciones: comprueba siempre las bases oficiales. "
            f"<a href='{baja}'>Darme de baja</a></p></div>"
        )
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"{len(mias)} nueva(s) convocatoria(s) · {SITIO_VISIBLE}"
        msg["From"] = formataddr((SITIO_VISIBLE, remitente))
        msg["To"] = s["email"]
        msg["List-Unsubscribe"] = f"<{baja}>"
        msg.attach(MIMEText(html_body, "html", "utf-8"))
        try:
            srv.sendmail(remitente, [s["email"]], msg.as_string())
            enviados += 1
        except Exception as e:  # noqa: BLE001
            print(f"[aviso] correo a un suscriptor falló: {e}", file=sys.stderr)
        time.sleep(0.5)
    srv.quit()
    print(f"Correo: {enviados} mensajes enviados.")


def main() -> int:
    DATOS.mkdir(exist_ok=True)
    datos = json.loads(F_CONV.read_text("utf-8")) if F_CONV.exists() else {"convocatorias": []}
    convs = datos.get("convocatorias", [])
    vistos = json.loads(F_VISTOS.read_text("utf-8")) if F_VISTOS.exists() else {}
    primera = not convs
    hoy = dt.datetime.now(dt.timezone(dt.timedelta(hours=1))).date()
    releer = not primera and datos.get("version", 1) < VERSION_CLASIFICACION
    dias = int(os.environ.get("DIAS_ATRAS") or (105 if releer else 75 if primera else 10))
    print(f"Revisando BOE desde hace {dias} días (primera carga: {primera}, relectura por cambio de clasificación: {releer})")
    if releer:  # son unos tres meses de boletines: a días sueltos en paralelo, o no cabe en el tiempo del robot
        with ThreadPoolExecutor(4) as hilos:
            fechas = [hoy - dt.timedelta(days=i) for i in range(dias, -1, -1)]
            nuevas = [c for lote in hilos.map(lambda d: recorrer(d, d, vistos, True), fechas) for c in lote]
    else:
        nuevas = recorrer(hoy - dt.timedelta(days=dias), hoy, vistos)

    por_id = {c["id"]: c for c in convs}
    if releer:
        # Lo ya guardado no es novedad. De los boletines autonómicos solo queda el título: se vuelve a leer.
        nuevas_reales = [c for c in nuevas if c["id"] not in por_id and c["fecha"] >= (hoy - dt.timedelta(days=10)).isoformat()]
        for c in convs:
            if c["boletin"] != "BOE" and PLAZAS_RE.search(c["titulo"]):
                c["resumen"] = resumen_de(c["titulo"], [])
                c["turno"] = {**(c.get("turno") or {}), **{k: v for k, v in turnos_de(c["titulo"]).items() if v}}
    for c in nuevas:
        por_id[c["id"]] = c
    if releer:
        nuevas = nuevas_reales

    # Boletines autonómicos: una fuente nueva no avisa por Telegram la
    # primera vez (sería una avalancha de atrasados), solo se guarda.
    import autonomicos
    print("Revisando boletines autonómicos")
    fuentes = json.loads(F_FUENTES.read_text("utf-8")) if F_FUENTES.exists() else {}
    regionales, estado = autonomicos.recorrer(sys.modules[__name__], hoy, min(dias, 10), fuentes)
    for clave, st in estado.items():
        previo = fuentes.get(clave, {})
        st["desde"] = previo.get("desde") or (hoy.isoformat() if st.get("ok") else None)
        st["revisado"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        if not st.get("ok") and previo.get("ultimo_ok"):
            st["ultimo_ok"] = previo["ultimo_ok"]
        elif st.get("ok"):
            st["ultimo_ok"] = st["revisado"]
    for c in regionales:
        if c["id"] in por_id:
            continue
        por_id[c["id"]] = c
        clave = {f["boletin"]: f["clave"] for f in autonomicos.FUENTES}.get(c["boletin"], c["boletin"].lower())
        # Lo recuperado de días atrás se guarda, pero no se anuncia como nuevo
        if fuentes.get(clave, {}).get("desde") and c["fecha"] >= (hoy - dt.timedelta(days=10)).isoformat():
            nuevas.append(c)
    F_FUENTES.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    limite = (hoy - dt.timedelta(days=CONSERVAR_DIAS)).isoformat()
    convs = sorted((c for c in por_id.values() if c["fecha"] >= limite), key=lambda c: (c["fecha"], c["id"]), reverse=True)
    lim_vistos = (hoy - dt.timedelta(days=150)).isoformat()
    vistos = {k: v for k, v in vistos.items() if v >= lim_vistos}

    salida = {
        "actualizado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "fuente": "BOE (sección II.B) y los boletines oficiales de las 17 comunidades autónomas",
        "version": VERSION_CLASIFICACION,
        "total": len(convs),
        "convocatorias": convs,
    }
    F_CONV.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    F_VISTOS.write_text(json.dumps(vistos, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    guardar_feed(convs)
    print(f"Total: {len(convs)} publicaciones guardadas, {len(nuevas)} nuevas.")

    if not primera and (releer or os.environ.get("NOTIFICAR") == "luego"):
        dejar_pendientes(nuevas)
    if not primera and not releer and os.environ.get("NOTIFICAR", "1") == "1":
        telegram(nuevas, hoy)
        publicidad_libro(hoy)
    return 0


if __name__ == "__main__":
    sys.exit(main())

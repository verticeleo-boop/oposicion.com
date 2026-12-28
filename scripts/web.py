"""Prepara los datos que enseña la web a partir de data/convocatorias.json.

Es el único sitio donde se decide qué se publica y cómo se corrige cada ficha:
paginas.py lo usa para las páginas y escribe data/web.json, que es lo que lee
assets/app.js. data/convocatorias.json se queda como archivo completo.
"""
from __future__ import annotations

import datetime as dt
import re

import actualizar as A

# Una publicación de bases sin plazo se da por vigente este tiempo.
DIAS_BASES = 90

RANGOS = [
    ("comisari", r"comisari"), ("intendente", r"intendent"), ("subinspector", r"subinspector"),
    ("inspector", r"\binspector"), ("sargento", r"sargent"), ("cabo", r"\bcabos?\b|\bcaporal"),
    ("oficial", r"\boficial"), ("auxiliar", r"auxiliar"), ("tecnico", r"tecnic"),
    ("base", r"agente|policia|bomber|guardia|vigilante|guarda"),
]


def _rango(resumen: str) -> str:
    puesto = re.split(r"\b(?:del?|en) (?:la |el )?(?:policia|guardia|cuerpo|ayuntamiento)", A.norm(resumen))[0]
    for texto in (puesto, A.norm(resumen)):
        for clave, rx in RANGOS:
            if re.search(rx, texto):
                return clave
    return ""


def _organismos(nombre: str) -> set[str]:
    n = re.sub(r"^(excmo\.?|excelentisimo|ilmo\.?)\s+", "", A.norm(nombre))
    m = re.match(r"((?:ayuntamiento|ajuntament|concello) de )(.+)", n)
    if m and "/" in m.group(2):  # Peníscola/Peñíscola
        return {"ayuntamiento de " + x.strip() for x in m.group(2).split("/")}
    return {re.sub(r"^(ajuntament|concello) ", "ayuntamiento ", n)}


def es_local(c: dict) -> bool:
    return c.get("ambito") == "Local" or bool(A.TG_LOCAL.search(A.norm(c.get("organismo", ""))))


def _categorias(c: dict) -> list[str]:
    cats = list(c["categorias"])
    if c.get("puestos"):  # leídas puesto a puesto: ya son las buenas
        return cats
    if len(cats) > 1:
        # Si el puesto deja claro el cuerpo, manda sobre lo que se cite en el resto del texto.
        del_puesto = [k for k in A.clasificar(A.norm(c.get("resumen", ""))) if k in cats]
        if del_puesto and not re.search(r"\(y \d+ más\)", c.get("resumen", "")):
            return del_puesto
        if "fuerzas-armadas" in cats and "policia-nacional" in cats and "defensa" in A.norm(c["organismo"]):
            cats.remove("policia-nacional")
    return cats


def _plazas(c: dict) -> tuple[int, dict]:
    """Plazas a las que se puede optar (libre y promoción, sin movilidad) y su reparto."""
    resumen, turno = c.get("resumen") or "", c.get("turno") or {}
    if c.get("puestos"):
        conocidas = {k: v for k, v in turno.items() if k != "movilidad" and v}
        suma = sum(conocidas.values())
        return suma or sum(p["n"] for p in c["puestos"]), conocidas
    n = A._plazas_y_puesto(resumen)[0]
    if n is None:
        m = A.NUM_PLAZAS.search(A.norm(resumen))
        n = A.a_numero(m.group(1)) if m else None
    n = n or 0
    if n == 1 and re.search(r"plaza de superior categoria", A.norm(resumen)):
        n = 0
    conocidas = {k: v for k, v in turno.items() if k != "movilidad" and v}
    suma = sum(conocidas.values())
    if not n or not suma:
        return (n or suma), conocidas
    if "movilidad" in turno:
        return suma, conocidas
    if re.search(r"\(y \d+ más\)", resumen):
        dudoso = len(conocidas) > 1 and len(set(conocidas.values())) == 1  # el mismo número en ambos turnos
        return (n, {}) if dudoso else (max(n, suma), conocidas if suma >= n else {})
    return n, (conocidas if suma == n else {})


TURNO_TXT = {"libre": "turno libre", "promocion": "promoción interna", "movilidad": "movilidad"}


def _resumen(c: dict, plazas: int) -> str:
    puestos = c.get("puestos") or []
    if len(puestos) > 1:  # «6 de Cabo de Bomberos (turno libre) · 6 de Cabo de Bomberos (promoción interna)»
        # Si todas van por el mismo turno, ya lo dice la etiqueta de la ficha
        varios = len({tuple(sorted(p["turno"])) for p in puestos}) > 1
        return " · ".join(
            f"{p['n']}\u00a0de\u00a0{p['puesto']}" + (f" ({TURNO_TXT[next(iter(p['turno']))]})" if varios and len(p["turno"]) == 1 else "")
            for p in sorted(puestos, key=lambda p: set(p["turno"]) == {"movilidad"}))
    r = re.sub(r"\s*\(exp$", "", c.get("resumen") or "").strip()
    if re.match(r"(convocatoria\b|una plaza de superior categoria)", A.norm(r)):
        r = ""
    if r:
        return r
    # Convocatorias estatales y autonómicas: el puesto está en el epígrafe o en el título.
    puesto = (c.get("epigrafe") or "").strip()
    if not puesto or A.norm(puesto).startswith("personal "):
        titulo = re.sub(r"\s+", " ", c.get("titulo") or "")
        m = re.search(r"\b(?:en|al) (?:el |la |los )?((?:Cuerpo|Escala|Escalas|Cuerpos) .+?)(?:,|\.|$)", titulo)
        puesto = m.group(1) if m else ""
    if not puesto:
        return ""
    return f"{plazas} {'plaza' if plazas == 1 else 'plazas'}: {puesto}" if plazas else puesto


CAMBIO = re.compile(r"modificacion (?:parcial )?de (?:la|las) (?:bases|convocatoria)|ampliacion del plazo|se amplia el plazo")
NO_CAMBIO = re.compile(r"relacion|admitid|\blistas?\b|tribunal|adjudica|traslado")


def _anotar_cambios(out: list[dict], convs: list[dict]) -> list[dict]:
    """Una corrección o un cambio de bases no es otra convocatoria: se anota en la
    original, porque puede mover el plazo. Si la original no está, un cambio de bases
    se queda como ficha, que es lo único que hay de esa oposición."""
    sobran = set()
    for x in convs:
        t = A.norm(x["titulo"])
        cambio = bool(CAMBIO.search(t))
        if NO_CAMBIO.search(t) or not (cambio or A.tipo_de(t) == "correccion"):
            continue
        r = _rango(x.get("resumen") or x["titulo"])
        hay = [c for c in out if c["id"] != x["id"] and c["local"] and not CAMBIO.search(A.norm(c["titulo"]))
               and A.norm(c["organismo"]) == A.norm(x["organismo"]) and set(c["categorias"]) & set(x["categorias"])
               and 0 <= (dt.date.fromisoformat(x["fecha"]) - dt.date.fromisoformat(c["fecha"])).days <= 120
               and _rango(c["resumen"]) == r]
        for c in hay:
            if x["fecha"] >= (c.get("cambio") or {}).get("fecha", ""):
                c["cambio"] = {"fecha": x["fecha"], "boletin": x["boletin"], "url": x["url"]}
        if hay:
            sobran.add(x["id"])
    return [c for c in out if c["id"] not in sobran]


def preparar(convs: list[dict], hoy: dt.date) -> list[dict]:
    """Fichas publicables, con cuerpo, plazas, plazo y estado revisados."""
    out = []
    for c in convs:
        if c["boletin"] != "BOE":  # solo se guarda el título: se relee con las reglas de hoy
            c = {**c, "tipo": A.tipo_de(A.norm(c["titulo"])), "resumen": A.resumen_de(c["titulo"], []) or c.get("resumen", ""),
                 "turno": A.turnos_del_titulo(c["titulo"]) or c.get("turno") or {}}
        if c.get("puestos") and all(set(p["turno"]) == {"movilidad"} for p in c["puestos"]):
            continue
        if not A.para_web(c):
            continue
        c = dict(c)
        c["organismo"] = re.sub(r"^(Excmo|Ilmo|Excma|Ilma)\.?\s+", "", c["organismo"])
        c["categorias"] = _categorias(c)
        c["plazas"], c["reparto"] = _plazas(c)
        c["resumen"] = _resumen(c, c["plazas"])
        c["local"] = es_local(c)
        if c.get("plazo"):
            p = dict(c["plazo"])
            p["fin"] = A.fin_de_plazo(dt.date.fromisoformat(c["fecha"]), p["dias"], p["tipo"]).isoformat()
            c["plazo"] = p
        out.append(c)

    out = _anotar_cambios(out, convs)

    # Las bases salen primero en el boletín autonómico y el plazo se abre con el
    # anuncio del BOE: cuando llega el anuncio, la ficha de las bases sobra. Algún
    # boletín autonómico repite el anuncio unos días después: también sobra.
    boe: dict[str, list[dict]] = {}
    for c in out:
        if c["boletin"] == "BOE":
            for o in _organismos(c["organismo"]):
                boe.setdefault(o, []).append(c)
    for c in out:
        if c["boletin"] == "BOE" or c.get("plazo"):
            continue
        for o in _organismos(c["organismo"]):
            for b in boe.get(o, []):
                dias = (dt.date.fromisoformat(b["fecha"]) - dt.date.fromisoformat(c["fecha"])).days
                r1, r2 = _rango(c["resumen"]), _rango(b["resumen"])
                if -10 <= dias <= 180 and set(b["categorias"]) & set(c["categorias"]) and (not r1 or not r2 or r1 == r2):
                    c["sustituida"] = b["id"]
    for c in out:
        if not c.get("plazo") and not c.get("sustituida"):
            edad = (hoy - dt.date.fromisoformat(c["fecha"])).days
            c["pendiente"] = c["boletin"] != "BOE" and edad <= DIAS_BASES
    return out


CAMPOS = ("id", "fecha", "boletin", "organismo", "titulo", "resumen", "epigrafe", "categorias", "ambito", "ccaa",
          "provincia", "plazo", "turno", "reparto", "plazas", "local", "pendiente", "sustituida", "cambio", "bases", "url", "pdf")


def para_navegador(c: dict) -> dict:
    return {k: c[k] for k in CAMPOS if c.get(k) not in (None, "", {}, [], False)}


def fuentes_con_fallo(fuentes: dict, hoy: dt.date) -> list[dict]:
    """Boletines que llevan más de tres días sin poder leerse."""
    import autonomicos
    out = []
    for f in autonomicos.FUENTES:
        st = fuentes.get(f["clave"])
        if not st or st.get("ok"):
            continue
        ok = (st.get("ultimo_ok") or "")[:10]
        if not ok or (hoy - dt.date.fromisoformat(ok)).days > 3:
            out.append({"boletin": f["boletin"].split(" ")[0], "ccaa": f["ccaa"], "desde": ok or None})
    return out

"""Pruebas de la limpieza de fichas (scripts/web.py) y de la lectura de feeds rotos."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import actualizar as A  # noqa: E402
import autonomicos as B  # noqa: E402
import paginas as P  # noqa: E402
import web as W  # noqa: E402

HOY = dt.date(2026, 12, 26)


def conv(**k):
    base = {"id": "X", "fecha": "2026-12-20", "boletin": "BOE", "organismo": "Ayuntamiento de Prueba", "epigrafe": "",
            "titulo": "Convocatoria para proveer varias plazas", "resumen": "Dos plazas de Agente de la Policía Local",
            "categorias": ["policia-local"], "tipo": "convocatoria", "ambito": "Local", "ccaa": "Andalucía", "provincia": "",
            "plazo": {"dias": 20, "tipo": "habiles", "fin": "2000-01-01"}, "turno": {"libre": 2}, "bases": "", "url": "u", "pdf": ""}
    return {**base, **k}


def una(**k):
    return W.preparar([conv(**k)], HOY)[0]


# Cifras con punto de millar
assert A.a_numero("2.704") == 2704
assert A.turnos_de("Se convocan 2.704 plazas de Policía Nacional, turno libre") == {"libre": 2704}
# Viernes Santo no es hábil
assert not A.es_habil(dt.date(2027, 3, 26)) and A.es_habil(dt.date(2027, 3, 25))
# La movilidad no cuenta como plaza a la que optar
assert una(resumen="Siete plazas de Bombero/a (y 1 más)", categorias=["bomberos"], turno={"movilidad": 7, "libre": 3})["plazas"] == 3
assert una(resumen="Cinco plazas de Inspector/a de Policía Local (y 1 más)", turno={"promocion": 10})["plazas"] == 10
# Convocatoria estatal: el puesto sale del epígrafe
c = una(resumen="Convocatoria. 126 plazas", epigrafe="Cuerpo Especial de Instituciones Penitenciarias", categorias=["prisiones"],
        ambito="Estatal", turno={"libre": 126})
assert c["plazas"] == 126 and c["resumen"] == "126 plazas: Cuerpo Especial de Instituciones Penitenciarias", c
# Cuerpo equivocado y plazas ajenas
assert una(categorias=["policia-local", "bomberos"])["categorias"] == ["policia-local"]
assert not W.preparar([conv(resumen="Una plaza de Agente Cívico/a", turno={"libre": 1})], HOY)
# Las bases desaparecen cuando sale el anuncio del BOE, y solo las del mismo puesto
bases = conv(id="D1", boletin="DOGC", fecha="2026-11-25", plazo=None)
cabo = conv(id="D2", boletin="DOGC", fecha="2026-11-25", plazo=None, resumen="Una plaza de cabo de la Policía Local")
r = {c["id"]: c for c in W.preparar([conv(), bases, cabo], HOY)}
assert r["D1"].get("sustituida") == "X" and not r["D2"].get("sustituida") and r["D2"]["pendiente"]
# Un anuncio ilegible no tumba el feed entero
f = B._feed("<rss><channel><item><title>Policía & Bomberos</title><link>a</link></item>"
            "<item><title>roto <b</title></item><item><title>Bien</title><link>b</link></item></channel></rss>".encode())
assert [x["enlace"] for x in f] == ["a", "b"], f
# Los cuerpos sin plazo abierto cuentan cuándo salió la última
assert "3.240" in P.ultima("guardia-civil", [])["texto"]
# Números compuestos: «noventa y tres» no es «tres»
for t, n in [("noventa y tres", 93), ("Cincuenta y cinco", 55), ("ciento veintidós", 122), ("Doscientas", 200), ("cien", 100),
             ("Treinta y una", 31), ("veintitrés", 23), ("una", 1)]:
    assert A.a_numero(t) == n, t
    assert A.PLAZAS_RE.search(f"proveer: {t} plazas de Bombero/a").group(1) == t, t
TXT = ("se han publicado las bases que han de regir la convocatoria para proveer: Cuarenta y siete plazas de Bombero/a, "
       "pertenecientes a la clase Servicio de extinción de incendios, por el sistema de concurso, en turno de movilidad. "
       "Noventa y tres plazas de Bombero/a, clase Servicio de extinción de incendios, por el sistema de concurso-oposición, en turno libre. "
       "Una plaza de Técnico/a Superior de Administración, subescala Técnica, en turno de promoción interna. El plazo será de diez días hábiles.")
p = A.puestos_de(TXT)
assert [(x["n"], x["turno"]) for x in p] == [(47, {"movilidad": 47}), (93, {"libre": 93})], p
# El puesto manda sobre el organismo que lo convoca (casos reales de diciembre de 2026)
def sale(**k):
    return bool(W.preparar([conv(**{"turno": {}, "departamento": "ADMINISTRACIÓN LOCAL", **k})], HOY))


for puesto in ("Técnico/a de recursos humanos", "Técnico/a Especialista en Sistema de Información Geográfica", "Administrativo/a", "Agente Cívico/a"):
    assert not sale(resumen=f"Una plaza de {puesto}", categorias=["bomberos"]), puesto
for puesto in ("Bombero/a", "Cabo", "Suboficial", "Oficial Mecánico/a Conductor/a", "Jefe/a de Dotación", "Subinspector/a", "Alguacil", "Técnico/a"):
    assert sale(resumen=f"Una plaza de {puesto}", categorias=["bomberos"]), puesto
assert sale(resumen="", categorias=["bomberos"])
# Turnos escritos de otras maneras
assert A.turnos_del_titulo("Convocatoria de una plaza de Subinspector de Policía. Promoción interna.") == {"promocion": None}
assert A.turnos_del_titulo("bases para una plaza de Agente de la Policía Local, por tuno libre") == {"libre": 1}
assert A.turnos_de("siete plazas de agente de policía local, por la que serán provistas cuatro por turno libre, por el sistema de "
                   "oposición libre, y tres por movilidad, por el sistema de concurso.") == {"libre": 4, "movilidad": 3}
# Cada turno, con sus plazas
c = una(resumen="Doce plazas de Bombero/a", categorias=["bomberos"], turno={"libre": 6, "promocion": 6})
assert c["plazas"] == 12 and c["reparto"] == {"libre": 6, "promocion": 6}
# Una corrección no es una convocatoria: se anota en la original, y solo si es del mismo puesto
assert A.tipo_de(A.norm("Diligencia de enmienda de error material en las bases del proceso selectivo")) == "correccion"
cor = conv(id="C1", tipo="correccion", fecha="2026-12-23", titulo="Corrección de errores de la convocatoria", url="c")
otra = conv(id="X2", resumen="Una plaza de Cabo de la Policía Local")
r = {c["id"]: c for c in W.preparar([conv(), otra, cor], HOY)}
assert set(r) == {"X", "X2"} and r["X"]["cambio"]["url"] == "c" and "cambio" not in r["X2"]
# Una fuente que falla todos los días no puede figurar como leída
class _Caido:
    norm = staticmethod(A.norm)

    @staticmethod
    def http(url, **k):
        raise OSError("sin respuesta")


lim = B._Limitado(_Caido, 5)
try:
    lim.http("u")
except OSError:
    pass
assert lim.fallos == ["sin respuesta"] and not lim.bien
assert sale(resumen="35 plazas de Enfermero/a de Instituciones Penitenciarias", categorias=["prisiones"], ambito="Estatal")
# Tras una avería se recupera desde el último día leído
assert B.dias_de({"ultimo_ok": "2026-12-10T10:00:00"}, HOY, 10) == 17 and B.dias_de({"ultimo_ok": "2026-12-25T10:00:00"}, HOY, 10) == 10
assert B.dias_de({}, HOY, 10) == 10
print("OK web")

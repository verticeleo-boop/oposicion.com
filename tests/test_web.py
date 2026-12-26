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
# Auxiliar administrativo: solo si el boletín dice que hay psicotécnico
AUX = ("El número de plazas convocadas en el Cuerpo General Auxiliar de la Administración del Estado por el sistema de ingreso libre, "
       "código 1146, será de 1.450 plazas. Habrá 30 preguntas de carácter psicotécnico. El plazo será de veinte días hábiles contados a partir del siguiente.")
assert A.auxiliar_con_psicotecnico("Cuerpos", "Ministerio", AUX)["turno"] == {"libre": 1450}
assert not A.auxiliar_con_psicotecnico("Cuerpos", "Ministerio", AUX.replace("psicotécnico", "práctico"))
print("OK web")

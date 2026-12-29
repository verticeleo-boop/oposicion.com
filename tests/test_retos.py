"""Pruebas de los retos de Telegram, contra un Telegram y un GitHub de mentira.

    python3 tests/test_retos.py                 con preguntas inventadas
    python3 tests/test_retos.py banco.json      con el banco y el plan de verdad
Nunca se conecta a los servidores reales.
"""
import base64
import contextlib
import copy
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import retos as R  # noqa: E402
import retos_plan as P  # noqa: E402

UTC = dt.timezone.utc
TOKEN = "123:SECRETO"
CUPOS = {"Cálculo mental": (1, 54, 35), "Razonamiento lógico": (13, 42, 35), "Series y códigos": (3, 65, 22),
         "Aptitud verbal": (47, 32, 11), "Atención y datos": (11, 64, 15), "Visión espacial y tiempo": (5, 59, 26)}


def inventado():
    banco = []
    for c, n in CUPOS.items():
        for d, k in zip(R.DIFICULTADES, n):
            for _ in range(k):
                i = len(banco) + 1
                banco.append({"id": i, "categoria": c, "dificultad": d, "sendPoll": {
                    "question": f"Pregunta {i}", "options": [{"text": f"{i}-{j}"} for j in range(4)], "type": "quiz",
                    "is_anonymous": True, "allows_multiple_answers": False, "correct_option_ids": [i % 4], "explanation": f"Porque {i}"}})
    return banco


class Servidor(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def responder(self, codigo, cuerpo):
        datos = json.dumps(cuerpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def do_POST(self):
        s = self.server
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.path.startswith(f"/bot{TOKEN}/")
        s.llamadas += 1
        fallo = s.fallos.pop(s.llamadas, None)
        if fallo in ("corte_antes", "corte_despues"):
            if fallo == "corte_despues":
                s.canal.append((self.path.split("/")[-1], d))
            self.close_connection = True
            return
        if fallo:
            self.responder(*fallo)
            return
        s.canal.append((self.path.split("/")[-1], d))
        self.responder(200, {"ok": True, "result": {"message_id": len(s.canal)}})

    def do_GET(self):
        s = self.server
        if s.historial is None:
            return self.responder(404, {})
        self.responder(200, {"content": base64.encodebytes(s.historial).decode(), "sha": hashlib.sha1(s.historial).hexdigest()})

    def do_PUT(self):
        s = self.server
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s.guardados += 1
        fallo = s.fallos_git.pop(s.guardados, None)
        if fallo == "caido":
            s.git_caido = True
        if s.git_caido:
            return self.responder(503, {})
        assert d["branch"] == "retos-historial"
        if d["sha"] != hashlib.sha1(s.historial).hexdigest():
            return self.responder(409, {})
        s.historial = base64.b64decode(d["content"])
        if fallo == "corte_despues":
            self.close_connection = True
            return
        self.responder(200, {"content": {"sha": hashlib.sha1(s.historial).hexdigest()}})


VACIO = json.dumps({"version": 1, "semanas": []}).encode()
srv = ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
os.environ["no_proxy"] = "127.0.0.1"
R.time.sleep = lambda s: None  # los reintentos de GitHub, sin esperas


def limpio(**k):
    srv.canal, srv.llamadas, srv.fallos, srv.historial = [], 0, {}, VACIO
    srv.guardados, srv.fallos_git, srv.git_caido = 0, {}, False
    srv.__dict__.update(k)


def git():
    g = R.HistorialGitHub("a/b", "x")
    g.url = f"{BASE}/contents/historial.json"
    return g


esperas, salida = [], io.StringIO()


def lanzar(ahora, base=BASE, **k):
    with contextlib.redirect_stdout(salida):
        try:
            return R.publicar(PLAN, BANCO, git(), R.Telegram(TOKEN, "@prueba", base, esperas.append), ahora,
                              dormir=esperas.append, reloj=lambda: ahora, **k)
        except R.Fallo as e:
            print(e)
            return "fallo"


def encuestas():
    return [d["question"] for m, d in srv.canal if m == "sendPoll"]


def hist():
    return json.loads(srv.historial)


hechas = []


def prueba(nombre):
    hechas.append(nombre)
    print(f"✓ {nombre}")


# --- Banco y plan
REAL = len(sys.argv) > 1
if REAL:
    datos = Path(sys.argv[1]).read_bytes()
    BANCO, PLAN = R.leer_banco(datos), json.loads(R.F_PLAN.read_text("utf-8"))
    R.validar_plan(PLAN, BANCO, R.huella(datos))
    assert P.generar(BANCO, R.huella(datos)) == PLAN
else:
    BANCO = inventado()
    PLAN = P.generar(BANCO, "x")
    R.validar_plan(PLAN, BANCO, "x")
POR_ID = {p["id"]: p for p in BANCO}
TEXTO = {p["sendPoll"]["question"]: p for p in BANCO}
assert len(TEXTO) == len(BANCO) == 540
prueba("Banco válido, plan reproducible y cada pregunta una sola vez")

mala = copy.deepcopy(BANCO[0])
for cambio, valor in (("question", "x" * 301), ("explanation", "x" * 201), ("explanation", "a\nb\nc\nd"), ("options", mala["sendPoll"]["options"][:3]),
                      ("options", [{"text": "igual"}] * 4), ("options", [{"text": "😀" * 51}] + mala["sendPoll"]["options"][1:]),
                      ("correct_option_ids", [4]), ("correct_option_ids", [0, 1]), ("correct_option_ids", [True]), ("is_anonymous", False)):
    m = copy.deepcopy(mala)
    m["sendPoll"][cambio] = valor
    assert R.errores_pregunta(m), cambio
prueba("Los límites de Telegram y las preguntas mal formadas se detectan")

dif = [Counter(POR_ID[i]["dificultad"] for i in s) for s in PLAN["semanas"]]
formas = Counter(tuple(c[d] for d in R.DIFICULTADES) for c in dif)
assert max(P.desvio(c["Básica"], c["Alta"]) for c in dif) == 2 and formas[(1, 3, 2)] == 44
altas = [{POR_ID[i]["categoria"] for i in s if POR_ID[i]["dificultad"] == "Alta"} for s in PLAN["semanas"]]
assert not any(a & b for a, b in zip(altas, altas[1:]))
prueba(f"Dificultad: {dict(formas)}; ninguna categoría difícil repite dos semanas seguidas")

# --- Calendario
C = R.CANARIAS
for ahora, viernes in (("2027-01-08T16:59:59+00:00", "2027-01-01"), ("2027-01-08T17:00:00+00:00", "2027-01-08"),
                       ("2027-03-26T17:00:00+00:00", "2027-03-26"),  # último viernes de invierno
                       ("2027-04-02T15:59:59+00:00", "2027-03-26"), ("2027-04-02T16:00:00+00:00", "2027-04-02"),
                       ("2027-10-29T16:00:00+00:00", "2027-10-29"),  # último de verano
                       ("2027-11-05T16:30:00+00:00", "2027-10-29"), ("2027-11-05T17:00:00+00:00", "2027-11-05")):
    assert R.ultimo_viernes(dt.datetime.fromisoformat(ahora)).date().isoformat() == viernes, ahora
dia = dt.date(2027, 1, 1)
for _ in range(200):
    cita = dt.datetime.combine(dia, dt.time(17), C)
    assert cita.astimezone(R.ZoneInfo("Europe/Madrid")).hour == 18
    assert R.falta_para_la_cita(cita - dt.timedelta(minutes=1)) == dt.timedelta(minutes=1) and R.falta_para_la_cita(cita) is None
    dia += dt.timedelta(days=7)
prueba("17:00 en Canarias y 18:00 en la península, en invierno y en verano, 200 viernes")

# --- 90 semanas seguidas
limpio()
inicio = dt.date(2027, 1, 8)
viernes = [dt.datetime.combine(inicio + dt.timedelta(days=7 * k), dt.time(17), C) for k in range(90)]
for k, v in enumerate(viernes):
    assert lanzar(v) == 0
    assert lanzar(v + dt.timedelta(hours=2)) == 0  # segunda ejecución del mismo viernes
    assert len(srv.canal) == 7 * (k + 1)
for k in range(90):
    tanda = srv.canal[7 * k:7 * k + 7]
    assert tanda[0] == ("sendMessage", {"chat_id": "@prueba", "text": R.INTRO, "parse_mode": "HTML"})
    assert [m for m, _ in tanda[1:]] == ["sendPoll"] * 6
    assert Counter(TEXTO[d["question"]]["categoria"] for _, d in tanda[1:]) == Counter(R.CATEGORIAS)
    for _, d in tanda[1:]:
        o = TEXTO[d["question"]]["sendPoll"]
        assert d == {"chat_id": "@prueba", **{x: o[x] for x in ("question", "options", "type", "is_anonymous",
                                                               "allows_multiple_answers", "correct_option_ids", "explanation")}}
assert Counter(encuestas()) == Counter(TEXTO.keys())
prueba("90 viernes simulados: 540 encuestas, cada una una vez, con sus opciones, solución y explicación; relanzar no duplica")
h = hist()
assert len(h["semanas"]) == 90 and all(R.cerrada(s) and all(e["message_id"] and e["fecha"] for e in s["encuestas"]) for s in h["semanas"])
assert len(srv.historial) < 900_000
assert "⚠️ se agota" in R.tabla_estado(PLAN, BANCO, h)
n = len(srv.canal)
assert lanzar(viernes[-1] + dt.timedelta(days=7)) == 1 and len(srv.canal) == n
prueba("El historial guarda número y fecha de todas; al agotarse avisa y no publica")

# --- Interrupciones, en cada uno de los siete envíos
V = viernes[0]
SEIS = [POR_ID[i]["sendPoll"]["question"] for i in PLAN["semanas"][0]]
for paso in range(1, 8):
    limpio(fallos={paso: "corte_despues"})  # llegó a publicarse, pero no nos enteramos
    assert lanzar(V) == 1 and lanzar(V) == 0
    assert encuestas() == SEIS and len(srv.canal) == 7
    limpio(fallos={paso: "corte_antes"})  # no llegó: no se repite sola, sí a petición
    assert lanzar(V) == 1 and lanzar(V) == 0 and len(srv.canal) == 6
    assert lanzar(V, reenviar_dudosas=True) == 0 and len(srv.canal) == 7 and sorted(encuestas()) == sorted(SEIS)
    limpio(fallos={paso: (502, {})})
    assert lanzar(V) == 1 and lanzar(V) == 0 and len(srv.canal) == 6
prueba("Corte de red en cualquiera de los siete envíos: nunca se repite una encuesta")
for guardado in range(1, 15):  # el robot muere, o GitHub no guarda, en cualquier punto
    limpio(fallos_git={guardado: "caido"})
    assert lanzar(V) == "fallo"
    srv.git_caido = False
    lanzar(V)
    assert lanzar(V) == 0
    assert max(Counter(encuestas()).values()) == 1 and [q for q in SEIS if q in encuestas()] == encuestas()
    assert len(encuestas()) >= 5
    limpio(fallos_git={guardado: "corte_despues"})
    assert lanzar(V) == 0 and encuestas() == SEIS
prueba("GitHub caído en cualquiera de los catorce guardados: se retoma donde iba y sin repetir")

# --- Errores de Telegram
limpio(fallos={3: (429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 17}})})
esperas.clear()
assert lanzar(V) == 0 and encuestas() == SEIS and 18 in esperas and esperas.count(R.PAUSA) == 6
prueba("Límite de velocidad (429): espera lo que pide Telegram y sigue")
limpio(fallos={4: (400, {"ok": False, "description": "Bad Request: x"})})
assert lanzar(V) == 1 and len(encuestas()) == 5
assert lanzar(V + dt.timedelta(hours=1)) == 0 and sorted(encuestas()) == sorted(SEIS)
prueba("Una encuesta rechazada (400) no frena las demás y se reintenta sola")
for codigo in (401, 403):
    limpio(fallos={1: (codigo, {"ok": False, "description": "no"})})
    assert lanzar(V) == 1 and srv.llamadas == 1 and not srv.canal
    assert lanzar(V) == 0 and encuestas() == SEIS
prueba("Sin permiso (401 y 403) se detiene al primer intento; arreglado, publica todo")
limpio()
assert lanzar(V, base="http://127.0.0.1:9") == 1 and not srv.canal
assert lanzar(V) == 0 and encuestas() == SEIS
prueba("Sin conexión con Telegram: no da nada por enviado y luego se recupera")

# --- Historial
limpio(historial=None)
assert lanzar(V) == "fallo" and not srv.canal
prueba("Si falta el historial no se empieza de cero: no se publica nada")
limpio()
g1, g2 = git(), git()
g1.leer(), g2.leer()
g1.guardar({"version": 1, "semanas": [1]}, "a")
try:
    g2.guardar({"version": 1, "semanas": [2]}, "b")
    raise SystemExit("dos ejecuciones han escrito a la vez")
except R.Fallo:
    pass
prueba("Dos ejecuciones a la vez: la segunda se detiene antes de enviar")
limpio(fallos={4: (400, {})})
lanzar(V)
assert lanzar(viernes[1]) == 0 and hist()["semanas"][1]["semana"] == 2 and "Por revisar" in R.tabla_estado(PLAN, BANCO, hist())
prueba("Una semana incompleta y olvidada no se mezcla con la siguiente y queda anotada")
malo = hist()
malo["semanas"][0]["encuestas"][0]["id"] = 999
limpio(historial=json.dumps(malo).encode())
assert lanzar(viernes[2]) == "fallo" and not srv.canal
prueba("Un historial que no cuadra con el plan detiene la publicación")

# --- Orden completa: desactivado, horario y secretos
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "banco.json").write_text(json.dumps(BANCO, ensure_ascii=False), "utf-8")
    sha = R.huella((tmp / "banco.json").read_bytes())
    (tmp / "plan.json").write_text(json.dumps({**PLAN, "banco_sha256": sha}), "utf-8")
    R.F_PLAN, R.F_CONFIG = tmp / "plan.json", tmp / "config.json"
    os.environ.update(RETOS_HISTORIAL=str(tmp / "h.json"), TELEGRAM_BOT_TOKEN=TOKEN, TELEGRAM_CHAT_ID="@prueba")
    os.environ.pop("GITHUB_ACTIONS", None)
    (tmp / "h.json").write_bytes(VACIO)
    orden = ["publicar", "--programado", "--banco", str(tmp / "banco.json")]
    Original, reloj = R.Telegram, {}
    R.Telegram = lambda t, c: Original(t, c, BASE, lambda s: None)

    class Fecha(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return reloj["t"].astimezone(tz)

    class DT:
        def __getattr__(self, n): return Fecha if n == "datetime" else getattr(dt, n)
    R.dt = DT()

    def dormir(s):
        reloj["t"] += dt.timedelta(seconds=s)
    R.time.sleep = dormir
    R.publicar.__defaults__ = (False, lambda s: None, None)

    def orden_en(fecha, args=orden):
        reloj["t"] = dt.datetime.fromisoformat(fecha)
        with contextlib.redirect_stdout(salida):
            return R.main(args)

    limpio()
    R.F_CONFIG.write_text('{"activo": false}')
    assert orden_en("2027-01-08T17:00:00+00:00") == 0 and srv.llamadas == 0
    prueba("Con «activo» en false no se envía nada, ni programado ni a mano")
    R.F_CONFIG.write_text('{"activo": true}')
    assert orden_en("2027-01-08T11:00:00+00:00") == 0 and srv.llamadas == 0   # seis horas antes
    assert orden_en("2027-01-07T23:00:00+00:00") == 0 and srv.llamadas == 0   # jueves
    assert orden_en("2027-01-09T01:00:00+00:00") == 1 and srv.llamadas == 0   # tarde: avisa
    assert orden_en("2027-01-12T10:00:00+00:00") == 0 and srv.llamadas == 0   # martes: calla
    assert orden_en("2027-01-08T12:30:00+00:00") == 0 and len(srv.canal) == 7  # espera
    assert dt.timedelta(0) <= reloj["t"] - V < dt.timedelta(seconds=5)
    assert orden_en("2027-01-08T19:30:00+00:00") == 0 and len(srv.canal) == 7
    assert orden_en("2027-01-09T01:00:00+00:00") == 0 and len(srv.canal) == 7
    assert orden_en("2027-04-02T12:30:00+00:00") == 0 and len(srv.canal) == 14
    assert reloj["t"].astimezone(UTC).hour == 16
    prueba("Llegue cuando llegue el robot: espera a las 17:00, no se adelanta, no repite y avisa si ya es tarde")
    antes = (tmp / "h.json").read_bytes()
    n = srv.llamadas
    assert orden_en("2027-04-03T12:00:00+00:00", ["simular", "--semanas", "90", "--banco", str(tmp / "banco.json")]) == 0
    assert orden_en("2027-04-03T12:00:00+00:00", ["estado", "--banco", str(tmp / "banco.json")]) == 0
    assert srv.llamadas == n and (tmp / "h.json").read_bytes() == antes
    prueba("Simular y ver el estado no envían ni guardan nada")
    os.environ["GITHUB_ACTIONS"] = "true"
    try:
        orden_en("2027-04-03T12:00:00+00:00", ["simular", "--textos", "--banco", str(tmp / "banco.json")])
        raise SystemExit("ha enseñado los textos en GitHub")
    except R.Fallo:
        pass
    os.environ.pop("GITHUB_ACTIONS")

registro = salida.getvalue()
assert TOKEN not in registro and "SECRETO" not in registro
assert not any(q in registro for q in TEXTO if len(q) > 25)
assert not re.search(r"\d+:SECRETO", srv.historial.decode())
prueba("Ni el token, ni las preguntas, ni las soluciones aparecen en los registros")
print(f"\n{len(hechas)} comprobaciones correctas ({'banco real' if REAL else 'banco inventado'}).")

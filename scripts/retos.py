#!/usr/bin/env python3
"""Retos psicotécnicos de los viernes en el canal de Telegram.

    python3 scripts/retos.py simular [--semanas N] [--banco banco.json --textos]
    python3 scripts/retos.py estado
    python3 scripts/retos.py publicar [--programado] [--reenviar-dudosas]

No comparte nada con la publicación de convocatorias salvo el bot: tiene su propio
workflow, y su historial vive en la rama `retos-historial`, no en `main`.

Variables de entorno
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID   los mismos secretos que usa actualizar.py
  RETOS_CLAVE                            clave que descifra retos/banco.enc
  GITHUB_TOKEN, GITHUB_REPOSITORY        los pone GitHub Actions; guardan el historial
  RETOS_HISTORIAL                        (pruebas) ruta de un historial local

Regla principal: antes de enviar cada mensaje se anota que se va a enviar, y después que
se ha enviado. Si algo se corta en medio, no se sabe si llegó: se da por «dudoso» y NO se
repite. Es preferible una encuesta de menos que una repetida.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import http.client
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
F_BANCO = RAIZ / "retos" / "banco.enc"
F_PLAN = RAIZ / "retos" / "plan.json"
F_CONFIG = RAIZ / "retos" / "config.json"
RAMA = "retos-historial"
F_HISTORIAL = "historial.json"

CANARIAS = ZoneInfo("Atlantic/Canary")
VIERNES, HORA = 4, 17                       # 17:00 de Canarias = 18:00 peninsular, todo el año
ESPERA_MAX = dt.timedelta(hours=5)          # lo que aguarda despierto un robot que llega pronto
RETRASO_MAX = dt.timedelta(hours=5)         # hasta las 22:00 de Canarias se publica solo
AVISO_RETRASO = dt.timedelta(hours=36)      # hasta cuándo avisar de que el viernes no salió
PAUSA = 4                                   # segundos entre encuestas
AVISO_AGOTADAS = 8                          # avisar cuando a una categoría le queden estas o menos

# Texto de Leo (29-12-2026)
INTRO = ("🧠 <b>RETO PSICOTÉCNICO SEMANAL</b>\n\n"
         "Pon a prueba tu razonamiento, agilidad mental y capacidad de atención. Lee bien los enunciados: "
         "la respuesta más evidente no siempre es la correcta.")
CATEGORIAS = ("Cálculo mental", "Razonamiento lógico", "Series y códigos",
              "Aptitud verbal", "Atención y datos", "Visión espacial y tiempo")
DIFICULTADES = ("Básica", "Media", "Alta")
IDEAL = {"Básica": 1, "Media": 3, "Alta": 2}

# Límites de sendPoll (https://core.telegram.org/bots/api#sendpoll)
MAX_PREGUNTA, MAX_OPCION, MAX_EXPLICACION, MAX_SALTOS = 300, 100, 200, 2


# Todo lo que puede salir mal al hablar con un servidor sin que este llegue a contestar bien
CORTES = (OSError, http.client.HTTPException, ValueError)


class Fallo(Exception):
    """No se puede seguir. El mensaje nunca lleva credenciales ni textos de preguntas."""


class NoEnviado(Exception):
    """Es seguro que Telegram no ha publicado el mensaje."""


class Dudoso(Exception):
    """No se sabe si Telegram lo ha publicado."""


# --- Banco y plan -----------------------------------------------------------

def huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def largo(texto: str) -> int:
    """Longitud como la cuenta Telegram (UTF-16): un emoji ocupa dos."""
    return len(texto.encode("utf-16-le")) // 2


def errores_pregunta(p: dict) -> list[str]:
    e = []
    s = p.get("sendPoll") or {}
    opciones = [o.get("text", "") for o in s.get("options", [])]
    pregunta, explicacion = s.get("question", ""), s.get("explanation", "")
    correctas = s.get("correct_option_ids")
    if p.get("categoria") not in CATEGORIAS:
        e.append("categoría desconocida")
    if p.get("dificultad") not in DIFICULTADES:
        e.append("dificultad desconocida")
    if not 1 <= largo(pregunta) <= MAX_PREGUNTA:
        e.append(f"enunciado de {largo(pregunta)} caracteres")
    if not 1 <= largo(explicacion) <= MAX_EXPLICACION or explicacion.count("\n") > MAX_SALTOS:
        e.append(f"explicación de {largo(explicacion)} caracteres")
    if len(opciones) != 4 or len({o.strip().casefold() for o in opciones}) != 4:
        e.append("no tiene cuatro alternativas distintas")
    if any(not 1 <= largo(o) <= MAX_OPCION for o in opciones):
        e.append("alternativa vacía o demasiado larga")
    if any(t != t.strip() for t in (pregunta, explicacion, *opciones)):
        e.append("espacios sobrantes")
    if not (isinstance(correctas, list) and len(correctas) == 1 and type(correctas[0]) is int and 0 <= correctas[0] < 4):
        e.append("no tiene una única respuesta correcta")
    if s.get("type") != "quiz" or s.get("is_anonymous") is not True or s.get("allows_multiple_answers") is not False:
        e.append("no es un cuestionario anónimo de respuesta única")
    return e


def leer_banco(datos: bytes) -> list[dict]:
    try:
        banco = json.loads(datos)
    except ValueError:
        raise Fallo("El banco de preguntas no es un JSON válido.") from None
    ids = [p.get("id") for p in banco]
    if len(set(ids)) != len(ids):
        raise Fallo("Hay identificadores repetidos en el banco.")
    malas = [f"{p.get('id')}: {', '.join(e)}" for p in banco if (e := errores_pregunta(p))]
    if malas:
        raise Fallo("Preguntas que Telegram rechazaría o mal formadas:\n" + "\n".join(malas))
    return banco


def abrir_banco(ruta: str | None) -> tuple[list[dict], str]:
    if ruta:
        datos = Path(ruta).read_bytes()
    else:
        clave = os.environ.get("RETOS_CLAVE", "").strip()  # al pegarla se cuelan saltos de línea
        if not clave:
            raise Fallo("Falta el secreto RETOS_CLAVE: sin él no se puede leer el banco de preguntas.")
        r = subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "600000",
                            "-pass", "env:RETOS_CLAVE", "-in", str(F_BANCO)],
                           capture_output=True, env={**os.environ, "RETOS_CLAVE": clave})
        if r.returncode:
            raise Fallo("RETOS_CLAVE no abre el banco de preguntas. Revisa que esté copiada entera.")
        datos = r.stdout
    return leer_banco(datos), huella(datos)


def validar_plan(plan: dict, banco: list[dict], sha: str | None = None) -> None:
    if sha and plan["banco_sha256"] != sha:
        raise Fallo("El banco de preguntas no es el mismo con el que se hizo el plan.")
    por_id = {p["id"]: p for p in banco}
    usadas = [i for s in plan["semanas"] for i in s]
    if sorted(usadas) != sorted(por_id):
        raise Fallo("El plan no usa cada pregunta exactamente una vez.")
    for n, s in enumerate(plan["semanas"], 1):
        if sorted(por_id[i]["categoria"] for i in s) != sorted(CATEGORIAS):
            raise Fallo(f"La semana {n} del plan no tiene una pregunta de cada categoría.")


# --- Historial --------------------------------------------------------------

def http_json(req: urllib.request.Request, espera: int = 30) -> dict:
    with urllib.request.urlopen(req, timeout=espera) as r:
        return json.loads(r.read())


class HistorialLocal:
    def __init__(self, ruta: str):
        self.ruta = Path(ruta)

    def leer(self) -> dict:
        if not self.ruta.exists():
            raise Fallo(f"No existe el historial {self.ruta}.")
        return json.loads(self.ruta.read_text("utf-8"))

    def guardar(self, h: dict, motivo: str) -> None:
        self.ruta.write_text(json.dumps(h, ensure_ascii=False, indent=1), "utf-8")


class HistorialGitHub:
    """historial.json en su propia rama. Cada guardado indica la versión que se leyó (sha): si
    otra ejecución ha escrito entretanto, GitHub lo rechaza y esta se para sin publicar."""

    def __init__(self, repo: str, token: str):
        self.url = f"https://api.github.com/repos/{repo}/contents/{F_HISTORIAL}"
        self.cab = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                    "User-Agent": "retos-telegram", "X-GitHub-Api-Version": "2022-11-28"}
        self.sha = None

    def leer(self) -> dict:
        for intento in range(4):
            try:
                r = http_json(urllib.request.Request(f"{self.url}?ref={RAMA}", headers=self.cab))
                h = json.loads(base64.b64decode(r["content"]))
                self.sha = r["sha"]
                return h
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    # Nunca empezar de cero por las buenas: se repetirían preguntas.
                    raise Fallo(f"No se encuentra el historial (rama {RAMA}). No se publica nada.") from None
                error = f"HTTP {e.code}"
            except (*CORTES, KeyError) as e:
                error = type(e).__name__
            time.sleep(3 * (intento + 1))
        raise Fallo(f"No se puede leer el historial ({error}). No se publica nada.")

    def guardar(self, h: dict, motivo: str) -> None:
        texto = json.dumps(h, ensure_ascii=False, indent=1)
        cuerpo = json.dumps({"message": motivo, "branch": RAMA, "sha": self.sha,
                             "content": base64.b64encode(texto.encode()).decode()}).encode()
        for intento in range(5):
            try:
                r = http_json(urllib.request.Request(self.url, data=cuerpo, headers=self.cab, method="PUT"))
                self.sha = r["content"]["sha"]
                return
            except urllib.error.HTTPError as e:
                error = f"HTTP {e.code}"
                if e.code in (409, 422):
                    if self._ya_guardado(texto):
                        return
                    raise Fallo("Otra ejecución ha cambiado el historial. Esta se detiene.") from None
            except (*CORTES, KeyError) as e:
                error = type(e).__name__
                if self._ya_guardado(texto):
                    return
            time.sleep(3 * (intento + 1))
        raise Fallo(f"No se puede guardar el historial ({error}). Se detiene el envío.")

    def _ya_guardado(self, texto: str) -> bool:
        """Tras un corte de red: ¿llegó a escribirse lo que se mandaba?"""
        try:
            r = http_json(urllib.request.Request(f"{self.url}?ref={RAMA}", headers=self.cab))
            if base64.b64decode(r["content"]).decode() == texto:
                self.sha = r["sha"]
                return True
        except (*CORTES, KeyError):
            pass
        return False


def abrir_historial():
    if os.environ.get("RETOS_HISTORIAL"):
        return HistorialLocal(os.environ["RETOS_HISTORIAL"])
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        raise Fallo("Faltan GITHUB_REPOSITORY y GITHUB_TOKEN para leer el historial.")
    return HistorialGitHub(repo, token)


def validar_historial(h: dict, plan: dict) -> None:
    for n, s in enumerate(h["semanas"], 1):
        if s["semana"] != n or n > len(plan["semanas"]) or [e["id"] for e in s["encuestas"]] != plan["semanas"][n - 1]:
            raise Fallo(f"La semana {n} del historial no coincide con el plan. No se publica nada.")
    fechas = [s["viernes"] for s in h["semanas"]]
    if fechas != sorted(set(fechas)):
        raise Fallo("Las fechas del historial están repetidas o desordenadas. No se publica nada.")


def cerrada(s: dict) -> bool:
    return all(x["estado"] in ("enviada", "dudosa") for x in [s["intro"], *s["encuestas"]])


# --- Telegram ---------------------------------------------------------------

class Telegram:
    def __init__(self, token: str, chat: str, base: str = "https://api.telegram.org", dormir=time.sleep):
        self.url, self.chat, self.dormir = f"{base}/bot{token}/", chat, dormir

    def enviar(self, metodo: str, datos: dict) -> dict:
        """Devuelve el mensaje publicado. Solo reintenta cuando es seguro que no se publicó."""
        cuerpo = json.dumps({"chat_id": self.chat, **datos}).encode()
        motivo = ""
        for intento in range(5):
            req = urllib.request.Request(self.url + metodo, data=cuerpo, headers={"Content-Type": "application/json"})
            espera = 5 * (intento + 1)
            try:
                r = http_json(req, 40)
                if r.get("ok") and isinstance(r.get("result"), dict):
                    return r["result"]
                raise Dudoso("respuesta inesperada de Telegram")
            except urllib.error.HTTPError as e:
                try:
                    r = json.loads(e.read())
                except CORTES:
                    r = {}
                motivo = f"Telegram respondió {e.code}: {str(r.get('description', 'sin detalle'))[:200]}"
                if e.code in (401, 403, 404):
                    raise Fallo(motivo + ". Revisa el token y que el bot sea administrador del canal.") from None
                if e.code == 429:
                    espera = int((r.get("parameters") or {}).get("retry_after", espera)) + 1
                    if espera > 300:
                        raise NoEnviado(motivo) from None
                elif e.code >= 500:
                    raise Dudoso(motivo) from None
                else:
                    raise NoEnviado(motivo) from None
            except urllib.error.URLError as e:
                # Sin conexión no ha salido nada; cualquier otro corte puede ser después de enviar.
                if not isinstance(e.reason, (socket.gaierror, ConnectionRefusedError)):
                    raise Dudoso(f"corte de red ({type(e.reason).__name__})") from None
                motivo = f"sin conexión con Telegram ({type(e.reason).__name__})"
            except CORTES as e:
                raise Dudoso(f"corte de red ({type(e).__name__})") from None
            self.dormir(espera)
        raise NoEnviado(motivo)


def datos_encuesta(p: dict) -> dict:
    s = p["sendPoll"]
    return {"question": s["question"], "options": [{"text": o["text"]} for o in s["options"]], "type": "quiz",
            "is_anonymous": True, "allows_multiple_answers": False,
            "correct_option_ids": s["correct_option_ids"], "explanation": s["explanation"]}


# --- Calendario -------------------------------------------------------------

def ultimo_viernes(ahora: dt.datetime) -> dt.datetime:
    """El último viernes a las 17:00 de Canarias que ya ha pasado."""
    local = ahora.astimezone(CANARIAS)
    dia = local.date() - dt.timedelta(days=(local.weekday() - VIERNES) % 7)
    cita = dt.datetime.combine(dia, dt.time(HORA), CANARIAS)
    if cita > local:
        cita = dt.datetime.combine(dia - dt.timedelta(days=7), dt.time(HORA), CANARIAS)
    return cita


def falta_para_la_cita(ahora: dt.datetime) -> dt.timedelta | None:
    """Tiempo hasta las 17:00 si hoy es viernes y aún no han llegado."""
    local = ahora.astimezone(CANARIAS)
    if local.weekday() != VIERNES:
        return None
    cita = dt.datetime.combine(local.date(), dt.time(HORA), CANARIAS)
    falta = cita.astimezone(dt.timezone.utc) - ahora.astimezone(dt.timezone.utc)
    return falta if falta > dt.timedelta(0) else None


# --- Órdenes ----------------------------------------------------------------

def aviso(texto: str, nivel: str = "warning") -> None:
    print(f"::{nivel}::{texto}" if os.environ.get("GITHUB_ACTIONS") else f"[{nivel}] {texto}")


def publicar(plan: dict, banco: list[dict], almacen, tg: Telegram, ahora: dt.datetime,
             reenviar_dudosas: bool = False, dormir=time.sleep, reloj=None) -> int:
    """Publica la semana que toca, o termina la que quedó a medias. Devuelve 0 si todo está bien."""
    reloj = reloj or (lambda: dt.datetime.now(dt.timezone.utc))
    por_id = {p["id"]: p for p in banco}
    cita = ultimo_viernes(ahora).date().isoformat()
    h = almacen.leer()
    validar_historial(h, plan)
    ultima = h["semanas"][-1] if h["semanas"] else None

    if ultima and ultima["viernes"] > cita:
        raise Fallo("El historial tiene una fecha futura. No se publica nada.")
    if ultima and ultima["viernes"] == cita:
        semana = ultima
        if cerrada(semana) and not reenviar_dudosas:
            print(f"Los retos del viernes {cita} ya están publicados. No hay nada que hacer.")
            return 0
        print(f"Se retoma la semana {semana['semana']} ({cita}).")
    else:
        if ultima and not cerrada(ultima):
            quedan = [e["id"] for e in ultima["encuestas"] if e["estado"] not in ("enviada", "dudosa")]
            aviso(f"La semana {ultima['semana']} se quedó sin publicar las preguntas {quedan}.")
        n = len(h["semanas"]) + 1
        if n > len(plan["semanas"]):
            aviso("Se han acabado las preguntas: hacen falta más para seguir publicando.", "error")
            return 1
        semana = {"semana": n, "viernes": cita, "intro": {"estado": "pendiente"},
                  "encuestas": [{"id": i, "estado": "pendiente"} for i in plan["semanas"][n - 1]]}
        h["semanas"].append(semana)

    problemas = 0
    for x in [semana["intro"], *semana["encuestas"]]:
        if x["estado"] == "enviando":  # se cortó en medio la vez anterior
            x["estado"] = "dudosa"
            problemas += 1
            aviso(f"No se sabe si llegó a salir {nombre(x)}: míralo en el canal. No se repite.")
        if x["estado"] == "dudosa" and reenviar_dudosas:
            x["estado"] = "pendiente"
    if problemas:
        almacen.guardar(h, f"Retos, semana {semana['semana']}: envíos dudosos")

    primero = True
    for x in [semana["intro"], *semana["encuestas"]]:
        if x["estado"] in ("enviada", "dudosa"):
            continue
        if not primero:
            dormir(PAUSA)
        primero = False
        x.pop("error", None)
        x["estado"] = "enviando"
        almacen.guardar(h, f"Retos, semana {semana['semana']}: enviando {nombre(x)}")
        try:
            if "id" in x:
                m = tg.enviar("sendPoll", datos_encuesta(por_id[x["id"]]))
            else:
                m = tg.enviar("sendMessage", {"text": INTRO, "parse_mode": "HTML"})
            x.update(estado="enviada", message_id=m.get("message_id"), fecha=reloj().isoformat(timespec="seconds"))
        except Dudoso as e:
            x.update(estado="dudosa", error=str(e))
            problemas += 1
            aviso(f"No se sabe si llegó a salir {nombre(x)}: {e}. Míralo en el canal. No se repite.")
        except (NoEnviado, Fallo) as e:
            x.update(estado="pendiente", error=str(e))
            problemas += 1
            aviso(f"No ha salido {nombre(x)}: {e}", "error")
            if isinstance(e, Fallo) or "id" not in x:  # sin presentación, o sin permiso, no se sigue
                almacen.guardar(h, f"Retos, semana {semana['semana']}: envío detenido")
                return 1
        almacen.guardar(h, f"Retos, semana {semana['semana']}: {nombre(x)} {x['estado']}")
        print(f"{nombre(x)}: {x['estado']}")

    quedan = len(plan["semanas"]) - len(h["semanas"])
    print(f"Semana {semana['semana']} de {len(plan['semanas'])}. Quedan {quedan} preguntas por categoría.")
    if quedan <= AVISO_AGOTADAS:
        aviso(f"Se están acabando las preguntas: quedan {quedan} semanas.")
    return 1 if problemas else 0


def nombre(x: dict) -> str:
    return f"la pregunta {x['id']}" if "id" in x else "la presentación"


def tabla_estado(plan: dict, banco: list[dict], h: dict) -> str:
    por_id = {p["id"]: p for p in banco}
    hechas = {e["id"] for s in h["semanas"] for e in s["encuestas"] if e["estado"] in ("enviada", "dudosa")}
    empezadas = {e["id"] for s in h["semanas"] for e in s["encuestas"]}
    lineas = ["| Categoría | Publicadas | Quedan | Básica | Media | Alta |", "|---|---:|---:|---:|---:|---:|"]
    for c in CATEGORIAS:
        suyas = [p for p in banco if p["categoria"] == c]
        libres = [p for p in suyas if p["id"] not in empezadas]
        n = Counter(p["dificultad"] for p in libres)
        marca = " ⚠️ se agota" if len(libres) <= AVISO_AGOTADAS else ""
        lineas.append(f"| {c}{marca} | {sum(p['id'] in hechas for p in suyas)} | {len(libres)} | "
                      + " | ".join(str(n[d]) for d in DIFICULTADES) + " |")
    raras = [f"- Semana {s['semana']} ({s['viernes']}): {nombre(x)}, {x['estado']}"
             for s in h["semanas"] for x in [s["intro"], *s["encuestas"]] if x["estado"] != "enviada"]
    if raras:
        lineas += ["", "Por revisar:", *raras]
    return "\n".join(lineas)


def tabla_simulacion(plan: dict, banco: list[dict], h: dict, ahora: dt.datetime, semanas: int, textos: bool) -> str:
    """Lo próximo que saldría. Sin `textos` no enseña preguntas: el registro de Actions es público."""
    por_id = {p["id"]: p for p in banco}
    hechas = len(h["semanas"])
    fecha = ultimo_viernes(ahora).date()
    if hechas and h["semanas"][-1]["viernes"] == fecha.isoformat() or falta_para_la_cita(ahora) or \
            ahora - ultimo_viernes(ahora) > RETRASO_MAX:
        fecha += dt.timedelta(days=7)
    lineas = []
    for k, ids in enumerate(plan["semanas"][hechas:hechas + semanas]):
        n = Counter(por_id[i]["dificultad"] for i in ids)
        lineas += [f"\n### Semana {hechas + k + 1} · viernes {fecha + dt.timedelta(days=7 * k):%d-%m-%Y} · "
                   f"{n['Básica']} básica, {n['Media']} medias, {n['Alta']} altas\n"]
        if not textos:
            lineas += ["| Orden | N.º | Categoría | Dificultad |", "|---:|---:|---|---|"]
        for o, i in enumerate(ids, 1):
            p, s = por_id[i], por_id[i]["sendPoll"]
            if not textos:
                lineas.append(f"| {o} | {i:03d} | {p['categoria']} | {p['dificultad']} |")
                continue
            lineas += [f"**{o}. {s['question']}**  ", f"*{i:03d} · {p['categoria']} · {p['dificultad']}*\n"]
            for j, op in enumerate(s["options"]):
                lineas.append(f"- {'ABCD'[j]}. {op['text']}{' ✅' if j in s['correct_option_ids'] else ''}")
            lineas.append(f"\n{s['explanation']}\n")
    return "\n".join(lineas) if lineas else "No quedan semanas por publicar."


def esperar_cita(programado: bool) -> bool:
    """Decide si una ejecución programada debe publicar ahora. GitHub lanza las tareas con horas
    de retraso y sin avisar, así que se piden varias y la primera que llega aguarda a las 17:00."""
    ahora = dt.datetime.now(dt.timezone.utc)
    if not programado:
        return True
    falta = falta_para_la_cita(ahora)
    if falta:
        if falta > ESPERA_MAX:
            print(f"Faltan {falta} para las 17:00 de Canarias: es demasiado pronto. Lo hará otra ejecución.")
            return False
        print(f"Se espera {falta} hasta las 17:00 de Canarias.", flush=True)
        while (falta := falta_para_la_cita(dt.datetime.now(dt.timezone.utc))) and falta > dt.timedelta(0):
            time.sleep(min(falta.total_seconds(), 300) + 0.05)
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Retos psicotécnicos de los viernes en Telegram")
    ap.add_argument("modo", choices=("simular", "estado", "publicar"))
    ap.add_argument("--semanas", type=int, default=1)
    ap.add_argument("--textos", action="store_true", help="enseña preguntas y soluciones (solo en tu ordenador)")
    ap.add_argument("--banco", help="banco sin cifrar, para usarlo en tu ordenador")
    ap.add_argument("--programado", action="store_true")
    ap.add_argument("--reenviar-dudosas", action="store_true")
    a = ap.parse_args(argv)

    if a.textos and os.environ.get("GITHUB_ACTIONS"):
        raise Fallo("--textos no se puede usar en GitHub: el registro es público y enseñaría las soluciones.")
    if a.modo == "publicar" and json.loads(F_CONFIG.read_text("utf-8")).get("activo") is not True:
        print("Las publicaciones están desactivadas (retos/config.json). No se envía nada.")
        return 0

    plan = json.loads(F_PLAN.read_text("utf-8"))
    banco, sha = abrir_banco(a.banco)
    validar_plan(plan, banco, sha)
    almacen = abrir_historial()

    if a.modo != "publicar":
        h = almacen.leer()
        validar_historial(h, plan)
        ahora = dt.datetime.now(dt.timezone.utc)
        texto = "Banco y plan correctos.\n\n" + tabla_estado(plan, banco, h)
        if a.modo == "simular":
            texto += "\n\nSIMULACIÓN: no se ha enviado nada.\n" + tabla_simulacion(plan, banco, h, ahora, a.semanas, a.textos)
        print(texto)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(texto + "\n")
        return 0

    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        raise Fallo("Faltan los secretos TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID.")
    if not esperar_cita(a.programado):
        return 0
    ahora = dt.datetime.now(dt.timezone.utc)
    retraso = ahora - ultimo_viernes(ahora)
    if a.programado and retraso > RETRASO_MAX:
        h = almacen.leer()
        cita = ultimo_viernes(ahora).date().isoformat()
        if retraso < AVISO_RETRASO and not any(s["viernes"] == cita and cerrada(s) for s in h["semanas"]):
            aviso("El viernes no se publicaron los retos completos y ya es tarde para hacerlo solo. "
                  "Lánzalos a mano con el modo «publicar».", "error")
            return 1
        print("Fuera del horario de publicación. No hay nada que hacer.")
        return 0
    return publicar(plan, banco, almacen, Telegram(token, chat), ahora, a.reenviar_dudosas)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Fallo as e:
        aviso(str(e).replace("\n", " · "), "error")
        sys.exit(1)

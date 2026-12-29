#!/usr/bin/env python3
"""Reparte las 540 preguntas en 90 semanas y escribe retos/plan.json.

Se ejecuta una sola vez, en el ordenador, con el banco sin cifrar:

    python3 scripts/retos_plan.py banco.json

El plan solo lleva números de pregunta, nunca textos ni soluciones. Con el mismo
banco y la misma semilla sale siempre el mismo plan. El vigente se hizo el 29-12-2026 y
después se retocaron enunciados sin mover ninguna pregunta de semana. NO volver a generarlo una vez
que haya semanas publicadas: el historial dejaría de cuadrar y el robot se pararía.
"""
from __future__ import annotations

import json
import math
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import retos as R  # noqa: E402

SEMILLA = 540
IDEAL = R.IDEAL


def desvio(b: int, a: int) -> int:
    """Distancia de una semana a 1 básica, 3 medias y 2 altas."""
    m = len(R.CATEGORIAS) - a - b
    return abs(b - IDEAL["Básica"]) + abs(m - IDEAL["Media"]) + abs(a - IDEAL["Alta"])


def repartir_dificultad(cupos: dict[str, dict[str, int]], semanas: int, azar: random.Random) -> list[dict[str, str]]:
    """Qué dificultad toca en cada categoría y semana. Recocido simulado: manda acercarse al
    1-3-2 (al cuadrado, para que ninguna semana cargue con todo el desvío); después, que las
    categorías difíciles cambien de una semana a otra."""
    cats = list(cupos)
    filas = {c: [d for d, n in cupos[c].items() for _ in range(n)] for c in cats}
    for c in cats:
        azar.shuffle(filas[c])

    def coste_semana(s: int) -> float:
        dif = [filas[c][s] for c in cats]
        return 20 * desvio(dif.count("Básica"), dif.count("Alta")) ** 2

    def coste_par(s: int) -> float:
        if s < 0 or s + 1 >= semanas:
            return 0
        total = 0.0
        for c in cats:
            if filas[c][s] == filas[c][s + 1]:
                total += {"Alta": 6, "Básica": 1, "Media": 0}[filas[c][s]]
        return total

    def local(s1: int, s2: int) -> float:
        pares = {s1 - 1, s1, s2 - 1, s2}
        return coste_semana(s1) + coste_semana(s2) + sum(coste_par(p) for p in pares)

    vueltas = 400_000
    for i in range(vueltas):
        temp = 30 * (0.002 ** (i / vueltas))
        c = azar.choice(cats)
        s1, s2 = azar.sample(range(semanas), 2)
        f = filas[c]
        if f[s1] == f[s2]:
            continue
        antes = local(s1, s2)
        f[s1], f[s2] = f[s2], f[s1]
        delta = local(s1, s2) - antes
        if delta > 0 and azar.random() >= math.exp(-delta / temp):
            f[s1], f[s2] = f[s2], f[s1]
    return [{c: filas[c][s] for c in cats} for s in range(semanas)]


def palabras(p: dict) -> set[str]:
    return set(re.findall(r"[a-záéíóúüñ]{4,}", p["sendPoll"]["question"].lower()))


def elegir_preguntas(banco: list[dict], dificultad: list[dict[str, str]], azar: random.Random) -> list[dict[str, int]]:
    """Pone una pregunta concreta en cada hueco. Aleja las que se parecen (mismo tipo de
    ejercicio) y evita que en una semana casi todas las soluciones sean la misma letra."""
    semanas = len(dificultad)
    por_id = {p["id"]: p for p in banco}
    texto = {i: palabras(p) for i, p in por_id.items()}
    letra = {i: p["sendPoll"]["correct_option_ids"][0] for i, p in por_id.items()}
    plan: list[dict[str, int]] = [{} for _ in range(semanas)]
    for c in R.CATEGORIAS:
        for d in R.DIFICULTADES:
            ids = sorted(p["id"] for p in banco if p["categoria"] == c and p["dificultad"] == d)
            azar.shuffle(ids)
            for s in range(semanas):
                if dificultad[s][c] == d:
                    plan[s][c] = ids.pop()
            assert not ids

    def parecido(a: int, b: int) -> float:
        fa, fb = por_id[a].get("familia"), por_id[b].get("familia")
        if fa and fa == fb:
            return 1.0
        union = texto[a] | texto[b]
        j = len(texto[a] & texto[b]) / len(union) if union else 0
        return j if j > 0.25 else 0

    def coste(c: str, s: int) -> float:
        total = 0.0
        for lejos in range(1, 7):
            for t in (s - lejos, s + lejos):
                if 0 <= t < semanas:
                    total += parecido(plan[s][c], plan[t][c]) * (7 - lejos)
        letras = [letra[i] for i in plan[s].values()]
        return total + sum(max(0, letras.count(k) - 2) ** 2 for k in range(4)) * 2

    huecos = [(c, d, [s for s in range(semanas) if dificultad[s][c] == d]) for c in R.CATEGORIAS for d in R.DIFICULTADES]
    huecos = [h for h in huecos if len(h[2]) > 1]
    pesos = [len(h[2]) for h in huecos]
    for _ in range(60_000):
        c, _d, libres = azar.choices(huecos, pesos)[0]
        s1, s2 = azar.sample(libres, 2)
        antes = coste(c, s1) + coste(c, s2)
        plan[s1][c], plan[s2][c] = plan[s2][c], plan[s1][c]
        if coste(c, s1) + coste(c, s2) > antes:
            plan[s1][c], plan[s2][c] = plan[s2][c], plan[s1][c]
    return plan


def generar(banco: list[dict], huella: str) -> dict:
    azar = random.Random(SEMILLA)
    cupos = {c: {d: sum(p["categoria"] == c and p["dificultad"] == d for p in banco) for d in R.DIFICULTADES}
             for c in R.CATEGORIAS}
    semanas = {sum(v.values()) for v in cupos.values()}
    if len(semanas) != 1:
        raise R.Fallo(f"Las categorías no tienen el mismo número de preguntas: {cupos}")
    plan = elegir_preguntas(banco, repartir_dificultad(cupos, semanas.pop(), azar), azar)
    filas = []
    for s in plan:
        orden = list(s.values())
        azar.shuffle(orden)  # el sitio que ocupa una pregunta no delata su dificultad
        filas.append(orden)
    return {"version": 1, "banco_sha256": huella, "semanas": filas}


if __name__ == "__main__":
    ruta = Path(sys.argv[1])
    datos = ruta.read_bytes()
    banco = R.leer_banco(datos)
    plan = generar(banco, R.huella(datos))
    R.validar_plan(plan, banco)
    filas = ",\n".join("  " + json.dumps(s) for s in plan["semanas"])
    R.F_PLAN.write_text('{\n "version": 1,\n "banco_sha256": "%s",\n "semanas": [\n%s\n ]\n}\n' % (plan["banco_sha256"], filas), "utf-8")
    print(f"Plan de {len(plan['semanas'])} semanas escrito en {R.F_PLAN}")

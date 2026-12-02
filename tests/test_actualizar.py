import sys, datetime as dt, json
sys.path.insert(0, 'scripts')
import actualizar as a
det = a.leer_xml(open('tests/torello.xml','rb').read())
it = {"identificador":"BOE-A-2026-24960","titulo":"Resolución de 23 de noviembre de 2026, del Ayuntamiento de Torelló (Barcelona), referente a la convocatoria para proveer varias plazas.","url_html":"https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-24960","url_pdf":{"texto":"x.pdf"}}
r = a.analizar(it, "ADMINISTRACIÓN LOCAL", "Personal funcionario y laboral", dt.date(2026,11,27), det)
print(json.dumps(r, ensure_ascii=False, indent=1))
assert r["categorias"]==["policia-local"] and r["tipo"]=="convocatoria"
assert r["provincia"]=="Barcelona" and r["ccaa"]=="Cataluña"
assert r["plazo"]["fin"]=="2026-12-29", r["plazo"]
assert r["organismo"]=="Ayuntamiento de Torelló"
# Almería sin paréntesis
print(a.ubicar("ADMINISTRACIÓN LOCAL","Resolución de 23 de noviembre de 2026, del Ayuntamiento de Almería, referente a la convocatoria para proveer una plaza.",[]))
print(a.ubicar("ADMINISTRACIÓN LOCAL","Resolución de 1 de 2026, del Cabildo Insular de Tenerife, referente a la convocatoria para proveer varias plazas.",[]))
print(a.ubicar("COMUNIDAD AUTÓNOMA DE CANARIAS","x",[]), a.ubicar("MINISTERIO DEL INTERIOR","x",[]))
print(a.tipo_de(a.norm("Resolución por la que se aprueba la relación de admitidos y excluidos del proceso convocado")))
print(a.clasificar(a.norm("Dirección General de la Guardia Civil, ingreso en los centros docentes de formación para la incorporación a la Escala de Cabos y Guardias")))
print(a.clasificar(a.norm("Ministerio del Interior Cuerpo Nacional de Policía escala básica")))
print(a.fin_de_plazo(dt.date(2026,11,27),20,"naturales"))
a.F_FEED = __import__('pathlib').Path('/tmp/feed.xml'); a.guardar_feed([r]); print(open('/tmp/feed.xml').read()[:300])
print(a.texto_aviso(r))
print("OK")

# --- Turno de acceso -------------------------------------------------------
assert r["turno"] == {"libre": 3}, r["turno"]  # Torelló: el turno libre es de las plazas de policía
assert a.turnos_de("Bases para cubrir seis plazas de Policía Local por turno de acceso libre y mediante oposición.") == {"libre": 6}
assert a.turnos_de("Convocatoria de cinco plazas de agente de la policía local: cuatro plazas por turno libre y una plaza por el turno de movilidad.") == {"libre": 4, "movilidad": 1}
assert a.turnos_de("Plazas de Subinspector de la Policía Local por promoción interna.") == {"promocion": None}
assert a.turnos_de("Una plaza de agente de movilidad del Ayuntamiento.") == {}  # «agente de movilidad» no es un turno
assert a._texto_turno({}, 1) == "Turno: ver bases"
assert a._texto_turno({"libre": 4, "movilidad": 1}, 5) == "4 libre + 1 movilidad"

# --- Resumen diario de Telegram ---------------------------------------------
base = dict(r)
assert a.para_telegram(base)
assert not a.para_telegram(dict(base, tipo="oep"))
assert not a.para_telegram(dict(base, titulo="Anuncio de la modificación de las bases de la convocatoria de 140 plazas de bombero"))
assert not a.para_telegram(dict(base, titulo="Orden por la que se convoca la provisión de puesto de trabajo por libre designación"))
assert not a.para_telegram(dict(base, resumen="Un puesto de Jefe/a de servicios generales"))
assert not a.para_telegram(dict(base, boletin="DOGC", id="DOGC-1"))  # entidad local: se espera al extracto del BOE
assert a._plazas_y_puesto("Cuatro plazas de Policía Local (y 1 más)") == (4, "Policía Local")
msgs = a.resumen_telegram([base, dict(base, id="BOE-X")], dt.date(2026, 12, 2))  # duplicado: sale una vez
print(msgs[0])
assert len(msgs) == 1 and msgs[0].count("Ayto. de Torelló") == 1
assert "miércoles 2 de diciembre" in msgs[0] and "3 plazas de Agente de la Policía Local · Turno libre · hasta el 29/12*" in msgs[0]
muchas = [dict(base, id=f"BOE-{i}", organismo=f"Ayuntamiento {i}", ccaa=f"Comunidad {i:02d}") for i in range(40)]
largos = a.resumen_telegram(muchas, dt.date(2026, 12, 2))
assert len(largos) > 1 and all(len(m) <= 4096 for m in largos)
assert a.resumen_telegram([dict(base, tipo="listas")], dt.date(2026, 12, 2)) == []
print("OK Telegram")

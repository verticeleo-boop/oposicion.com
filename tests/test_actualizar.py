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

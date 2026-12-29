# Retos psicotécnicos de los viernes

Cada viernes a las 17:00 de Canarias (18:00 en la península) el bot publica en el canal un mensaje de
presentación y seis encuestas en modo cuestionario, una por categoría. Hay 90 semanas.

| Pieza | Qué es |
|---|---|
| `.github/workflows/retos.yml` | Cuándo se ejecuta y ejecución manual |
| `scripts/retos.py` | Simula, enseña el estado y publica |
| `scripts/retos_plan.py` | Hizo el reparto de las 90 semanas. **No volver a usarlo** una vez empezadas |
| `tests/test_retos.py` | Pruebas contra un Telegram y un GitHub de mentira |
| `retos/banco.enc` | Las 540 preguntas, cifradas (AES-256): este repositorio es público |
| `retos/plan.json` | Qué números de pregunta tocan cada semana |
| `retos/config.json` | `"activo": true` publica; `false` no envía nada |
| rama `retos-historial` | `historial.json`: lo publicado, con fecha e identificador del mensaje. **No borrarla** |

## Configuración

1. **Settings → Secrets and variables → Actions → New repository secret**: `RETOS_CLAVE`, con la clave
   que descifra el banco. `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` ya existen y se aprovechan.
2. **Actions → Retos psicotécnicos del viernes → Run workflow**, modo `simular`: debe decir «Banco y plan correctos».
3. Para empezar a publicar, poner `"activo": true` en `retos/config.json`. Para parar, `false`.

## Ejecución manual

- `simular`: las próximas semanas (número, categoría y dificultad). Los textos no salen porque el registro es público.
- `estado`: cuántas preguntas quedan por categoría y qué hay que revisar.
- `publicar`: publica los retos del último viernes si no salieron, o termina los que quedaron a medias.
  Si ya están, no hace nada. Con el robot activo y sin nada publicado aún, publica en el momento.

Con las preguntas a la vista, en un ordenador que tenga el banco sin cifrar:

```bash
echo '{"version": 1, "semanas": []}' > /tmp/historial.json
RETOS_HISTORIAL=/tmp/historial.json python3 scripts/retos.py simular --semanas 90 --textos --banco banco.json
python3 tests/test_retos.py banco.json
```

## Si algo falla

GitHub avisa por correo cuando una ejecución falla.

- **«No se sabe si llegó a salir…»**: se cortó la conexión justo al enviar. No se repite sola. Mira el canal; si no
  está, ejecuta `publicar` marcando *reenviar_dudosas*.
- **«El viernes no se publicaron los retos completos»**: ejecuta `publicar` a mano.
- **«Revisa el token…»**: el bot ha perdido el permiso de administrador o el token ha cambiado.

## Cambiar el banco

Corregir un texto obliga a cifrarlo de nuevo y a poner la huella nueva en `banco_sha256` de `plan.json`:

```bash
RETOS_CLAVE=… openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:RETOS_CLAVE -in banco.json -out retos/banco.enc
sha256sum banco.json
```

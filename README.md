# oposición.com

Buscador de convocatorias de oposiciones de **Policía Local, Policía Nacional, Guardia Civil, policías autonómicas, Bomberos, Fuerzas Armadas, Prisiones, Vigilancia Aduanera, agentes forestales y emergencias**: todas las pruebas que suelen llevar psicotécnicos.

- Web estática (HTML + CSS + JS, sin dependencias) publicada con GitHub Pages en https://oposición.com
- Los datos se recopilan automáticamente **todos los días** desde la API de datos abiertos del BOE (sección II.B) y desde los boletines autonómicos (`scripts/autonomicos.py`: BOC, BOJA, BOCM, BOCYL, BORM y BOA), leyendo cada disposición para saber la plaza, el boletín de las bases y el plazo.

## Cómo funciona

| Pieza | Qué hace |
|---|---|
| `scripts/actualizar.py` | Recorre los sumarios del BOE, filtra los cuerpos de seguridad y emergencias, calcula el plazo estimado y genera `data/convocatorias.json` y `data/feed.xml`. Envía avisos por Telegram y correo si están configurados. |
| `.github/workflows/actualizar.yml` | Ejecuta el script todos los días (y al subir cambios), guarda los datos y publica la web. |
| `scripts/web.py` | Única regla de qué se enseña: quita trámites, plazas ajenas y bases ya sustituidas por el anuncio del BOE; corrige cuerpo, plazas y plazo. |
| `scripts/paginas.py` | Con lo anterior genera `data/web.json` (lo que lee el buscador), las páginas por cuerpo, la guía, el calendario y el sitemap. En `ULTIMAS` está la última convocatoria de los cuerpos que convocan una vez al año: actualízala cuando salga otra. |
| `index.html`, `assets/` | Buscador con filtros por cuerpo, comunidad, turno, estado del plazo y fecha. |
| `assets/config.js` | Ajustes editables: enlace del canal de Telegram, frecuencia del anuncio del libro. |
| `retos/`, `scripts/retos.py`, `.github/workflows/retos.yml` | Seis retos psicotécnicos en el canal cada viernes. Va aparte de lo anterior: ver `retos/README.md`. |

Ejecución manual: pestaña **Actions → Actualizar convocatorias y publicar → Run workflow** (se puede indicar cuántos días revisar).

## Avisos

### Telegram
1. En Telegram, habla con **@BotFather** → `/newbot` y guarda el token.
2. Crea un canal público (p. ej. `@oposicioncom`) y añade el bot como administrador.
3. En GitHub: **Settings → Secrets and variables → Actions** y crea `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` (`@oposicioncom`).
4. Pon el enlace del canal en `assets/config.js` (`telegramUrl`).

### Correo
Las altas se guardan en Supabase (tabla `oposicion_suscriptores`, solo accesible mediante las funciones `oposicion_alta` y `oposicion_baja`). Para enviar los correos crea estos secretos con los datos de tu proveedor SMTP (Gmail con contraseña de aplicación, Brevo, Resend…):
`SMTP_HOST`, `SMTP_PORT` (465 o 587), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, y además `OPOSICION_CLAVE` (la clave que permite al robot leer la lista de suscriptores; está guardada en la tabla `oposicion_config` de Supabase).

## Desarrollo local

```bash
python3 scripts/actualizar.py      # descarga datos (DIAS_ATRAS=10 por defecto)
python3 -m http.server 8000        # abre http://localhost:8000
python3 tests/test_actualizar.py   # pruebas del analizador
```

Los plazos son estimaciones; la información oficial está siempre en el boletín enlazado.

## Enlaces del libro

Las rutas que el libro imprime (`/erratas`, `/guias/...`, `/descargas`) se redirigen automáticamente a psicotecnicosdesdecero.com desde `404.html`.

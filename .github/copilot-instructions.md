# Instrucciones para GitHub Copilot — Proyecto RetroAL (torneos_retroal)

> Lee este documento al iniciar cualquier sesión de trabajo en este repositorio.
> Contiene la estructura del proyecto, el flujo de despliegue y las reglas
> que hay que respetar siempre. Complementa (no sustituye) a
> `ESPECIFICACIONES.md`, que tiene el detalle funcional/modelo de datos.

## Qué es este proyecto

Web de tabla de puntuaciones (high scores) para juegos recreativos/arcade,
con estética retro CRT/neón. Gestiona juegos, jugadores, parámetros de
puntuación configurables, torneos mensuales, retos y supertorneos.

- **Frontend**: React + Vite, en `frontend/`.
- **Backend**: PHP puro (sin framework) + SQLite (PDO), en `backend/api/*.php`.
- **Hosting de producción**: Synology NAS, servido por Web Station (PHP-FPM +
  reverse proxy).

## Ubicaciones clave

- **Repositorio local**: `C:\Users\mfarr\Dropbox\GITHUB\tornoes_retroal`
  (movido aquí el 30/09/2026 desde `C:\Users\mfarr\Dropbox\php\retroal` —
  si ves referencias a la ruta antigua en documentación vieja, están obsoletas).
- **Remoto GitHub**: `https://github.com/manuelfarrapeira/torneos_retroal.git`
  (rama `main`).
- **Destino en producción (NAS)**: `\\nas_farra\web\codefm`
  (= `/volume1/web/codefm` visto por SSH desde el propio NAS).
- **Base de datos de producción**: `\\nas_farra\web\codefm\data\tareas.db`
  (SQLite). Esa misma base de datos la comparte otra app distinta
  ("Mis Tareas", tabla `tareas`) — no tocar esa tabla.
- **Acceso al NAS**: Debes de usar el MCP `ssh-nas`.

## Reglas duras (no negociables)

1. **NUNCA hagas `git commit` ni `git push` si el usuario no lo pide
   explícitamente para ese cambio concreto.** Deja los cambios en el
   working directory sin commitear salvo petición expresa.
2. **NUNCA uses `robocopy /MIR` (ni `/PURGE`) contra la raíz
   `\\nas_farra\web\codefm\`.** Ahí conviven `api/` (backend),
   `data/` (BD de producción) y `uploads/` (imágenes de usuarios), que NO
   están en `frontend/dist`. Un `/MIR` a la raíz ya borró esas tres carpetas
   una vez (24/sep/2026) sin posibilidad de recuperación (sin papelera ni
   snapshots en el NAS). El `/MIR` solo está permitido limitado a la
   subcarpeta `assets/` (ver `deploy.ps1`), nunca a la raíz.
3. **Nunca borrar ni sobrescribir `backend/uploads/`** (logos, carátulas,
   capturas subidas por usuarios) ni la base de datos `backend/data/tareas.db`
   / la del NAS, salvo petición explícita.
4. Antes de dar por terminado un cambio, publícalo en el NAS (el usuario
   prueba siempre contra la web real, no solo en local) — salvo que el propio
   usuario pida explícitamente no desplegar todavía.

## Flujo de despliegue

Usar siempre el script de la raíz del proyecto, que compila y sincroniza de
forma segura (borra automáticamente los builds antiguos en `assets/`, pero
nunca toca `uploads/`, `data/` ni `api/`):

```powershell
cd C:\Users\mfarr\Dropbox\GITHUB\tornoes_retroal
powershell -ExecutionPolicy Bypass -File deploy.ps1
```

Qué hace `deploy.ps1`:
1. `npm run build` dentro de `frontend/`.
2. `robocopy frontend\dist\assets \\nas_farra\web\codefm\assets /MIR`
   (con guard de seguridad que aborta si la ruta destino no termina en
   `\assets`) — limpia hashes de builds anteriores de Vite.
3. Copia (`Copy-Item -Force`, sin `/MIR`) los ficheros raíz de `dist/`
   (`index.html`, favicons) a la raíz del NAS.

Si solo se tocó el **backend** (`backend/api/*.php`), no hace falta build:
copiar directamente el/los `.php` modificados a
`\\nas_farra\web\codefm\api\` con `Copy-Item`, y si es posible
verificar con `php -l` por SSH (`ssh-nas`) que no hay errores de sintaxis.

## Desarrollo local

Entorno probado y funcionando (WebStorm/IntelliJ en Windows):

- PHP no está en el PATH del sistema; el ejecutable está en
  `C:\xampp\php\php.exe` (PHP 8.2.12, con `pdo_sqlite`).
- Hay un `package.json` en la **raíz** del proyecto (no confundir con
  `frontend/package.json`) con scripts de orquestación usando `concurrently`:
  - `npm run backend` → ejecuta `node scripts/start-backend.js`, que lanza
    `php.exe -S localhost:8000` con `backend/` como docroot (evita problemas
    de escapado de rutas que sí daban error al invocar php.exe directamente
    desde un script npm).
  - `npm run frontend` → `npm run dev --prefix frontend` (Vite en :5173).
  - `npm run dev` → ambos a la vez con `concurrently`.
- `frontend/vite.config.js` tiene proxy configurado para desarrollo:
  `/api` → `http://localhost:8000` y `/uploads` → `http://localhost:8000`
  (necesario para que las imágenes de `backend/uploads/` carguen en local;
  si se pierde este proxy, la app carga datos pero ninguna imagen).
- Run configurations de WebStorm en `.idea/runConfigurations/` (tipo
  `js.build_tools.npm`, NO usar `ShConfigurationType` ni
  `BatchConfigurationType` — no están soportados/fiables en esta instalación
  de WebStorm): `Backend (PHP server)`, `Frontend (dev)`, `Frontend (build)`,
  `Frontend (preview build)`, y el compuesto `Local (backend + frontend)`
  que lanza los dos primeros a la vez.
- `backend/start-server.bat` existe como alternativa manual (doble clic) para
  arrancar el backend sin pasar por npm/WebStorm.

## Estructura del frontend (`frontend/src/`)

Refactorizado el 30/09/2026 desde un único `App.jsx` de 4247 líneas a una
estructura modular (App.jsx quedó en ~1999 líneas, solo orquesta estado
global y pasa props a cada pestaña):

```
src/
├── App.jsx              # Estado global (useState), handlers, layout, navegación de pestañas
├── App.css              # Todos los estilos (tema retro CRT/neón) — NO dividido, sigue siendo un único fichero
├── main.jsx
├── api/
│   └── endpoints.js      # Constantes de rutas API (API_JUEGOS, API_USUARIOS, etc.)
├── hooks/
│   └── useDragScroll.js  # Scroll horizontal arrastrando con el ratón
├── utils/
│   ├── constants.js      # TIPO_LABEL, MESES, AÑOS_TORNEO, JUEGOS_DEMO
│   ├── date.js           # fechaLarga, hoyISO
│   ├── file.js           # fileToDataUrl
│   ├── format.jsx        # formatearValorParam, formatearNombreJuegoClasificacion
│   └── text.js           # normalizarTexto
└── components/
    ├── sprites/PixelSprite.jsx        # Sprites pixel-art SVG originales (sin copyright)
    ├── common/                        # AsyncImage, DropZone, LogoThumb, BannerPlaceholder,
    │                                   # SelectorJuego, SelectorJuegoMultiAdd, SelectorUsuario,
    │                                   # SelectorTorneo, TiempoInput
    ├── forms/                         # JuegoForm, UsuarioForm, ParametroForm, ScoreForm, TorneoForm
    ├── tables/                        # RankingTable, SuperGeneralTable
    └── tabs/                          # VerTab, MeterTab, JuegosTab, UsuariosTab, ParametrosTab, TorneosTab
                                        # (una por cada valor de la variable de estado `tab` en App.jsx)
```

Convenciones al añadir código nuevo:
- Componentes/lógica reutilizable → su carpeta correspondiente en
  `components/`, `utils/` o `hooks/`, NO añadir todo de vuelta a `App.jsx`.
- El estado global (useState) y los handlers que llaman a la API se quedan
  en `App.jsx`; los componentes de pestaña (`components/tabs/`) los reciben
  por **props** (no se usa React Context ni Redux en este proyecto).
- No tocar `App.css` al mover componentes — todos siguen compartiendo las
  mismas clases CSS globales.

## Estructura del backend (`backend/api/`)

- `db.php` — conexión PDO + `CREATE TABLE IF NOT EXISTS` del esquema.
  ⚠️ `IF NOT EXISTS` no actualiza tablas ya existentes: si cambias el
  esquema, en producción puede hacer falta un `ALTER TABLE`/`CREATE INDEX`
  manual por SSH con `sqlite3`.
- `helpers.php` — `ok()`/`fail()`/`bodyJson()`. `fail()` responde SIEMPRE
  HTTP 200 (Web Station sustituye cualquier código ≥400 por su página de
  error genérica), metiendo el código real en `status` dentro del JSON. El
  frontend detecta fallos mirando `data?.error`, nunca `res.ok`.
- `juegos.php`, `usuarios.php` (= "JUGADORES" en la UI), `parametros.php`,
  `torneos.php`, `puntuaciones.php`, `clasificacion.php`,
  `torneos_jugador.php`, `auth.php`, `normas.php`.

Ver `ESPECIFICACIONES.md` para el modelo de datos completo (juegos,
jugadores, parámetros, puntuaciones, torneos/retos/supertorneos) y
peculiaridades del hosting.

## Batocera y los "ports" (carpeta `port/`)

Cuando el usuario habla de **"Batocera"** se refiere a su consola/máquina
arcade con Batocera (v43) y EmulationStation, en la red local (hostname
`batocera`). Cuando habla de **"los ports"** se refiere a los ports de
Batocera (scripts `.sh` en `/userdata/roms/scripts/`, sistema *Scripts*; antes estaban en *Ports*, y los instaladores migran los antiguos) que
muestran contenido de Arcades Retroal. Su código vive en este repositorio,
en la carpeta `port/` de la raíz, con una subcarpeta por port
(`port/ayuda`, `port/torneos`; al crear uno nuevo, una
subcarpeta más sin prefijo `port_`). No forman parte de la web (frontend/backend)
ni se despliegan con `deploy.ps1`.

- **Acceso**: MCP `ssh-batocera` (usuario `root`, SSH puerto 22, host
  `batocera`; la clave está en la documentación de los ports). Primero hay
  que abrir sesión con `ssh_connect`. Los ficheros de Batocera están en
  `/userdata` (también por red en `\\BATOCERA\share`). No hacer cambios en
  Batocera sin que el usuario lo pida.
- **Backend que consumen**: la API pública `https://torneos.retroal.es/api/`
  (`tutoriales.php`, `records.php`, `clasificacion_torneito.php`). Si se
  cambia una de esas respuestas, hay que comprobar que los ports siguen
  funcionando.
- **Stack**: Python 3 + pygame (interfaz con mando), mpv + yt-dlp + deno
  (vídeo de YouTube) y Firefox flatpak (modo kiosk). Los scripts `.sh` deben
  tener saltos de línea Linux (LF) y permisos `chmod +x`.

### `port/ayuda/` — instalador de los ports "Tutoriales", "Avisos", "Documentación" y "Asistencia Remota" (sistema Ayuda)
Un único instalador (instalar.sh) instala cuatro ports independientes en el sistema Ayuda: Tutoriales (system/retroal-tutoriales/), Avisos (system/retroal-avisos/ + servicio system/services/retroal_avisos con popup al arrancar), Documentación (system/retroal-documentacion/documentacion.py: lista los PDF activos de `https://toolbox.retroal.com/api/documentacion.php`, al abrir uno lo descarga SIEMPRE a un directorio temporal (para ver la última versión), lo abre con `retroal-ayuda/visor_pdf.py` y lo borra al cerrar; no guarda nada y requiere internet; lanzador `Documentacion.sh`, nombre visible "Documentación") y Asistencia Remota (system/retroal-rustdesk/, RustDesk). Las antiguas carpetas port/tutoriales, port/avisos y servicios_batocera/rustdesk ya no existen.

Lista los vídeos tutoriales con miniaturas y los reproduce en streaming
(720p máx., sin descargarlos), sin navegador. Instalación: ver la nota común más abajo.
- `roms/ports/Tutoriales.sh` (lanzador) e `images/` (carátula)
  → `/userdata/roms/scripts/`
- `system/retroal-tutoriales/tutoriales.py` (app) y `mpv-input.conf`
  → `/userdata/system/retroal-tutoriales/`
- `system/bin/yt-dlp` y `deno` → `/userdata/system/bin/`
  (si yt-dlp falla con YouTube: `/userdata/system/bin/yt-dlp -U`)
- Cachés generadas en Batocera: `tutoriales.json`, `thumbs/`; log `/tmp/tut.log`.

### "- CARGAR JUEGOS -" (`port/torneos/archivos/cargar-juegos/`)
Añade a la colección Torneos los juegos nuevos de `https://torneos.retroal.es/api/juegos_parametros.php` (por su campo `rom`),
muestra en pantalla (xterm visible, sin ocultar la consola) los juegos actuales, los añadidos y los no enlazables, y reinicia ES
(parando ES antes de escribir `custom-Torneos.cfg`, porque ES lo reescribe al cerrarse). App en `/userdata/system/retroal-cargar-juegos/`.

### "- GRABACIONES -" (dentro de `port/torneos/archivos/grabaciones/`)
Ya no es un port independiente: lo instala `port/torneos/instalar.sh` y forma parte de la colección "Torneos"
(app → `/userdata/system/retroal-grabaciones/`, port e imágenes → `/userdata/roms/scripts/`).
Lista las grabaciones de partidas de `/userdata/screenshots` (vídeos
`<rom>-AAMMDD-HHMMSS.mkv`) y las reproduce con mpv. Agrupa los vídeos por juego: cada juego es una fila con su logo (`<marquee>` del
`gamelist.xml` de `/userdata/roms/*/`) y su nombre (`<name>`), y debajo una tira horizontal
con scroll lateral de miniaturas pequeñas (fotograma ffmpeg, fecha y duración). Izq/der
navega por los vídeos de un juego y arriba/abajo cambia de juego. Con X (o Supr) elimina el vídeo seleccionado
tras un aviso de confirmación (por defecto "Cancelar"). Con Y (o M) muestra un código QR para descargar el vídeo seleccionado desde el móvil
(servidor HTTP temporal con token aleatorio, misma red local; antes pregunta si enviarlo como MKV o convertido a MP4 —copia sin recodificar si ya es H.264/AAC— y el MP4 temporal, en `tmp/`, se borra al cerrar el QR; QR con la librería `segno` incluida en `grabaciones/segno/` y copiada por `instalar.sh`). Sin internet.
Cachés en Batocera: `thumbs/` y `juegos.json`.

**Instalación (ayuda y torneos):** cada carpeta lleva su `instalar.sh` (idempotente; copia la app, el port y sus imágenes, registra el juego en el `gamelist.xml` de Ports con copia `.bak` sin pisar lo existente, y recarga ES) y un `INSTALAR.txt`/`LEEME.txt`. En una Batocera nueva: copiar la carpeta a `/userdata/instalador-<nombre>` y ejecutar `bash /userdata/instalador-<nombre>/instalar.sh`. Si se añade o cambia un fichero de un port, hay que reflejarlo en su `instalar.sh`.

**Leyendas de botones:** la leyenda inferior de las tres apps pygame se dibuja con iconos PNG de los botones (origen: `D:\imagenes-arcade`; a, b, x, start, updown, leftright, updownleftright) guardados en una carpeta `iconos/` junto al `.py` (`port/ayuda/system/retroal-tutoriales/iconos`, `port/ayuda/system/retroal-avisos/iconos`, `port/torneos/archivos/grabaciones/iconos`, `port/torneos/archivos/iconos`) y copiados por cada `instalar.sh`. Se usa el método `draw_hints([(icono, texto), ...], x, y, fuente)` de cada app; para otra leyenda, añadir el PNG a la carpeta `iconos/` del port. En "- WEB TORNEOS -" (Firefox kiosk, `?kiosk=1`) la leyenda la pinta la propia web: `frontend/src/components/common/KioskLegend.jsx` (iconos en `frontend/src/assets/botones/`); debe coincidir con `port/torneos/archivos/torneos.sh.keys` (ratón=joystick, B=clic, Y/X=scroll, L/R=página, START=F5, hotkey+START=salir). Durante la reproducción de vídeo (tutoriales y grabaciones) la leyenda es una imagen BGRA generada por `App.build_legend()` y superpuesta en mpv con `overlay-add` (id 2) junto a la barra de progreso; aparece con la actividad y en pausa.

### `port/torneos/` — instalador de "- WEB TORNEOS -", "- ULTIMOS RECORDS -", "- GRABACIONES -" y "- CARGAR JUEGOS -"
Se instala en Batocera copiando la carpeta a `/userdata/instalador-torneos` y
ejecutando `bash /userdata/instalador-torneos/instalar.sh` (idempotente; hace
copias `.bak`). Ver `LEEME.txt`.
- **- WEB TORNEOS -** (`archivos/torneos.sh`, `torneos.sh.keys`, `user.js`):
  abre `https://torneos.retroal.es/?kiosk=1` en Firefox kiosk (perfil
  `kiosk-torneos`); la palanca hace de ratón (`VELOCIDAD=0.7`).
- **- ULTIMOS RECORDS -** (`archivos/ultimos-records.sh` y `.py`): pantalla
  pygame con los récords de Torneito, Reto y Supertorneos (+ clasificación
  general de Torneito); se instala en `/userdata/system/retroal-records/`
  como `records.py`, con caché y refresco cada 10 min.
- Crea/activa la colección **"Torneos"** en EmulationStation con ambos ports
  y copia sus imágenes al tema 00-RETROAL-THEME (`archivos/coleccion-Torneos/`).

## Gestor Batocera (carpeta `gestor_batocera/`)

Panel de administración (HTML/JS + API PHP) de descargas, tutoriales y avisos de Batocera.
**Regla:** cada vez que se modifique algo en `gestor_batocera/`, publicarlo SIEMPRE en el NAS en
`\\nas_farra\web\codefm\administrador_batocera` copiando solo los ficheros modificados con `Copy-Item -Force`
(mismas subcarpetas: `api/`, `assets/`, `index.html`). NUNCA `/MIR`/`/PURGE` y NUNCA tocar
`data/` ni `descargas/` del destino (datos y ficheros de producción). Verificar con `php -l` por `ssh-nas` si se tocó PHP.

## Servicio Batocera Manager (carpeta `servicios_batocera/`)

Servicio web (Python, puerto 8080) de Batocera para capturas, grabaciones y
"Partidas" de torneo. La copia fuente en el repo está en
`servicios_batocera/grabar_pantalla/system/retroal-batocera-manager/` (código) y
`servicios_batocera/grabar_pantalla/system/services/grabacion_pantalla` (script de servicio);
`servicios_batocera/grabar_pantalla/` es además el paquete instalable (lleva `instalar.sh`
e `INSTALAR.txt`; se comprime en un `.rar` con la carpeta `grabar_pantalla` y se publica en
la pestaña Servicios del `gestor_batocera`). En Batocera
viven en `/userdata/system/retroal-batocera-manager/` y
`/userdata/system/services/grabacion_pantalla` (`\\BATOCERA\share\system\...`).

**Regla de trabajo:** cualquier cambio sobre este servicio se hace PRIMERO en `servicios_batocera/grabar_pantalla/` y DESPUÉS se instala en Batocera para probarlo (copiando la carpeta a `/userdata/instalador-grabar_pantalla` y ejecutando su `instalar.sh`, o copiando a SMB `\\BATOCERA\share\system\...`).
Nunca editar solo en Batocera. Tras copiar código Python reiniciar con
`bash /userdata/system/services/grabacion_pantalla stop` y luego `start` por SSH
(`ssh-batocera`); los cambios en `web/` solo necesitan recargar la página.
No sobrescribir ni versionar el estado de runtime de Batocera
(`game_session.json`, `batocera_manager.pid`, `logs/`, `juegos_catalogo.json`,
`__pycache__`): no copiarlos desde el repo hacia Batocera.

- Pestaña **Partidas** (`core/games.py`, `web/js/games.js`): el campo "Juego" es
  un desplegable con logo (catálogo) que también admite texto libre. El catálogo
  se descarga SIEMPRE de `https://torneos.retroal.es/api/juegos_parametros.php`
  (`backend/api/juegos_parametros.php`: juegos + parámetros con tipo
  `numero|tiempo|texto`, `es_ranking`, `logo_url`); solo si falla usa la última
  copia en `juegos_catalogo.json`. Juego del catálogo → al terminar se piden un
  input por parámetro (los de ranking obligatorios); juego libre → Puntuación y
  Fase como antes.
- Los vídeos de partida se mueven de `/userdata/recordings` a `/userdata/partidas`
  (con `.json` y `_resumen.svg`).

## Git / control de versiones

- `.gitignore` excluye: `backend/uploads/`, `frontend/node_modules/`,
  `frontend/dist/`, `deploy/` (carpeta obsoleta eliminada), `node_modules/`
  y `package-lock.json` de la raíz, `.idea/` (config de WebStorm) y
  `backend/data/tareas.db` (base de datos con datos reales, no se versiona).
- Recuerda la regla dura: nunca commit/push sin petición explícita del usuario.

## Mobile / responsive

La app tiene una versión de escritorio y otra optimizada para móvil (media
queries en `App.css`, principalmente `@media (max-width: 768px)`). Ha habido
mucho trabajo de pulido específico para móvil (popups que no exceden el
viewport, columnas apiladas al 100% de ancho, imágenes carátula+screenshot
en línea con alturas igualadas, subtabs del modal de detalle de jugador
visibles en móvil, etc.) — al tocar CSS, comprobar siempre el efecto en
ambas resoluciones y tener cuidado con la especificidad de `:not()` en
selectores (añade especificidad extra que puede saltarse el orden de
cascada esperado; usar `@media` para overrides de escritorio en vez de
depender del orden de las reglas).

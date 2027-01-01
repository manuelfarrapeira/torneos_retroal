#!/bin/bash
rm -f "$NO_ENLAZADOS"
DOMINIO_WEB=https://torneos.retroal.es
#!/bin/bash
# Instala los ports de Arcades Retroal y los añade a la colección Torneos:
#  - "- WEB TORNEOS -" (web de torneos en modo kiosk con Firefox)
#  - "- ULTIMOS RECORDS -" (tablas de Torneito, Reto y Supertorneos, sin navegador)
#  - "- GRABACIONES -" (partidas grabadas en /userdata/screenshots, reproducidas con mpv)
#  - "- CARGAR JUEGOS -" (añade a la colección los juegos nuevos publicados en torneos.retroal.es)
#  - "- GRABAR VIDEO -" (graba la pantalla con ffmpeg en MKV/MP4; vídeos en /userdata/videos_ffmpeg)
# Uso (en Batocera, desde un terminal: F1 > Herramientas > Abrir terminal):
#   bash /userdata/instalador-torneos/instalar.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)/archivos"
NOMBRE="- WEB TORNEOS - "
NOMBRE2="- ULTIMOS RECORDS - "
NOMBRE3="- GRABACIONES - "
NOMBRE4="- CARGAR JUEGOS - "
NOMBRE5="- GRABAR VIDEO - "
GRABVID_DIR=/userdata/system/retroal-grabar-video
VIDEOS_DIR=/userdata/videos_ffmpeg
CARGAR_DIR=/userdata/system/retroal-cargar-juegos
GRAB_DIR=/userdata/system/retroal-grabaciones
RECORDS_DIR=/userdata/system/retroal-records
PORTS=/userdata/roms/scripts
TORNEOS_DIR=$PORTS/torneos  # carpeta de Scripts con los lanzadores (las imágenes siguen en $PORTS/images)
FF_ID=org.mozilla.firefox
FF_CONFIG=/userdata/saves/flatpak/data/.var/app/$FF_ID/config/mozilla/firefox
PERFIL=kiosk-torneos
ES_API=http://127.0.0.1:1234
ES_CONFIG=/userdata/system/configs/emulationstation
COLECCION=Torneos
API_JUEGOS=https://torneos.retroal.es/api/juegos_parametros.php
NO_ENLAZADOS=/tmp/retroal-torneos-no-enlazados.txt
TEMAS=/userdata/themes

# Registro de la instalación: todo lo que se muestra y cada fichero copiado (origen -> destino)
LOG=/userdata/system/logs/instalador-torneos.log
mkdir -p "$(dirname "$LOG")"
{ echo; echo "##### Instalación $(date '+%Y-%m-%d %H:%M:%S') #####"; } >> "$LOG"
exec > >(tee -a "$LOG") 2>&1

paso() { echo; echo "==> $*"; }
log_copia() { echo "  [COPIA] $1 -> $2 [$3]"; }
# cp y mkdir registran cada operación (los destinos con comodín se expanden antes de llegar aquí)
cp() {
  local destino="${!#}" origenes=("${@:1:$#-1}") o rc=0
  for o in "${origenes[@]}"; do
    if command cp "$o" "$destino"; then log_copia "$o" "$destino" OK; else log_copia "$o" "$destino" "FALLO"; rc=1; fi
  done
  return $rc
}
copiar_dir() {
  rm -rf "$2"
  if command cp -r "$1" "$2"; then log_copia "$1" "$2" OK; else log_copia "$1" "$2" "FALLO"; return 1; fi
}
copiar_texto() {
  if tr -d '\r' < "$1" > "$2"; then log_copia "$1" "$2" "OK (texto, LF)"; else log_copia "$1" "$2" "FALLO"; return 1; fi
}

FF_FALLO=0
paso "Comprobando Firefox (flatpak)"
if flatpak info $FF_ID >/dev/null 2>&1; then
  echo "Firefox ya instalado"
else
  # En algunas versiones de Batocera no viene configurado el remoto flathub
  # ("No se encontraron referencias similares a flathub"): se añade antes de instalar.
  # Si la instalación falla, el resto continúa y se avisa al final.
  if ! flatpak remotes --system 2>/dev/null | grep -qx 'flathub'; then
    echo "Remoto flathub no configurado: añadiéndolo"
    flatpak remote-add --system --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo \
      || flatpak remote-add --system --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo \
      || echo "AVISO: no se pudo añadir el remoto flathub"
  fi
  if ! flatpak install -y --system flathub $FF_ID; then
    FF_FALLO=1
    echo "AVISO: no se pudo instalar Firefox; se continúa con el resto de la instalación."
  fi
fi

paso "Copiando script, mapeo de mandos e imágenes"
mkdir -p "$PORTS/images" "$TORNEOS_DIR"
copiar_texto "$ORIGEN/torneos.sh" "$TORNEOS_DIR/${NOMBRE}.sh"
chmod 755 "$TORNEOS_DIR/${NOMBRE}.sh"
copiar_texto "$ORIGEN/torneos.sh.keys" "$TORNEOS_DIR/${NOMBRE}.sh.keys"
chmod 644 "$TORNEOS_DIR/${NOMBRE}.sh.keys"
cp "$ORIGEN/clasificacion-torneos.jpg" "$ORIGEN/caratula-torneos.jpg" "$PORTS/images/"
cp "$ORIGEN/logos/"*.png "$PORTS/images/"  # logos (marquee) de los 5 ports

paso "Instalando el port \"$NOMBRE2\" (pantalla propia, sin navegador)"
mkdir -p "$RECORDS_DIR"
copiar_texto "$ORIGEN/ultimos-records.py" "$RECORDS_DIR/records.py"
chmod 755 "$RECORDS_DIR/records.py"
copiar_texto "$ORIGEN/evmapy-torneos.py" "$RECORDS_DIR/evmapy-torneos.py"
chmod 755 "$RECORDS_DIR/evmapy-torneos.py"
mkdir -p "$RECORDS_DIR/iconos"
cp "$ORIGEN/iconos/"*.png "$RECORDS_DIR/iconos/"
copiar_texto "$ORIGEN/ultimos-records.sh" "$TORNEOS_DIR/${NOMBRE2}.sh"
chmod 755 "$TORNEOS_DIR/${NOMBRE2}.sh"
cp "$ORIGEN/ultimos-records-horizontal.jpeg" "$ORIGEN/ultimos-records-vertical.jpeg" "$PORTS/images/"

paso "Instalando el port \"$NOMBRE3\" (grabaciones de partidas con mpv)"
for cmd in ffmpeg ffprobe mpv; do
  command -v "$cmd" >/dev/null 2>&1 && echo "$cmd OK" || echo "AVISO: no se encuentra '$cmd' (viene con Batocera)"
done
mkdir -p "$GRAB_DIR/iconos"
copiar_texto "$ORIGEN/grabaciones/grabaciones.py" "$GRAB_DIR/grabaciones.py"
chmod 755 "$GRAB_DIR/grabaciones.py"
copiar_texto "$ORIGEN/grabaciones/mpv-input.conf" "$GRAB_DIR/mpv-input.conf"
cp "$ORIGEN/grabaciones/iconos/"*.png "$GRAB_DIR/iconos/"
copiar_dir "$ORIGEN/grabaciones/segno" "$GRAB_DIR/segno"  # generador de QR (puro Python)
copiar_texto "$ORIGEN/grabaciones/grabaciones.sh" "$TORNEOS_DIR/${NOMBRE3}.sh"
chmod 755 "$TORNEOS_DIR/${NOMBRE3}.sh"
cp "$ORIGEN/grabaciones/grabaciones-horizontal.jpeg" "$PORTS/images/grabaciones.jpeg"
cp "$ORIGEN/grabaciones/grabaciones-vertical.jpeg" "$PORTS/images/grabaciones-vertical.jpeg"

paso "Instalando el port \"$NOMBRE4\" (añade a la colección los juegos nuevos del servicio)"
mkdir -p "$CARGAR_DIR"
copiar_texto "$ORIGEN/cargar-juegos/cargar-juegos.py" "$CARGAR_DIR/cargar-juegos.py"
chmod 755 "$CARGAR_DIR/cargar-juegos.py"
mkdir -p "$CARGAR_DIR/iconos"
cp "$ORIGEN/iconos/"*.png "$CARGAR_DIR/iconos/"
copiar_texto "$ORIGEN/cargar-juegos/cargar-juegos.sh" "$TORNEOS_DIR/${NOMBRE4}.sh"
chmod 755 "$TORNEOS_DIR/${NOMBRE4}.sh"
cp "$ORIGEN/cargar-juegos/cargar-juegos-horizontal.jpeg" "$PORTS/images/cargar-juegos.jpeg"
cp "$ORIGEN/cargar-juegos/cargar-juegos-vertical.jpeg" "$PORTS/images/cargar-juegos-vertical.jpeg"

paso "Instalando el port \"$NOMBRE5\" (graba la pantalla con ffmpeg)"
command -v ffmpeg >/dev/null 2>&1 && echo "ffmpeg OK" || echo "AVISO: no se encuentra ffmpeg (viene con Batocera)"
mkdir -p "$VIDEOS_DIR" && chmod 777 "$VIDEOS_DIR"
mkdir -p "$GRABVID_DIR/iconos"
copiar_texto "$ORIGEN/grabar-video/grabar-video.py" "$GRABVID_DIR/grabar-video.py"
chmod 755 "$GRABVID_DIR/grabar-video.py"
cp "$ORIGEN/iconos/"*.png "$GRABVID_DIR/iconos/"
cp "$ORIGEN/grabar-video/grabar-video-horizontal.jpeg" "$PORTS/images/grabar-video.jpeg"
cp "$ORIGEN/grabar-video/grabar-video-vertical.jpeg" "$PORTS/images/grabar-video-vertical.jpeg"
copiar_texto "$ORIGEN/grabar-video/grabar-video.sh" "$TORNEOS_DIR/${NOMBRE5}.sh"
chmod 755 "$TORNEOS_DIR/${NOMBRE5}.sh"

paso "Creando perfil de Firefox '$PERFIL'"
mkdir -p "$FF_CONFIG/$PERFIL"
copiar_texto "$ORIGEN/user.js" "$FF_CONFIG/$PERFIL/user.js"
# Si Firefox tiene una política WebsiteFilter (bloqueo de sitios), se quita: afecta a todo Firefox y debe poder navegarse por cualquier web
for POL in /userdata/saves/flatpak/binaries/extension/org.mozilla.firefox.systemconfig/*/*/policies/policies.json; do
  [ -f "$POL" ] || continue
  python3 - "$POL" <<'PYEOF'
import json, shutil, sys
ruta = sys.argv[1]
with open(ruta, encoding="utf-8") as f:
    datos = json.load(f)
if "WebsiteFilter" not in datos.get("policies", {}):
    print("policies.json sin WebsiteFilter: no se modifica")
    sys.exit(0)
del datos["policies"]["WebsiteFilter"]
shutil.copy2(ruta, ruta + ".bak")
with open(ruta, "w", encoding="utf-8") as f:
    json.dump(datos, f, indent=2, ensure_ascii=False)
print("policies.json actualizado: sin bloqueo de sitios web")
PYEOF
done
INI="$FF_CONFIG/profiles.ini"
if [ ! -f "$INI" ]; then
  printf '[General]\nStartWithLastProfile=1\nVersion=2\n' > "$INI"
fi
if grep -q "^Path=$PERFIL\s*$" "$INI"; then
  echo "El perfil ya estaba registrado"
else
  cp "$INI" "$INI.bak"
  N=0
  while grep -q "^\[Profile$N\]" "$INI"; do N=$((N+1)); done
  printf '\n[Profile%s]\nName=%s\nIsRelative=1\nPath=%s\n' "$N" "$PERFIL" "$PERFIL" >> "$INI"
fi

paso "Añadiendo el juego al gamelist.xml de Scripts"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Si EmulationStation está abierto, recargar primero para que guarde sus cambios pendientes
# y no sobrescriba después lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
# Copias del gamelist en copia_gamelist (dd-mm-yyyy-ssmmhh), máximo 5: al hacer la sexta se borra la más antigua
COPIAS_GL="$PORTS/copia_gamelist"; mkdir -p "$COPIAS_GL"
[ -f "$PORTS/gamelist.xml" ] && cp "$PORTS/gamelist.xml" "$COPIAS_GL/gamelist-$(date +%d-%m-%Y-%S%M%H).xml"
ls -1t "$COPIAS_GL"/gamelist-*.xml 2>/dev/null | tail -n +6 | while IFS= read -r f; do rm -f "$f"; done
python3 - "$PORTS/gamelist.xml" "$NOMBRE" "$NOMBRE2" "$NOMBRE3" "$NOMBRE4" "$NOMBRE5" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, nombre1, nombre2, nombre3, nombre4, nombre5 = sys.argv[1:7]
juegos = [
    (nombre1, "Web oficial de los torneos de Arcades Retroal: consulta las clasificaciones, récords, retos y torneos de los jugadores.",
     "/userdata/roms/scripts/images/clasificacion-torneos.jpg", "/userdata/roms/scripts/images/caratula-torneos.jpg"),
    (nombre2, "Últimos récords de Arcades Retroal: Torneito, Reto y Supertorneos, con la tabla de cada juego.",
     "/userdata/roms/scripts/images/ultimos-records-horizontal.jpeg", "/userdata/roms/scripts/images/ultimos-records-vertical.jpeg"),
    (nombre3, "Grabaciones de partidas de Arcades Retroal: lista los vídeos con el nombre del juego, una imagen y la fecha, y permite reproducirlos o eliminarlos.",
     "/userdata/roms/scripts/images/grabaciones.jpeg", "/userdata/roms/scripts/images/grabaciones-vertical.jpeg"),
    (nombre4, "Carga juegos nuevos en la colección Torneos: consulta torneos.retroal.es, añade los juegos que tengan ROM en esta Batocera, muestra la lista de los añadidos y de los que ya estaban, y reinicia EmulationStation si hay novedades.",
     "/userdata/roms/scripts/images/cargar-juegos.jpeg", "/userdata/roms/scripts/images/cargar-juegos-vertical.jpeg"),
    (nombre5, "Graba la pantalla con ffmpeg (MP4): elige el juego de la colección, inicia la grabación antes de jugar y vuelve a abrirlo al terminar para finalizarla. Vídeos en share/videos_ffmpeg.",
     "/userdata/roms/scripts/images/grabar-video.jpeg", "/userdata/roms/scripts/images/grabar-video-vertical.jpeg"),
]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
LOGOS = ["web-torneos", "ultimos-records", "grabaciones", "cargar-juegos", "grabar-video"]
VISIBLES = [" \uf091 Web torneos", " \uf0a3 Últimos records", " \uf1c8 Grabaciones", " \uf11b Actualizar lista de juegos torneos", " \uf192 Grabar partida"]  # <name>: lo que ve el usuario; el espacio inicial (ASCII) los deja antes que los juegos si ES ordena por nombre
for orden, (nombre, desc, imagen, caratula) in enumerate(juegos, 1):
    datos = [
        ("name", VISIBLES[orden - 1]),
        ("sortname", f"- {orden} {nombre}"),  # empieza por "-" (arriba en la colección); el primero da la imagen a la carpeta
        ("desc", desc),
        *([("image", imagen), ("thumbnail", caratula), ("boxart", caratula)] if imagen else []),
        ("marquee", f"/userdata/roms/scripts/images/{LOGOS[orden - 1]}-logo.png"),
        ("developer", "Arcades Retroal"),
        ("releasedate", "20260101T000000"),
        ("region", "es"),
        ("lang", "es"),
    ]
    path = "./torneos/" + nombre + ".sh"
    juego = next((g for g in raiz.findall("game") if g.findtext("path") == path), None)
    if juego is None:
        juego = ET.SubElement(raiz, "game")
        ET.SubElement(juego, "path").text = path
    for etiqueta, valor in datos:
        for e in juego.findall(etiqueta):
            juego.remove(e)
        ET.SubElement(juego, etiqueta).text = valor
    print("Juego registrado:", path)
# Carpeta "torneos" en Scripts (EmulationStation la muestra como carpeta que contiene los lanzadores)
carpeta = next((g for g in raiz.findall("folder") if g.findtext("path") == "./torneos"), None)
if carpeta is None:
    carpeta = ET.SubElement(raiz, "folder")
    ET.SubElement(carpeta, "path").text = "./torneos"
for etiqueta, valor in (("name", "Torneos"),
                        ("desc", "Ports de Arcades Retroal: web de torneos, últimos récords, grabaciones, cargar juegos y grabar vídeo."),
                        ("image", "/userdata/roms/scripts/images/clasificacion-torneos.jpg"), ("thumbnail", "/userdata/roms/scripts/images/caratula-torneos.jpg"),
                        ("boxart", "/userdata/roms/scripts/images/caratula-torneos.jpg"),
                        ("marquee", "/userdata/roms/scripts/images/torneos-retroal-logo.png")):
    for e in carpeta.findall(etiqueta):
        carpeta.remove(e)
    ET.SubElement(carpeta, etiqueta).text = valor
print("Carpeta registrada: ./torneos")
ET.indent(arbol, space="\t")
arbol.write(ruta, encoding="utf-8", xml_declaration=True)
EOF

COLECCION_REAL=$COLECCION
CAMBIO_AJUSTES=0
ESTADO=$(mktemp)

paso_coleccion() {
paso "Colección '$COLECCION'"
mkdir -p "$ES_CONFIG/collections"
# Reutilizar la colección si ya existe aunque esté escrita con otras mayúsculas/minúsculas
CFG=$(find "$ES_CONFIG/collections" -maxdepth 1 -iname "custom-$COLECCION.cfg" | head -1)
if [ -z "$CFG" ]; then
  CFG="$ES_CONFIG/collections/custom-$COLECCION.cfg"
  : > "$CFG"
  echo "Colección creada"
fi
COLECCION_REAL=$(basename "$CFG" .cfg); COLECCION_REAL=${COLECCION_REAL#custom-}
for JUEGO in "$NOMBRE" "$NOMBRE2" "$NOMBRE3" "$NOMBRE4" "$NOMBRE5"; do
  ENLACE="./roms/scripts/torneos/${JUEGO}.sh"
  if grep -qxF "$ENLACE" "$CFG"; then
    echo "'$JUEGO' ya estaba en la colección"
  else
    [ -s "$CFG" ] && [ -n "$(tail -c1 "$CFG")" ] && echo >> "$CFG"
    echo "$ENLACE" >> "$CFG"
    echo "'$JUEGO' añadido a la colección"
  fi
done

# Juegos arcade de la colección: solo se añaden los que existen en esta Batocera.
: > "$NO_ENLAZADOS"
JSON_JUEGOS=$(mktemp)
echo "Descargando la lista de juegos de $API_JUEGOS"
if ! curl -fsS -m 60 -o "$JSON_JUEGOS" "$API_JUEGOS"; then
  rm -f "$JSON_JUEGOS"
  echo "AVISO: no se pudo descargar la lista de juegos; no se añaden los juegos arcade a la colección."
  echo "  (sin internet o servicio caído: vuelve a ejecutar el instalador)"
else
  python3 - "$JSON_JUEGOS" "$CFG" "$NO_ENLAZADOS" <<'PYEOF'
import json, os, sys
ruta_json, cfg, ruta_no = sys.argv[1:4]
with open(ruta_json, encoding="utf-8") as f:
    juegos = json.load(f)
if isinstance(juegos, dict):
    juegos = juegos.get("juegos") or juegos.get("data") or []

# Índice de ROMs por nombre de fichero (en minúsculas) hasta 2 niveles: /userdata/roms/<sistema>/<fichero>
indice = {}
raiz = "/userdata/roms"
for sistema in sorted(os.listdir(raiz)) if os.path.isdir(raiz) else []:
    d = os.path.join(raiz, sistema)
    if os.path.isdir(d):
        for fich in os.listdir(d):
            if os.path.isfile(os.path.join(d, fich)):
                indice.setdefault(fich.lower(), []).append("./roms/%s/%s" % (sistema, fich))

existentes = []
if os.path.exists(cfg):
    with open(cfg, encoding="utf-8", errors="replace") as f:
        existentes = [l.strip() for l in f.read().replace("\r", "").split("\n") if l.strip()]
nuevas, anadidos, ya, sin_rom, no_enlazados = [], 0, 0, 0, []
for j in juegos:
    rom = (j.get("rom") or "").strip()
    nombre = (j.get("nombre") or "?").strip()
    if not rom:
        sin_rom += 1          # juego sin ROM en el servicio: no hay nada que enlazar
        continue
    enlace = rom if rom.startswith("./") else "./" + rom.lstrip("/")
    if not os.path.isfile("/userdata/" + enlace[2:]):
        # Si la ROM está en otra carpeta de sistema, se busca por nombre de fichero
        alt = indice.get(os.path.basename(enlace).lower())
        if not alt:
            print("  No encontrada: %s (%s)" % (enlace, nombre))
            no_enlazados.append((nombre, rom))
            continue
        enlace = alt[0]
        print("  %s: %s -> %s" % (nombre, rom, enlace))
    if enlace in existentes or enlace in nuevas:
        ya += 1
        continue
    nuevas.append(enlace)
    anadidos += 1
if nuevas:
    with open(cfg, "a", encoding="utf-8", newline="") as f:
        if existentes and os.path.getsize(cfg) and not open(cfg, "rb").read().endswith(b"\n"):
            f.write("\n")
        f.write("".join(e + "\n" for e in nuevas))
with open(ruta_no, "w", encoding="utf-8") as f:
    for nombre, rom in no_enlazados:
        f.write("%s\t%s\n" % (nombre, rom))
print("Juegos del servicio: %d (con ROM: %d, sin ROM en el servicio: %d)" % (len(juegos), len(juegos) - sin_rom, sin_rom))
print("Juegos añadidos a la colección: %d (ya estaban: %d, ROM no encontrada en esta Batocera: %d)" % (anadidos, ya, len(no_enlazados)))
PYEOF
  rm -f "$JSON_JUEGOS"
fi

CAMBIO_AJUSTES=$(activar_coleccion)
[ "$CAMBIO_AJUSTES" = 1 ] && echo "Colección activada en EmulationStation" || echo "La colección ya estaba activada"
printf 'COLECCION_REAL=%q; CAMBIO_AJUSTES=%q\n' "$COLECCION_REAL" "$CAMBIO_AJUSTES" > "$ESTADO"
}

# Marca la colección como activa en es_settings.cfg (imprime 1 si cambió algo, 0 si ya estaba)
activar_coleccion() {
python3 - "$ES_CONFIG/es_settings.cfg" "$COLECCION_REAL" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, coleccion = sys.argv[1], sys.argv[2]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("config"); arbol = ET.ElementTree(raiz)
nodo = next((n for n in raiz.findall("string") if n.get("name") == "CollectionSystemsCustom"), None)
if nodo is None:
    nodo = ET.SubElement(raiz, "string", name="CollectionSystemsCustom", value="")
actuales = [c for c in nodo.get("value", "").split(",") if c]
if coleccion in actuales:
    print(0)
else:
    if os.path.exists(ruta):
        import glob, shutil, time
        carpeta = os.path.join(os.path.dirname(ruta), "copias_es_settings")
        os.makedirs(carpeta, exist_ok=True)
        # Se conservan solo las 5 últimas copias: se elimina la más antigua antes de crear la nueva
        copias = sorted(glob.glob(os.path.join(carpeta, "es_settings.cfg.bak-*")))
        for vieja in copias[:max(0, len(copias) - 4)]:
            os.remove(vieja)
        shutil.copy(ruta, os.path.join(carpeta, "es_settings.cfg.bak-" + time.strftime("%Y%m%d%H%M%S")))
    nodo.set("value", ",".join(actuales + [coleccion]))
    ET.indent(arbol, space="\t")
    arbol.write(ruta, encoding="utf-8", xml_declaration=True)
    print(1)
EOF
}

paso_imagenes_tema() {
TEMA=$(sed -n 's/.*name="ThemeSet" value="\([^"]*\)".*/\1/p' "$ES_CONFIG/es_settings.cfg" 2>/dev/null | head -n1)
TEMA_DIR="$TEMAS/$TEMA"
paso "Imágenes de la colección en el tema activo (${TEMA:-predeterminado})"
echo "  Tema activo: '${TEMA:-<ninguno en es_settings.cfg>}' -> carpeta esperada: $TEMA_DIR (existe: $([ -d "$TEMA_DIR" ] && echo sí || echo no))"
echo "  $TEMA_DIR/art/logos existe: $([ -d "$TEMA_DIR/art/logos" ] && echo sí || echo no); $TEMA_DIR/system/infos existe: $([ -d "$TEMA_DIR/system/infos" ] && echo sí || echo no)"
echo "  Temas en $TEMAS: $(ls "$TEMAS" 2>/dev/null | tr '\n' ' ')"
# Las imágenes siguen la estructura de 00-RETROAL-THEME (art/logos, system/infos...);
# solo se copian si el tema activo está en /userdata/themes y usa esa misma estructura.
if [ -z "$TEMA" ] || [ ! -d "$TEMA_DIR" ]; then
  echo "AVISO: el tema activo no está en $TEMAS (tema del sistema); no se copian las imágenes de la colección."
elif [ ! -d "$TEMA_DIR/art/logos" ] || [ ! -d "$TEMA_DIR/system/infos" ]; then
  echo "AVISO: el tema '$TEMA' no usa la estructura de 00-RETROAL-THEME; no se copian las imágenes de la colección."
else
  ART="$ORIGEN/coleccion-Torneos"
  for variante in Torneos torneos custom-Torneos custom-torneos; do
    for sub in logos wheel/ovalcustom consoles figurines controllers2; do
      mkdir -p "$TEMA_DIR/art/$sub"
      cp "$ART/art/$sub/Torneos.png" "$TEMA_DIR/art/$sub/$variante.png"
    done
    mkdir -p "$TEMA_DIR/art/controllers" "$TEMA_DIR/system/infos" "$TEMA_DIR/system/$variante"
    cp "$ART/art/controllers/Torneos.svg" "$TEMA_DIR/art/controllers/$variante.svg"
    cp "$ART/system/infos/Torneos.xml" "$TEMA_DIR/system/infos/$variante.xml"
    cp "$ART/system/Torneos/"* "$TEMA_DIR/system/$variante/"
  done
  # Iconos que sustituyen al glifo de Font Awesome (\uXXXX) del nombre de cada port en la lista de la colección:
  # resources/fontoverrides/<CÓDIGO>.png. Si ya existe uno distinto se guarda un .bak la primera vez.
  mkdir -p "$TEMA_DIR/resources/fontoverrides"
  for f in "$ART/resources/fontoverrides/"*.png; do
    destino="$TEMA_DIR/resources/fontoverrides/$(basename "$f")"
    if [ -f "$destino" ] && cmp -s "$f" "$destino"; then continue; fi
    [ -f "$destino" ] && [ ! -f "$destino.bak" ] && cp "$destino" "$destino.bak"
    cp "$f" "$destino"
  done
  echo "Imágenes copiadas en $TEMA"
fi
}

# La colección y las imágenes del tema son opcionales: si fallan, el juego ya está
# instalado en Scripts y la instalación continúa.
FALLOS=""
opcional() {
  set +e
  ( set -e; "$2" )
  local rc=$?
  set -e
  if [ $rc != 0 ]; then
    echo "AVISO: no se pudo completar: $1. Los juegos siguen instalados en Scripts."
    FALLOS="$FALLOS $1;"
  fi
}
opcional "la colección" paso_coleccion
[ -s "$ESTADO" ] && . "$ESTADO"
rm -f "$ESTADO"
opcional "las imágenes de la colección" paso_imagenes_tema

if [ $ES_ACTIVO = 1 ] && [ -z "$RETROAL_SIN_RECARGA" ]; then
  paso "Recargando la lista de juegos de EmulationStation"
  curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true
fi

echo "Registro de la instalación (ficheros copiados y destinos): $LOG"
if [ -z "$FALLOS" ]; then
  paso "Instalación completada. Busca 'Web torneos', 'Últimos records', 'Grabaciones', 'Cargar juegos torneos' y 'Grabar partida' en Scripts y en la colección '$COLECCION_REAL'."
else
  paso "Instalación completada con avisos. Busca 'Web torneos', 'Últimos records', 'Grabaciones', 'Cargar juegos torneos' y 'Grabar partida' en Scripts. Falló:$FALLOS revisa los mensajes de arriba."
fi

if [ $ES_ACTIVO = 1 ]; then
  echo
  echo "Para que aparezca la colección hay que reiniciar EmulationStation."
  RESP=s
  if [ -t 0 ]; then read -r -p "¿Reiniciar EmulationStation ahora? [S/n] " RESP; fi
  case "$RESP" in
    [nN]*) echo "Reinícialo más tarde desde Menú > Salir > Reiniciar EmulationStation (si no aparece activada, vuelve a ejecutar este instalador con EmulationStation parado)." ;;
    *)
      # ES reescribe es_settings.cfg al cerrarse y pisaría el cambio. Cada instalador deja un script
      # por colección en RELEVO_DIR; luego se para ES, se aplican todos y se arranca de nuevo. Si este
      # instalador corre dentro de ES (port Retroal ToolBox), parar ES lo mata a él también, así
      # que con terminal el relevo va desacoplado (setsid) y sin terminal lo ejecuta el instalador al salir.
      RELEVO_DIR=/tmp/retroal-relevo.d
      mkdir -p "$RELEVO_DIR"
      {
        echo '#!/bin/bash'
        echo "ES_CONFIG='$ES_CONFIG'; COLECCION_REAL='$COLECCION_REAL'"
        declare -f activar_coleccion
        echo 'activar_coleccion >/dev/null 2>&1'
        # ES reescribe las colecciones personalizadas al cerrarse: se reponen las líneas que falten
        echo "CFG_COL='$ES_CONFIG/collections/custom-$COLECCION_REAL.cfg'; LISTA_COL='$RELEVO_DIR/$COLECCION_REAL.lista'"
        echo 'while IFS= read -r l || [ -n "$l" ]; do [ -z "$l" ] || grep -qxF "$l" "$CFG_COL" || { [ -s "$CFG_COL" ] && [ -n "$(tail -c1 "$CFG_COL")" ] && echo >> "$CFG_COL"; echo "$l" >> "$CFG_COL"; }; done < "$LISTA_COL"'
      } > "$RELEVO_DIR/$COLECCION_REAL.sh"
      tr -d '\r' < "$ES_CONFIG/collections/custom-$COLECCION_REAL.cfg" > "$RELEVO_DIR/$COLECCION_REAL.lista" 2>/dev/null || true
      if [ -t 0 ]; then
        setsid nohup bash -c "sleep 1; killall emulationstation >/dev/null 2>&1; for i in \$(seq 1 200); do pidof emulationstation >/dev/null || break; sleep 0.1; done; for f in $RELEVO_DIR/*.sh; do bash \"\$f\"; done; rm -rf $RELEVO_DIR" >/dev/null 2>&1 < /dev/null &
        echo "EmulationStation se reiniciará en unos segundos con la colección activada."
      else
        echo "EmulationStation se reiniciará al salir del instalador para activar la colección."
      fi
      ;;
  esac
fi

# Último aviso, para que quede visible al final de todo
if [ "$FF_FALLO" = 1 ]; then
  echo
  echo "!! NO SE HA PODIDO INSTALAR FIREFOX."
  echo "!! Instálalo por tu cuenta (flatpak install --system flathub org.mozilla.firefox)"
  echo "!! para que funcione '- WEB TORNEOS -'. El resto se ha instalado correctamente."
fi

# Resumen final (lo último que se ve): juegos del servicio con ROM que no se pudieron enlazar
if [ -s "$NO_ENLAZADOS" ]; then
  echo
  echo "!! JUEGOS CON ROM QUE NO SE HAN PODIDO ENLAZAR A LA COLECCIÓN ($(wc -l < "$NO_ENLAZADOS")):"
  while IFS=$'\t' read -r N R; do echo "!!   - $N  ($R)"; done < "$NO_ENLAZADOS"
fi
rm -f "$NO_ENLAZADOS"
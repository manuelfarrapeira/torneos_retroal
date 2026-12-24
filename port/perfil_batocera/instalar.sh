#!/bin/bash
# Instala el port "Retroal Gestor Perfiles" de Arcades Retroal en Batocera (perfiles de usuario con sus
# propias partidas, favoritos, colecciones activas y sistemas ocultos; muestra el perfil activo en el tema).
# Uso (en Batocera, desde un terminal: F1 > Herramientas > Abrir terminal):
#   bash /userdata/instalador-perfiles/instalar.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
NOMBRE="Retroal Gestor Perfiles"
TITULO="Retroal Gestor Perfiles"
APP_DIR=/userdata/system/retroal-gestor-perfiles
PORTS=/userdata/roms/scripts
ES_API=http://127.0.0.1:1234

paso() { echo; echo "==> $*"; }
copiar_texto() { tr -d '\r' < "$1" > "$2"; }

paso "Comprobando requisitos"
command -v python3 >/dev/null 2>&1 && echo "python3 OK" || echo "AVISO: no se encuentra 'python3' (viene con Batocera)"
python3 -c "import gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk" 2>/dev/null && echo "Gtk3 OK" || echo "AVISO: python3 no tiene Gtk3 (gi)"
python3 -c "import pygame" 2>/dev/null && echo "pygame OK" || echo "AVISO: python3 no tiene pygame (el mando no funcionaría)"
command -v rsync >/dev/null 2>&1 && echo "rsync OK" || echo "AVISO: no se encuentra 'rsync'"

paso "Instalando la aplicación en $APP_DIR"
mkdir -p "$APP_DIR/avatares" "$APP_DIR/iconos"
copiar_texto "$ORIGEN/system/retroal-gestor-perfiles/gestor_perfiles-v15.py" "$APP_DIR/gestor_perfiles-v15.py"
chmod 755 "$APP_DIR/gestor_perfiles-v15.py"
cp "$ORIGEN/system/retroal-gestor-perfiles/iconos/"*.png "$APP_DIR/iconos/"
# Avatares incluidos: la app los copia a /userdata/perfiles/imagenes/perfil al arrancar (sin pisar los que existan)
cp "$ORIGEN/system/retroal-gestor-perfiles/avatares/"* "$APP_DIR/avatares/"

paso "Instalando el port \"$TITULO\" en Scripts"
mkdir -p "$PORTS/images"
copiar_texto "$ORIGEN/roms/ports/${NOMBRE}.sh" "$PORTS/${NOMBRE}.sh"
chmod 755 "$PORTS/${NOMBRE}.sh"
copiar_texto "$ORIGEN/roms/ports/${NOMBRE}.sh.keys" "$PORTS/${NOMBRE}.sh.keys"
chmod 644 "$PORTS/${NOMBRE}.sh.keys"
cp "$ORIGEN/roms/ports/images/gestor-perfiles-horizontal.jpeg" "$ORIGEN/roms/ports/images/gestor-perfiles-vertical.jpeg" "$PORTS/images/"
cp "$ORIGEN/roms/ports/images/gestor-perfiles-logo.png" "$PORTS/images/"

paso "Registrando el juego en el gamelist.xml de Scripts"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Con EmulationStation abierto, se recarga antes para que no sobrescriba lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
# Copias del gamelist en copia_gamelist (dd-mm-yyyy-ssmmhh), máximo 5: al hacer la sexta se borra la más antigua
COPIAS_GL="$PORTS/copia_gamelist"; mkdir -p "$COPIAS_GL"
[ -f "$PORTS/gamelist.xml" ] && cp "$PORTS/gamelist.xml" "$COPIAS_GL/gamelist-$(date +%d-%m-%Y-%S%M%H).xml"
ls -1t "$COPIAS_GL"/gamelist-*.xml 2>/dev/null | tail -n +6 | while IFS= read -r f; do rm -f "$f"; done
python3 - "$PORTS/gamelist.xml" "$NOMBRE" "$TITULO" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, nombre, titulo = sys.argv[1:4]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
datos = [
    ("name", titulo),
    ("desc", "Cambia de perfil de usuario: cada perfil tiene sus partidas, favoritos, contadores y colecciones activas. El perfil activo se muestra en pantalla."),
    ("image", "./images/gestor-perfiles-horizontal.jpeg"),
    ("thumbnail", "./images/gestor-perfiles-vertical.jpeg"),
    ("boxart", "./images/gestor-perfiles-vertical.jpeg"),
    ("marquee", "./images/gestor-perfiles-logo.png"),
    ("developer", "Arcades Retroal"),
    ("releasedate", "20260101T000000"),
    ("region", "es"),
    ("lang", "es"),
]
path = "./" + nombre + ".sh"
juego = next((g for g in raiz.findall("game") if g.findtext("path") == path), None)
if juego is None:
    juego = ET.SubElement(raiz, "game")
    ET.SubElement(juego, "path").text = path
for etiqueta, valor in datos:
    # No se pisa lo que ya exista (imagen personalizada, contador de partidas...)
    if juego.find(etiqueta) is None:
        ET.SubElement(juego, etiqueta).text = valor
ET.indent(arbol, space="\t")
arbol.write(ruta, encoding="utf-8", xml_declaration=True)
print("Juego registrado:", path)
EOF

if [ $ES_ACTIVO = 1 ] && [ -z "$RETROAL_SIN_RECARGA" ]; then
  paso "Recargando la lista de juegos de EmulationStation"
  curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true
fi

paso "Instalación completada. Busca '${TITULO}' en Scripts (si no aparece: Menú > Ajustes de juego > Actualizar listas de juegos)."
echo "La primera vez te pedirá el nombre de tu primer perfil y guardará el estado actual en /userdata/perfiles."

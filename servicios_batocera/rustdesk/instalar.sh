#!/bin/bash
# Instala el port "Gestor Remoto" (RustDesk) de Arcades Retroal en Batocera: una pantalla (pygame, con mando) para
# instalar RustDesk, ver su ID y contraseña y regenerarlos. El port se añade al sistema Scripts.
# Uso (en Batocera, desde un terminal: F1 > Herramientas > Abrir terminal):
#   bash /userdata/instalador-rustdesk/instalar.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
NOMBRE="Asistencia Remota"
NOMBRE_ANTIGUO1="- CONTROL REMOTO - "
NOMBRE_ANTIGUO2="Gestor Remoto"
APP_DIR=/userdata/system/retroal-rustdesk
SCRIPTS=/userdata/roms/scripts
ES_API=http://127.0.0.1:1234

paso() { echo; echo "==> $*"; }
copiar_texto() { tr -d '\r' < "$1" > "$2"; }

paso "Comprobando requisitos"
command -v python3 >/dev/null 2>&1 && echo "python3 OK" || echo "AVISO: no se encuentra 'python3' (viene con Batocera)"
python3 -c "import pygame" 2>/dev/null && echo "pygame OK" || echo "AVISO: python3 no tiene pygame"

paso "Instalando la aplicación en $APP_DIR"
mkdir -p "$APP_DIR/iconos"
copiar_texto "$ORIGEN/system/retroal-rustdesk/rustdesk.py" "$APP_DIR/rustdesk.py"
chmod 755 "$APP_DIR/rustdesk.py"
cp "$ORIGEN/system/retroal-rustdesk/iconos/"*.png "$APP_DIR/iconos/"

paso "Quitando los scripts antiguos de RustDesk (los sustituye este port)"
mkdir -p "$SCRIPTS/images"
for viejo in "$NOMBRE_ANTIGUO" "- RUSTDESK - " "- INSTALAR RUSTDESK - " "- DATOS RUSTDESK - " "- RUSTDESK ID - " "- RUSTDESK CONTRASEÑA - "; do
  rm -f "$SCRIPTS/${viejo}.sh" "$SCRIPTS/${viejo}.sh.keys"
done

paso "Instalando el port \"$NOMBRE\" en Scripts"
copiar_texto "$ORIGEN/roms/scripts/${NOMBRE}.sh" "$SCRIPTS/${NOMBRE}.sh"
chmod 755 "$SCRIPTS/${NOMBRE}.sh"
cp "$ORIGEN/roms/scripts/images/rustdesk.jpeg" "$ORIGEN/roms/scripts/images/rustdesk-vertical.jpeg" "$SCRIPTS/images/"
cp "$ORIGEN/roms/scripts/images/rustdesk-logo.png" "$SCRIPTS/images/"

paso "Registrando el juego en el gamelist.xml de Scripts"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Con EmulationStation abierto, se recarga antes para que no sobrescriba lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
# Copias del gamelist en copia_gamelist (dd-mm-yyyy-ssmmhh), máximo 5: al hacer la sexta se borra la más antigua
COPIAS_GL="$SCRIPTS/copia_gamelist"; mkdir -p "$COPIAS_GL"
[ -f "$SCRIPTS/gamelist.xml" ] && cp "$SCRIPTS/gamelist.xml" "$COPIAS_GL/gamelist-$(date +%d-%m-%Y-%S%M%H).xml"
ls -1t "$COPIAS_GL"/gamelist-*.xml 2>/dev/null | tail -n +6 | while IFS= read -r f; do rm -f "$f"; done
python3 - "$SCRIPTS/gamelist.xml" "$NOMBRE" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, nombre = sys.argv[1:3]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
# Entradas de los scripts antiguos de RustDesk
antiguos = {"./- CONTROL REMOTO - .sh", "./- RUSTDESK - .sh", "./- INSTALAR RUSTDESK - .sh", "./- DATOS RUSTDESK - .sh", "./- RUSTDESK ID - .sh",
            "./- RUSTDESK CONTRASEÑA - .sh"}
for g in [g for g in raiz.findall("game") if g.findtext("path") in antiguos]:
    raiz.remove(g)
datos = [
    ("name", nombre),
    ("desc", "Control remoto de esta Batocera con RustDesk: instala RustDesk, muestra el ID y la contraseña y permite regenerarlos."),
    ("image", "./images/rustdesk.jpeg"),
    ("thumbnail", "./images/rustdesk-vertical.jpeg"),
    ("boxart", "./images/rustdesk-vertical.jpeg"),
    ("marquee", "./images/rustdesk-logo.png"),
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

paso "Instalación completada. Busca '${NOMBRE}' en el sistema Scripts (si no aparece: Menú > Ajustes de juego > Actualizar listas de juegos)."

# Si se copió a /userdata/instalador-* (instalación manual), el instalador ya no hace falta: se elimina
# (con la ToolBox se descomprime en una carpeta temporal que la propia ToolBox borra).
case "$ORIGEN" in
  /userdata/instalador-*) cd / && rm -rf "$ORIGEN" && echo "Eliminada la carpeta $ORIGEN" ;;
esac

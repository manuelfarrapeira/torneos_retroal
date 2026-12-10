#!/bin/bash
# Instala el port "- TUTORIALES -" de Arcades Retroal en Batocera (vídeos de YouTube con mpv + yt-dlp).
# Uso (en Batocera, desde un terminal: F1 > Herramientas > Abrir terminal):
#   bash /userdata/instalador-tutoriales/instalar.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
NOMBRE="- TUTORIALES - "
APP_DIR=/userdata/system/retroal-tutoriales
BIN_DIR=/userdata/system/bin
PORTS=/userdata/roms/ports
ES_API=http://127.0.0.1:1234

paso() { echo; echo "==> $*"; }
copiar_texto() { tr -d '\r' < "$1" > "$2"; }

paso "Comprobando requisitos"
for cmd in python3 mpv; do
  command -v "$cmd" >/dev/null 2>&1 && echo "$cmd OK" || echo "AVISO: no se encuentra '$cmd' (viene con Batocera)"
done
python3 -c "import pygame" 2>/dev/null && echo "pygame OK" || echo "AVISO: python3 no tiene pygame"

paso "Instalando la aplicación en $APP_DIR"
mkdir -p "$APP_DIR"
copiar_texto "$ORIGEN/system/retroal-tutoriales/tutoriales.py" "$APP_DIR/tutoriales.py"
copiar_texto "$ORIGEN/system/retroal-tutoriales/mpv-input.conf" "$APP_DIR/mpv-input.conf"
chmod 755 "$APP_DIR/tutoriales.py"
mkdir -p "$APP_DIR/iconos"
cp "$ORIGEN/system/retroal-tutoriales/iconos/"*.png "$APP_DIR/iconos/"

paso "Instalando yt-dlp y deno en $BIN_DIR"
mkdir -p "$BIN_DIR"
for b in yt-dlp deno; do
  cp "$ORIGEN/system/bin/$b" "$BIN_DIR/$b"
  chmod 755 "$BIN_DIR/$b"
done

paso "Instalando el port \"$NOMBRE\" en Ports"
mkdir -p "$PORTS/images"
copiar_texto "$ORIGEN/roms/ports/${NOMBRE}.sh" "$PORTS/${NOMBRE}.sh"
chmod 755 "$PORTS/${NOMBRE}.sh"
cp "$ORIGEN/roms/ports/images/tutoriales.jpeg" "$ORIGEN/roms/ports/images/tutoriales-vertical.jpeg" "$PORTS/images/"

paso "Registrando el juego en el gamelist.xml de Ports"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Con EmulationStation abierto, se recarga antes para que no sobrescriba lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
[ -f "$PORTS/gamelist.xml" ] && cp "$PORTS/gamelist.xml" "$PORTS/gamelist.xml.bak-$(date +%Y%m%d%H%M%S)"
python3 - "$PORTS/gamelist.xml" "$NOMBRE" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, nombre = sys.argv[1:3]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
datos = [
    ("name", nombre),
    ("desc", "Vídeos tutoriales de Arcades Retroal: controles, puesta en marcha, Wi-Fi, actualizaciones y más. Se reproducen directamente, sin navegador."),
    ("image", "./images/tutoriales.jpeg"),
    ("thumbnail", "./images/tutoriales-vertical.jpeg"),
    ("boxart", "./images/tutoriales-vertical.jpeg"),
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

if [ $ES_ACTIVO = 1 ]; then
  paso "Recargando la lista de juegos de EmulationStation"
  curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true
fi

paso "Instalación completada. Busca '${NOMBRE}' en Ports (si no aparece: Menú > Ajustes de juego > Actualizar listas de juegos)."

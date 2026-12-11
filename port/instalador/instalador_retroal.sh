#!/bin/bash
# Instala el port "- INSTALADOR RETROAL -" de Arcades Retroal en Batocera: descarga e instala
# los demás ports publicados en https://torneos.retroal.com/api/info_ports.php
# Uso: copiar este script y la carpeta "ficheros_instalador" a /userdata/roms/scripts (\\BATOCERA\share\roms\scripts)
# y ejecutarlo desde el menú de Batocera (Scripts). También: bash /userdata/roms/scripts/instalador_retroal.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)/ficheros_instalador"
[ -d "$ORIGEN" ] || { echo "ERROR: falta la carpeta ficheros_instalador junto a este script"; exit 1; }
NOMBRE="- INSTALADOR RETROAL - "
NOMBRE_ANTIGUO="- INSTALAR PORTS - "
APP_DIR=/userdata/system/retroal-instalador
PORTS=/userdata/roms/ports
ES_API=http://127.0.0.1:1234

paso() { echo; echo "==> $*"; }
copiar_texto() { tr -d '\r' < "$1" > "$2"; }

paso "Comprobando requisitos"
for cmd in python3 curl unrar; do
  command -v "$cmd" >/dev/null 2>&1 && echo "$cmd OK" || echo "AVISO: no se encuentra '$cmd'"
done
python3 -c "import pygame" 2>/dev/null && echo "pygame OK" || echo "AVISO: python3 no tiene pygame"

paso "Instalando la aplicación en $APP_DIR"
mkdir -p "$APP_DIR"
copiar_texto "$ORIGEN/system/retroal-instalador/instalador.py" "$APP_DIR/instalador.py"
chmod 755 "$APP_DIR/instalador.py"
mkdir -p "$APP_DIR/iconos"
cp "$ORIGEN/system/retroal-instalador/iconos/"*.png "$APP_DIR/iconos/"

# El lanzador va como .txt para que EmulationStation no lo liste como script en roms/scripts.
paso "Instalando el port \"$NOMBRE\" en Ports"
mkdir -p "$PORTS/images"
rm -f "$PORTS/${NOMBRE_ANTIGUO}.sh"
copiar_texto "$ORIGEN/roms/ports/lanzador.txt" "$PORTS/${NOMBRE}.sh"
chmod 755 "$PORTS/${NOMBRE}.sh"
cp "$ORIGEN/roms/ports/images/instalador.jpeg" "$ORIGEN/roms/ports/images/instalador-vertical.jpeg" "$PORTS/images/"

paso "Registrando el juego en el gamelist.xml de Ports"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Con EmulationStation abierto, se recarga antes para que no sobrescriba lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
[ -f "$PORTS/gamelist.xml" ] && cp "$PORTS/gamelist.xml" "$PORTS/gamelist.xml.bak-$(date +%Y%m%d%H%M%S)"
python3 - "$PORTS/gamelist.xml" "$NOMBRE" "$NOMBRE_ANTIGUO" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, nombre, antiguo = sys.argv[1:4]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
datos = [
    ("name", nombre),
    ("desc", "Instalador de ports de Arcades Retroal: consulta la lista de ports disponibles en internet, descarga el que elijas y lo instala."),
    ("image", "./images/instalador.jpeg"),
    ("thumbnail", "./images/instalador-vertical.jpeg"),
    ("boxart", "./images/instalador-vertical.jpeg"),
    ("developer", "Arcades Retroal"),
    ("releasedate", "20260101T000000"),
    ("region", "es"),
    ("lang", "es"),
]
path = "./" + nombre + ".sh"
# Migración del nombre anterior del port
for g in raiz.findall("game"):
    if g.findtext("path") == "./" + antiguo + ".sh":
        raiz.remove(g)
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

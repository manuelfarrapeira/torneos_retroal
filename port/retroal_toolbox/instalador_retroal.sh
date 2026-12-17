#!/bin/bash
# Instala el port "Retroal ToolBox" de Arcades Retroal en Batocera: descarga e instala
# los demás ports publicados en https://torneos.retroal.com/api/info_ports.php
# Uso: copiar este script y la carpeta "ficheros_instalador" a /userdata/roms/scripts (\\BATOCERA\share\roms\scripts)
# y ejecutarlo desde el menú de Batocera (Scripts). También: bash /userdata/roms/scripts/instalador_retroal.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)/ficheros_instalador"
[ -d "$ORIGEN" ] || { echo "ERROR: falta la carpeta ficheros_instalador junto a este script"; exit 1; }
NOMBRE="Retroal ToolBox"
NOMBRE_ANTIGUO="- Retroal ToolBox - "
NOMBRE_ANTIGUO2="- INSTALADOR RETROAL - "
NOMBRE_ANTIGUO3="- INSTALAR PORTS - "
APP_DIR=/userdata/system/retroal-instalador
PORTS=/userdata/roms/scripts
ES_API=http://127.0.0.1:1234

paso() { echo; echo "==> $*"; }
copiar_texto() { tr -d '\r' < "$1" > "$2"; }
# Los ports viven en roms/scripts. Si hubiera una instalación anterior en roms/ports, se quitan de
# allí (ficheros y gamelist) y se actualizan las rutas en las colecciones personalizadas.
PORTS_ANTIGUO=/userdata/roms/ports
migrar_de_ports() {
  local n c
  for n in "$@"; do
    rm -f "$PORTS_ANTIGUO/${n}.sh" "$PORTS_ANTIGUO/${n}.sh.keys"
    for c in "${ES_CONFIG:-/userdata/system/configs/emulationstation}"/collections/custom-*.cfg; do
      if [ -f "$c" ]; then sed -i "s#^\./roms/ports/${n}\.sh\r\?\$#./roms/scripts/${n}.sh#" "$c"; fi
    done
  done
  if [ -f "$PORTS_ANTIGUO/gamelist.xml" ]; then
    python3 - "$PORTS_ANTIGUO/gamelist.xml" "$@" <<'PYEOF'
import sys
import xml.etree.ElementTree as ET
ruta, nombres = sys.argv[1], ["./" + n + ".sh" for n in sys.argv[2:]]
arbol = ET.parse(ruta); raiz = arbol.getroot()
quitados = [g for g in raiz.findall("game") if g.findtext("path") in nombres]
for g in quitados:
    raiz.remove(g)
if quitados:
    ET.indent(arbol, space="\t")
    arbol.write(ruta, encoding="utf-8", xml_declaration=True)
    print("Quitados de Ports:", len(quitados))
PYEOF
  fi
}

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
# Versión instalada de la ToolBox: la app la compara con la de info_toolbox.php para ofrecer la actualización
copiar_texto "$ORIGEN/system/retroal-instalador/version.txt" "$APP_DIR/version.txt"

# El lanzador va como .txt para que EmulationStation no lo liste como script en roms/scripts.
paso "Instalando el port \"$NOMBRE\" en Scripts"
mkdir -p "$PORTS/images"
rm -f "$PORTS/${NOMBRE_ANTIGUO}.sh" "$PORTS/${NOMBRE_ANTIGUO2}.sh" "$PORTS/${NOMBRE_ANTIGUO3}.sh"
for c in /userdata/system/configs/emulationstation/collections/custom-*.cfg; do
  [ -f "$c" ] && sed -i "s#/${NOMBRE_ANTIGUO}\.sh#/${NOMBRE}.sh#" "$c"
done
copiar_texto "$ORIGEN/roms/ports/lanzador.txt" "$PORTS/${NOMBRE}.sh"
chmod 755 "$PORTS/${NOMBRE}.sh"
cp "$ORIGEN/roms/ports/images/instalador.jpeg" "$ORIGEN/roms/ports/images/instalador-vertical.jpeg" "$PORTS/images/"

paso "Comprobando que existe el sistema Scripts en EmulationStation"
python3 - /userdata/system/configs/emulationstation <<'PYEOF'
import glob, os, sys
es_config = sys.argv[1]
ficheros = glob.glob(os.path.join(es_config, "es_systems*.cfg")) + ["/usr/share/emulationstation/es_systems.cfg"]
for ruta in ficheros:
    if os.path.exists(ruta) and "<name>scripts</name>" in open(ruta, encoding="utf-8", errors="replace").read():
        print("Sistema Scripts ya definido en", ruta)
        break
else:
    # Batocera limpia: se crea en un fichero propio que sobrevive a reinicios
    destino = os.path.join(es_config, "es_systems_scripts.cfg")
    with open(destino, "w", encoding="utf-8", newline="\n") as f:
        f.write("""<?xml version="1.0" encoding="UTF-8"?>
<systemList>
  <system>
        <fullname>Scripts</fullname>
        <name>scripts</name>
        <manufacturer>##Arcades Retroal</manufacturer>
        <release>2015</release>
        <hardware>pc</hardware>
        <path>/userdata/roms/scripts</path>
        <extension>.sh</extension>
        <command>xterm -fs 14 -fg green -bg black -fa "Monospace" -en UTF-8 -sb -rightbar -e bash -c "cd ~/; /bin/bash %ROM%"</command>
        <platform>scripts</platform>
        <theme>scripts</theme>
  </system>
</systemList>
""")
    print("Sistema Scripts creado en", destino)
PYEOF

paso "Registrando el juego en el gamelist.xml de Scripts"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Con EmulationStation abierto, se recarga antes para que no sobrescriba lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
migrar_de_ports "$NOMBRE" "$NOMBRE_ANTIGUO" "$NOMBRE_ANTIGUO2" "$NOMBRE_ANTIGUO3"
[ -f "$PORTS/gamelist.xml" ] && cp "$PORTS/gamelist.xml" "$PORTS/gamelist.xml.bak-$(date +%Y%m%d%H%M%S)"
python3 - "$PORTS/gamelist.xml" "$NOMBRE" "$NOMBRE_ANTIGUO" "$NOMBRE_ANTIGUO2" "$NOMBRE_ANTIGUO3" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, nombre = sys.argv[1:3]; antiguos = ["./" + n + ".sh" for n in sys.argv[3:]]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
datos = [
    ("name", nombre),
    ("desc", "Instalador de utilidades de Arcades Retroal: consulta la lista de utilidades disponibles en internet, descarga el que elijas y lo instala."),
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
    if g.findtext("path") in antiguos:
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

if [ $ES_ACTIVO = 1 ] && [ -z "$RETROAL_SIN_RECARGA" ]; then
  paso "Recargando la lista de juegos de EmulationStation"
  curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true
fi

paso "Instalación completada. Busca '${NOMBRE}' en Scripts (si no aparece: Menú > Ajustes de juego > Actualizar listas de juegos)."

# Este instalador solo sirve para la primera instalación: si todo ha ido bien (set -e habría abortado
# antes), se elimina a sí mismo y la carpeta ficheros_instalador. Si algo falla se conservan para reintentar.
paso "Eliminando el instalador inicial (ya no es necesario)"
case "$ORIGEN" in
  */ficheros_instalador) rm -rf "$ORIGEN" ;;
esac
rm -f "$0"
echo "Eliminados: $0 y $ORIGEN"
# Si se copió dentro de una carpeta /userdata/instalador-* (instalación manual), se elimina entera
RAIZ="$(dirname "$ORIGEN")"
case "$RAIZ" in
  /userdata/instalador-*) cd / && rm -rf "$RAIZ" && echo "Eliminada la carpeta $RAIZ" ;;
esac

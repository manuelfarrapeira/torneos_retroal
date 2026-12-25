#!/bin/bash
# Instala el port "00. Gestor Backups" de Arcades Retroal en Batocera (copias de seguridad
# de la configuración y las partidas guardadas, restauración y borrado de copias).
# Uso (en Batocera, desde un terminal: F1 > Herramientas > Abrir terminal):
#   bash /userdata/instalador-backup/instalar.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
NOMBRE="Backups"
TITULO="Backups"
NOMBRE_ANTIGUO1="- Gestor Backup y Restaurar -"
NOMBRE_ANTIGUO2="00. Gestor Backups"
PORTS=/userdata/roms/scripts
ES_API=http://127.0.0.1:1234

paso() { echo; echo "==> $*"; }
copiar_texto() { tr -d '\r' < "$1" > "$2"; }

paso "Instalando el port \"$TITULO\" en Scripts"
mkdir -p "$PORTS/images" /userdata/system/retroal-backups/
copiar_texto "$ORIGEN/roms/ports/${NOMBRE}.sh" "$PORTS/${NOMBRE}.sh"
chmod 755 "$PORTS/${NOMBRE}.sh"
cp "$ORIGEN/roms/ports/images/backup-horizontal.jpeg" "$ORIGEN/roms/ports/images/backup-vertical.jpeg" "$PORTS/images/"
cp "$ORIGEN/roms/ports/images/backup-logo.png" "$PORTS/images/"

paso "Registrando el juego en el gamelist.xml de Scripts"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Con EmulationStation abierto, se recarga antes para que no sobrescriba lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
# Copias del gamelist en copia_gamelist (dd-mm-yyyy-ssmmhh), máximo 5: al hacer la sexta se borra la más antigua
COPIAS_GL="$PORTS/copia_gamelist"; mkdir -p "$COPIAS_GL"
[ -f "$PORTS/gamelist.xml" ] && cp "$PORTS/gamelist.xml" "$COPIAS_GL/gamelist-$(date +%d-%m-%Y-%S%M%H).xml"
ls -1t "$COPIAS_GL"/gamelist-*.xml 2>/dev/null | tail -n +6 | while IFS= read -r f; do rm -f "$f"; done
rm -f "$PORTS/${NOMBRE_ANTIGUO1}.sh"
rm -f "$PORTS/${NOMBRE_ANTIGUO2}.sh"
python3 - "$PORTS/gamelist.xml" "$NOMBRE" "$TITULO" "$NOMBRE_ANTIGUO" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, nombre, titulo, antiguo = sys.argv[1:5]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
# Se elimina la entrada con el nombre anterior del port
for g in raiz.findall("game"):
    if g.findtext("path") == "./" + antiguo + ".sh":
        raiz.remove(g)
datos = [
    ("name", titulo),
    ("desc", "Crea copias de seguridad de la configuración y las partidas guardadas de Batocera, restáuralas o bórralas."),
    ("image", "./images/backup-horizontal.jpeg"),
    ("thumbnail", "./images/backup-vertical.jpeg"),
    ("boxart", "./images/backup-vertical.jpeg"),
    ("marquee", "./images/backup-logo.png"),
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

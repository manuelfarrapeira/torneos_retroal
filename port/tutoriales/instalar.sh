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

ES_CONFIG=/userdata/system/configs/emulationstation
TEMAS=/userdata/themes
COLECCION=Tutoriales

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
        import shutil, time
        shutil.copy(ruta, ruta + ".bak-" + time.strftime("%Y%m%d%H%M%S"))
    nodo.set("value", ",".join(actuales + [coleccion]))
    ET.indent(arbol, space="\t")
    arbol.write(ruta, encoding="utf-8", xml_declaration=True)
    print(1)
EOF
}

COLECCION_REAL=$COLECCION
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
ENLACE="./roms/ports/${NOMBRE}.sh"
if grep -qxF "$ENLACE" "$CFG"; then
  echo "'$NOMBRE' ya estaba en la colección"
else
  [ -s "$CFG" ] && [ -n "$(tail -c1 "$CFG")" ] && echo >> "$CFG"
  echo "$ENLACE" >> "$CFG"
  echo "'$NOMBRE' añadido a la colección"
fi
activar_coleccion >/dev/null
echo "Colección activada en EmulationStation"
}

paso_imagenes_tema() {
TEMA=$(sed -n 's/.*name="ThemeSet" value="\([^"]*\)".*/\1/p' "$ES_CONFIG/es_settings.cfg" 2>/dev/null | head -n1)
TEMA_DIR="$TEMAS/$TEMA"
paso "Imágenes de la colección en el tema activo (${TEMA:-predeterminado})"
if [ -z "$TEMA" ] || [ ! -d "$TEMA_DIR" ]; then
  echo "AVISO: el tema activo no está en $TEMAS (tema del sistema); no se copian las imágenes de la colección."
elif [ ! -d "$TEMA_DIR/art/logos" ] || [ ! -d "$TEMA_DIR/system" ]; then
  echo "AVISO: el tema '$TEMA' no usa la estructura de 00-RETROAL-THEME; no se copian las imágenes de la colección."
else
  ART="$ORIGEN/coleccion-Tutoriales"
  for variante in Tutoriales tutoriales custom-Tutoriales custom-tutoriales; do
    cp "$ART/art/logos/Tutoriales.png" "$TEMA_DIR/art/logos/$variante.png"
    mkdir -p "$TEMA_DIR/system/$variante"
    cp "$ART/system/Tutoriales/"* "$TEMA_DIR/system/$variante/"
  done
  echo "Imágenes copiadas en $TEMA"
fi
}

FALLOS=0
set +e
( set -e; paso_imagenes_tema )
[ $? != 0 ] && echo "AVISO: no se pudieron copiar las imágenes de la colección."
set -e
set +e
( set -e; paso_coleccion )
[ $? != 0 ] && { FALLOS=1; echo "AVISO: no se pudo crear la colección; el port sigue instalado en Ports."; }
set -e
# paso_coleccion corre en un subshell: se recalcula el nombre real aquí
CFG_REAL=$(find "$ES_CONFIG/collections" -maxdepth 1 -iname "custom-$COLECCION.cfg" | head -1)
[ -n "$CFG_REAL" ] && COLECCION_REAL=$(basename "$CFG_REAL" .cfg) && COLECCION_REAL=${COLECCION_REAL#custom-}

if [ $ES_ACTIVO = 1 ]; then
  paso "Recargando la lista de juegos de EmulationStation"
  curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true
fi

paso "Instalación completada. Busca '${NOMBRE}' en Ports y en la colección '$COLECCION_REAL' (si no aparece: Menú > Ajustes de juego > Actualizar listas de juegos)."

if [ $ES_ACTIVO = 1 ] && [ $FALLOS = 0 ]; then
  echo
  echo "Para que aparezca la colección hay que reiniciar EmulationStation."
  RESP=s
  if [ -t 0 ]; then read -r -p "¿Reiniciar EmulationStation ahora? [S/n] " RESP; fi
  case "$RESP" in
    [nN]*) echo "Reinícialo más tarde desde Menú > Salir > Reiniciar EmulationStation (si no aparece activada, vuelve a ejecutar este instalador con EmulationStation parado)." ;;
    *)
      # ES reescribe es_settings.cfg al cerrarse y pisaría el cambio. Si este instalador corre
      # dentro de ES (port "INSTALADOR RETROAL"), parar ES lo mata a él también, así que el
      # relevo lo hace un script desacoplado (setsid) que sobrevive: para ES, activa y arranca.
      RELEVO=/tmp/retroal-reiniciar-es.sh
      {
        echo '#!/bin/bash'
        echo "ES_CONFIG='$ES_CONFIG'; COLECCION_REAL='$COLECCION_REAL'"
        declare -f activar_coleccion
        echo 'sleep 4'
        echo '/etc/init.d/S31emulationstation stop >/dev/null 2>&1 || batocera-es-swissknife --shutdown >/dev/null 2>&1'
        echo 'sleep 4'
        echo 'activar_coleccion >/dev/null 2>&1'
        echo '/etc/init.d/S31emulationstation start >/dev/null 2>&1'
      } > "$RELEVO"
      if [ -t 0 ]; then
        setsid nohup bash "$RELEVO" >/dev/null 2>&1 < /dev/null &
        echo "EmulationStation se reiniciará en unos segundos con la colección activada."
      else
        # Sin terminal (lanzado desde el port INSTALADOR RETROAL): no se toca ES ahora; el instalador
        # ejecutará este relevo al salir.
        echo "EmulationStation se reiniciará al salir del instalador para activar la colección."
      fi
      ;;
  esac
fi

#!/bin/bash
# Instala el port "Tutoriales" de Arcades Retroal en Batocera (vídeos de YouTube con mpv + yt-dlp).
# El port se añade al sistema "Ayuda" (junto al PDF de ayuda), no a Scripts ni a una colección propia.
# Uso (en Batocera, desde un terminal: F1 > Herramientas > Abrir terminal):
#   bash /userdata/instalador-tutoriales/instalar.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
NOMBRE="Tutoriales"
NOMBRE_ANTIGUO="- TUTORIALES - "
APP_DIR=/userdata/system/retroal-tutoriales
BIN_DIR=/userdata/system/bin
LANZADOR_DIR=/userdata/system/retroal-ayuda
AYUDA=/userdata/roms/ayuda
ES_CONFIG=/userdata/system/configs/emulationstation
TEMAS=/userdata/themes
ES_API=http://127.0.0.1:1234

paso() { echo; echo "==> $*"; }
copiar_texto() { tr -d '\r' < "$1" > "$2"; }

# Quita el juego de un gamelist.xml (usado para limpiar instalaciones anteriores en ports y scripts)
quitar_de_gamelist() {
  [ -f "$1/gamelist.xml" ] || return 0
  python3 - "$1/gamelist.xml" "./${NOMBRE}.sh" <<'PYEOF'
import sys
import xml.etree.ElementTree as ET
ruta, path = sys.argv[1:3]
arbol = ET.parse(ruta); raiz = arbol.getroot()
quitados = [g for g in raiz.findall("game") if g.findtext("path") == path]
for g in quitados:
    raiz.remove(g)
if quitados:
    ET.indent(arbol, space="\t")
    arbol.write(ruta, encoding="utf-8", xml_declaration=True)
    print("Quitado de", ruta)
PYEOF
}

# Elimina la antigua colección "Tutoriales" (config, entrada en es_settings.cfg e imágenes del tema)
quitar_coleccion() {
  rm -f "$ES_CONFIG"/collections/custom-[Tt]utoriales.cfg
  python3 - "$ES_CONFIG/es_settings.cfg" <<'PYEOF'
import os, sys, shutil, time
import xml.etree.ElementTree as ET
ruta = sys.argv[1]
if not os.path.exists(ruta):
    sys.exit(0)
arbol = ET.parse(ruta); raiz = arbol.getroot()
nodo = next((n for n in raiz.findall("string") if n.get("name") == "CollectionSystemsCustom"), None)
if nodo is not None:
    actuales = [c for c in nodo.get("value", "").split(",") if c]
    nuevas = [c for c in actuales if c.lower() != "tutoriales"]
    if nuevas != actuales:
        shutil.copy(ruta, ruta + ".bak-" + time.strftime("%Y%m%d%H%M%S"))
        nodo.set("value", ",".join(nuevas))
        ET.indent(arbol, space="\t")
        arbol.write(ruta, encoding="utf-8", xml_declaration=True)
        print("Colección 'Tutoriales' desactivada")
PYEOF
  for t in "$TEMAS"/*/; do
    for v in Tutoriales tutoriales custom-Tutoriales custom-tutoriales; do
      rm -f "$t/art/logos/$v.png"
      rm -rf "$t/system/$v"
    done
  done
}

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

paso "Instalando el lanzador del sistema Ayuda en $LANZADOR_DIR"
mkdir -p "$LANZADOR_DIR"
copiar_texto "$ORIGEN/system/retroal-ayuda/lanzar.sh" "$LANZADOR_DIR/lanzar.sh"
copiar_texto "$ORIGEN/system/retroal-ayuda/visor_pdf.py" "$LANZADOR_DIR/visor_pdf.py"
chmod 755 "$LANZADOR_DIR/lanzar.sh" "$LANZADOR_DIR/visor_pdf.py"

paso "Configurando el sistema Ayuda para que admita .sh"
python3 - "$ES_CONFIG" "$LANZADOR_DIR/lanzar.sh" <<'PYEOF'
import glob, os, re, shutil, sys
es_config, lanzador = sys.argv[1:3]
ficheros = glob.glob(os.path.join(es_config, "es-systems", "es_systems_*.cfg")) + \
           glob.glob(os.path.join(es_config, "es_systems_*.cfg")) + \
           ["/usr/share/emulationstation/es_systems.cfg"]
definido = False
for ruta in ficheros:
    if not os.path.exists(ruta):
        continue
    with open(ruta, encoding="utf-8", newline="") as f:
        texto = f.read()
    m = re.search(r"<name>ayuda</name>.*?</system>", texto, re.S)
    if not m:
        continue
    # La subcarpeta es-systems solo guarda copias: EmulationStation no la carga
    if "/es-systems/" not in ruta.replace("\\", "/"):
        definido = True
    bloque = nuevo = m.group(0)
    if not re.search(r"<extension>[^<]*\.sh[\s<]", nuevo):
        nuevo = re.sub(r"(<extension>[^<]*?)\s*</extension>", r"\1 .sh</extension>", nuevo, count=1)
    if "<command>emulatorlauncher " in nuevo:
        nuevo = nuevo.replace("<command>emulatorlauncher ", "<command>/bin/bash " + lanzador + " ", 1)
    # Con plataforma imageviewer EmulationStation abre los ficheros con su visor interno y no ejecuta el .sh
    nuevo = nuevo.replace("<platform>imageviewer</platform>", "<platform>scripts</platform>", 1)
    if nuevo == bloque:
        print("Ya configurado:", ruta)
        continue
    if not os.path.exists(ruta + ".bak-ayuda"):
        shutil.copy(ruta, ruta + ".bak-ayuda")
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        f.write(texto.replace(bloque, nuevo, 1))
    print("Sistema Ayuda actualizado en", ruta)
if not definido:
    # Batocera limpia: el sistema Ayuda no existe, se crea en un fichero propio que sobrevive a reinicios
    destino = os.path.join(es_config, "es_systems_ayuda.cfg")
    with open(destino, "w", encoding="utf-8", newline="\n") as f:
        f.write("""<?xml version="1.0" encoding="UTF-8"?>
<systemList>
  <system>
        <fullname>Ayuda</fullname>
        <name>ayuda</name>
        <manufacturer>##Arcades Retroal</manufacturer>
        <release>2015</release>
        <hardware>pc</hardware>
        <path>/userdata/roms/ayuda</path>
        <extension>.jpg .jpeg .png .bmp .psd .tga .gif .hdr .pic .ppm .pgm .mkv .pdf .mp4 .avi .webm .cbz .mp3 .wav .ogg .flac .mod .xm .stm .s3m .far .it .669 .mtm .sh</extension>
        <command>/bin/bash """ + lanzador + """ %CONTROLLERSCONFIG% -system %SYSTEM% -rom %ROM% -gameinfoxml %GAMEINFOXML% -systemname %SYSTEMNAME%</command>
        <platform>scripts</platform>
        <theme>ayuda</theme>
  </system>
</systemList>
""")
    print("Sistema Ayuda creado en", destino)
PYEOF
# /usr/share está en un overlay: sin guardarlo, el cambio se perdería al reiniciar Batocera
command -v batocera-save-overlay >/dev/null 2>&1 && batocera-save-overlay >/dev/null 2>&1 && echo "Overlay guardado"

paso "Añadiendo el arte del sistema Ayuda al tema 00-RETROAL-THEME (solo lo que falte)"
TEMA=/userdata/themes/00-RETROAL-THEME
if [ -d "$TEMA" ]; then
  for rel in system/ayuda/background.png art/logos/ayuda.png art/consoles/ayuda.png; do
    if [ -f "$TEMA/$rel" ]; then echo "ya existe: $rel"
    else mkdir -p "$(dirname "$TEMA/$rel")" && cp "$ORIGEN/system/retroal-ayuda/tema/$rel" "$TEMA/$rel" && echo "creado: $rel"; fi
  done
else
  echo "El tema 00-RETROAL-THEME no está instalado: no se añade el arte"
fi

paso "Instalando el port \"$NOMBRE\" en Ayuda"
mkdir -p "$AYUDA/images"
# Migración del nombre anterior del port
rm -f "$AYUDA/${NOMBRE_ANTIGUO}.sh" "$AYUDA/${NOMBRE_ANTIGUO}.sh.keys"
for c in "$ES_CONFIG"/collections/custom-*.cfg; do
  [ -f "$c" ] && sed -i "s#/${NOMBRE_ANTIGUO}\.sh#/${NOMBRE}.sh#" "$c"
done
copiar_texto "$ORIGEN/roms/ports/${NOMBRE}.sh" "$AYUDA/${NOMBRE}.sh"
chmod 755 "$AYUDA/${NOMBRE}.sh"
cp "$ORIGEN/roms/ports/images/tutoriales.jpeg" "$ORIGEN/roms/ports/images/tutoriales-vertical.jpeg" "$AYUDA/images/"

paso "Registrando el juego en el gamelist.xml de Ayuda"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Con EmulationStation abierto, se recarga antes para que no sobrescriba lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
[ -f "$AYUDA/gamelist.xml" ] && cp "$AYUDA/gamelist.xml" "$AYUDA/gamelist.xml.bak-$(date +%Y%m%d%H%M%S)"
python3 - "$AYUDA/gamelist.xml" "$NOMBRE" "$NOMBRE_ANTIGUO" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta, nombre, antiguo = sys.argv[1:4]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
for g in [g for g in raiz.findall("game") if g.findtext("path") == "./" + antiguo + ".sh"]:
    raiz.remove(g)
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

paso "Quitando instalaciones anteriores (Ports y Scripts)"
for viejo in /userdata/roms/ports /userdata/roms/scripts; do
  rm -f "$viejo/${NOMBRE}.sh" "$viejo/${NOMBRE}.sh.keys"
  quitar_de_gamelist "$viejo"
done

if [ $ES_ACTIVO = 1 ] && [ -z "$RETROAL_SIN_RECARGA" ]; then
  paso "Recargando la lista de juegos de EmulationStation"
  curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true
fi

paso "Instalación completada. Busca '${NOMBRE}' en el sistema Ayuda (si no aparece: Menú > Ajustes de juego > Actualizar listas de juegos)."

# EmulationStation reescribe es_settings.cfg al cerrarse y hay que reiniciarlo para que lea el
# sistema Ayuda modificado: la colección antigua se quita con ES parado.
if [ $ES_ACTIVO = 1 ]; then
  echo
  echo "Para aplicar los cambios hay que reiniciar EmulationStation."
  RESP=s
  if [ -t 0 ]; then read -r -p "¿Reiniciar EmulationStation ahora? [S/n] " RESP; fi
  case "$RESP" in
    [nN]*) echo "Reinícialo más tarde desde Menú > Salir > Reiniciar EmulationStation y vuelve a ejecutar este instalador con EmulationStation parado para quitar la colección antigua." ;;
    *)
      RELEVO_DIR=/tmp/retroal-relevo.d
      mkdir -p "$RELEVO_DIR"
      {
        echo '#!/bin/bash'
        echo "ES_CONFIG='$ES_CONFIG'; TEMAS='$TEMAS'"
        declare -f quitar_coleccion
        echo 'quitar_coleccion >/dev/null 2>&1'
      } > "$RELEVO_DIR/tutoriales.sh"
      # Si este instalador corre dentro de ES, parar ES lo mata a él también: con terminal el
      # relevo va desacoplado (setsid) y sin terminal lo ejecuta el instalador al salir.
      if [ -t 0 ]; then
        setsid nohup bash -c "sleep 1; killall emulationstation >/dev/null 2>&1; for i in \$(seq 1 200); do pidof emulationstation >/dev/null || break; sleep 0.1; done; for f in $RELEVO_DIR/*.sh; do bash \"\$f\"; done; rm -rf $RELEVO_DIR" >/dev/null 2>&1 < /dev/null &
        echo "EmulationStation se reiniciará en unos segundos."
      else
        echo "EmulationStation se reiniciará al salir del instalador."
      fi
      ;;
  esac
else
  quitar_coleccion
fi

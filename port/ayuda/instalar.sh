#!/bin/bash
# Instala en Batocera los ports "Tutoriales", "Avisos" y "Asistencia Remota" (RustDesk) de Arcades Retroal (vídeos de YouTube con mpv + yt-dlp)
# en el sistema "Ayuda" (junto al PDF de ayuda), más el servicio del popup de avisos al arrancar.
# Uso (en Batocera, desde un terminal: F1 > Herramientas > Abrir terminal):
#   bash /userdata/instalador-ayuda/instalar.sh
set -e

ORIGEN="$(cd "$(dirname "$0")" && pwd)"
BIN_DIR=/userdata/system/bin
LANZADOR_DIR=/userdata/system/retroal-ayuda
AYUDA=/userdata/roms/ayuda
ES_CONFIG=/userdata/system/configs/emulationstation
ES_API=http://127.0.0.1:1234

paso() { echo; echo "==> $*"; }
copiar_texto() { tr -d '\r' < "$1" > "$2"; }

paso "Comprobando requisitos"
for cmd in python3 mpv; do
  command -v "$cmd" >/dev/null 2>&1 && echo "$cmd OK" || echo "AVISO: no se encuentra '$cmd' (viene con Batocera)"
done
python3 -c "import pygame" 2>/dev/null && echo "pygame OK" || echo "AVISO: python3 no tiene pygame"

paso "Instalando la aplicación Tutoriales en /userdata/system/retroal-tutoriales"
APP_DIR=/userdata/system/retroal-tutoriales
mkdir -p "$APP_DIR/iconos"
copiar_texto "$ORIGEN/system/retroal-tutoriales/tutoriales.py" "$APP_DIR/tutoriales.py"
copiar_texto "$ORIGEN/system/retroal-tutoriales/mpv-input.conf" "$APP_DIR/mpv-input.conf"
chmod 755 "$APP_DIR/tutoriales.py"
cp "$ORIGEN/system/retroal-tutoriales/iconos/"*.png "$APP_DIR/iconos/"

paso "Instalando la aplicación Avisos en /userdata/system/retroal-avisos"
APP_DIR=/userdata/system/retroal-avisos
mkdir -p "$APP_DIR/iconos"
copiar_texto "$ORIGEN/system/retroal-avisos/avisos.py" "$APP_DIR/avisos.py"
copiar_texto "$ORIGEN/system/retroal-avisos/mpv-input.conf" "$APP_DIR/mpv-input.conf"
copiar_texto "$ORIGEN/system/retroal-avisos/aviso_popup.py" "$APP_DIR/aviso_popup.py"
chmod 755 "$APP_DIR/avisos.py" "$APP_DIR/aviso_popup.py"
cp "$ORIGEN/system/retroal-avisos/iconos/"*.png "$APP_DIR/iconos/"

paso "Instalando la aplicación Documentación en /userdata/system/retroal-documentacion"
APP_DIR=/userdata/system/retroal-documentacion
mkdir -p "$APP_DIR/iconos"
copiar_texto "$ORIGEN/system/retroal-documentacion/documentacion.py" "$APP_DIR/documentacion.py"
chmod 755 "$APP_DIR/documentacion.py"
cp "$ORIGEN/system/retroal-documentacion/iconos/"*.png "$APP_DIR/iconos/"
command -v pdftoppm >/dev/null 2>&1 && echo "pdftoppm OK" || echo "AVISO: no se encuentra 'pdftoppm' (lo necesita el visor de PDF)"

paso "Instalando la aplicación Asistencia Remota (RustDesk) en /userdata/system/retroal-rustdesk"
APP_DIR=/userdata/system/retroal-rustdesk
mkdir -p "$APP_DIR/iconos"
copiar_texto "$ORIGEN/system/retroal-rustdesk/rustdesk.py" "$APP_DIR/rustdesk.py"
chmod 755 "$APP_DIR/rustdesk.py"
cp "$ORIGEN/system/retroal-rustdesk/iconos/"*.png "$APP_DIR/iconos/"

paso "Instalando el servicio de avisos al arrancar (popup con los avisos nuevos)"
SERVICES_DIR=/userdata/system/services
SERVICIO=retroal_avisos
mkdir -p "$SERVICES_DIR"
[ -f "$SERVICES_DIR/$SERVICIO" ] && bash "$SERVICES_DIR/$SERVICIO" stop </dev/null || true
copiar_texto "$ORIGEN/system/services/$SERVICIO" "$SERVICES_DIR/$SERVICIO"
chmod 755 "$SERVICES_DIR/$SERVICIO"
if command -v batocera-services >/dev/null 2>&1; then
  batocera-services enable "$SERVICIO" </dev/null || echo "AVISO: no se pudo activar el servicio (actívalo en Menú > Ajustes del sistema > Servicios)"
else
  echo "AVISO: no se encuentra batocera-services; actívalo en Menú > Ajustes del sistema > Servicios"
fi
echo "El servicio mostrará el popup en el próximo arranque (no se lanza ahora)."

paso "Instalando yt-dlp y deno en $BIN_DIR (si ya existen se conservan, por si están actualizados)"
mkdir -p "$BIN_DIR"
for b in yt-dlp deno; do
  if [ -x "$BIN_DIR/$b" ]; then echo "$b ya instalado"
  else cp "$ORIGEN/system/bin/$b" "$BIN_DIR/$b"; chmod 755 "$BIN_DIR/$b"; echo "$b instalado"; fi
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

paso "Actualizando el arte del sistema Ayuda en el tema activo"
# Solo se copia al tema activo de EmulationStation, si está en /userdata/themes y usa la estructura
# de 00-RETROAL-THEME (carpetas art/logos y system/infos)
NOMBRE_TEMA=$(sed -n 's/.*name="ThemeSet" value="\([^"]*\)".*/\1/p' "$ES_CONFIG/es_settings.cfg" 2>/dev/null | head -n1)
TEMA="/userdata/themes/$NOMBRE_TEMA"
if [ -z "$NOMBRE_TEMA" ] || [ ! -d "$TEMA" ]; then
  echo "AVISO: el tema activo no está en /userdata/themes; no se añade el arte"
elif [ ! -d "$TEMA/art/logos" ] || [ ! -d "$TEMA/system/infos" ]; then
  echo "AVISO: el tema '$NOMBRE_TEMA' no usa la estructura de 00-RETROAL-THEME; no se añade el arte"
else
  echo "Tema activo: $NOMBRE_TEMA"
  # El fondo se actualiza siempre (con copia .bak si es distinto); el resto solo si falta
  REL=system/ayuda/background.png
  mkdir -p "$(dirname "$TEMA/$REL")"
  if [ -f "$TEMA/$REL" ] && cmp -s "$ORIGEN/system/retroal-ayuda/tema/$REL" "$TEMA/$REL"; then echo "fondo ya actualizado"
  else
    [ -f "$TEMA/$REL" ] && [ ! -f "$TEMA/$REL.bak" ] && cp "$TEMA/$REL" "$TEMA/$REL.bak"
    cp "$ORIGEN/system/retroal-ayuda/tema/$REL" "$TEMA/$REL" && echo "fondo actualizado"
  fi
  for rel in art/logos/ayuda.png art/consoles/ayuda.png; do
    if [ -f "$TEMA/$rel" ]; then echo "ya existe: $rel"
    else mkdir -p "$(dirname "$TEMA/$rel")" && cp "$ORIGEN/system/retroal-ayuda/tema/$rel" "$TEMA/$rel" && echo "creado: $rel"; fi
  done
fi


paso "Instalando los ports Tutoriales, Avisos, Documentación y Asistencia Remota en Ayuda"
mkdir -p "$AYUDA/images"
# Asistencia Remota vivía en Scripts: se retira de allí (fichero y entrada del gamelist) para que solo salga en Ayuda
rm -f "/userdata/roms/scripts/Asistencia Remota.sh" "/userdata/roms/scripts/Asistencia Remota.sh.keys"
if [ -f /userdata/roms/scripts/gamelist.xml ]; then
  python3 - /userdata/roms/scripts/gamelist.xml <<'PYEOF'
import xml.etree.ElementTree as ET, sys
ruta = sys.argv[1]
try:
    arbol = ET.parse(ruta); raiz = arbol.getroot()
    viejos = [g for g in raiz.findall("game") if g.findtext("path") == "./Asistencia Remota.sh"]
    for g in viejos: raiz.remove(g)
    if viejos:
        ET.indent(arbol, space="\t"); arbol.write(ruta, encoding="utf-8", xml_declaration=True)
        print("Entrada antigua de Scripts retirada")
except Exception as e:
    print("AVISO: no se pudo limpiar el gamelist de Scripts:", e)
PYEOF
fi
for nombre in Tutoriales Avisos Documentacion "Asistencia Remota"; do
  copiar_texto "$ORIGEN/roms/ports/${nombre}.sh" "$AYUDA/${nombre}.sh"
  chmod 755 "$AYUDA/${nombre}.sh"
  minus="$(echo "$nombre" | tr 'A-Z' 'a-z')"
  [ "$nombre" = "Asistencia Remota" ] && minus=rustdesk
  cp "$ORIGEN/roms/ports/images/${minus}.jpeg" "$ORIGEN/roms/ports/images/${minus}-vertical.jpeg" "$AYUDA/images/"
  [ -f "$ORIGEN/roms/ports/images/${minus}-logo.png" ] && cp "$ORIGEN/roms/ports/images/${minus}-logo.png" "$AYUDA/images/"
done

paso "Registrando los juegos en el gamelist.xml de Ayuda"
ES_ACTIVO=0
curl -s -m 5 "$ES_API/caps" >/dev/null 2>&1 && ES_ACTIVO=1
# Con EmulationStation abierto, se recarga antes para que no sobrescriba lo que escribamos.
if [ $ES_ACTIVO = 1 ]; then curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true; sleep 5; fi
# Copias del gamelist en copia_gamelist (dd-mm-yyyy-ssmmhh), máximo 5: al hacer la sexta se borra la más antigua
COPIAS_GL="$AYUDA/copia_gamelist"; mkdir -p "$COPIAS_GL"
[ -f "$AYUDA/gamelist.xml" ] && cp "$AYUDA/gamelist.xml" "$COPIAS_GL/gamelist-$(date +%d-%m-%Y-%S%M%H).xml"
ls -1t "$COPIAS_GL"/gamelist-*.xml 2>/dev/null | tail -n +6 | while IFS= read -r f; do rm -f "$f"; done
python3 - "$AYUDA/gamelist.xml" <<'EOF'
import os, sys
import xml.etree.ElementTree as ET
ruta = sys.argv[1]
if os.path.exists(ruta):
    arbol = ET.parse(ruta); raiz = arbol.getroot()
else:
    raiz = ET.Element("gameList"); arbol = ET.ElementTree(raiz)
PORTS = [
    ("Tutoriales", "tutoriales",
     "Vídeos tutoriales de Arcades Retroal: controles, puesta en marcha, Wi-Fi, actualizaciones y más. Se reproducen directamente, sin navegador."),
    ("Avisos", "avisos", "Vídeos de avisos de Arcades Retroal. Se reproducen directamente, sin navegador."),
    ("Documentacion", "documentacion",
     "Manuales y guías de Arcades Retroal en PDF: se descargan desde internet cada vez que se abren (siempre la última versión, no se guardan) y se leen con el mando."),
    ("Asistencia Remota", "rustdesk",
     "Control remoto de esta Batocera con RustDesk: instala RustDesk, muestra el ID y la contraseña y permite regenerarlos."),
]
NOMBRES = {"Documentacion": "Documentación"}
for nombre, clave, desc in PORTS:
    datos = [
        ("name", NOMBRES.get(nombre, nombre)),
        ("desc", desc),
        ("image", "./images/%s.jpeg" % clave),
        ("thumbnail", "./images/%s-vertical.jpeg" % clave),
        ("boxart", "./images/%s-vertical.jpeg" % clave),
        ("marquee", "./images/%s-logo.png" % clave),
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
    print("Juego registrado:", path)
ET.indent(arbol, space="\t")
arbol.write(ruta, encoding="utf-8", xml_declaration=True)
EOF

if [ $ES_ACTIVO = 1 ] && [ -z "$RETROAL_SIN_RECARGA" ]; then
  paso "Recargando la lista de juegos de EmulationStation"
  curl -s -m 30 "$ES_API/reloadgames" >/dev/null || true
fi

paso "Instalación completada. Busca 'Tutoriales', 'Avisos', 'Documentación' y 'Asistencia Remota' en el sistema Ayuda (si no aparecen: Menú > Ajustes de juego > Actualizar listas de juegos)."

# Si se copió a /userdata/instalador-* (instalación manual), el instalador ya no hace falta: se elimina
# (con la ToolBox se descomprime en una carpeta temporal que la propia ToolBox borra).
case "$ORIGEN" in
  /userdata/instalador-*) cd / && rm -rf "$ORIGEN" && echo "Eliminada la carpeta $ORIGEN" ;;
esac

# EmulationStation reescribe es_settings.cfg al cerrarse y hay que reiniciarlo para que lea el
# sistema Ayuda modificado.
if [ $ES_ACTIVO = 1 ]; then
  echo
  echo "Para aplicar los cambios hay que reiniciar EmulationStation."
  RESP=s
  if [ -t 0 ]; then read -r -p "¿Reiniciar EmulationStation ahora? [S/n] " RESP; fi
  case "$RESP" in
    [nN]*) echo "Reinícialo más tarde desde Menú > Salir > Reiniciar EmulationStation." ;;
    *)
      RELEVO_DIR=/tmp/retroal-relevo.d
      mkdir -p "$RELEVO_DIR"
      {
        echo '#!/bin/bash'
        # ES puede reescribir batocera.conf al cerrarse y perder el servicio activado: se reactiva con ES ya parado
        echo 'batocera-services enable retroal_avisos </dev/null >/dev/null 2>&1 || true'
      } > "$RELEVO_DIR/ayuda.sh"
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
fi

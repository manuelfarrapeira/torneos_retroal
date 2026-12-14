#!/bin/bash
# Instala RustDesk (control remoto) en Batocera mediante Flatpak y lo deja arrancando con el sistema.
# Ejecutar desde EmulationStation (sistema Scripts) o desde un terminal: bash "- INSTALAR RUSTDESK - .sh"
# Requiere internet. Al terminar se muestran el ID y una contraseña permanente aleatoria (se guardan en
# /userdata/system/rustdesk-id.txt). El registro de la instalación queda en /userdata/system/rustdesk-instalacion.log
exec > >(tee /userdata/system/rustdesk-instalacion.log) 2>&1
export DISPLAY="${DISPLAY:-:0}"
APP=com.rustdesk.RustDesk
SERVICIO=/userdata/system/services/rustdesk

paso() { echo; echo "==> $*"; }

command -v flatpak >/dev/null 2>&1 || { echo "ERROR: este Batocera no tiene flatpak"; sleep 10; exit 1; }

paso "Comprobando el repositorio Flathub"
flatpak remotes 2>/dev/null | grep -qi flathub || flatpak remote-add --system --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo

paso "Instalando RustDesk (puede tardar unos minutos)"
flatpak info --system "$APP" >/dev/null 2>&1 || flatpak install -y --noninteractive --system flathub "$APP" || { echo "ERROR: no se pudo instalar RustDesk"; sleep 10; exit 1; }

paso "Creando el servicio para que arranque con Batocera"
mkdir -p "$(dirname "$SERVICIO")"
cat > "$SERVICIO" <<'EOF'
#!/bin/bash
# Servicio de Batocera: arranca RustDesk en segundo plano para poder conectarse en remoto.
case "$1" in
  start)
    export DISPLAY=:0
    (sleep 20; flatpak run com.rustdesk.RustDesk --server >/tmp/rustdesk.log 2>&1) &
    ;;
  stop)
    flatpak kill com.rustdesk.RustDesk 2>/dev/null
    ;;
esac
EOF
chmod 755 "$SERVICIO"
batocera-services enable rustdesk 2>/dev/null || echo "AVISO: actívalo en Menú > Ajustes del sistema > Servicios > rustdesk"

paso "Creando el script que muestra el ID: \"- RUSTDESK ID - .sh\" (en Scripts)"
cat > "/userdata/roms/scripts/- RUSTDESK ID - .sh" <<'EOF'
#!/bin/bash
# Muestra el ID de RustDesk de esta máquina (el que hay que escribir para conectarse en remoto).
ID="$(flatpak run com.rustdesk.RustDesk --get-id 2>/dev/null | tail -1)"
PASS="$(sed -n 's/^Contraseña: //p' /userdata/system/rustdesk-id.txt 2>/dev/null)"
echo
echo "=============================="
echo "  ID DE RUSTDESK: ${ID:-no disponible (¿está arrancado el servicio?)}"
echo "  CONTRASEÑA:     ${PASS:-no disponible}"
echo "=============================="
echo
echo "Pulsa una tecla para salir..."
read -r -n1 -t 120
EOF
chmod 755 "/userdata/roms/scripts/- RUSTDESK ID - .sh"

paso "Arrancando RustDesk"
flatpak kill "$APP" 2>/dev/null; sleep 2  # evita dos instancias si se ejecuta varias veces
batocera-services start rustdesk >/dev/null 2>&1 || bash "$SERVICIO" start
ID=""
for i in $(seq 1 40); do
  ID="$(flatpak run $APP --get-id 2>/dev/null | tail -1)"
  case "$ID" in ''|*[!0-9]*) ID="" ;; esac
  [ -n "$ID" ] && break
  sleep 2
done

paso "Fijando la contraseña permanente"
# El comando --password no funciona en la versión Flatpak, así que se escribe en la configuración con RustDesk parado
CFG="$(find /userdata/saves/flatpak/data/.var/app/$APP -name RustDesk.toml 2>/dev/null | head -1)"
PASS=""
if [ -n "$CFG" ]; then
  PASS="$(sed -n "s/^password = '\(.*\)'/\1/p" "$CFG" | head -1)"
  case "$PASS" in 00*) PASS="" ;; esac  # cifrada: no se puede leer
  if [ -z "$PASS" ] && grep -q "^password = ''" "$CFG"; then
    batocera-services stop rustdesk >/dev/null 2>&1
    flatpak kill "$APP" 2>/dev/null; sleep 3
    PASS="$(tr -dc 'A-HJ-NP-Za-km-z2-9' </dev/urandom | head -c 10)"
    cp "$CFG" "$CFG.bak"
    sed -i "s/^password = .*/password = '$PASS'/" "$CFG"
    batocera-services start rustdesk >/dev/null 2>&1 || bash "$SERVICIO" start
  fi
else
  echo "AVISO: no se encontró la configuración de RustDesk; la contraseña no se ha podido fijar."
fi
{ echo "ID: $ID"; echo "Contraseña: ${PASS:-no disponible, fíjala en RustDesk Ajustes Seguridad}"; } > /userdata/system/rustdesk-id.txt
echo
echo "=============================="
echo "  ID DE RUSTDESK: ${ID:-no disponible todavía}"
echo "  CONTRASEÑA:     ${PASS:-no disponible}"
echo "=============================="
echo "Más adelante puedes verlos ejecutando \"- RUSTDESK ID - .sh\" en Scripts (o en /userdata/system/rustdesk-id.txt)."
echo
echo "Instalación completada. Pulsa una tecla para salir..."
read -r -n1 -t 300

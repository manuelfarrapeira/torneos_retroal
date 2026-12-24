BATOCERA MANAGER - NUEVA PESTAÑA PARTIDAS

INSTALACIÓN
1. Haz una copia de seguridad de /userdata/system/retroal-batocera-manager.
2. Descomprime el contenido de este ZIP en /userdata/system/, conservando la carpeta retroal-batocera-manager.
3. Comprueba que se han sobrescrito server.py, config.py, web/index.html, web/style.css y web/js/app.js, y que se han añadido los nuevos archivos.
4. Reinicia el servicio desde el menú de Batocera o por SSH:
   /userdata/system/services/grabacion_pantalla stop
   /userdata/system/services/grabacion_pantalla start
5. Abre la web y recárgala completamente en el móvil (si hace falta, cierra y vuelve a abrir la pestaña).

ARCHIVOS NUEVOS
- api/games.py
- core/games.py
- core/images.py
- web/js/games.js

FUNCIONAMIENTO
- Los vídeos y resúmenes se guardan en /userdata/partidas.
- La captura original permanece en /userdata/screenshots.
- Los vídeos de partidas dejan de estar en /userdata/recordings y pasan a /userdata/partidas.
- La puntuación es obligatoria; la fase es opcional. Los resúmenes se generan como SVG autocontenido para no depender de Pillow ni de ImageMagick.
- El estado de una partida pendiente se conserva en game_session.json si se reinicia el servicio.

IMPORTANTE
Esta versión debe probarse primero con una partida corta. Si el comando batocera-screenshot no crea un archivo nuevo en /userdata/screenshots, o si batocera-record utiliza un formato/ruta distinto, el servidor mostrará un error sin borrar la captura original.

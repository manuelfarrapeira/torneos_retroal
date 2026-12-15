<?php
// API pública de solo lectura de una sección ($seccion la define cada info_*.php).
//   GET info_<seccion>.php                 -> [{id, titulo, resumen, version, batocera_desde, batocera_hasta, enlace}, ...]
//   GET info_<seccion>.php?descargar=<id>  -> descarga el fichero
// Solo se publican los elementos cuyo fichero existe en descargas/<seccion>.
require __DIR__ . '/common.php';

if (!isset($seccion) || !in_array($seccion, SECCIONES, true)) fail('Sección no válida');
if ($_SERVER['REQUEST_METHOD'] !== 'GET') fail('Método no permitido', 405);

$db = db();
$st = $db->prepare('SELECT id, titulo, resumen, fichero, version, bat_desde, bat_hasta FROM elementos WHERE seccion = ? AND activo = 1 ORDER BY orden, id');
$st->execute([$seccion]);
$filas = array_values(array_filter($st->fetchAll(), fn($f) => ficheroExiste($seccion, $f['fichero'])));

if (isset($_GET['descargar'])) {
    foreach ($filas as $f) {
        if ((string) $f['id'] === (string) $_GET['descargar']) {
            $real = resolverFichero($seccion, $f['fichero']);
            $ruta = carpetaDescargas($seccion) . DIRECTORY_SEPARATOR . $real;
            header_remove('Content-Type');
            header('Content-Type: application/octet-stream');
            header('Content-Disposition: attachment; filename="' . $real . '"');
            header('Content-Length: ' . filesize($ruta));
            readfile($ruta);
            exit;
        }
    }
    fail('Elemento no encontrado', 404);
}

$esquema = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http';
$base = $esquema . '://' . $_SERVER['HTTP_HOST'] . $_SERVER['SCRIPT_NAME'];

ok(array_map(fn($f) => [
    'id' => (string) $f['id'],
    'titulo' => $f['titulo'],
    'resumen' => htmlATexto($f['resumen']),
    'resumen_html' => esHtml($f['resumen']) ? sanitizarHtml($f['resumen']) : '',
    'version' => $f['version'],
    'batocera_desde' => $f['bat_desde'],
    'batocera_hasta' => $f['bat_hasta'],
    'enlace' => $base . '?descargar=' . $f['id'],
], $filas));

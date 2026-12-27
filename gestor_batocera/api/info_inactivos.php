<?php
// API de Retroal ToolBox para ports/scripts/servicios INACTIVOS (solo con contraseña).
//   POST info_inactivos.php {clave}  -> [{id, seccion, titulo, resumen, version, batocera_desde, batocera_hasta, enlace}, ...]
//   GET  info_inactivos.php?descargar=<id>&t=<firma>  -> descarga el fichero (la firma la entrega el listado)
// La contraseña solo existe aquí como hash bcrypt; la firma de descarga es un HMAC con ese hash como clave.
require __DIR__ . '/common.php';

const HASH_CLAVE = '$2y$10$pprWR7FNSQI08pK9qPeG2uT0wEjTKT95yCJbP5t8t31lBqDKF524W';

function firmaInactivo(int $id): string {
    return hash_hmac('sha256', 'inactivo|' . $id, HASH_CLAVE);
}

$db = db();
$sql = 'SELECT id, seccion, titulo, resumen, fichero, version, bat_desde, bat_hasta FROM elementos WHERE activo = 0 AND seccion IN (\'ports\',\'scripts\',\'servicios\') ORDER BY orden, id';

if ($_SERVER['REQUEST_METHOD'] === 'GET' && isset($_GET['descargar'])) {
    $id = (int) $_GET['descargar'];
    if (!hash_equals(firmaInactivo($id), (string) ($_GET['t'] ?? ''))) fail('No autorizado', 403);
    foreach ($db->query($sql)->fetchAll() as $f) {
        if ((int) $f['id'] !== $id || !ficheroExiste($f['seccion'], $f['fichero'])) continue;
        $real = resolverFichero($f['seccion'], $f['fichero']);
        $ruta = carpetaDescargas($f['seccion']) . DIRECTORY_SEPARATOR . $real;
        header_remove('Content-Type');
        header('Content-Type: application/octet-stream');
        header('Content-Disposition: attachment; filename="' . $real . '"');
        header('Content-Length: ' . filesize($ruta));
        readfile($ruta);
        exit;
    }
    fail('Elemento no encontrado', 404);
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') fail('Método no permitido', 405);
$clave = (string) (bodyJson()['clave'] ?? '');
if (!password_verify($clave, HASH_CLAVE)) {
    sleep(1);
    fail('Contraseña incorrecta', 403);
}

$esquema = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http';
$base = $esquema . '://' . $_SERVER['HTTP_HOST'] . $_SERVER['SCRIPT_NAME'];
$filas = array_values(array_filter($db->query($sql)->fetchAll(), fn($f) => ficheroExiste($f['seccion'], $f['fichero'])));

ok(array_map(fn($f) => [
    'id' => (string) $f['id'],
    'seccion' => $f['seccion'],
    'titulo' => $f['titulo'],
    'resumen' => htmlATexto($f['resumen']),
    'resumen_html' => esHtml($f['resumen']) ? sanitizarHtml($f['resumen']) : '',
    'version' => $f['version'],
    'batocera_desde' => $f['bat_desde'],
    'batocera_hasta' => $f['bat_hasta'],
    'enlace' => $base . '?descargar=' . $f['id'] . '&t=' . firmaInactivo((int) $f['id']),
], $filas));

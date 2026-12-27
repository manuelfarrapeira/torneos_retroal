<?php
// API pública de solo lectura con la documentación en PDF activa:
//   GET documentacion.php                -> [{id, titulo, fichero, tamano, fecha, url}, ...] (orden, id)
//   GET documentacion.php?descargar=<id> -> el PDF (solo si el documento está activo)
// "fecha" es la de modificación del PDF (timestamp Unix) y "tamano" son bytes: el port los usa para saber si debe volver a descargarlo.
require __DIR__ . '/common.php';

if ($_SERVER['REQUEST_METHOD'] !== 'GET') fail('Método no permitido', 405);

$dir = carpetaDocumentacion();
$filas = db()->query('SELECT id, titulo, fichero FROM documentacion WHERE activo = 1 ORDER BY orden, id')->fetchAll();
$existentes = [];
foreach ($filas as $f) {
    if (ficheroSeguro($f['fichero']) && is_file($dir . '/' . $f['fichero'])) $existentes[(int) $f['id']] = $f;
}

if (isset($_GET['descargar'])) {
    $d = $existentes[(int) $_GET['descargar']] ?? null;
    if ($d === null) fail('Documento no encontrado', 404);
    enviarPdf($dir . '/' . $d['fichero']);
}

$esquema = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http';
$base = $esquema . '://' . $_SERVER['HTTP_HOST'] . $_SERVER['SCRIPT_NAME'];
ok(array_map(fn($f) => [
    'id' => (int) $f['id'],
    'titulo' => $f['titulo'],
    'fichero' => $f['fichero'],
    'tamano' => filesize($dir . '/' . $f['fichero']),
    'fecha' => filemtime($dir . '/' . $f['fichero']),
    'url' => $base . '?descargar=' . $f['id'],
], array_values($existentes)));

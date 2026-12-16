<?php
// API pública de solo lectura con los avisos activos:
//   [{id, titulo, enlace, vigente}, ...]
// vigente: false sin fecha_aviso; si no, true cuando hoy < fecha_aviso + dias_vigencia
// (dias_vigencia vacío/null = 0). Hoy según Europe/Madrid.
require __DIR__ . '/common.php';

if ($_SERVER['REQUEST_METHOD'] !== 'GET') fail('Método no permitido', 405);

$hoy = new DateTimeImmutable('today', new DateTimeZone('Europe/Madrid'));
$filas = db()->query('SELECT id, titulo, enlace, fecha_aviso, dias_vigencia FROM avisos WHERE activo = 1 ORDER BY orden, id')->fetchAll();
$salida = [];
foreach ($filas as $f) {
    $vigente = false;
    $ini = $f['fecha_aviso'] !== '' ? DateTimeImmutable::createFromFormat('!Y-m-d', $f['fecha_aviso'], $hoy->getTimezone()) : false;
    if ($ini) $vigente = $hoy < $ini->modify('+' . (int) $f['dias_vigencia'] . ' days');
    $salida[] = ['id' => (int) $f['id'], 'titulo' => $f['titulo'], 'enlace' => $f['enlace'], 'vigente' => $vigente];
}
ok($salida);

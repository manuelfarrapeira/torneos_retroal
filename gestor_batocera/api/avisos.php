<?php
// API pública de solo lectura con los avisos activos:
//   GET avisos.php[?batocera=43] -> [{id, titulo, enlace, vigente, batocera_desde, batocera_hasta}, ...]
// vigente: false sin fecha_aviso; si no, true cuando hoy < fecha_aviso + dias_vigencia
// (dias_vigencia vacío/null = 0). Hoy según Europe/Madrid.
require __DIR__ . '/common.php';

if ($_SERVER['REQUEST_METHOD'] !== 'GET') fail('Método no permitido', 405);

$hoy = new DateTimeImmutable('today', new DateTimeZone('Europe/Madrid'));
$filas = db()->query('SELECT id, titulo, enlace, fecha_aviso, dias_vigencia, bat_desde, bat_hasta FROM avisos WHERE activo = 1 ORDER BY orden, id')->fetchAll();
// ?batocera=<versión mayor>: solo los avisos cuyo rango desde/hasta (ambos incluidos, vacío = sin límite) la contiene
$ver = isset($_GET['batocera']) && preg_match('/^\s*(\d{1,3})/', (string) $_GET['batocera'], $m) ? (int) $m[1] : null;
$salida = [];
foreach ($filas as $f) {
    if ($ver !== null
        && (($f['bat_desde'] !== '' && $ver < (int) $f['bat_desde']) || ($f['bat_hasta'] !== '' && $ver > (int) $f['bat_hasta']))) continue;
    $vigente = false;
    $ini = $f['fecha_aviso'] !== '' ? DateTimeImmutable::createFromFormat('!Y-m-d', $f['fecha_aviso'], $hoy->getTimezone()) : false;
    if ($ini) $vigente = $hoy < $ini->modify('+' . (int) $f['dias_vigencia'] . ' days');
    $salida[] = ['id' => (int) $f['id'], 'titulo' => $f['titulo'], 'enlace' => $f['enlace'], 'vigente' => $vigente,
                'batocera_desde' => $f['bat_desde'], 'batocera_hasta' => $f['bat_hasta']];
}
ok($salida);

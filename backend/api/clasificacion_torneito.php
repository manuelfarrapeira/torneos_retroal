<?php
// Clasificación general del Torneíto Retroal: puntos por jugador (1000 al 1º,
// 900 al 2º... 100 al 10º de cada juego) y el top10 de cada juego.

require __DIR__ . '/helpers.php';

const PUNTOS_POSICION = [1000, 900, 800, 700, 600, 500, 400, 300, 200, 100];

try {
    $db = getDb();

    $juegos = $db->query('SELECT id, nombre, logo FROM juegos')->fetchAll();

    $base = (!empty($_SERVER['HTTP_X_FORWARDED_PROTO']) ? $_SERVER['HTTP_X_FORWARDED_PROTO'] : ((!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http'))
        . '://' . ($_SERVER['HTTP_HOST'] ?? 'localhost')
        . rtrim(str_replace('\\', '/', dirname(dirname($_SERVER['SCRIPT_NAME'] ?? '/api/clasificacion_torneito.php'))), '/') . '/';

    $parametrosPorJuego = [];
    $nombres = [];
    $logos = [];
    foreach ($juegos as $j) {
        $nombres[(int) $j['id']] = $j['nombre'];
        $logos[(int) $j['id']] = $j['logo'] ? $base . ltrim($j['logo'], '/') : null;
        $pj = parametrosDelJuego($db, (int) $j['id']);
        if (!empty($pj)) $parametrosPorJuego[(int) $j['id']] = $pj;
    }

    if (empty($parametrosPorJuego)) {
        ok(['jugadores' => [], 'juegos' => []]);
    }

    $juegoIds = implode(',', array_keys($parametrosPorJuego));
    $filasTodas = $db->query("
        SELECT p.id, p.juego_id, p.usuario_id, p.fecha, p.creado_en, u.nombre AS usuario
        FROM puntuaciones p
        JOIN usuarios u ON u.id = p.usuario_id
        WHERE p.juego_id IN ($juegoIds) AND p.torneo_id IS NULL
    ")->fetchAll();

    $porPuntuacion = [];
    if (!empty($filasTodas)) {
        $ids = implode(',', array_map(fn($f) => (int) $f['id'], $filasTodas));
        foreach ($db->query("
            SELECT pv.puntuacion_id, pv.parametro_id, pa.nombre, pa.tipo, pv.valor_texto, pv.valor_num
            FROM puntuacion_valores pv
            JOIN parametros pa ON pa.id = pv.parametro_id
            WHERE pv.puntuacion_id IN ($ids)
        ")->fetchAll() as $v) {
            $porPuntuacion[$v['puntuacion_id']][$v['parametro_id']] = $v;
        }
    }

    $porJuego = [];
    foreach ($filasTodas as $f) {
        $f['valores'] = $porPuntuacion[$f['id']] ?? [];
        $porJuego[(int) $f['juego_id']][] = $f;
    }

    $puntos = [];
    $juegosOut = [];
    foreach ($parametrosPorJuego as $juegoId => $pj) {
        $filas = $porJuego[$juegoId] ?? [];
        if (empty($filas)) continue;
        $top10 = array_slice(ordenarPorRanking($filas, $pj), 0, 10);
        $posiciones = [];
        foreach ($top10 as $i => $f) {
            $puntos[$f['usuario']] = ($puntos[$f['usuario']] ?? 0) + PUNTOS_POSICION[$i];
            $posiciones[] = [
                'posicion' => $i + 1,
                'usuario' => $f['usuario'],
                'puntos' => PUNTOS_POSICION[$i],
                'fecha' => $f['fecha'],
                'valores' => array_values(array_map(fn($v) => [
                    'parametro' => $v['nombre'],
                    'tipo' => $v['tipo'],
                    'valor' => $v['valor_texto'],
                    'valor_num' => $v['valor_num'] !== null ? (float) $v['valor_num'] : null,
                ], $f['valores'])),
            ];
        }
        $juegosOut[] = ['juego_id' => $juegoId, 'juego' => $nombres[$juegoId] ?? null, 'logo' => $logos[$juegoId] ?? null, 'top10' => $posiciones];
    }

    $jugadores = [];
    foreach ($puntos as $nombre => $p) {
        if ($p > 0) $jugadores[] = ['nombre' => (string) $nombre, 'puntos' => $p];
    }
    usort($jugadores, fn($a, $b) => $b['puntos'] <=> $a['puntos'] ?: strcasecmp($a['nombre'], $b['nombre']));
    foreach ($jugadores as $i => &$j) $j['posicion'] = $i + 1;
    unset($j);

    usort($juegosOut, fn($a, $b) => strcasecmp((string) $a['juego'], (string) $b['juego']));

    ok(['jugadores' => $jugadores, 'juegos' => $juegosOut]);
} catch (Throwable $e) {
    fail(500, 'Error del servidor: ' . $e->getMessage());
}

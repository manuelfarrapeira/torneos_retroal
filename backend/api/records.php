<?php
// Últimos récords: 20 del Torneíto Retroal (clasificación general), 10 de cada
// reto mensual y 10 del último juego de cada supertorneo.

require __DIR__ . '/helpers.php';

function ultimosRecords(PDO $db, ?int $torneoId, ?int $juegoId, int $limite): array {
    $where = $torneoId === null ? 'p.torneo_id IS NULL' : 'p.torneo_id = :t';
    if ($juegoId !== null) $where .= ' AND p.juego_id = :j';
    $stmt = $db->prepare("
        SELECT p.id, p.juego_id, p.fecha, p.creado_en, u.nombre AS usuario, j.nombre AS juego
        FROM puntuaciones p
        JOIN usuarios u ON u.id = p.usuario_id
        JOIN juegos j ON j.id = p.juego_id
        WHERE $where
        ORDER BY p.fecha DESC, p.creado_en DESC, p.id DESC
        LIMIT $limite
    ");
    if ($torneoId !== null) $stmt->bindValue(':t', $torneoId, PDO::PARAM_INT);
    if ($juegoId !== null) $stmt->bindValue(':j', $juegoId, PDO::PARAM_INT);
    $stmt->execute();
    $filas = $stmt->fetchAll();
    if (!$filas) return [];

    $ids = implode(',', array_map(fn($f) => (int) $f['id'], $filas));
    $vals = [];
    foreach ($db->query("
        SELECT pv.puntuacion_id, pa.nombre, pa.tipo, pv.valor_texto, pv.valor_num
        FROM puntuacion_valores pv
        JOIN parametros pa ON pa.id = pv.parametro_id
        WHERE pv.puntuacion_id IN ($ids)
        ORDER BY pv.id ASC
    ")->fetchAll() as $v) {
        $vals[$v['puntuacion_id']][] = [
            'parametro' => $v['nombre'],
            'tipo' => $v['tipo'],
            'valor' => $v['valor_texto'],
            'valor_num' => $v['valor_num'] !== null ? (float) $v['valor_num'] : null,
        ];
    }

    return array_map(fn($f) => [
        'id' => (int) $f['id'],
        'juego_id' => (int) $f['juego_id'],
        'juego' => $f['juego'],
        'usuario' => $f['usuario'],
        'fecha' => $f['fecha'],
        'valores' => $vals[$f['id']] ?? [],
    ], $filas);
}

try {
    $db = getDb();

    $resultado = [
        'torneito' => ultimosRecords($db, null, null, 30),
        'retos' => [],
        'supertorneos' => [],
    ];

    $retos = $db->query("SELECT id, nombre, mes, anio FROM torneos WHERE tipo = 'mensual' ORDER BY anio DESC, mes DESC, id DESC")->fetchAll();
    foreach ($retos as $reto) {
        $resultado['retos'][] = [
            'id' => (int) $reto['id'],
            'nombre' => $reto['nombre'],
            'mes' => $reto['mes'] !== null ? (int) $reto['mes'] : null,
            'anio' => $reto['anio'] !== null ? (int) $reto['anio'] : null,
            'records' => ultimosRecords($db, (int) $reto['id'], null, 10),
        ];
    }

    $supers = $db->query("SELECT id, nombre FROM torneos WHERE tipo = 'super' ORDER BY id ASC")->fetchAll();
    $stmtJuego = $db->prepare('
        SELECT j.id, j.nombre FROM torneo_juegos tj
        JOIN juegos j ON j.id = tj.juego_id
        WHERE tj.torneo_id = :t
        ORDER BY tj.orden DESC, tj.id DESC
        LIMIT 1
    ');
    foreach ($supers as $s) {
        $stmtJuego->execute([':t' => $s['id']]);
        $juego = $stmtJuego->fetch();
        $resultado['supertorneos'][] = [
            'id' => (int) $s['id'],
            'nombre' => $s['nombre'],
            'juego' => $juego ? ['id' => (int) $juego['id'], 'nombre' => $juego['nombre']] : null,
            'records' => $juego ? ultimosRecords($db, (int) $s['id'], (int) $juego['id'], 10) : [],
        ];
    }

    // Primero los supertorneos con récords más recientes; los que no tienen, al final.
    usort($resultado['supertorneos'], function ($a, $b) {
        $fa = $a['records'][0]['fecha'] ?? '';
        $fb = $b['records'][0]['fecha'] ?? '';
        return strcmp($fb, $fa) ?: $b['id'] <=> $a['id'];
    });

    // Juegos únicos que aparecen en los récords, con el enlace a su logo.
    $juegoIds = [];
    $recoger = function (array $records) use (&$juegoIds) {
        foreach ($records as $r) $juegoIds[$r['juego_id']] = true;
    };
    $recoger($resultado['torneito']);
    foreach ($resultado['retos'] as $r) $recoger($r['records']);
    foreach ($resultado['supertorneos'] as $s) $recoger($s['records']);

    $base = (!empty($_SERVER['HTTP_X_FORWARDED_PROTO']) ? $_SERVER['HTTP_X_FORWARDED_PROTO'] : ((!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http'))
        . '://' . ($_SERVER['HTTP_HOST'] ?? 'localhost')
        . rtrim(str_replace('\\', '/', dirname(dirname($_SERVER['SCRIPT_NAME'] ?? '/api/records.php'))), '/') . '/';

    $resultado['juegos'] = [];
    if ($juegoIds) {
        $lista = implode(',', array_map('intval', array_keys($juegoIds)));
        foreach ($db->query("SELECT id, nombre, logo FROM juegos WHERE id IN ($lista) ORDER BY nombre COLLATE NOCASE")->fetchAll() as $j) {
            $resultado['juegos'][] = [
                'id' => (int) $j['id'],
                'nombre' => $j['nombre'],
                'logo' => $j['logo'] ? $base . ltrim($j['logo'], '/') : null,
            ];
        }
    }

    ok($resultado);
} catch (Throwable $e) {
    fail('Error del servidor: ' . $e->getMessage(), 500);
}

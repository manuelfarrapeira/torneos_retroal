<?php
// Retos mensuales para el port "Últimos records": por cada reto, su nombre, la
// imagen (logo del juego o carátula del reto) y el top10 de cada uno de sus juegos.

require __DIR__ . '/helpers.php';

try {
    $db = getDb();

    $base = (!empty($_SERVER['HTTP_X_FORWARDED_PROTO']) ? $_SERVER['HTTP_X_FORWARDED_PROTO'] : ((!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http'))
        . '://' . ($_SERVER['HTTP_HOST'] ?? 'localhost')
        . rtrim(str_replace('\\', '/', dirname(dirname($_SERVER['SCRIPT_NAME'] ?? '/api/records_retos.php'))), '/') . '/';
    $url = fn(?string $ruta) => $ruta ? $base . ltrim($ruta, '/') : null;

    $retos = $db->query("SELECT id, nombre, mes, anio, caratula_reto FROM torneos WHERE tipo = 'mensual' ORDER BY anio DESC, mes DESC, id DESC")->fetchAll();

    $stmtJuegos = $db->prepare('
        SELECT j.id, j.nombre, j.logo
        FROM torneo_juegos tj
        JOIN juegos j ON j.id = tj.juego_id
        WHERE tj.torneo_id = :t
        ORDER BY tj.orden ASC, tj.id ASC
    ');
    $stmtPunt = $db->prepare('
        SELECT p.id, p.fecha, p.creado_en, u.nombre AS usuario
        FROM puntuaciones p
        JOIN usuarios u ON u.id = p.usuario_id
        WHERE p.torneo_id = :t AND p.juego_id = :j
    ');
    $stmtVal = $db->prepare('
        SELECT pv.puntuacion_id, pv.parametro_id, pa.nombre, pa.tipo, pv.valor_texto, pv.valor_num
        FROM puntuacion_valores pv
        JOIN parametros pa ON pa.id = pv.parametro_id
        WHERE pv.puntuacion_id IN (SELECT id FROM puntuaciones WHERE torneo_id = :t AND juego_id = :j)
    ');

    $salida = [];
    foreach ($retos as $r) {
        $stmtJuegos->execute([':t' => $r['id']]);
        $juegosOut = [];

        foreach ($stmtJuegos->fetchAll() as $j) {
            $juegoId = (int) $j['id'];
            $stmtPunt->execute([':t' => $r['id'], ':j' => $juegoId]);
            $filas = $stmtPunt->fetchAll();

            $valores = [];
            if ($filas) {
                $stmtVal->execute([':t' => $r['id'], ':j' => $juegoId]);
                foreach ($stmtVal->fetchAll() as $v) {
                    $valores[$v['puntuacion_id']][$v['parametro_id']] = $v;
                }
            }
            foreach ($filas as &$f) $f['valores'] = $valores[$f['id']] ?? [];
            unset($f);

            $top = [];
            foreach (array_slice(ordenarPorRanking($filas, parametrosDelJuego($db, $juegoId)), 0, 10) as $i => $f) {
                $top[] = [
                    'posicion' => $i + 1,
                    'usuario' => $f['usuario'],
                    'fecha' => $f['fecha'],
                    'valores' => array_values(array_map(fn($v) => [
                        'parametro' => $v['nombre'],
                        'tipo' => $v['tipo'],
                        'valor' => $v['valor_texto'],
                        'valor_num' => $v['valor_num'] !== null ? (float) $v['valor_num'] : null,
                    ], $f['valores'])),
                ];
            }

            $juegosOut[] = ['id' => $juegoId, 'nombre' => $j['nombre'], 'logo' => $url($j['logo']), 'top10' => $top];
        }

        $salida[] = [
            'id' => (int) $r['id'],
            'nombre' => $r['nombre'],
            'logo' => $juegosOut ? ($juegosOut[0]['logo'] ?? $url($r['caratula_reto'])) : $url($r['caratula_reto']),
            'juegos' => $juegosOut,
        ];
    }

    ok(['retos' => $salida]);
} catch (Throwable $e) {
    fail('Error del servidor: ' . $e->getMessage(), 500);
}

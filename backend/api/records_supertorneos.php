<?php
// Supertorneos para el port "Últimos records": por cada supertorneo, su logo,
// la clasificación general (10 puntos al 1º ... 1 punto al 10º de cada juego,
// igual que la web) y el top10 de cada uno de sus juegos.

require __DIR__ . '/helpers.php';

const PUNTOS_SUPER = [10, 9, 8, 7, 6, 5, 4, 3, 2, 1];

function urlPublica(string $base, ?string $ruta): ?string {
    return $ruta ? $base . ltrim($ruta, '/') : null;
}

try {
    $db = getDb();

    $base = (!empty($_SERVER['HTTP_X_FORWARDED_PROTO']) ? $_SERVER['HTTP_X_FORWARDED_PROTO'] : ((!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off') ? 'https' : 'http'))
        . '://' . ($_SERVER['HTTP_HOST'] ?? 'localhost')
        . rtrim(str_replace('\\', '/', dirname(dirname($_SERVER['SCRIPT_NAME'] ?? '/api/records_supertorneos.php'))), '/') . '/';

    $supers = $db->query("SELECT id, nombre, logo, caratula_reto FROM torneos WHERE tipo = 'super' ORDER BY id ASC")->fetchAll();

    $stmtJuegos = $db->prepare('
        SELECT j.id, j.nombre, j.logo
        FROM torneo_juegos tj
        JOIN juegos j ON j.id = tj.juego_id
        WHERE tj.torneo_id = :t
        ORDER BY tj.orden DESC, tj.id DESC
    ');
    $stmtPunt = $db->prepare('
        SELECT p.id, p.usuario_id, p.fecha, p.creado_en, u.nombre AS usuario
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
    foreach ($supers as $s) {
        $stmtJuegos->execute([':t' => $s['id']]);
        $juegosOut = [];
        $usuarios = [];
        $ultima = '';

        foreach ($stmtJuegos->fetchAll() as $j) {
            $juegoId = (int) $j['id'];
            $stmtPunt->execute([':t' => $s['id'], ':j' => $juegoId]);
            $filas = $stmtPunt->fetchAll();

            $valores = [];
            if ($filas) {
                $stmtVal->execute([':t' => $s['id'], ':j' => $juegoId]);
                foreach ($stmtVal->fetchAll() as $v) {
                    $valores[$v['puntuacion_id']][$v['parametro_id']] = $v;
                }
            }
            foreach ($filas as &$f) $f['valores'] = $valores[$f['id']] ?? [];
            unset($f);

            $filas = ordenarPorRanking($filas, parametrosDelJuego($db, $juegoId));

            $top = [];
            foreach ($filas as $i => $f) {
                if ($i < count(PUNTOS_SUPER)) {
                    $uid = (int) $f['usuario_id'];
                    $usuarios[$uid] ??= ['usuario' => $f['usuario'], 'puntos' => 0, 'juegos' => 0];
                    $usuarios[$uid]['puntos'] += PUNTOS_SUPER[$i];
                    $usuarios[$uid]['juegos']++;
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
                if (strcmp((string) $f['fecha'], $ultima) > 0) $ultima = (string) $f['fecha'];
            }

            $juegosOut[] = [
                'id' => $juegoId,
                'nombre' => $j['nombre'],
                'logo' => urlPublica($base, $j['logo']),
                'top10' => $top,
            ];
        }

        $clasificacion = array_values($usuarios);
        usort($clasificacion, fn($a, $b) => $b['puntos'] <=> $a['puntos'] ?: strcasecmp($a['usuario'], $b['usuario']));
        foreach ($clasificacion as $i => &$c) $c['posicion'] = $i + 1;
        unset($c);

        $salida[] = [
            'id' => (int) $s['id'],
            'nombre' => $s['nombre'],
            'logo' => urlPublica($base, $s['logo'] ?: $s['caratula_reto']),
            'ultima_fecha' => $ultima ?: null,
            'clasificacion' => $clasificacion,
            'juegos' => $juegosOut,
        ];
    }

    // Primero los supertorneos con actividad más reciente.
    usort($salida, fn($a, $b) => strcmp((string) $b['ultima_fecha'], (string) $a['ultima_fecha']) ?: $b['id'] <=> $a['id']);

    ok(['supertorneos' => $salida]);
} catch (Throwable $e) {
    fail('Error del servidor: ' . $e->getMessage(), 500);
}

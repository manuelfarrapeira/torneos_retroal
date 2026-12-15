<?php
// HTML sencillo para las descripciones: se admite una lista cerrada de etiquetas y, como único atributo,
// el color. Todo lo demás (scripts, eventos, enlaces, estilos...) se elimina al guardar y al publicar.

const HTML_ETIQUETAS = ['p', 'br', 'b', 'strong', 'i', 'em', 'u', 's', 'h1', 'h2', 'h3', 'h4', 'ul', 'ol', 'li', 'span', 'font', 'div', 'hr'];
const HTML_SIN_CIERRE = ['br', 'hr'];

// ¿Contiene etiquetas HTML? (si no, es texto plano de las descripciones antiguas)
function esHtml(string $s): bool {
    return preg_match('/<\/?[a-zA-Z][^>]*>/', $s) === 1;
}

function colorCssSeguro(string $c): ?string {
    $c = trim($c);
    if (preg_match('/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/', $c)
        || preg_match('/^[a-zA-Z]{3,20}$/', $c)
        || preg_match('/^rgb\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*\)$/', $c)) {
        return $c;
    }
    return null;
}

function colorDeEtiqueta(string $attrs): ?string {
    if (preg_match('/\bstyle\s*=\s*(?:"([^"]*)"|\'([^\']*)\')/i', $attrs, $m)) {
        $css = $m[1] !== '' ? $m[1] : ($m[2] ?? '');
        if (preg_match('/(?:^|;)\s*color\s*:\s*([^;]+)/i', $css, $c)) return colorCssSeguro($c[1]);
    }
    if (preg_match('/\bcolor\s*=\s*(?:"([^"]*)"|\'([^\']*)\')/i', $attrs, $m)) {
        return colorCssSeguro($m[1] !== '' ? $m[1] : ($m[2] ?? ''));
    }
    return null;
}

// Devuelve el HTML limpio: solo etiquetas permitidas y, como mucho, style="color:..."; el texto se escapa.
function sanitizarHtml(string $h): string {
    $partes = preg_split('/(<[^<>]*>)/', $h, -1, PREG_SPLIT_DELIM_CAPTURE);
    $out = '';
    foreach ($partes as $i => $p) {
        if ($i % 2 === 0) {
            $out .= htmlspecialchars($p, ENT_NOQUOTES | ENT_SUBSTITUTE, 'UTF-8', false);
            continue;
        }
        if (!preg_match('/^<(\/?)\s*([a-zA-Z0-9]+)([^>]*)>$/', $p, $m)) continue;
        $tag = strtolower($m[2]);
        if (!in_array($tag, HTML_ETIQUETAS, true)) continue;
        if ($tag === 'font') $tag = 'span';
        if ($m[1] === '/') {
            if (!in_array($tag, HTML_SIN_CIERRE, true)) $out .= "</$tag>";
            continue;
        }
        $color = in_array($tag, HTML_SIN_CIERRE, true) ? null : colorDeEtiqueta($m[3]);
        $out .= '<' . $tag . ($color !== null ? ' style="color:' . htmlspecialchars($color, ENT_QUOTES) . '"' : '') . '>';
    }
    return trim($out);
}

// Versión en texto plano (para clientes antiguos que no interpretan HTML).
function htmlATexto(string $h): string {
    if (!esHtml($h)) return $h;
    $h = preg_replace('/<li[^>]*>/i', '• ', $h);
    $h = preg_replace('/<\/(p|div|h[1-4]|li|ul|ol)>|<br\s*\/?>|<hr\s*\/?>/i', "\n", $h);
    $t = html_entity_decode(strip_tags($h), ENT_QUOTES | ENT_HTML5, 'UTF-8');
    return trim(preg_replace("/\n{3,}/", "\n\n", str_replace("\r", '', $t)));
}

// HTML seguro para mostrar una descripción en el panel (texto plano: se escapa y se respetan los saltos de línea).
function resumenParaVista(string $s): string {
    return esHtml($s) ? sanitizarHtml($s) : nl2br(htmlspecialchars($s, ENT_QUOTES, 'UTF-8'));
}

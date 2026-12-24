import base64
import html
import mimetypes
from pathlib import Path


def create_summary_image(screenshot, destination, game, player, score="", phase="", details=""):
    """Create a self-contained SVG summary (no third-party Python dependency required)."""
    screenshot = Path(screenshot)
    destination = Path(destination).with_suffix(".svg")
    mime = mimetypes.guess_type(screenshot.name)[0] or "image/png"
    encoded = base64.b64encode(screenshot.read_bytes()).decode("ascii")
    game_text = html.escape(str(game))
    player_text = html.escape(str(player))
    score_text = html.escape(str(score) if score else "—")
    phase_text = html.escape(str(phase) if phase else "—")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1200" height="900" viewBox="0 0 1200 900">
<rect width="1200" height="900" fill="#111827"/>
<rect x="32" y="32" width="1136" height="636" rx="18" fill="#080d16" stroke="#374151" stroke-width="2"/>
<image x="48" y="48" width="1104" height="604" preserveAspectRatio="xMidYMid meet" href="data:{mime};base64,{encoded}"/>
<text x="600" y="730" text-anchor="middle" fill="#f9fafb" font-family="Arial, sans-serif" font-size="44" font-weight="bold">{game_text}</text>
<line x1="64" y1="758" x2="1136" y2="758" stroke="#374151" stroke-width="2"/>
<g font-family="Arial, sans-serif" font-size="28">
<text x="80" y="815" fill="#9ca3af">Jugador</text><text x="1120" y="815" text-anchor="end" fill="#f9fafb" font-weight="bold">{player_text}</text>
<text x="80" y="860" fill="#9ca3af">Puntuación</text><text x="1120" y="860" text-anchor="end" fill="#f9fafb" font-weight="bold">{score_text}</text>
</g>
{f'<text x="600" y="890" text-anchor="middle" fill="#9ca3af" font-family="Arial, sans-serif" font-size="18">{html.escape(str(details))}</text>' if details else (f'<text x="600" y="890" text-anchor="middle" fill="#9ca3af" font-family="Arial, sans-serif" font-size="18">Fase: {phase_text}</text>' if phase else '')}
</svg>"""
    destination.write_text(svg, encoding="utf-8")
    return destination.name

"""Generate static Quant Terminal SVG assets (hero + footer) in dark and light themes."""
from __future__ import annotations

from theme import THEMES, esc, svg_doc, write_asset

W = 840


def hero_svg(t: dict[str, str]) -> str:
    """Render the Quant Terminal hero banner."""
    h = 196
    css = (
        ".pulse{animation:pulse 2.2s ease-in-out infinite}"
        "@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}"
    )
    defs = (
        f'<pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse">'
        f'<path d="M 28 0 L 0 0 0 28" fill="none" stroke="{t["line"]}" stroke-width="0.7" opacity="0.55"/>'
        f"</pattern>"
        f'<radialGradient id="glow" cx="85%" cy="28%" r="55%">'
        f'<stop offset="0%" stop-color="{t["cyan"]}" stop-opacity="0.18"/>'
        f'<stop offset="100%" stop-color="{t["cyan"]}" stop-opacity="0"/>'
        f"</radialGradient>"
        f'<clipPath id="clip"><rect width="{W}" height="{h}" rx="14"/></clipPath>'
    )
    parts = [
        f'<g clip-path="url(#clip)">',
        f'<rect width="{W}" height="{h}" fill="{t["card"]}"/>',
        f'<rect width="{W}" height="{h}" fill="url(#grid)"/>',
        f'<rect width="{W}" height="{h}" fill="url(#glow)"/>',
        # Terminal window bar
        f'<rect x="0" y="0" width="{W}" height="34" fill="{t["chrome"]}"/>',
        f'<line x1="0" y1="34" x2="{W}" y2="34" stroke="{t["line"]}"/>',
        '<circle cx="20" cy="17" r="5" fill="#EF4444"/>',
        '<circle cx="38" cy="17" r="5" fill="#F59E0B"/>',
        '<circle cx="56" cy="17" r="5" fill="#10B981"/>',
        f'<text class="m" x="78" y="21" font-size="12" fill="{t["muted"]}">'
        'pranshup04@vjti-mumbai:~/open-source — zsh</text>',
        # Status pill on top-right of chrome
        f'<rect x="{W - 226}" y="7" width="212" height="20" rx="10" '
        f'fill="{t["mint"]}" fill-opacity="0.12" stroke="{t["mint"]}" stroke-opacity="0.55"/>',
        f'<circle class="pulse" cx="{W - 213}" cy="17" r="3.5" fill="{t["mint"]}"/>',
        f'<text class="m" x="{W - 203}" y="21" font-size="10.5" font-weight="600" fill="{t["mint"]}">'
        'OPEN TO SWE &amp; SYSTEMS</text>',
        # Hero body
        f'<text class="s" x="30" y="88" font-size="38" font-weight="700" fill="{t["text"]}">'
        'Pranshu Pandey</text>',
        f'<text class="m" x="30" y="122" font-size="13.5" font-weight="600" fill="{t["mint"]}">'
        '$ role="Systems &amp; Distributed Backend Engineer"  campus="B.Tech IT @ VJTI Mumbai"</text>',
        f'<text class="s" x="30" y="152" font-size="13.5" fill="{t["muted"]}">'
        'C++17 Order Matching Engines  ·  FastAPI &amp; ZeroMQ Pipelines  ·  Open-Source Contributor</text>',
        f'<text class="m" x="30" y="177" font-size="11.5" fill="{t["cyan"]}">'
        'TradeVerse  ·  StreamQuant  ·  BlueByte AI  ·  Open Library  ·  PEcAn  ·  JSON Schema</text>',
        "</g>",
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{h - 1}" rx="14" '
        f'fill="none" stroke="{t["line"]}"/>',
    ]
    return svg_doc(W, h, "".join(parts), "Pranshu Pandey — Quant Terminal Hero", css=css, defs=defs)


def footer_svg(t: dict[str, str]) -> str:
    """Render the Quant Terminal exit footer."""
    h = 54
    parts = [
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{h - 1}" rx="12" '
        f'fill="{t["card"]}" stroke="{t["line"]}"/>',
        f'<circle cx="24" cy="27" r="4" fill="{t["mint"]}"/>',
        f'<text class="m" x="38" y="31" font-size="12.5" fill="{t["text"]}">'
        'pranshup04@vjti-mumbai:~$ <tspan fill="' + t["mint"] + '">exit 0</tspan></text>',
        f'<text class="m" x="{W - 22}" y="31" font-size="11.5" fill="{t["muted"]}" text-anchor="end">'
        'Systems  ·  Quant  ·  Open Source</text>',
    ]
    return svg_doc(W, h, "".join(parts), esc("process exited with code 0"))


def main() -> None:
    for name, theme in THEMES.items():
        write_asset("hero.svg", name, hero_svg(theme))
        write_asset("footer.svg", name, footer_svg(theme))
    print("Generated static hero.svg and footer.svg for dark + light themes.")


if __name__ == "__main__":
    main()

"""Shared Quant Terminal theme tokens and SVG primitives (pure Python stdlib)."""
from __future__ import annotations

import html
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(ROOT, "assets")

MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
SANS = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

THEMES = {
    "dark": {
        "bg": "#0B1215",
        "chrome": "#111C22",
        "card": "#0F171B",
        "card2": "#162127",
        "line": "#1F2E36",
        "text": "#E6EDF3",
        "muted": "#8B949E",
        "faint": "#4B5963",
        "mint": "#00F090",
        "cyan": "#38BDF8",
        "amber": "#F59E0B",
        "violet": "#A371F7",
    },
    "light": {
        "bg": "#F8FAFC",
        "chrome": "#E2E8F0",
        "card": "#FFFFFF",
        "card2": "#F1F5F9",
        "line": "#CBD5E1",
        "text": "#0F172A",
        "muted": "#475569",
        "faint": "#94A3B8",
        "mint": "#059669",
        "cyan": "#0284C7",
        "amber": "#D97706",
        "violet": "#7C3AED",
    },
}

BASE_CSS = (
    f".m{{font-family:{MONO}}}"
    f".s{{font-family:{SANS}}}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
)


def esc(value: object) -> str:
    """HTML-escape text for safe SVG attribute and node interpolation."""
    return html.escape(str(value), quote=True)


def approx_width(text: str, font_size: float, mono: bool = True) -> float:
    """Estimate rendered text width in px without external font libraries."""
    factor = 0.61 if mono else 0.54
    return len(text) * font_size * factor


def card(w: int, h: int, t: dict[str, str], rx: int = 14, sw: float = 1.0) -> str:
    """Return a rounded SVG background card rect."""
    return (
        f'<rect x="{sw / 2}" y="{sw / 2}" width="{w - sw}" height="{h - sw}" rx="{rx}" '
        f'fill="{t["card"]}" stroke="{t["line"]}" stroke-width="{sw}"/>'
    )


def svg_doc(w: int, h: int, body: str, title: str, css: str = "", defs: str = "") -> str:
    """Wrap SVG elements in an accessible, responsive SVG document."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">'
        f"<title>{esc(title)}</title>"
        f"<defs><style>{BASE_CSS}{css}</style>{defs}</defs>"
        f"{body}</svg>"
    )


def write_asset(filename: str, theme: str, content: str) -> str:
    """Write SVG asset only when changed to avoid noisy git commits."""
    folder = os.path.join(ASSETS, theme)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, filename)
    existing = open(path, encoding="utf-8").read() if os.path.exists(path) else None
    if existing != content:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
    return path

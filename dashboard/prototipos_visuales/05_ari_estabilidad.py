#!/usr/bin/env python3
"""Render the compact ARI triangle from corrected temporal results."""

from __future__ import annotations

import html
import subprocess
from pathlib import Path

import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
ASSETS = OUT / "assets"
RESULTS = ROOT / "reports/clustering/estabilidad_temporal_corregida"

INK = "#153B59"
MUTED = "#536579"
WHITE = "#FFFFFF"
BLUE_DARK = (24, 72, 125)
BLUE_STOPS = [
    (0.0, (239, 246, 255)),
    (0.35, (147, 197, 232)),
    (0.7, (59, 130, 190)),
    (1.0, BLUE_DARK),
]

PRE = "Prepandemia (2009–2019)"
PAN = "Pandemia (2020–2021)"
POST = "Pospandemia (2022–2024)"
EXPECTED = {
    (PAN, PRE): 0.033,
    (POST, PRE): 0.246,
    (POST, PAN): 0.213,
}
WIDTH, HEIGHT = 1650, 850


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def cell_color(value: float) -> str:
    """Fixed 0–1 blue scale, matching the heatmap's sequential blue ramp."""
    value = max(0.0, min(1.0, value))
    for i in range(len(BLUE_STOPS) - 1):
        x0, c0 = BLUE_STOPS[i]
        x1, c1 = BLUE_STOPS[i + 1]
        if value <= x1:
            fraction = (value - x0) / (x1 - x0)
            rgb = tuple(round(a + fraction * (b - a)) for a, b in zip(c0, c1))
            return "#%02X%02X%02X" % rgb
    return "#%02X%02X%02X" % BLUE_DARK


def load_and_validate() -> dict[tuple[str, str], float]:
    source = RESULTS / "ari_estabilidad_temporal.csv"
    ari = pd.read_csv(source)
    temporal = ari[ari["version"].eq("COVID-19 incluido")].copy()
    observed = {(r.periodo_a, r.periodo_b): float(r.ARI) for r in temporal.itertuples()}
    expected_pairs = {
        (PRE, PAN): 0.033,
        (PAN, POST): 0.213,
        (PRE, POST): 0.246,
    }
    if len(temporal) != 3 or set(observed) != set(expected_pairs):
        raise ValueError("Las comparaciones ARI no corresponden a los tres períodos corregidos.")
    for pair, expected in expected_pairs.items():
        if round(observed[pair], 3) != expected:
            raise ValueError(f"ARI inesperado para {pair}: {observed[pair]:.6f}; esperado {expected:.3f}.")
    return {
        (PAN, PRE): observed[(PRE, PAN)],
        (POST, PRE): observed[(PRE, POST)],
        (POST, PAN): observed[(PAN, POST)],
    }


def build_svg(values: dict[tuple[str, str], float]) -> str:
    # The only three cells are the lower triangle of the pairwise matrix.
    # No diagonal or empty cell is drawn.
    left, row_label_w, cell_w, cell_h = 35, 320, 510, 175
    grid_x = left + row_label_w
    header_y = 205
    row_1_y = 270
    row_2_y = 455

    cells = [
        (grid_x, row_1_y, values[(PAN, PRE)], "Prepandemia frente a pandemia"),
        (grid_x, row_2_y, values[(POST, PRE)], "Prepandemia frente a pospandemia"),
        (grid_x + cell_w, row_2_y, values[(POST, PAN)], "Pandemia frente a pospandemia"),
    ]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="11in" height="5.67in" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="ari-title ari-desc">',
        '<title id="ari-title">Estabilidad temporal de los agrupamientos</title>',
        '<desc id="ari-desc">Matriz triangular de similitud ARI. Pandemia frente a prepandemia: 0.033. Pospandemia frente a prepandemia: 0.246. Pospandemia frente a pandemia: 0.213.</desc>',
        '<rect width="100%" height="100%" fill="#FFFFFF"/>',
        f'<g font-family="Inter, Avenir Next, Arial, sans-serif" fill="{INK}">',
        '<text x="35" y="75" font-size="66" font-weight="700">Estabilidad temporal de los agrupamientos</text>',
        f'<text x="37" y="128" font-size="37" font-weight="400" fill="{MUTED}">Índice de Rand ajustado (ARI).</text>',
    ]

    # Column headers; wrapped years retain legibility without a tall header.
    header_centers = [grid_x + cell_w / 2, grid_x + cell_w + cell_w / 2]
    headers = [("Prepandemia", "2009–2019"), ("Pandemia", "2020–2021")]
    for x, (period_name, years) in zip(header_centers, headers):
        parts.append(f'<text x="{x}" y="{header_y}" text-anchor="middle" font-size="39" font-weight="600">{period_name}</text>')
        parts.append(f'<text x="{x}" y="{header_y+43}" text-anchor="middle" font-size="32" font-weight="400" fill="{MUTED}">({years})</text>')

    # Row labels follow the requested triangular orientation.
    row_label_x = grid_x - 15
    for y, (period_name, years) in [(row_1_y + cell_h / 2, ("Pandemia", "2020–2021")), (row_2_y + cell_h / 2, ("Pospandemia", "2022–2024"))]:
        parts.append(f'<text x="{row_label_x}" y="{y-8}" text-anchor="end" font-size="38" font-weight="600">{period_name}</text>')
        parts.append(f'<text x="{row_label_x}" y="{y+35}" text-anchor="end" font-size="31" font-weight="400" fill="{MUTED}">({years})</text>')

    for x, y, value, label in cells:
        fill = cell_color(value)
        parts.append(f'<rect x="{x+8}" y="{y+8}" width="{cell_w-16}" height="{cell_h-16}" rx="14" fill="{fill}"/>')
        parts.append(f'<text x="{x+cell_w/2}" y="{y+cell_h/2+15}" text-anchor="middle" font-size="57" font-weight="400" fill="{INK}" aria-label="{esc(label)}: {value:.3f}">{value:.3f}</text>')

    # Concise interpretation and takeaway; no independent color scale is shown.
    parts.extend([
        f'<text x="{left}" y="690" font-size="30" font-weight="500"><tspan font-weight="650">Cerca de 0:</tspan> los grupos cambian mucho.</text>',
        f'<text x="{left+700}" y="690" font-size="30" font-weight="500"><tspan font-weight="650">Cerca de 1:</tspan> los grupos se parecen mucho.</text>',
        f'<text x="{left}" y="728" font-size="24" font-weight="400" fill="{MUTED}">Esta explicación corresponde al tramo no negativo del ARI.</text>',
        f'<text x="{left}" y="790" font-size="34" font-weight="500">El mayor cambio en los agrupamientos departamentales</text>',
        f'<text x="{left}" y="832" font-size="34" font-weight="500">se observó entre la prepandemia y la pandemia.</text>',
        '</g></svg>',
    ])
    return "\n".join(parts)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    values = load_and_validate()
    svg_path = ASSETS / "ari_estabilidad.svg"
    svg_path.write_text(build_svg(values) + "\n", encoding="utf-8")

    png_path = ASSETS / "ari_estabilidad.png"
    subprocess.run(["rsvg-convert", "-d", "300", "-p", "300", "-o", str(png_path), str(svg_path)], check=True)
    with Image.open(png_path) as rendered:
        rendered.save(png_path, dpi=(300, 300), optimize=True)

    html_doc = '''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Estabilidad temporal de los agrupamientos</title><link rel="stylesheet" href="css/05_ari.css"></head>
<body><main class="page"><figure class="ari-figure"><img src="assets/ari_estabilidad.svg" alt="Matriz triangular ARI: pandemia frente a prepandemia, 0.033; pospandemia frente a prepandemia, 0.246; pospandemia frente a pandemia, 0.213. El mayor cambio se observó entre prepandemia y pandemia."></figure>
<nav class="downloads" aria-label="Descargas"><a href="assets/ari_estabilidad.svg">Figura SVG</a><a href="assets/ari_estabilidad.png">Figura PNG</a></nav>
<footer>Fuente: resultados corregidos de estabilidad temporal. Los valores son índices, no porcentajes.</footer></main></body></html>'''
    (OUT / "05_ari_estabilidad.html").write_text(html_doc, encoding="utf-8")
    print("ARI verificados:", {f"{row} vs. {col}": f"{value:.3f}" for (row, col), value in values.items()})
    print(f"SVG: {svg_path}")
    print(f"PNG: {png_path} (300 DPI)")


if __name__ == "__main__":
    main()

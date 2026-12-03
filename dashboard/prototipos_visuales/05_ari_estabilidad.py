#!/usr/bin/env python3
"""Build poster-ready ARI stability prototype 05 from corrected outputs."""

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
BLUE = "#3A6EA5"
TERRACOTTA = "#C96A4A"
SAGE = "#6B8E5E"
PALE = "#F4F7FA"
BORDER = "#DCE5ED"
WHITE = "#FFFFFF"

PERIODS = [
    "Prepandemia (2009–2019)",
    "Pandemia (2020–2021)",
    "Pospandemia (2022–2024)",
]
PAIRS = [
    (PERIODS[0], PERIODS[1]),
    (PERIODS[1], PERIODS[2]),
    (PERIODS[0], PERIODS[2]),
]
EXPECTED = {
    PAIRS[0]: 0.033,
    PAIRS[1]: 0.213,
    PAIRS[2]: 0.246,
}
WIDTH, HEIGHT = 4000, 1510


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def blend_color(start: str, end: str, proportion: float) -> str:
    p = max(0.0, min(1.0, float(proportion)))
    a = tuple(int(start[i:i+2], 16) for i in (1, 3, 5))
    b = tuple(int(end[i:i+2], 16) for i in (1, 3, 5))
    rgb = tuple(round(x + (y-x)*p) for x, y in zip(a, b))
    return "#%02X%02X%02X" % rgb


def load_and_validate() -> tuple[dict, float]:
    ari = pd.read_csv(RESULTS / "ari_estabilidad_temporal.csv")
    temporal = ari[ari["version"].eq("COVID-19 incluido")].copy()
    if len(temporal) != 3:
        raise ValueError(f"Se esperaban tres comparaciones temporales corregidas; hay {len(temporal)}.")
    observed = {(r.periodo_a, r.periodo_b): float(r.ARI) for r in temporal.itertuples()}
    if set(observed) != set(PAIRS):
        raise ValueError(f"Las comparaciones no corresponden a los períodos solicitados: {set(observed)}")
    for pair, expected in EXPECTED.items():
        if round(observed[pair], 3) != expected:
            raise ValueError(f"ARI inesperado para {pair}: {observed[pair]:.6f}; esperado redondeado {expected:.3f}.")

    sensitivity = ari[ari["version"].str.startswith("Sensibilidad COVID", na=False)].copy()
    if len(sensitivity) != 3 or not sensitivity["ARI"].round(3).eq(1.000).all():
        raise ValueError("La sensibilidad corregida no muestra ARI=1.000 en los tres períodos.")
    if set(sensitivity["periodo_a"]) != set(PERIODS) or not sensitivity["periodo_a"].eq(sensitivity["periodo_b"]).all():
        raise ValueError("Las filas de sensibilidad no corresponden a comparaciones dentro de cada período.")

    assignments = pd.read_csv(RESULTS / "asignaciones_cluster_periodo.csv")
    if len(assignments) != 66 or assignments.duplicated(["periodo", "depto_res"]).any():
        raise ValueError("Las asignaciones corregidas no contienen las 66 filas únicas esperadas.")
    if not assignments["cluster_alineado"].eq(assignments["cluster_sin_covid_alineado"]).all():
        raise ValueError("Las asignaciones con y sin COVID-19 difieren; no se puede afirmar ARI=1.000.")
    if not assignments.groupby("periodo")["depto_res"].nunique().eq(22).all():
        raise ValueError("Las asignaciones no contienen 22 departamentos en cada período.")
    return observed, float(sensitivity["ARI"].min())


def build_svg(values: dict, sensitivity_ari: float) -> str:
    # Three nodes sit on the same timeline. The long upper arc is the direct
    # prepandemia-to-pospandemia comparison; the lower links compare neighbors.
    node_centers = [520, 2000, 3480]
    node_width, node_top, node_height = 430, 410, 138
    node_lefts = [x - node_width / 2 for x in node_centers]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="20in" height="7.55in" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="ari-title ari-desc">',
        '<title id="ari-title">Baja estabilidad temporal de los perfiles de mortalidad</title>',
        '<desc id="ari-desc">Comparaciones ARI de 0.033, 0.213 y 0.246 entre tres períodos, más una sensibilidad con ARI de 1.000 al excluir COVID-19.</desc>',
        f'<defs><linearGradient id="ari-scale" x1="0" x2="1"><stop offset="0%" stop-color="{TERRACOTTA}"/><stop offset="100%" stop-color="{SAGE}"/></linearGradient></defs>',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{WHITE}"/>',
        f'<g font-family="Inter, Avenir Next, Arial, sans-serif" fill="{INK}">',
        '<text x="100" y="105" font-size="96" font-weight="750">Baja estabilidad temporal de los perfiles de mortalidad</text>',
        f'<text x="102" y="165" font-size="42" fill="{MUTED}">Similitud entre los agrupamientos departamentales antes, durante y después de la pandemia.</text>',
    ]

    # Long comparison arc is drawn first so the nodes conceal its endpoints.
    long_ari = values[PAIRS[2]]
    long_color = blend_color(TERRACOTTA, SAGE, long_ari)
    parts.append(f'<path d="M {node_centers[0]},{node_top} C 1120,285 2880,285 {node_centers[2]},{node_top}" fill="none" stroke="{long_color}" stroke-width="18" stroke-linecap="round"/>')
    parts.append(f'<text x="2000" y="225" text-anchor="middle" font-size="30" font-weight="550" fill="{MUTED}">Prepandemia vs. pospandemia</text>')
    parts.append(f'<text x="2000" y="300" text-anchor="middle" font-size="76" font-weight="700" fill="{long_color}">{long_ari:.3f}</text>')

    # Neighboring-period comparisons. Labels are adjacent to their own links and
    # contain the source values at three-decimal precision, never percentages.
    for idx, pair in enumerate(PAIRS[:2]):
        x1 = node_lefts[idx] + node_width
        x2 = node_lefts[idx+1]
        value = values[pair]
        color = blend_color(TERRACOTTA, SAGE, value)
        y = node_top + node_height / 2
        parts.append(f'<path d="M {x1},{y:.1f} C {x1+330},{y:.1f} {x2-330},{y:.1f} {x2},{y:.1f}" fill="none" stroke="{color}" stroke-width="18" stroke-linecap="round"/>')
        mx = (x1 + x2) / 2
        label = "Prepandemia vs. pandemia" if idx == 0 else "Pandemia vs. pospandemia"
        size = 92 if idx == 0 else 82
        weight = 800 if idx == 0 else 700
        parts.append(f'<text x="{mx}" y="620" text-anchor="middle" font-size="{size}" font-weight="{weight}" fill="{color}">{value:.3f}</text>')
        parts.append(f'<text x="{mx}" y="665" text-anchor="middle" font-size="30" font-weight="500" fill="{MUTED}">{esc(label)}</text>')

    # Period nodes.
    for x, left, period in zip(node_centers, node_lefts, PERIODS):
        parts.append(f'<rect x="{left}" y="{node_top}" width="{node_width}" height="{node_height}" rx="22" fill="#EAF0F5" stroke="{BORDER}" stroke-width="3"/>')
        title, years = period.split(" ", 1)
        parts.append(f'<text x="{x}" y="{node_top+58}" text-anchor="middle" font-size="43" font-weight="700">{esc(title)}</text>')
        parts.append(f'<text x="{x}" y="{node_top+105}" text-anchor="middle" font-size="35" font-weight="500" fill="{MUTED}">{esc(years)}</text>')

    # Compact interpretation scale from 0 to 1, without arbitrary categories.
    parts.append('<text x="300" y="790" font-size="38" font-weight="650">¿Qué tan similares son los agrupamientos?</text>')
    scale_x, scale_y, scale_w, scale_h = 300, 825, 3400, 30
    parts.append(f'<rect x="{scale_x}" y="{scale_y}" width="{scale_w}" height="{scale_h}" rx="15" fill="url(#ari-scale)"/>')
    parts.append(f'<text x="{scale_x}" y="900" font-size="31" font-weight="550" fill="{TERRACOTTA}">0</text>')
    parts.append(f'<text x="{scale_x+scale_w}" y="900" text-anchor="end" font-size="31" font-weight="550" fill="{SAGE}">1</text>')
    parts.append(f'<text x="{scale_x}" y="948" font-size="30" fill="{INK}">Cerca de 0: Los grupos cambian mucho</text>')
    parts.append(f'<text x="{scale_x+scale_w}" y="948" text-anchor="end" font-size="30" fill="{INK}">Cerca de 1: Los grupos se parecen mucho</text>')
    parts.append(f'<text x="{scale_x}" y="988" font-size="25" fill="{MUTED}">Se muestra el tramo no negativo del índice.</text>')

    # Integrated principal takeaway, with a restrained terracotta cue.
    parts.append(f'<rect x="180" y="1030" width="18" height="132" rx="9" fill="{TERRACOTTA}"/>')
    parts.append('<text x="230" y="1080" font-size="34" font-weight="500">Los valores bajos del ARI evidencian una baja estabilidad temporal de los agrupamientos</text>')
    parts.append('<text x="230" y="1125" font-size="34" font-weight="500">departamentales, con la mayor reconfiguración entre la prepandemia y la pandemia (ARI = 0.033).</text>')

    # Secondary within-period COVID sensitivity result.
    parts.append(f'<rect x="180" y="1210" width="3640" height="220" rx="24" fill="{PALE}" stroke="{BORDER}" stroke-width="3"/>')
    parts.append(f'<text x="235" y="1274" font-size="33" font-weight="600" fill="{MUTED}">Sensibilidad a COVID-19</text>')
    parts.append(f'<text x="235" y="1368" font-size="70" font-weight="700" fill="{BLUE}">ARI = {sensitivity_ari:.3f}</text>')
    parts.append('<text x="1050" y="1300" font-size="33" font-weight="500">Excluir COVID-19 como característica del modelo no modificó la asignación</text>')
    parts.append('<text x="1050" y="1350" font-size="33" font-weight="500">de los departamentos dentro de cada período.</text>')
    parts.append('</g></svg>')
    return "\n".join(parts)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    values, sensitivity_ari = load_and_validate()
    svg = build_svg(values, sensitivity_ari)
    svg_path = ASSETS / "ari_estabilidad.svg"
    svg_path.write_text(svg + "\n", encoding="utf-8")
    png_path = ASSETS / "ari_estabilidad.png"
    subprocess.run(["rsvg-convert", "-d", "300", "-p", "300", "-o", str(png_path), str(svg_path)], check=True)
    with Image.open(png_path) as rendered:
        rendered.save(png_path, dpi=(300, 300), optimize=True)

    html_doc = '''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Baja estabilidad temporal de los perfiles de mortalidad</title><link rel="stylesheet" href="css/05_ari.css"></head>
<body><main class="page"><figure class="ari-figure"><img src="assets/ari_estabilidad.svg" alt="Comparación del ARI entre prepandemia y pandemia: 0.033; pandemia y pospandemia: 0.213; prepandemia y pospandemia: 0.246. La sensibilidad al excluir COVID-19 es ARI 1.000 dentro de cada período."></figure>
<nav class="downloads" aria-label="Descargas"><a href="assets/ari_estabilidad.svg">Figura SVG</a><a href="assets/ari_estabilidad.png">Figura PNG</a></nav>
<footer>Fuente: resultados corregidos de estabilidad temporal. Los valores son índices, no porcentajes ni proporciones de departamentos que cambiaron.</footer></main></body></html>'''
    (OUT / "05_ari_estabilidad.html").write_text(html_doc, encoding="utf-8")
    print("ARI temporal verificado:", {f"{a} vs. {b}": round(values[(a, b)], 3) for a, b in PAIRS})
    print(f"Sensibilidad a COVID-19 verificada: ARI={sensitivity_ari:.3f} en los tres períodos.")
    print(f"SVG: {svg_path}")
    print(f"PNG: {png_path}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Render the corrected temporal-clustering Sankey prototype 03."""

from __future__ import annotations

import csv
import html
import math
import subprocess
from pathlib import Path

import pandas as pd
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
ASSETS = OUT / "assets"
RESULTS = ROOT / "reports/clustering/estabilidad_temporal_corregida"

PERIODS = [
    ("Prepandemia (2009–2019)", "Prepandemia (2009–2019)"),
    ("Pandemia (2020–2021)", "Pandemia (2020–2021)"),
    ("Pospandemia (2022–2024)", "Pospandemia (2022–2024)"),
]
PERIOD_KEYS = [row[0] for row in PERIODS]
COLORS = {1: "#3A6EA5", 2: "#C96A4A", 3: "#6B8E5E"}
INK = "#16324F"
MUTED = "#536579"
PAGE = "#F4F7FA"
WHITE = "#FFFFFF"

WIDTH, HEIGHT = 4000, 1320
NODE_X = [430, 1900, 3370]
NODE_W = 190
STACK_Y = 340
UNIT = 32
NODE_GAP = 28


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def load_and_validate():
    assignments = pd.read_csv(RESULTS / "asignaciones_cluster_periodo.csv")
    assignments = assignments[assignments["periodo"].isin(PERIOD_KEYS)].copy()
    if len(assignments) != 66:
        raise ValueError(f"Se esperaban 66 asignaciones corregidas; se encontraron {len(assignments)}.")
    if assignments.duplicated(["periodo", "depto_res"]).any():
        raise ValueError("Hay departamentos duplicados dentro de un período.")
    if not assignments.groupby("periodo")["depto_res"].nunique().eq(22).all():
        raise ValueError("Cada período debe incluir exactamente 22 departamentos.")
    if set(assignments["cluster_alineado"].astype(int).unique()) != {1, 2, 3}:
        raise ValueError("Las asignaciones corregidas deben contener C1, C2 y C3.")

    summary = pd.read_csv(RESULTS / "departamentos_por_cluster.csv")
    summary = summary[(summary["version"] == "COVID-19 incluido") & summary["periodo"].isin(PERIOD_KEYS)]
    observed = assignments.groupby(["periodo", "cluster_alineado"]).size().to_dict()
    recorded = {(r.periodo, int(r.cluster_alineado)): int(r.departamentos) for r in summary.itertuples()}
    for period in PERIOD_KEYS:
        for cluster in (1, 2, 3):
            key = (period, cluster)
            if int(observed.get(key, 0)) != recorded.get(key):
                raise ValueError(f"El conteo corregido no coincide entre asignaciones y resumen: {key}.")

    # El archivo de transiciones corregido solo se utiliza para COVID-19 incluido.
    transitions_file = pd.read_csv(RESULTS / "transiciones_clusters.csv")
    transitions_file = transitions_file[transitions_file["version"] == "COVID-19 incluido"].copy()
    transitions_file = transitions_file[
        transitions_file["periodo_a"].isin(PERIOD_KEYS) & transitions_file["periodo_b"].isin(PERIOD_KEYS)
    ]
    transitions = {}
    for (period_a, period_b, cluster_a, cluster_b), group in transitions_file.groupby(
        ["periodo_a", "periodo_b", "cluster_a", "cluster_b"], sort=False
    ):
        transitions[(period_a, period_b, int(cluster_a), int(cluster_b))] = int(group["departamentos"].sum())

    # Recalcular solo conteos de transición desde las asignaciones corregidas y comparar;
    # no se ajustan modelos ni se modifican asignaciones.
    assignment_transitions = {}
    for period_a, period_b in zip(PERIOD_KEYS, PERIOD_KEYS[1:]):
        left = assignments[assignments.periodo == period_a][["depto_res", "cluster_alineado"]]
        right = assignments[assignments.periodo == period_b][["depto_res", "cluster_alineado"]]
        joined = left.merge(right, on="depto_res", validate="one_to_one", suffixes=("_a", "_b"))
        if len(joined) != 22:
            raise ValueError(f"La unión de asignaciones entre {period_a} y {period_b} no conserva 22 departamentos.")
        counts = joined.groupby(["cluster_alineado_a", "cluster_alineado_b"]).size()
        for (cluster_a, cluster_b), count in counts.items():
            assignment_transitions[(period_a, period_b, int(cluster_a), int(cluster_b))] = int(count)
        if sum(assignment_transitions[k] for k in assignment_transitions if k[:2] == (period_a, period_b)) != 22:
            raise ValueError(f"Los flujos entre {period_a} y {period_b} no suman 22.")

    if transitions != assignment_transitions:
        raise ValueError("Las transiciones corregidas del archivo no coinciden con las asignaciones por departamento.")

    for period_a, period_b in zip(PERIOD_KEYS, PERIOD_KEYS[1:]):
        for cluster in (1, 2, 3):
            outflow = sum(v for (pa, pb, ca, _), v in transitions.items() if pa == period_a and pb == period_b and ca == cluster)
            inflow = sum(v for (pa, pb, _, cb), v in transitions.items() if pa == period_a and pb == period_b and cb == cluster)
            source_count = int(observed[(period_a, cluster)])
            target_count = int(observed[(period_b, cluster)])
            if outflow != source_count or inflow != target_count:
                raise ValueError(
                    f"Los flujos no coinciden con C{cluster} en {period_a} → {period_b}: "
                    f"salida {outflow}/{source_count}, entrada {inflow}/{target_count}."
                )

    return assignments, transitions, observed


def node_tops(observed: dict) -> dict[tuple[str, int], float]:
    positions = {}
    for period in PERIOD_KEYS:
        y = STACK_Y
        for cluster in (1, 2, 3):
            positions[(period, cluster)] = y
            y += observed[(period, cluster)] * UNIT + NODE_GAP
    return positions


def cubic(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    q = 1 - t
    return q**3 * p0 + 3*q*q*t*p1 + 3*q*t*t*p2 + t**3*p3


def build_sankey(transitions: dict, observed: dict) -> tuple[str, list[dict]]:
    tops = node_tops(observed)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="20in" height="6.6in" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="sankey-title sankey-desc">',
        '<title id="sankey-title">Transición territorial entre perfiles de mortalidad</title>',
        '<desc id="sankey-desc">Diagrama Sankey que muestra los movimientos de 22 departamentos entre tres perfiles alineados en prepandemia, pandemia y pospandemia.</desc>',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{WHITE}"/>',
        f'<g font-family="Inter, Avenir Next, Arial, sans-serif" fill="{INK}">',
        '<text x="100" y="105" font-size="100" font-weight="750">Transición territorial entre perfiles de mortalidad</text>',
        f'<text x="102" y="170" font-size="42" fill="{MUTED}">Redistribución de los 22 departamentos entre períodos.</text>',
    ]

    for i, (period, label) in enumerate(PERIODS):
        cx = NODE_X[i] + NODE_W / 2
        parts.append(f'<text x="{cx}" y="260" text-anchor="middle" font-size="54" font-weight="700">{esc(label)}</text>')

    # Coordenadas de las subdivisiones de cada nodo: las salidas se ordenan por
    # cluster destino y las entradas por cluster origen, conservando C1–C3.
    source_segments = {}
    target_segments = {}
    for period_a, period_b in zip(PERIOD_KEYS, PERIOD_KEYS[1:]):
        for cluster_a in (1, 2, 3):
            cursor = tops[(period_a, cluster_a)]
            outgoing = sorted(
                (key, count) for key, count in transitions.items()
                if key[0] == period_a and key[1] == period_b and key[2] == cluster_a
            )
            for key, count in outgoing:
                h = count * UNIT
                source_segments[key] = (cursor, cursor + h)
                cursor += h
            if cursor != tops[(period_a, cluster_a)] + observed[(period_a, cluster_a)] * UNIT:
                raise ValueError(f"La segmentación de salida del nodo {period_a} C{cluster_a} es inconsistente.")

        for cluster_b in (1, 2, 3):
            cursor = tops[(period_b, cluster_b)]
            incoming = sorted(
                (key, count) for key, count in transitions.items()
                if key[0] == period_a and key[1] == period_b and key[3] == cluster_b
            )
            for key, count in incoming:
                h = count * UNIT
                target_segments[key] = (cursor, cursor + h)
                cursor += h
            if cursor != tops[(period_b, cluster_b)] + observed[(period_b, cluster_b)] * UNIT:
                raise ValueError(f"La segmentación de entrada del nodo {period_b} C{cluster_b} es inconsistente.")

    # Ribbons are drawn first so nodes remain crisp on top of all crossings.
    flow_labels = []
    for key, count in sorted(transitions.items(), key=lambda item: (PERIOD_KEYS.index(item[0][0]), item[0][2], item[0][3])):
        period_a, period_b, cluster_a, cluster_b = key
        stage = PERIOD_KEYS.index(period_a)
        sx, ex = NODE_X[stage] + NODE_W, NODE_X[stage + 1]
        sy0, sy1 = source_segments[key]
        dy0, dy1 = target_segments[key]
        c1x = sx + (ex - sx) * 0.44
        c2x = ex - (ex - sx) * 0.44
        path = (
            f'M {sx},{sy0:.2f} C {c1x:.2f},{sy0:.2f} {c2x:.2f},{dy0:.2f} {ex},{dy0:.2f} '
            f'L {ex},{dy1:.2f} C {c2x:.2f},{dy1:.2f} {c1x:.2f},{sy1:.2f} {sx},{sy1:.2f} Z'
        )
        parts.append(f'<path d="{path}" fill="{COLORS[cluster_a]}" fill-opacity="0.40" stroke="none"/>')
        flow_labels.append({"key": key, "count": count, "sx": sx, "ex": ex, "sy": (sy0+sy1)/2, "dy": (dy0+dy1)/2})

    # Place labels on their own curves; offset along a curve only when needed to
    # keep labels from colliding with neighboring transition counts.
    occupied = []
    for item in sorted(flow_labels, key=lambda row: (PERIOD_KEYS.index(row["key"][0]), -row["count"])):
        sx, ex, sy, dy = item["sx"], item["ex"], item["sy"], item["dy"]
        c1x, c2x = sx + (ex-sx)*0.44, ex - (ex-sx)*0.44
        stage = PERIOD_KEYS.index(item["key"][0])
        candidates = (0.50, 0.38, 0.62, 0.28, 0.72, 0.18, 0.82)
        label = str(item["count"])
        box_w = 62 if len(label) > 1 else 40
        box_h = 38
        selected_point = None
        for t in candidates:
            x = cubic(sx, c1x, c2x, ex, t)
            y = cubic(sy, sy, dy, dy, t)
            # Labels in different stage gaps cannot collide; test against same-gap labels.
            conflicts = any(
                abs(x-ox) < (box_w+ow)/2 + 8 and abs(y-oy) < (box_h+oh)/2 + 6 and occupied_stage == stage
                for ox, oy, ow, oh, occupied_stage in occupied
            )
            if not conflicts:
                selected_point = (x, y)
                break
        if selected_point is None:
            selected_point = (cubic(sx, c1x, c2x, ex, 0.5), cubic(sy, sy, dy, dy, 0.5))
        x, y = selected_point
        item["stage"] = stage
        item["label_x"], item["label_y"] = x, y
        occupied.append((x, y, box_w, box_h, item["stage"]))

    # Node rectangles are narrow relative to the flow field; height is exactly
    # proportional to the department count (same unit across all three periods).
    for pi, period in enumerate(PERIOD_KEYS):
        x = NODE_X[pi]
        for cluster in (1, 2, 3):
            count = int(observed[(period, cluster)])
            y = tops[(period, cluster)]
            h = count * UNIT
            parts.append(f'<rect x="{x}" y="{y:.2f}" width="{NODE_W}" height="{h:.2f}" rx="10" fill="{COLORS[cluster]}"/>')
            parts.append(f'<text x="{x+NODE_W/2}" y="{y+h/2+15}" text-anchor="middle" font-size="48" font-weight="700" fill="{WHITE}">C{cluster} · {count}</text>')

    # Labels are plain text on ribbons—no white rectangles or badges.
    for item in flow_labels:
        label = str(item["count"])
        size = 42 if len(label) == 1 else 46
        parts.append(
            f'<text x="{item["label_x"]:.2f}" y="{item["label_y"]+size*0.34:.2f}" '
            f'text-anchor="middle" font-size="{size}" font-weight="600" fill="{INK}" '
            f'stroke="{WHITE}" stroke-opacity="0.52" stroke-width="3" paint-order="stroke">{label}</text>'
        )

    note1 = "Los bloques muestran el número de departamentos que pertenecen a cada perfil. Los flujos representan los departamentos que permanecen o cambian de agrupamiento entre períodos."
    note2 = "El grosor de cada flujo es proporcional al número de departamentos."
    note3 = "C1–C3 son agrupamientos alineados; su composición epidemiológica puede variar entre períodos."
    parts.append(f'<text x="100" y="1180" font-size="32" fill="{MUTED}">{esc(note1)}</text>')
    parts.append(f'<text x="100" y="1225" font-size="32" fill="{MUTED}">{esc(note2)}</text>')
    parts.append(f'<text x="100" y="1270" font-size="32" fill="{MUTED}">{esc(note3)}</text>')
    parts.append('</g></svg>')
    return "\n".join(parts), flow_labels


def write_csv(transitions: dict) -> None:
    rows = []
    for (period_a, period_b, cluster_a, cluster_b), count in sorted(
        transitions.items(), key=lambda item: (PERIOD_KEYS.index(item[0][0]), item[0][2], item[0][3])
    ):
        rows.append({
            "periodo_origen": period_a,
            "cluster_origen": f"C{cluster_a}",
            "periodo_destino": period_b,
            "cluster_destino": f"C{cluster_b}",
            "departamentos": count,
        })
    path = ASSETS / "sankey_transiciones_valores.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    _, transitions, observed = load_and_validate()
    svg, _ = build_sankey(transitions, observed)
    svg_path = ASSETS / "sankey_transiciones.svg"
    svg_path.write_text(svg + "\n", encoding="utf-8")
    png_path = ASSETS / "sankey_transiciones.png"
    subprocess.run(["rsvg-convert", "-d", "300", "-p", "300", "-o", str(png_path), str(svg_path)], check=True)
    with Image.open(png_path) as rendered:
        rendered.save(png_path, dpi=(300, 300), optimize=True)
    write_csv(transitions)

    html_doc = '''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Transición territorial entre perfiles de mortalidad</title><link rel="stylesheet" href="css/03_sankey.css"></head>
<body><main class="page"><figure class="sankey-figure"><img src="assets/sankey_transiciones.svg" alt="Diagrama Sankey de la transición de departamentos entre perfiles en los períodos prepandemia, pandemia y pospandemia. El grosor de cada flujo representa el número de departamentos."></figure>
<nav class="downloads" aria-label="Descargas"><a href="assets/sankey_transiciones_valores.csv">Tabla de respaldo (CSV)</a><a href="assets/sankey_transiciones.svg">Figura SVG</a><a href="assets/sankey_transiciones.png">Figura PNG</a></nav>
<footer>Fuente: resultados corregidos de estabilidad temporal, con COVID-19 incluido. Los conteos corresponden a departamentos de residencia, no a defunciones ni tasas poblacionales.</footer></main></body></html>'''
    (OUT / "03_sankey_transiciones.html").write_text(html_doc, encoding="utf-8")

    print(f"Transiciones validadas: {len(transitions)} flujos; cada par de períodos suma 22 departamentos.")
    print("Nodos por período:", {period: [observed[(period, c)] for c in (1, 2, 3)] for period in PERIOD_KEYS})
    print(f"SVG: {svg_path}")
    print(f"PNG: {png_path}")
    print(f"CSV: {ASSETS / 'sankey_transiciones_valores.csv'}")


if __name__ == "__main__":
    main()

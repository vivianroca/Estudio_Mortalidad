#!/usr/bin/env python3
"""Create V4 poster-only SVG variants from approved presentation assets.

Only layout and typography change. Cell values, map paths, assignments, and
Sankey transitions are carried forward from V3 and checked against the
corrected result files; no clustering model is fitted here.
"""
from __future__ import annotations

import html
import importlib.util
import re
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
POSTER = Path(__file__).resolve().parent
ASSETS = POSTER / "assets"
NS = "{http://www.w3.org/2000/svg}"
COLORS = {1: "#3A6EA5", 2: "#C96A4A", 3: "#6B8E5E"}
CAUSES = [
    "Diabetes mellitus", "Infarto del miocardio", "Neumonía",
    "Fibrosis y cirrosis del hígado", "Gastroenteritis y colitis",
    "Accidente cerebrovascular", "COVID-19", "Enfermedad renal crónica",
    "Insuficiencia renal", "Desnutrición proteicocalórica",
]


def corrected_sankey_module():
    path = ROOT / "dashboard/prototipos_visuales/03_sankey_transiciones.py"
    spec = importlib.util.spec_from_file_location("poster_v4_sankey_validation", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def build_maps() -> None:
    source = (ASSETS / "mapas_v3.svg").read_text(encoding="utf-8")
    source = source.replace("SourceSans3-VF.ttf')", "SourceSans3-VF.ttf?v=poster-v4')")
    # Enlarge legend symbols and text within each period panel. Geometry paths,
    # transforms, profile labels, and counts remain unchanged.
    source = source.replace('width="42" height="42"', 'width="56" height="56"')
    source = source.replace('font-size="61" font-weight="400"', 'font-size="76" font-weight="400"')
    source = source.replace('font-size="62" font-weight="400"', 'font-size="68" font-weight="400"')
    if source.count('class="department"') != 66:
        raise ValueError("La figura de mapas debe conservar 22 polígonos por período.")
    if source.count('font-size="76"') != 9 or source.count('font-size="68"') != 9:
        raise ValueError("No se actualizaron las nueve leyendas de forma consistente.")
    (ASSETS / "mapas_v4.svg").write_text(source, encoding="utf-8")


def build_heatmap() -> None:
    root = ET.fromstring((ASSETS / "heatmap_v3.svg").read_text(encoding="utf-8"))
    texts: list[tuple[float, float, str, str]] = []
    for node in root.iter(NS + "text"):
        value = "".join(node.itertext()).strip()
        if value:
            texts.append((float(node.attrib.get("x", 0)), float(node.attrib.get("y", 0)), value,
                          node.attrib.get("fill", "#202B33")))

    source_rows: dict[float, dict[float, tuple[str, str]]] = {}
    for x, y, value, color in texts:
        if x >= 1500 and re.fullmatch(r"\d+\.\d%", value):
            source_rows.setdefault(y, {})[x] = (value, color)
    rows = [source_rows[y] for y in sorted(source_rows) if len(source_rows[y]) == 9]
    if len(rows) != 11:
        raise ValueError(f"Se esperaban 10 filas y una fila acumulada; se encontraron {len(rows)}.")

    fills: dict[float, dict[float, str]] = {}
    for node in root.iter(NS + "rect"):
        try:
            x, y, h = (float(node.attrib.get(k, -1)) for k in ("x", "y", "height"))
        except ValueError:
            continue
        if x >= 1275 and h == 235 and node.attrib.get("width") == "590":
            fills.setdefault(y, {})[x] = node.attrib.get("fill", "#FFFFFF")
    fill_rows = [fills[y] for y in sorted(fills)]
    if len(fill_rows) != 10 or any(len(row) != 9 for row in fill_rows):
        raise ValueError("El heatmap no conserva las 90 celdas fuente.")

    # Wider label column, nine equally sized data columns, taller rows.
    width, height = 6900, 3820
    grid_x, step, cell_w = 1870, 550, 540
    centers = [grid_x + step * i + cell_w / 2 for i in range(9)]
    counts = [6, 12, 4, 14, 5, 3, 5, 14, 3]
    periods = ["Prepandemia", "Pandemia", "Pospandemia"]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="heat-desc">',
        "<defs><style>@font-face{font-family:'Source Sans 3';src:url('SourceSans3-VF.ttf?v=poster-v4') format('truetype');font-weight:200 900}text{font-family:'Source Sans 3',Arial,sans-serif}</style></defs>",
        '<title id="heat-desc">Participación porcentual promedio de diez causas por período y perfil</title>',
    ]
    for group, period in enumerate(periods):
        center = grid_x + group * 3 * step + 1.5 * step
        out.append(f'<text x="{center}" y="112" text-anchor="middle" font-size="92" font-weight="600" fill="#153B59">{period}</text>')
    out.append('<text x="75" y="245" font-size="58" font-weight="400" fill="#555555">N.º de departamentos</text>')
    out.append(f'<line x1="70" y1="278" x2="6830" y2="278" stroke="#D7DFE6" stroke-width="3"/>')
    for col, center in enumerate(centers):
        cluster = col % 3 + 1
        out.append(f'<text x="{center}" y="245" text-anchor="middle" font-size="68" font-weight="400" fill="#555555">{counts[col]}</text>')
        out.append(f'<text x="{center}" y="370" text-anchor="middle" font-size="86" font-weight="600" fill="{COLORS[cluster]}">C{cluster}</text>')

    def add_row(idx: int, top: int) -> None:
        row_h = 270
        label_bg = "#F4F6F8" if idx % 2 else "#FFFFFF"
        out.append(f'<rect x="70" y="{top}" width="1770" height="{row_h}" fill="{label_bg}"/>')
        out.append(f'<line x1="70" y1="{top}" x2="6830" y2="{top}" stroke="#D7DFE6" stroke-width="3"/>')
        out.append(f'<line x1="70" y1="{top+row_h}" x2="6830" y2="{top+row_h}" stroke="#D7DFE6" stroke-width="3"/>')
        name = CAUSES[idx]
        words, lines, current = name.split(), [], ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > 34:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        line_h = 100
        start_y = top + row_h / 2 + (len(lines) - 1) * line_h / 2 + 32
        for line_idx, line in enumerate(lines):
            out.append(f'<text x="100" y="{start_y-line_idx*line_h}" font-size="94" font-weight="400" fill="#202B33">{html.escape(line)}</text>')

        original_vals = rows[idx]
        original_fills = fill_rows[idx]
        for col, center in enumerate(centers):
            value = original_vals[sorted(original_vals)[col]][0]
            fill = original_fills[sorted(original_fills)[col]]
            x = grid_x + col * step
            out.append(f'<rect x="{x+5}" y="{top+8}" width="{cell_w-10}" height="{row_h-16}" rx="8" fill="{fill}"/>')
            # Preserve the exact existing percentage string and contrast color.
            value_color = original_vals[sorted(original_vals)[col]][1]
            out.append(f'<text x="{center}" y="{top+158}" text-anchor="middle" font-size="82" font-weight="400" fill="{value_color}">{value}</text>')

    out.append('<text x="75" y="445" font-size="58" font-weight="500" fill="#555555">Principales causas de mortalidad</text>')
    for idx in range(6):
        add_row(idx, 485 + idx * 270)
    out.append('<text x="75" y="2185" font-size="58" font-weight="500" fill="#555555">Causas de interés analítico</text>')
    for idx in range(6, 10):
        add_row(idx, 2225 + (idx - 6) * 270)

    sum_top = 3340
    out.append(f'<rect x="70" y="{sum_top}" width="1770" height="235" fill="#E4EDF5"/>')
    out.append(f'<text x="100" y="{sum_top+145}" font-size="72" font-weight="600" fill="#153B59">Participación acumulada</text>')
    for col, center in enumerate(centers):
        value = rows[10][sorted(rows[10])[col]][0]
        x = grid_x + col * step
        out.append(f'<rect x="{x+5}" y="{sum_top+8}" width="{cell_w-10}" height="219" rx="8" fill="#EAF0F5"/>')
        out.append(f'<text x="{center}" y="{sum_top+145}" text-anchor="middle" font-size="78" font-weight="600" fill="#153B59">{value}</text>')
    out.append("</svg>")
    (ASSETS / "heatmap_v4.svg").write_text("\n".join(out), encoding="utf-8")


def build_sankey() -> None:
    module = corrected_sankey_module()
    _, transitions, observed = module.load_and_validate()
    first = sum(n for (a, b, _, _), n in transitions.items() if a == module.PERIOD_KEYS[0] and b == module.PERIOD_KEYS[1])
    second = sum(n for (a, b, _, _), n in transitions.items() if a == module.PERIOD_KEYS[1] and b == module.PERIOD_KEYS[2])
    if first != 22 or second != 22:
        raise ValueError(f"Los flujos deben sumar 22 departamentos por transición: {first}, {second}.")
    indexed = {
        (module.PERIOD_KEYS.index(a), module.PERIOD_KEYS.index(b), ca, cb): n
        for (a, b, ca, cb), n in transitions.items()
    }
    expected = {
        (0, 1, 1, 1): 4, (0, 1, 1, 3): 2, (0, 1, 2, 1): 7,
        (0, 1, 2, 2): 5, (0, 1, 3, 1): 3, (0, 1, 3, 3): 1,
        (1, 2, 1, 1): 5, (1, 2, 1, 2): 9, (1, 2, 2, 2): 5,
        (1, 2, 3, 3): 3,
    }
    if indexed != expected:
        raise ValueError("Las transiciones V4 difieren de los resultados corregidos.")

    width, height = 1500, 1270
    xs, node_w, stack_y, unit, gap = [130, 675, 1220], 150, 300, 38, 16
    top = {}
    for i, period in enumerate(module.PERIOD_KEYS):
        cursor = stack_y
        for cluster in (1, 2, 3):
            top[(i, cluster)] = cursor
            cursor += observed[(period, cluster)] * unit + gap
    source_segments, target_segments = {}, {}
    for i in (0, 1):
        for ca in (1, 2, 3):
            cursor = top[(i, ca)]
            for key, n in sorted((k, v) for k, v in indexed.items() if k[0] == i and k[2] == ca):
                source_segments[key] = (cursor, cursor + n * unit)
                cursor += n * unit
        for cb in (1, 2, 3):
            cursor = top[(i + 1, cb)]
            for key, n in sorted((k, v) for k, v in indexed.items() if k[0] == i and k[3] == cb):
                target_segments[key] = (cursor, cursor + n * unit)
                cursor += n * unit

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="sankey-desc">',
        "<defs><style>@font-face{font-family:'Source Sans 3';src:url('SourceSans3-VF.ttf?v=poster-v4') format('truetype');font-weight:200 900}text{font-family:'Source Sans 3',Arial,sans-serif}</style></defs>",
        '<title id="sankey-desc">Transición de los departamentos entre perfiles</title>',
    ]
    labels = ["Prepandemia", "Pandemia", "Pospandemia"]
    for i, label in enumerate(labels):
        center = xs[i] + node_w / 2
        svg.append(f'<text x="{center}" y="220" text-anchor="middle" font-size="58" font-weight="600" fill="#153B59">{label}</text>')

    occupied, flow_labels = [], []
    for (i, j, ca, cb), n in sorted(indexed.items()):
        sx, ex = xs[i] + node_w, xs[j]
        sy0, sy1 = source_segments[(i, j, ca, cb)]
        ty0, ty1 = target_segments[(i, j, ca, cb)]
        c1x, c2x = sx + (ex - sx) * .44, ex - (ex - sx) * .44
        d = (f'M {sx},{sy0:.2f} C {c1x:.2f},{sy0:.2f} {c2x:.2f},{ty0:.2f} {ex},{ty0:.2f} '
             f'L {ex},{ty1:.2f} C {c2x:.2f},{ty1:.2f} {c1x:.2f},{sy1:.2f} {sx},{sy1:.2f} Z')
        svg.append(f'<path d="{d}" fill="{COLORS[ca]}" fill-opacity="0.42" stroke="none"/>')
        flow_labels.append((i, n, sx, ex, (sy0 + sy1) / 2, (ty0 + ty1) / 2))
    for i, n, sx, ex, sy, ty in sorted(flow_labels, key=lambda r: (r[0], -r[1])):
        c1x, c2x = sx + (ex - sx) * .44, ex - (ex - sx) * .44
        x = y = None
        for t in (.5, .38, .62, .28, .72, .18, .82):
            xx = ((1-t)**3 * sx + 3*(1-t)**2*t*c1x + 3*(1-t)*t*t*c2x + t**3*ex)
            yy = ((1-t)**3 * sy + 3*(1-t)**2*t*sy + 3*(1-t)*t*t*ty + t**3*ty)
            if not any(abs(xx-ox) < 40 and abs(yy-oy) < 34 and i == oi for ox, oy, oi in occupied):
                x, y = xx, yy
                break
        if x is None:
            x, y = (sx + ex) / 2, (sy + ty) / 2
        occupied.append((x, y, i))
        color = "#FFFFFF" if n >= 7 else "#202B33"
        svg.append(f'<text x="{x:.1f}" y="{y+11:.1f}" text-anchor="middle" font-size="40" font-weight="400" fill="{color}">{n}</text>')
    for i, period in enumerate(module.PERIOD_KEYS):
        for cluster in (1, 2, 3):
            y = top[(i, cluster)]
            n = observed[(period, cluster)]
            svg.append(f'<rect x="{xs[i]}" y="{y}" width="{node_w}" height="{n*unit}" rx="3" fill="{COLORS[cluster]}"/>')
            svg.append(f'<text x="{xs[i]+node_w/2}" y="{y+n*unit/2+12}" text-anchor="middle" font-size="38" font-weight="500" fill="#FFFFFF">C{cluster} · {n}</text>')
    svg.append("</svg>")
    (ASSETS / "sankey_v4.svg").write_text("\n".join(svg), encoding="utf-8")


if __name__ == "__main__":
    build_maps()
    build_heatmap()
    build_sankey()
    print("V4 SVG variants generated; input percentages and transitions validated.")

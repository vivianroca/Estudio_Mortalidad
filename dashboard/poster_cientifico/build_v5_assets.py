#!/usr/bin/env python3
"""Build poster-only V5 SVG layouts from V4 values and corrected assignments.

This is presentation work only. It reuses V4 heatmap strings/colors and the
corrected cluster assignments for map/Sankey checks; it does not fit models.
"""
from __future__ import annotations

import html
import importlib.util
import re
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
ASSETS = Path(__file__).resolve().parent / "assets"
NS = "{http://www.w3.org/2000/svg}"
COLORS = {1: "#3A6EA5", 2: "#C96A4A", 3: "#6B8E5E"}
CAUSES = [
    "Diabetes mellitus", "Infarto del miocardio", "Neumonía",
    "Fibrosis y cirrosis del hígado", "Gastroenteritis y colitis",
    "Accidente cerebrovascular", "COVID-19", "Enfermedad renal crónica",
    "Insuficiencia renal", "Desnutrición proteicocalórica",
]
FONT_STYLE = "<defs><style>@font-face{font-family:'Source Sans 3';src:url('SourceSans3-VF.ttf?v=poster-v5') format('truetype');font-weight:200 900}text{font-family:'Source Sans 3',Arial,sans-serif}</style></defs>"


def sankey_source():
    path = ROOT / "dashboard/prototipos_visuales/03_sankey_transiciones.py"
    spec = importlib.util.spec_from_file_location("poster_v5_sankey_validation", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def build_maps() -> None:
    source = (ASSETS / "mapas_v4.svg").read_text(encoding="utf-8")
    old_paths = re.findall(r'<path class="department"[^>]+ d="([^"]+)"', source)
    if len(old_paths) != 66:
        raise ValueError("Se deben conservar exactamente los 66 polígonos originales.")
    source = source.replace("SourceSans3-VF.ttf?v=poster-v4", "SourceSans3-VF.ttf?v=poster-v5")
    source = source.replace('width="6900" height="3300" viewBox="0 0 6900 3300"',
                            'width="6900" height="2500" viewBox="0 0 6900 2500"')
    source = source.replace('scale(1.48)', 'scale(1.25)').replace(' 1545) scale(', ' 1370) scale(')
    source = source.replace('font-size="108"', 'font-size="80"')
    source = re.sub(r' y="(\d+)" width="56" height="56"',
                    lambda m: f' y="{2165 + (int(m.group(1))-2735)//56*84}" width="56" height="56"', source)
    source = source.replace('x1="70" y1="3060"', 'x1="70" y1="2440"')
    source = source.replace('y="3060" width="2100" height="42"', 'y="2440" width="2100" height="42"')
    # Profile legend baselines and metadata baselines are shifted as a unit.
    source = re.sub(r' y="(\d+)" font-size="76"',
                    lambda m: f' y="{2200 + (int(m.group(1))-2770)//95*84}" font-size="76"', source)
    source = re.sub(r' y="(\d+)" text-anchor="end" font-size="68"',
                    lambda m: f' y="{2200 + (int(m.group(1))-2770)//95*84}" text-anchor="end" font-size="68"', source)
    source = source.replace('text-anchor="end" font-size="68"', 'text-anchor="end" font-size="72"')
    source = re.sub(r' x="(\d+)" y="(\d+)" text-anchor="middle" font-size="70"',
                    lambda m: f' x="{m.group(1)}" y="{int(m.group(2))}" text-anchor="middle" font-size="70"', source)
    if re.findall(r'<path class="department"[^>]+ d="([^"]+)"', source) != old_paths:
        raise ValueError("Se alteró la geometría de los departamentos.")
    (ASSETS / "mapas_v5.svg").write_text(source, encoding="utf-8")


def build_heatmap() -> None:
    root = ET.fromstring((ASSETS / "heatmap_v4.svg").read_text(encoding="utf-8"))
    text_rows: dict[float, dict[float, tuple[str, str]]] = {}
    for node in root.iter(NS + "text"):
        value = "".join(node.itertext()).strip()
        if re.fullmatch(r"\d+\.\d%", value):
            x, y = float(node.attrib.get("x", 0)), float(node.attrib.get("y", 0))
            if x >= 1800:
                text_rows.setdefault(y, {})[x] = (value, node.attrib.get("fill", "#202B33"))
    rows = [text_rows[y] for y in sorted(text_rows) if len(text_rows[y]) == 9]
    if len(rows) != 11:
        raise ValueError(f"Se esperaban 10 filas de causas y una acumulada; hay {len(rows)}.")

    rect_rows: dict[float, dict[float, str]] = {}
    for node in root.iter(NS + "rect"):
        try:
            x = float(node.attrib.get("x", -1))
            y = float(node.attrib.get("y", -1))
            height = float(node.attrib.get("height", -1))
            width = float(node.attrib.get("width", -1))
        except ValueError:
            continue
        if x >= 1800 and height == 254 and width == 530:
            rect_rows.setdefault(y, {})[x] = node.attrib.get("fill", "#FFFFFF")
    fills = [rect_rows[y] for y in sorted(rect_rows)]
    if len(fills) != 10 or any(len(row) != 9 for row in fills):
        raise ValueError("No se recuperaron las 90 celdas coloreadas de V4.")

    width, height = 6900, 2380
    grid_x, step, cell_w, row_h = 1870, 550, 540, 170
    centers = [grid_x + step * i + cell_w / 2 for i in range(9)]
    counts = [6, 12, 4, 14, 5, 3, 5, 14, 3]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="heat-desc">',
           FONT_STYLE,
           '<title id="heat-desc">Participación porcentual promedio de diez causas por período y perfil</title>']
    for group, period in enumerate(("Prepandemia", "Pandemia", "Pospandemia")):
        x = grid_x + group * 3 * step + 1.5 * step
        out.append(f'<text x="{x}" y="90" text-anchor="middle" font-size="80" font-weight="600" fill="#153B59">{period}</text>')
    out.append('<text x="75" y="180" font-size="68" font-weight="400" fill="#555555">N.º de departamentos</text>')
    out.append('<line x1="70" y1="210" x2="6830" y2="210" stroke="#D7DFE6" stroke-width="3"/>')
    for col, center in enumerate(centers):
        cluster = col % 3 + 1
        out.append(f'<text x="{center}" y="180" text-anchor="middle" font-size="68" font-weight="400" fill="#555555">{counts[col]}</text>')
        out.append(f'<text x="{center}" y="280" text-anchor="middle" font-size="80" font-weight="600" fill="{COLORS[cluster]}">C{cluster}</text>')

    def data_row(idx: int, top: int) -> None:
        label_fill = "#F4F6F8" if idx % 2 else "#FFFFFF"
        out.append(f'<rect x="70" y="{top}" width="1770" height="{row_h}" fill="{label_fill}"/>')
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
        baseline = top + row_h / 2 + (len(lines) - 1) * 82 / 2 + 26
        for line_idx, line in enumerate(lines):
            out.append(f'<text x="100" y="{baseline-line_idx*82}" font-size="74" font-weight="400" fill="#202B33">{html.escape(line)}</text>')
        old_vals, old_fills = rows[idx], fills[idx]
        for col, center in enumerate(centers):
            value, color = old_vals[sorted(old_vals)[col]]
            fill = old_fills[sorted(old_fills)[col]]
            x = grid_x + col * step
            out.append(f'<rect x="{x+5}" y="{top+4}" width="{cell_w-10}" height="{row_h-8}" rx="7" fill="{fill}"/>')
            out.append(f'<text x="{center}" y="{top+106}" text-anchor="middle" font-size="70" font-weight="400" fill="{color}">{value}</text>')

    out.append('<text x="75" y="330" font-size="70" font-weight="500" fill="#555555">Principales causas de mortalidad</text>')
    for idx in range(6):
        data_row(idx, 360 + idx * row_h)
    out.append('<text x="75" y="1425" font-size="70" font-weight="500" fill="#555555">Causas de interés analítico</text>')
    for idx in range(6, 10):
        data_row(idx, 1455 + (idx-6) * row_h)
    total_top = 2165
    out.append(f'<rect x="70" y="{total_top}" width="1770" height="170" fill="#E4EDF5"/>')
    out.append(f'<text x="100" y="{total_top+108}" font-size="72" font-weight="600" fill="#153B59">Participación acumulada</text>')
    for col, center in enumerate(centers):
        value = rows[10][sorted(rows[10])[col]][0]
        x = grid_x + col * step
        out.append(f'<rect x="{x+5}" y="{total_top+5}" width="{cell_w-10}" height="160" rx="7" fill="#EAF0F5"/>')
        out.append(f'<text x="{center}" y="{total_top+108}" text-anchor="middle" font-size="70" font-weight="600" fill="#153B59">{value}</text>')
    out.append('</svg>')
    (ASSETS / "heatmap_v5.svg").write_text("\n".join(out), encoding="utf-8")


def build_sankey() -> None:
    module = sankey_source()
    _, transitions, observed = module.load_and_validate()
    indexed = {(module.PERIOD_KEYS.index(a), module.PERIOD_KEYS.index(b), ca, cb): n
               for (a, b, ca, cb), n in transitions.items()}
    expected = {
        (0, 1, 1, 1): 4, (0, 1, 1, 3): 2, (0, 1, 2, 1): 7,
        (0, 1, 2, 2): 5, (0, 1, 3, 1): 3, (0, 1, 3, 3): 1,
        (1, 2, 1, 1): 5, (1, 2, 1, 2): 9, (1, 2, 2, 2): 5,
        (1, 2, 3, 3): 3,
    }
    if indexed != expected or sum(v for k, v in indexed.items() if k[0] == 0) != 22 or sum(v for k, v in indexed.items() if k[0] == 1) != 22:
        raise ValueError("Los flujos no coinciden con las transiciones corregidas aprobadas.")

    width, height = 1800, 740
    xs, node_w, stack_y, unit, gap = [130, 825, 1520], 160, 140, 24, 7
    tops = {}
    for i, period in enumerate(module.PERIOD_KEYS):
        y = stack_y
        for cluster in (1, 2, 3):
            tops[(i, cluster)] = y
            y += observed[(period, cluster)] * unit + gap
    source_seg, target_seg = {}, {}
    for i in (0, 1):
        for ca in (1, 2, 3):
            y = tops[(i, ca)]
            for key, n in sorted((k, v) for k, v in indexed.items() if k[0] == i and k[2] == ca):
                source_seg[key] = (y, y+n*unit)
                y += n*unit
        for cb in (1, 2, 3):
            y = tops[(i+1, cb)]
            for key, n in sorted((k, v) for k, v in indexed.items() if k[0] == i and k[3] == cb):
                target_seg[key] = (y, y+n*unit)
                y += n*unit

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="sankey-desc">',
           FONT_STYLE, '<title id="sankey-desc">Transición de los departamentos entre perfiles</title>']
    for i, label in enumerate(("Prepandemia", "Pandemia", "Pospandemia")):
        svg.append(f'<text x="{xs[i]+node_w/2}" y="92" text-anchor="middle" font-size="32" font-weight="600" fill="#153B59">{label}</text>')
    occupied, flow_labels = [], []
    for (i, j, ca, cb), n in sorted(indexed.items()):
        sx, ex = xs[i]+node_w, xs[j]
        sy0, sy1 = source_seg[(i,j,ca,cb)]
        ty0, ty1 = target_seg[(i,j,ca,cb)]
        c1x, c2x = sx+(ex-sx)*.44, ex-(ex-sx)*.44
        d = (f'M {sx},{sy0:.2f} C {c1x:.2f},{sy0:.2f} {c2x:.2f},{ty0:.2f} {ex},{ty0:.2f} '
             f'L {ex},{ty1:.2f} C {c2x:.2f},{ty1:.2f} {c1x:.2f},{sy1:.2f} {sx},{sy1:.2f} Z')
        svg.append(f'<path d="{d}" fill="{COLORS[ca]}" fill-opacity="0.42"/>')
        flow_labels.append((i,n,sx,ex,(sy0+sy1)/2,(ty0+ty1)/2))
    for i,n,sx,ex,sy,ty in sorted(flow_labels,key=lambda r:(r[0],-r[1])):
        c1x,c2x=sx+(ex-sx)*.44,ex-(ex-sx)*.44
        x=y=None
        for t in (.5,.38,.62,.28,.72,.18,.82):
            u=1-t
            xx=u**3*sx+3*u*u*t*c1x+3*u*t*t*c2x+t**3*ex
            yy=u**3*sy+3*u*u*t*sy+3*u*t*t*ty+t**3*ty
            if not any(abs(xx-ox)<35 and abs(yy-oy)<28 and i==oi for ox,oy,oi in occupied):
                x,y=xx,yy
                break
        if x is None: x,y=(sx+ex)/2,(sy+ty)/2
        occupied.append((x,y,i))
        color="#FFFFFF" if n>=7 else "#202B33"
        svg.append(f'<text x="{x:.1f}" y="{y+8:.1f}" text-anchor="middle" font-size="30" font-weight="400" fill="{color}">{n}</text>')
    for i,period in enumerate(module.PERIOD_KEYS):
        for cluster in (1,2,3):
            y=tops[(i,cluster)]
            n=observed[(period,cluster)]
            svg.append(f'<rect x="{xs[i]}" y="{y}" width="{node_w}" height="{n*unit}" rx="3" fill="{COLORS[cluster]}"/>')
            svg.append(f'<text x="{xs[i]+node_w/2}" y="{y+n*unit/2+9}" text-anchor="middle" font-size="30" font-weight="500" fill="#FFFFFF">C{cluster} · {n}</text>')
    svg.append('</svg>')
    (ASSETS / "sankey_v5.svg").write_text("\n".join(svg), encoding="utf-8")


if __name__ == "__main__":
    build_maps()
    build_heatmap()
    build_sankey()
    print("V5 presentation SVGs built; data values and corrected transitions preserved.")

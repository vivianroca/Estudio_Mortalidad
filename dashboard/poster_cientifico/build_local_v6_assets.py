#!/usr/bin/env python3
"""Build V6 poster-only figure variants from validated project assets/results."""
from __future__ import annotations

import importlib.util
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

POSTER = Path(__file__).resolve().parent
ASSETS = POSTER / "assets"
OUT = ASSETS / "v6"
ROOT = POSTER.parents[1]
SVG = "{http://www.w3.org/2000/svg}"
COLORS = {"C1": "#0072B2", "C2": "#D55E00", "C3": "#6B6B6B"}
RAMP = ["#F4F4F4", "#BCD2D2", "#8CB3B3", "#508989", "#1B6B6B"]
CAUSES = [
    "Diabetes mellitus", "Infarto del miocardio", "Neumonía",
    "Fibrosis y cirrosis del hígado", "Gastroenteritis y colitis",
    "Accidente cerebrovascular", "COVID-19", "Enfermedad renal crónica",
    "Insuficiencia renal", "Desnutrición proteicocalórica",
]
EXPECTED_SIZES = [(6, 12, 4), (14, 5, 3), (5, 14, 3)]


def font_style() -> str:
    return ("<defs><style>@font-face{font-family:'Source Sans 3';"
            "src:url('../SourceSans3-VF.ttf?v=poster-v6-r1') format('truetype');"
            "font-weight:200 900}text{font-family:'Source Sans 3',sans-serif}</style></defs>")


def build_maps() -> None:
    root = ET.parse(ASSETS / "mapas_v5.svg").getroot()
    paths = root.findall(".//" + SVG + 'path[@class="department"]')
    if len(paths) != 66:
        raise ValueError(f"Se esperaban 66 geometrías departamentales; hay {len(paths)}.")
    periods = ["prepandemia", "pandemia", "pospandemia"]
    for period_i, period in enumerate(periods):
        subset = paths[period_i * 22:(period_i + 1) * 22]
        counts = Counter(p.attrib["data-cluster"] for p in subset)
        expected = {f"C{i+1}": n for i, n in enumerate(EXPECTED_SIZES[period_i])}
        if dict(counts) != expected:
            raise ValueError(f"Conteos de {period} no coinciden: {dict(counts)}")
        out = [('<svg xmlns="http://www.w3.org/2000/svg" width="1810" height="1900" '
                'viewBox="240 420 1810 1900" role="img" aria-label="Mapa departamental de Guatemala">'),
               font_style(), '<title>Asignación departamental del período</title>']
        for path in subset:
            path.attrib["fill"] = COLORS[path.attrib["data-cluster"]]
            # Recenter each source panel into the same local geographic frame.
            x_offsets = (800, 3400, 6000)
            path.attrib["transform"] = f"translate(1150 1370) scale(1.25) translate(-{x_offsets[period_i]} -1015)"
            out.append(ET.tostring(path, encoding="unicode"))
        out.append("</svg>")
        (OUT / f"mapa_{period}.svg").write_text("\n".join(out), encoding="utf-8")


def hexrgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i+2], 16) for i in (1, 3, 5))


def color_at(value: float, vmax: float) -> str:
    t = max(0.0, min(1.0, value / vmax)) if vmax else 0.0
    pos = t * (len(RAMP) - 1)
    lo = min(int(pos), len(RAMP) - 2)
    frac = pos - lo
    a, b = hexrgb(RAMP[lo]), hexrgb(RAMP[lo + 1])
    rgb = tuple(round(x + frac * (y - x)) for x, y in zip(a, b))
    return "#" + "".join(f"{v:02X}" for v in rgb)


def luminance(color: str) -> float:
    rgb = [v / 255 for v in hexrgb(color)]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
    return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]


def build_heatmap() -> None:
    root = ET.parse(ASSETS / "heatmap_v5.svg").getroot()
    rows_by_y: dict[float, list[tuple[float, str]]] = {}
    for node in root.findall(".//" + SVG + "text"):
        value = "".join(node.itertext()).strip()
        if re.fullmatch(r"\d+\.\d%", value):
            x, y = float(node.attrib.get("x", 0)), float(node.attrib.get("y", 0))
            if x >= 1800:
                rows_by_y.setdefault(y, []).append((x, value))
    rows = [sorted(rows_by_y[y]) for y in sorted(rows_by_y) if len(rows_by_y[y]) == 9]
    if len(rows) != 11:
        raise ValueError(f"Se esperaban 10 filas de causas y una acumulada; hay {len(rows)}.")
    values = [[float(v[:-1]) for _, v in row] for row in rows]
    vmax = max(max(row) for row in values[:10])
    if vmax != 15.4:
        raise ValueError(f"Dominio máximo esperado para escala aprobada: 15.4; encontrado {vmax}.")

    width, height = 6900, 2380
    grid_x, step, cell_w, row_h = 1870, 550, 540, 170
    centers = [grid_x + i * step + cell_w / 2 for i in range(9)]
    counts = [6, 12, 4, 14, 5, 3, 5, 14, 3]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Composición porcentual por enfermedad, período y perfil">',
           font_style(), '<title>Composición de los perfiles de mortalidad</title>']
    for group, period in enumerate(("Prepandemia", "Pandemia", "Pospandemia")):
        x = grid_x + (group * 3 + 1.5) * step
        out.append(f'<text x="{x}" y="105" text-anchor="middle" font-size="108" font-weight="600" fill="#1F4E79">{period}</text>')
    out.append('<text x="75" y="190" font-size="88" font-weight="400" fill="#555555">N.º de departamentos</text>')
    for i, center in enumerate(centers):
        cluster = f"C{i % 3 + 1}"
        out.append(f'<text x="{center}" y="190" text-anchor="middle" font-size="88" font-weight="400" fill="#555555">{counts[i]}</text>')
        out.append(f'<text x="{center}" y="285" text-anchor="middle" font-size="100" font-weight="600" fill="{COLORS[cluster]}">{cluster}</text>')
    out.append('<line x1="70" y1="305" x2="6830" y2="305" stroke="#D7DFE6" stroke-width="3"/>')

    def add_row(index: int, top: int, label: str, accumulated: bool = False) -> None:
        row_height = 175 if accumulated else row_h
        label_fill = "#D5E3E0" if accumulated else ("#F5F7F9" if index % 2 else "#FFFFFF")
        out.append(f'<rect x="70" y="{top}" width="1770" height="{row_height}" fill="{label_fill}"/>')
        out.append(f'<line x1="70" y1="{top}" x2="6830" y2="{top}" stroke="#D7DFE6" stroke-width="2"/>')
        out.append(f'<line x1="70" y1="{top+row_height}" x2="6830" y2="{top+row_height}" stroke="#D7DFE6" stroke-width="2"/>')
        font_size = 100 if accumulated else 104
        font_weight = 600 if accumulated else 400
        out.append(f'<text x="100" y="{top+row_height/2+31}" font-size="{font_size}" font-weight="{font_weight}" fill="#202B33">{label}</text>')
        for col, value in enumerate(values[index]):
            fill = "#D5E3E0" if accumulated else color_at(value, vmax)
            text_fill = "#1F4E79" if accumulated else ("#FFFFFF" if luminance(fill) < .37 else "#202B33")
            x = grid_x + col * step
            out.append(f'<rect x="{x+4}" y="{top+4}" width="{cell_w-8}" height="{row_height-8}" rx="5" fill="{fill}"/>')
            out.append(f'<text x="{centers[col]}" y="{top+row_height/2+31}" text-anchor="middle" font-size="100" font-weight="{500 if accumulated else 400}" fill="{text_fill}">{rows[index][col][1]}</text>')

    out.append('<text x="75" y="375" font-size="90" font-weight="500" fill="#1B6B6B">Principales causas de mortalidad</text>')
    for i in range(6):
        add_row(i, 395 + i * row_h, CAUSES[i])
    out.append('<text x="75" y="1455" font-size="90" font-weight="500" fill="#1B6B6B">Causas de interés analítico</text>')
    for i in range(6, 10):
        add_row(i, 1475 + (i - 6) * row_h, CAUSES[i])
    add_row(10, 2170, "Participación acumulada", accumulated=True)
    out.append('</svg>')
    (OUT / "heatmap_composicion.svg").write_text("\n".join(out), encoding="utf-8")


def load_sankey_module():
    path = ROOT / "dashboard/prototipos_visuales/03_sankey_transiciones.py"
    spec = importlib.util.spec_from_file_location("poster_v6_sankey_validation", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def build_sankey() -> None:
    module = load_sankey_module()
    _, transitions, observed = module.load_and_validate()
    indexed = {(module.PERIOD_KEYS.index(a), module.PERIOD_KEYS.index(b), ca, cb): n
               for (a, b, ca, cb), n in transitions.items()}
    expected = {
        (0, 1, 1, 1): 4, (0, 1, 1, 3): 2, (0, 1, 2, 1): 7,
        (0, 1, 2, 2): 5, (0, 1, 3, 1): 3, (0, 1, 3, 3): 1,
        (1, 2, 1, 1): 5, (1, 2, 1, 2): 9, (1, 2, 2, 2): 5,
        (1, 2, 3, 3): 3,
    }
    if indexed != expected:
        raise ValueError("Las transiciones corregidas no coinciden con los conteos aprobados.")

    width, height = 1000, 360
    xs, node_w, start_y, unit, gap = [20, 450, 880], 100, 102, 12, 6
    tops = {}
    for i, period in enumerate(module.PERIOD_KEYS):
        y = start_y
        for c in (1, 2, 3):
            tops[(i, c)] = y
            y += observed[(period, c)] * unit + gap
    source_seg, target_seg = {}, {}
    for i in (0, 1):
        for ca in (1, 2, 3):
            y = tops[(i, ca)]
            for key, n in sorted((k, v) for k, v in indexed.items() if k[0] == i and k[2] == ca):
                source_seg[key] = (y, y + n * unit)
                y += n * unit
        for cb in (1, 2, 3):
            y = tops[(i + 1, cb)]
            for key, n in sorted((k, v) for k, v in indexed.items() if k[0] == i and k[3] == cb):
                target_seg[key] = (y, y + n * unit)
                y += n * unit
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 30 {width} {height}" role="img" aria-label="Transiciones de departamentos entre tres períodos">',
           font_style(), '<title>Transiciones entre perfiles territoriales</title>']
    for i, period in enumerate(("Prepandemia", "Pandemia", "Pospandemia")):
        out.append(f'<text x="{xs[i]+node_w/2}" y="58" text-anchor="middle" font-size="20" font-weight="600" fill="#1F4E79">{period}</text>')
    labels = []
    for (i, j, ca, cb), n in sorted(indexed.items()):
        sx, ex = xs[i] + node_w, xs[j]
        sy0, sy1 = source_seg[(i, j, ca, cb)]
        ty0, ty1 = target_seg[(i, j, ca, cb)]
        c1x, c2x = sx + (ex - sx) * .45, ex - (ex - sx) * .45
        d = (f'M {sx},{sy0} C {c1x},{sy0} {c2x},{ty0} {ex},{ty0} L {ex},{ty1} '
             f'C {c2x},{ty1} {c1x},{sy1} {sx},{sy1} Z')
        out.append(f'<path d="{d}" fill="{COLORS[f"C{ca}"]}" fill-opacity="0.38"/>')
        labels.append((i, n, sx, ex, (sy0 + sy1) / 2, (ty0 + ty1) / 2))
    occupied = []
    for i, n, sx, ex, sy, ty in sorted(labels, key=lambda x: (x[0], -x[1])):
        c1x, c2x = sx + (ex - sx) * .45, ex - (ex - sx) * .45
        pos = None
        for t in (.50, .36, .64, .24, .76, .15, .85):
            u = 1 - t
            xx = u**3*sx + 3*u*u*t*c1x + 3*u*t*t*c2x + t**3*ex
            yy = u**3*sy + 3*u*u*t*sy + 3*u*t*t*ty + t**3*ty
            if not any(abs(xx-a) < 28 and abs(yy-b) < 22 and i == stage for a,b,stage in occupied):
                pos = (xx, yy)
                break
        if pos is None:
            pos = ((sx + ex) / 2, (sy + ty) / 2)
        xx, yy = pos
        occupied.append((xx, yy, i))
        out.append(f'<text x="{xx:.1f}" y="{yy+5:.1f}" text-anchor="middle" font-size="15" font-weight="400" fill="#202B33" stroke="#FFFFFF" stroke-width="2" stroke-linejoin="round" paint-order="stroke fill">{n}</text>')
    for i, period in enumerate(module.PERIOD_KEYS):
        for c in (1, 2, 3):
            y, n = tops[(i, c)], observed[(period, c)]
            out.append(f'<rect x="{xs[i]}" y="{y}" width="{node_w}" height="{n*unit}" rx="3" fill="{COLORS[f"C{c}"]}"/>')
            out.append(f'<text x="{xs[i]+node_w/2}" y="{y+n*unit/2+5}" text-anchor="middle" font-size="15" font-weight="500" fill="#FFFFFF">C{c} · {n}</text>')
    out.append('</svg>')
    (OUT / "sankey_transiciones.svg").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    build_maps()
    build_heatmap()
    build_sankey()
    print(f"Variantes V6 generadas en {OUT}")

#!/usr/bin/env python3
"""Build poster-only SVG variants from approved V2 graphics and corrected results.

This script only changes presentation. It never fits or recalculates a model.
"""
from __future__ import annotations

import html
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POSTER = Path(__file__).resolve().parent
ASSETS = POSTER / "assets"
RESULTS = ROOT / "reports/clustering/estabilidad_temporal_corregida"
FONT = "Source Sans 3"
PERIODS = ["Prepandemia", "Pandemia", "Pospandemia"]
PROFILE_NAMES = {
    (0, 1): "Metabólico-renal", (0, 2): "Cardiovascular", (0, 3): "Infeccioso-nutricional",
    (1, 1): "Metabólico-infeccioso", (1, 2): "Cardiovascular", (1, 3): "Renal-hipertensivo",
    (2, 1): "Cardiorrenal-infeccioso", (2, 2): "Metabólico-cardiorrespiratorio", (2, 3): "Renal-infeccioso",
}
COLORS = {1: "#3A6EA5", 2: "#C96A4A", 3: "#6B8E5E"}
FONT_DEFS = (
    "<defs><style>@font-face{font-family:'Source Sans 3';src:url('SourceSans3-VF.ttf') format('truetype');"
    "font-weight:200 900}text{font-family:'Source Sans 3',Arial,sans-serif}</style></defs>"
)


def esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def corrected_sankey_module():
    path = ROOT / "dashboard/prototipos_visuales/03_sankey_transiciones.py"
    spec = importlib.util.spec_from_file_location("sankey_corrected_source", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def build_mapas() -> None:
    source = (ASSETS / "poster_mapas.svg").read_text(encoding="utf-8")
    # Keep map path data byte-for-byte. The transform only changes scale/position.
    pattern = re.compile(
        r'<path class="department" data-cluster="([^"]+)" d="([^"]+)"[^>]*?'
        r'fill="(#[0-9A-Fa-f]{6})"([^>]*)></path>'
    )
    panel_offsets = [0, 2600, 5200]
    panels: list[list[str]] = [[], [], []]
    path_data: list[str] = []
    for match in pattern.finditer(source):
        cluster, d, fill, tail = match.groups()
        coords = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
        xs = coords[0::2]
        center_x = (min(xs) + max(xs)) / 2
        panel = min(range(3), key=lambda i: abs(center_x - (800 + 2600 * i)))
        offset = panel_offsets[panel]
        target_x = panel * 2300 + 1150
        transform = f"translate({target_x} 1545) scale(1.48) translate({-(offset + 800)} -1015)"
        path_data.append(d)
        panels[panel].append(
            f'<path class="department" data-cluster="{esc(cluster)}" d="{d}" transform="{transform}" '
            f'fill="{fill}" fill-rule="evenodd" stroke="#FFFFFF" stroke-width="2.2" stroke-linejoin="round"/>'
        )
    if len(path_data) != 66 or [len(p) for p in panels] != [22, 22, 22]:
        raise ValueError("La variante cartográfica debe contener 22 departamentos por período.")

    module = corrected_sankey_module()
    _, _, observed = module.load_and_validate()
    expected = [[6, 12, 4], [14, 5, 3], [5, 14, 3]]
    counts = [[int(observed[(module.PERIOD_KEYS[i], c)]) for c in (1, 2, 3)] for i in range(3)]
    if counts != expected:
        raise ValueError(f"Los conteos de los mapas no coinciden con resultados aprobados: {counts}")
    pct = [["27.3", "54.5", "18.2"], ["63.6", "22.7", "13.6"], ["22.7", "63.6", "13.6"]]

    body = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="6900" height="3300" viewBox="0 0 6900 3300" role="img" aria-labelledby="map-desc">',
        FONT_DEFS,
        '<title id="map-desc">Perfiles territoriales por departamento en los tres períodos</title>',
    ]
    for i, period in enumerate(PERIODS):
        x0 = i * 2300
        body.append(f'<text x="{x0+1150}" y="190" text-anchor="middle" font-size="108" font-weight="600" fill="#153B59">{period}</text>')
        body.append(f'<text x="{x0+1150}" y="285" text-anchor="middle" font-size="70" font-weight="400" fill="#555555">{("2009–2019", "2020–2021", "2022–2024")[i]}</text>')
        body.extend(panels[i])
        for cluster in (1, 2, 3):
            y = 2760 + (cluster - 1) * 95
            n = counts[i][cluster - 1]
            body.append(f'<rect x="{x0+75}" y="{y-25}" width="42" height="42" fill="{COLORS[cluster]}"/>')
            body.append(f'<text x="{x0+150}" y="{y+10}" font-size="61" font-weight="400" fill="#202B33">{esc(PROFILE_NAMES[(i, cluster)])}</text>')
            body.append(f'<text x="{x0+2200}" y="{y+10}" text-anchor="end" font-size="62" font-weight="400" fill="#555555">{n} departamentos · {pct[i][cluster-1]}%</text>')
        bar_x, bar_y, bar_w, bar_h = x0 + 100, 3060, 2100, 42
        cursor = bar_x
        for cluster, n in zip((1, 2, 3), counts[i]):
            width = bar_w * n / 22
            body.append(f'<rect x="{cursor:.1f}" y="{bar_y}" width="{width:.1f}" height="{bar_h}" fill="{COLORS[cluster]}"/>')
            cursor += width
    body.append('</svg>')
    output = "\n".join(body)
    if re.findall(r"<path[^>]+d=\"([^\"]+)\"", output) != path_data:
        raise ValueError("La presentación alteró la geometría fuente de algún departamento.")
    (ASSETS / "mapas_v3.svg").write_text(output, encoding="utf-8")


CAUSES = [
    "Diabetes mellitus", "Infarto del miocardio", "Neumonía", "Fibrosis y cirrosis del hígado",
    "Gastroenteritis y colitis", "Accidente cerebrovascular", "COVID-19", "Enfermedad renal crónica",
    "Insuficiencia renal", "Desnutrición proteicocalórica",
]


def build_heatmap() -> None:
    import xml.etree.ElementTree as ET

    root = ET.fromstring((ASSETS / "poster_heatmap.svg").read_text(encoding="utf-8"))
    ns = "{http://www.w3.org/2000/svg}"
    texts = []
    for node in root.iter(ns + "text"):
        value = "".join(node.itertext()).strip()
        if value:
            texts.append((float(node.attrib.get("x", 0)), float(node.attrib.get("y", 0)), value, node.attrib.get("fill", "#153B59")))
    percent_rows: dict[float, dict[float, tuple[str, str]]] = {}
    for x, y, value, color in texts:
        if x >= 1500 and re.fullmatch(r"\d+\.\d%", value):
            percent_rows.setdefault(y, {})[x] = (value, color)
    rows = [percent_rows[y] for y in sorted(percent_rows) if len(percent_rows[y]) == 9]
    # The 10 cause rows and the cumulative row are recovered verbatim from V2.
    if len(rows) != 11:
        raise ValueError(f"Se esperaban 10 filas de causas y la acumulada; se encontraron {len(rows)}.")

    rect_fills: dict[float, dict[float, str]] = {}
    for node in root.iter(ns + "rect"):
        try:
            x, y, h = float(node.attrib.get("x", -1)), float(node.attrib.get("y", -1)), float(node.attrib.get("height", -1))
        except ValueError:
            continue
        if x >= 1275 and h == 210 and node.attrib.get("width") == "610":
            rect_fills.setdefault(y, {})[x] = node.attrib.get("fill", "#FFFFFF")
    fill_rows = [rect_fills[y] for y in sorted(rect_fills)]
    if len(fill_rows) != 10 or any(len(row) != 9 for row in fill_rows):
        raise ValueError("No se recuperaron las 90 celdas originales del heatmap.")

    counts = [[6, 12, 4], [14, 5, 3], [5, 14, 3]]
    col_centers = [1650 + 600 * i for i in range(9)]
    periods = ["Prepandemia", "Pandemia", "Pospandemia"]
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="6900" height="3300" viewBox="0 0 6900 3300" role="img" aria-labelledby="heat-desc">',
        FONT_DEFS,
        '<title id="heat-desc">Porcentaje promedio departamental de diez causas por período y perfil</title>',
    ]
    for i, period in enumerate(periods):
        x = 1350 + i * 1800
        out.append(f'<text x="{x+900}" y="96" text-anchor="middle" font-size="86" font-weight="600" fill="#153B59">{period}</text>')
    out.append('<text x="75" y="178" font-size="56" font-weight="400" fill="#555555">N.º de departamentos</text>')
    out.append('<line x1="70" y1="205" x2="6850" y2="205" stroke="#D7DFE6" stroke-width="3"/>')
    for col, center in enumerate(col_centers):
        n = counts[col // 3][col % 3]
        cluster = col % 3 + 1
        out.append(f'<text x="{center}" y="178" text-anchor="middle" font-size="67" font-weight="400" fill="#555555">{n}</text>')
        out.append(f'<text x="{center}" y="277" text-anchor="middle" font-size="90" font-weight="600" fill="{COLORS[cluster]}">C{cluster}</text>')
    out.append('<text x="75" y="355" font-size="54" font-weight="500" fill="#555555">Principales causas de mortalidad</text>')

    def add_data_row(idx: int, display: str, top: int) -> None:
        rect_top, row_h = top + 5, 235
        fill = "#F4F6F8" if idx % 2 else "#FFFFFF"
        out.append(f'<rect x="70" y="{top}" width="1260" height="245" fill="{fill}"/>')
        out.append(f'<line x1="70" y1="{top}" x2="6850" y2="{top}" stroke="#D7DFE6" stroke-width="3"/>')
        out.append(f'<line x1="70" y1="{top+245}" x2="6850" y2="{top+245}" stroke="#D7DFE6" stroke-width="3"/>')
        words = display.split()
        lines = [display]
        if len(display) > 25:
            line, lines = "", []
            for word in words:
                candidate = f"{line} {word}".strip()
                if line and len(candidate) > 23:
                    lines.append(line); line = word
                else:
                    line = candidate
            if line: lines.append(line)
        if len(lines) == 1:
            out.append(f'<text x="88" y="{top+147}" font-size="104" font-weight="400" fill="#202B33">{esc(lines[0])}</text>')
        else:
            first = top + 112
            for li, line in enumerate(lines[:2]):
                out.append(f'<text x="88" y="{first+58*li}" font-size="99" font-weight="400" fill="#202B33">{esc(line)}</text>')
        values = rows[idx]
        for col, center in enumerate(col_centers):
            value, text_color = values[sorted(values)[col]]
            cell_fill = fill_rows[idx][sorted(fill_rows[idx])[col]]
            x = 1350 + col * 600
            out.append(f'<rect x="{x+5}" y="{rect_top}" width="590" height="{row_h}" rx="9" fill="{cell_fill}"/>')
            out.append(f'<text x="{center}" y="{top+150}" text-anchor="middle" font-size="83" font-weight="400" fill="{text_color}">{value}</text>')

    for i, cause in enumerate(CAUSES[:6]):
        add_data_row(i, cause, 375 + 245 * i)
    out.append('<text x="75" y="1915" font-size="54" font-weight="500" fill="#555555">Causas de interés analítico</text>')
    for j, cause in enumerate(CAUSES[6:]):
        add_data_row(j + 6, cause, 1940 + 245 * j)
    sum_top = 2935
    out.append(f'<rect x="70" y="{sum_top}" width="1260" height="210" fill="#E4EDF5"/>')
    out.append(f'<text x="88" y="{sum_top+128}" font-size="77" font-weight="600" fill="#153B59">Participación acumulada</text>')
    for col, center in enumerate(col_centers):
        value, _ = rows[10][sorted(rows[10])[col]]
        x = 1350 + col * 600
        out.append(f'<rect x="{x+5}" y="{sum_top+5}" width="590" height="200" rx="9" fill="#EAF0F5"/>')
        out.append(f'<text x="{center}" y="{sum_top+128}" text-anchor="middle" font-size="78" font-weight="600" fill="#153B59">{value}</text>')
    out.append('<text x="75" y="3230" font-size="43" font-weight="400" fill="#555555">Mayor intensidad del azul indica mayor participación porcentual. Los valores faltantes se indican con —; este conjunto no presenta faltantes.</text>')
    out.append('</svg>')
    (ASSETS / "heatmap_v3.svg").write_text("\n".join(out), encoding="utf-8")


def cubic(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    q = 1 - t
    return q**3 * p0 + 3*q*q*t*p1 + 3*q*t*t*p2 + t**3*p3


def build_sankey() -> None:
    source = corrected_sankey_module()
    _, transitions, observed = source.load_and_validate()
    expected = {
        (0, 1, 1, 1): 4, (0, 1, 1, 3): 2, (0, 1, 2, 1): 7, (0, 1, 2, 2): 5,
        (0, 1, 3, 1): 3, (0, 1, 3, 3): 1, (1, 2, 1, 1): 5, (1, 2, 1, 2): 9,
        (1, 2, 2, 2): 5, (1, 2, 3, 3): 3,
    }
    indexed = {(source.PERIOD_KEYS.index(a), source.PERIOD_KEYS.index(b), ca, cb): n for (a,b,ca,cb),n in transitions.items()}
    if indexed != expected:
        raise ValueError("Los flujos corregidos no coinciden con los conteos aprobados.")

    width, height = 1500, 1270
    xs, node_w, stack_y, unit, gap = [180, 705, 1230], 90, 300, 38, 16
    top = {}
    for i, period in enumerate(source.PERIOD_KEYS):
        cursor = stack_y
        for cluster in (1,2,3):
            top[(i, cluster)] = cursor
            cursor += observed[(period,cluster)] * unit + gap
    segments_source, segments_target = {}, {}
    for i in (0,1):
        for ca in (1,2,3):
            cursor=top[(i,ca)]
            for key,n in sorted((k,v) for k,v in indexed.items() if k[0]==i and k[2]==ca):
                segments_source[key]=(cursor,cursor+n*unit);cursor+=n*unit
        for cb in (1,2,3):
            cursor=top[(i+1,cb)]
            for key,n in sorted((k,v) for k,v in indexed.items() if k[0]==i and k[3]==cb):
                segments_target[key]=(cursor,cursor+n*unit);cursor+=n*unit

    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="1270" viewBox="0 0 {width} {height}" role="img" aria-labelledby="sankey-desc">', FONT_DEFS,
         '<title id="sankey-desc">Transición de los departamentos entre perfiles</title>']
    labels=["Prepandemia","Pandemia","Pospandemia"]
    for i,label in enumerate(labels):
        out.append(f'<text x="{xs[i]+node_w/2}" y="220" text-anchor="middle" font-size="54" font-weight="600" fill="#153B59">{label}</text>')
    occupied=[]; flow_items=[]
    for (i,j,ca,cb),n in sorted(indexed.items()):
        if i>1: continue
        sx,ex=xs[i]+node_w,xs[j]
        sy0,sy1=segments_source[(i,j,ca,cb)]
        ty0,ty1=segments_target[(i,j,ca,cb)]
        c1x=sx+(ex-sx)*.44;c2x=ex-(ex-sx)*.44
        d=(f'M {sx},{sy0:.2f} C {c1x:.2f},{sy0:.2f} {c2x:.2f},{ty0:.2f} {ex},{ty0:.2f} '
           f'L {ex},{ty1:.2f} C {c2x:.2f},{ty1:.2f} {c1x:.2f},{sy1:.2f} {sx},{sy1:.2f} Z')
        out.append(f'<path d="{d}" fill="{COLORS[ca]}" fill-opacity="0.42" stroke="none"/>')
        flow_items.append((i,n,sx,ex,(sy0+sy1)/2,(ty0+ty1)/2))
    # Labels ride their own ribbons; alternative curve positions prevent collisions.
    for i,n,sx,ex,sy,ty in sorted(flow_items,key=lambda r:(r[0],-r[1])):
        c1x=sx+(ex-sx)*.44;c2x=ex-(ex-sx)*.44
        x=y=None
        for t in (.5,.38,.62,.28,.72,.18,.82):
            xx=cubic(sx,c1x,c2x,ex,t);yy=cubic(sy,sy,ty,ty,t)
            if not any(abs(xx-ox)<40 and abs(yy-oy)<34 and i==oi for ox,oy,oi in occupied):
                x,y=xx,yy;break
        if x is None:x,y=cubic(sx,c1x,c2x,ex,.5),cubic(sy,sy,ty,ty,.5)
        occupied.append((x,y,i))
        color="#FFFFFF" if n>=7 else "#202B33"
        out.append(f'<text x="{x:.1f}" y="{y+11:.1f}" text-anchor="middle" font-size="36" font-weight="400" fill="{color}">{n}</text>')
    for i,period in enumerate(source.PERIOD_KEYS):
        for cluster in (1,2,3):
            y=top[(i,cluster)]; n=observed[(period,cluster)]
            out.append(f'<rect x="{xs[i]}" y="{y}" width="{node_w}" height="{n*unit}" rx="3" fill="{COLORS[cluster]}"/>')
            out.append(f'<text x="{xs[i]+node_w/2}" y="{y+n*unit/2+12}" text-anchor="middle" font-size="34" font-weight="500" fill="#FFFFFF">C{cluster} · {n}</text>')
    out.append('</svg>')
    (ASSETS / "sankey_v3.svg").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    build_mapas()
    build_heatmap()
    build_sankey()
    print("V3 poster SVG variants created from the approved corrected outputs.")

#!/usr/bin/env python3
"""Create poster V7 presentation assets from corrected, existing results."""
from __future__ import annotations

import csv
import importlib.util
import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

POSTER = Path(__file__).resolve().parent
ASSETS = POSTER / "assets"
SOURCE = POSTER / "assets" / "v6"
OUT = ASSETS / "v7"
RESULTS = POSTER.parents[1] / "reports/clustering/estabilidad_temporal_corregida"
SVG_NS = "{http://www.w3.org/2000/svg}"
CLUSTER = {"C1": "#0072B2", "C2": "#D55E00", "C3": "#6B6B6B"}
RAMP = ["#E8F1F0", "#BCD2D2", "#8CB3B3", "#508989", "#1B6B6B"]
PERIODS = ["Prepandemia", "Pandemia", "Pospandemia"]
PERIOD_KEYS = ["Prepandemia (2009–2019)", "Pandemia (2020–2021)", "Pospandemia (2022–2024)"]
CAUSES = [
    "Diabetes mellitus", "Infarto del miocardio", "Neumonía",
    "Fibrosis y cirrosis del hígado", "Gastroenteritis y colitis",
    "Accidente cerebrovascular", "COVID-19", "Enfermedad renal crónica",
    "Insuficiencia renal", "Desnutrición proteicocalórica",
]
SOURCE_CAUSE = {
    "Gastroenteritis y colitis": "Otras gastroenteritis y colitis de origen infeccioso y no especificado",
    "Accidente cerebrovascular": "Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico",
}
EXPECTED_SIZES = [(6, 12, 4), (14, 5, 3), (5, 14, 3)]
EXPECTED_TRANSITIONS = {
    (0, 1, 1, 1): 4, (0, 1, 1, 3): 2, (0, 1, 2, 1): 7,
    (0, 1, 2, 2): 5, (0, 1, 3, 1): 3, (0, 1, 3, 3): 1,
    (1, 2, 1, 1): 5, (1, 2, 1, 2): 9, (1, 2, 2, 2): 5,
    (1, 2, 3, 3): 3,
}
FONT_STYLE = (
    "<defs><style>@font-face{font-family:'Source Sans 3';"
    "src:url('../SourceSans3-VF.ttf?v=poster-v7') format('truetype');"
    "font-weight:200 900}text{font-family:'Source Sans 3'}</style></defs>"
)


def esc(value: str) -> str:
    return (value.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def color_at(value: float, vmax: float) -> str:
    if value == 0:
        return "#FFFFFF"
    pos = max(0.0, min(1.0, value / vmax)) * (len(RAMP) - 1)
    lo = min(int(pos), len(RAMP) - 2)
    frac = pos - lo
    a, b = rgb(RAMP[lo]), rgb(RAMP[lo + 1])
    return "#" + "".join(f"{round(x + frac * (y - x)):02X}" for x, y in zip(a, b))


def luminance(color: str) -> float:
    channels = [x / 255 for x in rgb(color)]
    linear = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in channels]
    return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]


def display_percent(value: float) -> str:
    if value == 0:
        return "0%"
    if 0 < value < 1:
        return "&lt;1%"
    rounded = Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return f"{rounded}%"


def copy_map_variants() -> None:
    expected = [dict(zip(("C1", "C2", "C3"), values)) for values in EXPECTED_SIZES]
    for i, name in enumerate(("prepandemia", "pandemia", "pospandemia")):
        source = SOURCE / f"mapa_{name}.svg"
        root = ET.parse(source).getroot()
        paths = root.findall(".//" + SVG_NS + "path")
        if len(paths) != 22:
            raise ValueError(f"El mapa {name} no contiene 22 geometrías.")
        counts = Counter(path.attrib.get("data-cluster") for path in paths)
        if dict(counts) != expected[i]:
            raise ValueError(f"Conteos del mapa {name} inesperados: {dict(counts)}")
        for path in paths:
            if path.attrib.get("fill") != CLUSTER[path.attrib.get("data-cluster", "")]:
                raise ValueError(f"Color no aprobado en {name}.")
        text = source.read_text(encoding="utf-8").replace("poster-v6-r1", "poster-v7")
        (OUT / f"mapa_{name}.svg").write_text(text, encoding="utf-8")


def corrected_values() -> tuple[dict, list, list]:
    source = RESULTS / "composicion_perfiles_detalle.csv"
    records = list(csv.DictReader(source.open(encoding="utf-8-sig", newline="")))
    included = [r for r in records if r["version"] == "COVID-19 incluido"]
    lookup = {}
    for row in included:
        label = row["causa_generalizada_v2"]
        selected = next((cause for cause in CAUSES if SOURCE_CAUSE.get(cause, cause) == label), None)
        if selected:
            key = (row["periodo"], int(row["cluster_alineado"]), selected)
            lookup[key] = float(row["promedio_departamental_cluster_pct"])
    expected_keys = {(period, c, cause) for period in PERIOD_KEYS for c in (1, 2, 3) for cause in CAUSES}
    if set(lookup) != expected_keys:
        missing = sorted(expected_keys - set(lookup))
        raise ValueError(f"La composición corregida no tiene los 90 valores completos: {missing[:3]}")
    sizes_csv = list(csv.DictReader((RESULTS / "departamentos_por_cluster.csv").open(encoding="utf-8-sig", newline="")))
    sizes = {(r["periodo"], int(r["cluster_alineado"])): int(r["departamentos"])
             for r in sizes_csv if r["version"] == "COVID-19 incluido"}
    for i, period in enumerate(PERIOD_KEYS):
        observed = tuple(sizes[(period, c)] for c in (1, 2, 3))
        if observed != EXPECTED_SIZES[i]:
            raise ValueError(f"Conteos corregidos inesperados para {period}: {observed}")
    accumulated = {(period, c): sum(lookup[(period, c, cause)] for cause in CAUSES)
                   for period in PERIOD_KEYS for c in (1, 2, 3)}
    return lookup, [sizes[(period, c)] for period in PERIOD_KEYS for c in (1, 2, 3)], [accumulated]


def build_heatmap() -> None:
    values, counts, accum_list = corrected_values()
    accumulated = accum_list[0]
    vmax = max(values.values())
    # Keep one fixed continuous domain for all 90 cause cells.
    width, height = 6900, 2630
    label_x, grid_x, step, cell_w = 75, 1870, 550, 540
    centers = [grid_x + c * step + cell_w / 2 for c in range(9)]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Composición de diez causas en nueve perfiles">', FONT_STYLE]
    for group, period in enumerate(PERIODS):
        x = grid_x + (group * 3 + 1.5) * step - 5
        out.append(f'<text x="{x}" y="112" text-anchor="middle" font-size="126" font-weight="600" fill="#1F4E79">{period}</text>')
    out.append(f'<text x="{label_x}" y="218" font-size="96" font-weight="400" fill="#555555">N.º de departamentos</text>')
    for col, center in enumerate(centers):
        count = counts[col]
        cluster = f"C{col % 3 + 1}"
        out.append(f'<text x="{center}" y="218" text-anchor="middle" font-size="100" font-weight="400" fill="#202B33">{count}</text>')
        out.append(f'<text x="{center}" y="318" text-anchor="middle" font-size="112" font-weight="600" fill="{CLUSTER[cluster]}">{cluster}</text>')
    out.append(f'<line x1="60" y1="345" x2="6840" y2="345" stroke="#D7DFE6" stroke-width="3"/>')
    row_h = 184

    def add_category(y: int, label: str) -> None:
        out.append(f'<rect x="60" y="{y-68}" width="6780" height="95" fill="#F5F7F9"/>')
        out.append(f'<text x="{label_x}" y="{y}" font-size="110" font-weight="400" fill="#1B6B6B">{esc(label)}</text>')
        out.append(f'<line x1="60" y1="{y+32}" x2="6840" y2="{y+32}" stroke="#D7DFE6" stroke-width="2"/>')

    def add_cause_row(index: int, top: int, cause: str) -> None:
        row_fill = "#F4F6F8" if index % 2 else "#FFFFFF"
        out.append(f'<rect x="60" y="{top}" width="1780" height="{row_h}" fill="{row_fill}"/>')
        out.append(f'<line x1="60" y1="{top}" x2="6840" y2="{top}" stroke="#D7DFE6" stroke-width="2"/>')
        out.append(f'<line x1="60" y1="{top+row_h}" x2="6840" y2="{top+row_h}" stroke="#D7DFE6" stroke-width="2"/>')
        out.append(f'<text x="{label_x}" y="{top+row_h/2+35}" font-size="110" font-weight="400" fill="#202B33">{esc(cause)}</text>')
        for col in range(9):
            period = PERIOD_KEYS[col // 3]
            cluster = col % 3 + 1
            value = values[(period, cluster, cause)]
            fill = color_at(value, vmax)
            ink = "#FFFFFF" if luminance(fill) < .37 else "#202B33"
            x = grid_x + col * step
            out.append(f'<rect x="{x+4}" y="{top+4}" width="{cell_w-8}" height="{row_h-8}" fill="{fill}" stroke="#FFFFFF" stroke-width="3"/>')
            out.append(f'<text x="{centers[col]}" y="{top+row_h/2+38}" text-anchor="middle" font-size="115" font-weight="400" fill="{ink}">{display_percent(value)}</text>')

    add_category(415, "Principales causas de mortalidad")
    top = 455
    for index, cause in enumerate(CAUSES[:6]):
        add_cause_row(index, top, cause)
        top += row_h
    add_category(top + 42, "Causas de interés analítico")
    top += 88
    for index, cause in enumerate(CAUSES[6:], start=6):
        add_cause_row(index, top, cause)
        top += row_h
    out.append(f'<rect x="60" y="{top}" width="6780" height="190" fill="#E8F1F0" stroke="#D7DFE6" stroke-width="2"/>')
    out.append(f'<text x="{label_x}" y="{top+124}" font-size="110" font-weight="600" fill="#202B33">Participación acumulada</text>')
    for col in range(9):
        period = PERIOD_KEYS[col // 3]
        value = accumulated[(period, col % 3 + 1)]
        x = grid_x + col * step
        out.append(f'<text x="{centers[col]}" y="{top+124}" text-anchor="middle" font-size="115" font-weight="400" fill="#202B33">{display_percent(value)}</text>')
    out.append('</svg>')
    (OUT / "heatmap_composicion.svg").write_text("\n".join(out), encoding="utf-8")

    with (OUT / "heatmap_valores_v7.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["enfermedad", *[f"{p} C{c}" for p in PERIODS for c in (1, 2, 3)], "participacion_acumulada"])
        for cause in CAUSES:
            writer.writerow([cause, *[format(values[(period, c, cause)], ".15g") for period in PERIOD_KEYS for c in (1, 2, 3)], ""])
        writer.writerow(["Participación acumulada", *[format(accumulated[(period, c)], ".15g") for period in PERIOD_KEYS for c in (1, 2, 3)]])


def validate_transitions() -> None:
    script = POSTER.parents[1] / "dashboard/prototipos_visuales/03_sankey_transiciones.py"
    spec = importlib.util.spec_from_file_location("poster_v7_sankey_check", script)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    _, transitions, _ = module.load_and_validate()
    indexed = {(module.PERIOD_KEYS.index(a), module.PERIOD_KEYS.index(b), ca, cb): count
               for (a, b, ca, cb), count in transitions.items()}
    if indexed != EXPECTED_TRANSITIONS:
        raise ValueError("Las transiciones corregidas no coinciden con los valores aprobados.")
    for i in (0, 1):
        if sum(n for (a, _, _, _), n in indexed.items() if a == i) != 22:
            raise ValueError(f"La transición {i+1} no suma 22.")
    src = SOURCE / "sankey_transiciones.svg"
    text = src.read_text(encoding="utf-8").replace("poster-v6-r1", "poster-v7").replace('font-size="20"', 'font-size="17.5"')
    (OUT / "sankey_transiciones.svg").write_text(text, encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    copy_map_variants()
    build_heatmap()
    validate_transitions()
    print(f"Assets V7 generados y validados: {OUT}")


if __name__ == "__main__":
    main()

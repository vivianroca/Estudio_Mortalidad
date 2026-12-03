#!/usr/bin/env python3
"""Build prototype 02 from corrected, aggregated temporal-clustering outputs.

This script does not access microdata and does not fit or rerun any model.
"""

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
RESULTS = ROOT / "reports/clustering/estabilidad_temporal_corregida"
ASSETS = OUT / "assets"

PERIODS = [
    ("Prepandemia (2009–2019)", "Prepandemia", "2009–2019"),
    ("Pandemia (2020–2021)", "Pandemia", "2020–2021"),
    ("Pospandemia (2022–2024)", "Pospandemia", "2022–2024"),
]
COLORS = {1: "#3A6EA5", 2: "#C96A4A", 3: "#6B8E5E"}
INK = "#16324F"
MUTED = "#536579"
GRID = "#DCE5ED"
PALE = "#F4F7FA"

# The concise labels are display labels. Exact V2 category names are retained
# in the backing table and are asserted against the corrected feature catalog.
CAUSES = [
    ("Diabetes mellitus", "Diabetes mellitus", "Principal"),
    ("Infarto del miocardio", "Infarto del miocardio", "Principal"),
    ("Neumonía", "Neumonía", "Principal"),
    ("Fibrosis y cirrosis del hígado", "Fibrosis y cirrosis del hígado", "Principal"),
    ("Gastroenteritis y colitis", "Otras gastroenteritis y colitis de origen infeccioso y no especificado", "Principal"),
    ("Accidente cerebrovascular", "Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico", "Principal"),
    ("COVID-19", "COVID-19", "Interés analítico"),
    ("Enfermedad renal crónica", "Enfermedad renal crónica", "Interés analítico"),
    ("Insuficiencia renal", "Insuficiencia renal", "Interés analítico"),
    ("Desnutrición proteicocalórica", "Desnutrición proteicocalórica", "Interés analítico"),
]
PROFILE_NAMES = {
    ("Prepandemia (2009–2019)", 1): "Metabólico-renal",
    ("Prepandemia (2009–2019)", 2): "Cardiovascular",
    ("Prepandemia (2009–2019)", 3): "Infeccioso-nutricional",
    ("Pandemia (2020–2021)", 1): "Metabólico-infeccioso",
    ("Pandemia (2020–2021)", 2): "Cardiovascular",
    ("Pandemia (2020–2021)", 3): "Renal-hipertensivo",
    ("Pospandemia (2022–2024)", 1): "Cardiorrenal-infeccioso",
    ("Pospandemia (2022–2024)", 2): "Metabólico-cardiorrespiratorio",
    ("Pospandemia (2022–2024)", 3): "Renal-infeccioso",
}


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def mix_color(value: float, vmax: float) -> str:
    """Common sequential blue scale; exactly-zero cells have a distinct fill."""
    if value == 0:
        return "#F1F4F7"
    t = max(0.0, min(1.0, value / vmax))
    # ColorBrewer-like light-to-deep blue ramp, interpolated continuously.
    stops = [(0.0, (239, 246, 255)), (0.35, (147, 197, 232)), (0.7, (59, 130, 190)), (1.0, (24, 72, 125))]
    for i in range(len(stops) - 1):
        if t <= stops[i + 1][0]:
            x0, c0 = stops[i]
            x1, c1 = stops[i + 1]
            f = (t - x0) / (x1 - x0)
            rgb = tuple(round(a + f * (b - a)) for a, b in zip(c0, c1))
            return "#%02X%02X%02X" % rgb
    return "#18487D"


def luminance(hex_color: str) -> float:
    values = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def load_values():
    detail = pd.read_csv(RESULTS / "composicion_perfiles_detalle.csv")
    detail = detail[detail["version"].eq("COVID-19 incluido")].copy()
    feature_catalog = pd.read_csv(RESULTS / "caracteristicas_modelo_v2.csv")
    counts = pd.read_csv(RESULTS / "departamentos_por_cluster.csv")
    counts = counts[counts["version"].eq("COVID-19 incluido")].copy()

    expected = {exact for _, exact, _ in CAUSES}
    present = set(feature_catalog["causa_generalizada_v2"].astype(str))
    absent = expected - present
    if absent:
        raise ValueError(f"Categorías pedidas no presentes en las características V2: {sorted(absent)}")
    if len(feature_catalog) != 20 or feature_catalog["causa_generalizada_v2"].duplicated().any():
        raise ValueError("La lista de características corregidas no contiene 20 causas únicas.")

    selected = detail[detail["causa_generalizada_v2"].isin(expected)]
    if selected.duplicated(["periodo", "cluster_alineado", "causa_generalizada_v2"]).any():
        raise ValueError("Hay filas duplicadas en la composición de perfil para las causas seleccionadas.")
    if len(selected) != 90 or selected["promedio_departamental_cluster_pct"].isna().any():
        raise ValueError(f"Se esperaban 90 celdas completas; se encontraron {len(selected)}.")

    counts = counts[counts["periodo"].isin([p[0] for p in PERIODS])]
    counts_map = {(r.periodo, int(r.cluster_alineado)): int(r.departamentos) for r in counts.itertuples()}
    if len(counts_map) != 9 or any(sum(counts_map[(p[0], c)] for c in (1, 2, 3)) != 22 for p in PERIODS):
        raise ValueError("Los conteos de departamento no suman 22 en cada período.")

    # Assert that the six requested primary causes equal the first six categories
    # ranked by V2 deaths; the display order remains the user-requested order.
    ranked = feature_catalog.sort_values("defunciones_catalogo_v2", ascending=False)
    top6 = set(ranked.head(6)["causa_generalizada_v2"].astype(str))
    main6 = {exact for _, exact, group in CAUSES if group == "Principal"}
    if top6 != main6:
        raise ValueError(f"Las seis causas principales no coinciden con Top 6 V2: {top6 ^ main6}")
    return selected, feature_catalog, counts_map


def render_svg(selected: pd.DataFrame, feature_catalog: pd.DataFrame, counts_map: dict[tuple[str, int], int]) -> tuple[str, dict]:
    # Fixed poster dimensions: 23 × 11.73 inches at 300 dpi.
    width, height = 6900, 3520
    left, label_w, cell_w = 70, 1200, 620
    table_x = left + label_w
    top = 170
    group_h, cluster_h = 130, 570
    main_header_y = top + group_h + cluster_h
    rows = [
        ("section", "Principales causas de mortalidad"),
        *[("cause", display) for display, _, group in CAUSES if group == "Principal"],
        ("section", "Causas de interés analítico"),
        *[("cause", display) for display, _, group in CAUSES if group == "Interés analítico"],
        ("sum", "Participación acumulada"),
    ]
    y0 = main_header_y + 32
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="23in" height="11.7333in" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Composición de los perfiles de mortalidad</title>',
        '<desc id="desc">Heatmap de diez causas en nueve combinaciones de período y perfil. Las celdas muestran el promedio porcentual departamental.</desc>',
        '<defs><linearGradient id="scale" x1="0" x2="1"><stop offset="0%" stop-color="#EFF6FF"/><stop offset="35%" stop-color="#93C5E8"/><stop offset="70%" stop-color="#3B82BE"/><stop offset="100%" stop-color="#18487D"/></linearGradient></defs>',
        f'<rect width="{width}" height="{height}" fill="#FFFFFF"/>',
        f'<g font-family="Inter, Avenir Next, Arial, sans-serif" fill="{INK}">',
        '<text x="70" y="96" font-size="108" font-weight="750">Composición de los perfiles de mortalidad</text>',
        f'<text x="70" y="148" font-size="36" fill="{MUTED}">Participación porcentual promedio de cada causa de muerte dentro de los perfiles departamentales · Guatemala, 2009–2024</text>',
    ]

    # Period bands and profile labels.
    for pi, (period, period_title, years) in enumerate(PERIODS):
        gx = table_x + pi * 3 * cell_w
        parts.append(f'<rect x="{gx}" y="{top}" width="{3*cell_w}" height="{group_h-9}" rx="15" fill="#EAF0F5"/>')
        parts.append(f'<text x="{gx+3*cell_w/2}" y="{top+103}" text-anchor="middle" font-size="98" font-weight="750">{esc(period_title)} · {esc(years)}</text>')
        for ci in range(3):
            cluster = ci + 1
            x = gx + ci * cell_w
            n = counts_map[(period, cluster)]
            name = PROFILE_NAMES[(period, cluster)]
            parts.append(f'<rect x="{x+5}" y="{top+group_h+3}" width="{cell_w-10}" height="{cluster_h-10}" rx="15" fill="#FFFFFF" stroke="{GRID}" stroke-width="2"/>')
            parts.append(f'<rect x="{x+5}" y="{top+group_h+3}" width="{cell_w-10}" height="18" rx="8" fill="{COLORS[cluster]}"/>')
            parts.append(f'<text x="{x+cell_w/2}" y="{top+group_h+96}" text-anchor="middle" font-size="100" font-weight="800" fill="{COLORS[cluster]}">C{cluster}</text>')
            profile_lines = wrap_profile(name)
            for line_no, line in enumerate(profile_lines):
                parts.append(f'<text x="{x+cell_w/2}" y="{top+group_h+178+line_no*88}" text-anchor="middle" font-size="82" font-weight="700">{esc(line)}</text>')
            parts.append(f'<text x="{x+cell_w/2}" y="{top+group_h+460}" text-anchor="middle" font-size="78" font-weight="750" fill="{MUTED}">{n}</text>')
            parts.append(f'<text x="{x+cell_w/2}" y="{top+group_h+525}" text-anchor="middle" font-size="70" font-weight="650" fill="{MUTED}">departamentos</text>')

    # Column-level counts agree with prototype 01 and sum to 22.
    values = {}
    all_vals = selected["promedio_departamental_cluster_pct"].astype(float)
    vmax = float(all_vals.max())
    for row in selected.itertuples():
        values[(row.periodo, int(row.cluster_alineado), row.causa_generalizada_v2)] = float(row.promedio_departamental_cluster_pct)

    y = y0
    main_n = 0
    cell_records = []
    cumulative_records = []
    for kind, label in rows:
        row_h = 110 if kind == "section" else (195 if kind == "sum" else 190)
        if kind == "section":
            if main_n:
                parts.append(f'<line x1="{left}" y1="{y+8}" x2="{table_x+9*cell_w}" y2="{y+8}" stroke="#9AABBA" stroke-width="4"/>')
            parts.append(f'<text x="{left}" y="{y+92}" font-size="90" font-weight="850" letter-spacing="1.2" fill="{MUTED}">{esc(label.upper())}</text>')
            y += row_h
            if main_n == 0:
                main_n = 1
            continue

        if kind == "sum":
            parts.append(f'<rect x="{left}" y="{y}" width="{label_w}" height="{row_h-6}" fill="#E4EDF5"/>')
            parts.append(f'<text x="{left+18}" y="{y+72}" font-size="90" font-weight="850">Participación</text>')
            parts.append(f'<text x="{left+18}" y="{y+160}" font-size="90" font-weight="850">acumulada</text>')
            for pi, (period, _, _) in enumerate(PERIODS):
                for ci in range(3):
                    cluster=ci+1; col=pi*3+ci; x=table_x+col*cell_w
                    total=sum(values[(period,cluster,exact)] for _,exact,_ in CAUSES)
                    cumulative_records.append({"tipo_fila":"Participación acumulada","periodo":period,"cluster":f"C{cluster}","departamentos":counts_map[(period,cluster)],"causa_visible":"Participación acumulada","causa_generalizada_v2":"","promedio_departamental_cluster_pct":total,"valor_mostrado_pct":round(total,1)})
                    parts.append(f'<rect x="{x+5}" y="{y+5}" width="{cell_w-10}" height="{row_h-16}" rx="9" fill="#EAF0F5" stroke="#FFFFFF" stroke-width="4"/>')
                    parts.append(f'<text x="{x+cell_w/2}" y="{y+132}" text-anchor="middle" font-size="78" font-weight="850">{total:.1f}%</text>')
            y += row_h
            continue

        display, exact, group = next(c for c in CAUSES if c[0] == label)
        label_lines = wrap_label(display, 20)
        first_baseline = y + (82 if len(label_lines) > 1 else 132)
        for line_no, line in enumerate(label_lines):
            parts.append(f'<text x="{left+18}" y="{first_baseline+line_no*82}" font-size="96" font-weight="650">{esc(line)}</text>')
        for pi, (period, _, _) in enumerate(PERIODS):
            for ci in range(3):
                cluster=ci+1; col=pi*3+ci; x=table_x+col*cell_w
                val=values[(period,cluster,exact)]
                fill=mix_color(val,vmax)
                text_color=INK if luminance(fill)>0.45 else "#FFFFFF"
                label_value=f"{val:.1f}%"
                parts.append(f'<rect x="{x+5}" y="{y+5}" width="{cell_w-10}" height="{row_h-10}" rx="9" fill="{fill}" stroke="#FFFFFF" stroke-width="4"/>')
                parts.append(f'<text x="{x+cell_w/2}" y="{y+132}" text-anchor="middle" font-size="78" font-weight="700" fill="{text_color}">{label_value}</text>')
                cell_records.append({"tipo_fila":"causa","bloque":group,"periodo":period,"cluster":f"C{cluster}","perfil_descriptivo":PROFILE_NAMES[(period,cluster)],"departamentos":counts_map[(period,cluster)],"causa_visible":display,"causa_generalizada_v2":exact,"promedio_departamental_cluster_pct":val,"valor_mostrado_pct":round(val,1)})
        y += row_h

    # Shared legend: use actual values, not normalized row/column scores.
    lx, ly, lw = 4250, 3320, 1380
    parts.append(f'<text x="{left}" y="{height-48}" font-size="38" fill="{MUTED}">Escala común · porcentaje promedio dentro del perfil; celdas gris claro = 0.0%; guion = dato faltante.</text>')
    parts.append(f'<text x="{lx}" y="{ly-52}" font-size="58" font-weight="700" fill="{MUTED}">Participación promedio (%)</text>')
    parts.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="54" rx="27" fill="url(#scale)"/>')
    for frac in (0, .25, .5, .75, 1):
        val=vmax*frac; tx=lx+lw*frac
        parts.append(f'<line x1="{tx}" y1="{ly+52}" x2="{tx}" y2="{ly+68}" stroke="{MUTED}" stroke-width="3"/>')
        parts.append(f'<text x="{tx}" y="{ly+105}" text-anchor="middle" font-size="50" fill="{MUTED}">{val:.1f}%</text>')
    parts.append(f'<rect x="{lx+lw+90}" y="{ly}" width="52" height="52" rx="8" fill="#F1F4F7" stroke="{GRID}"/>')
    parts.append(f'<text x="{lx+lw+158}" y="{ly+43}" font-size="48" fill="{MUTED}">0.0%</text>')
    parts.append(f'<rect x="{lx+lw+355}" y="{ly}" width="52" height="52" rx="8" fill="#E2E6EA" stroke="{GRID}"/>')
    parts.append(f'<text x="{lx+lw+423}" y="{ly+43}" font-size="48" fill="{MUTED}">— faltante</text>')
    parts.append('</g></svg>')
    counts_by_cause = feature_catalog.set_index("causa_generalizada_v2")["defunciones_catalogo_v2"].to_dict()
    for record in cell_records:
        record["defunciones_catalogo_v2"] = int(counts_by_cause[record["causa_generalizada_v2"]])
    for record in cumulative_records:
        record["bloque"] = ""
        record["perfil_descriptivo"] = PROFILE_NAMES[(record["periodo"], int(record["cluster"][1:]))]
        record["defunciones_catalogo_v2"] = ""
    records = cell_records + cumulative_records
    return "\n".join(parts), {"values": values, "vmax": vmax, "records": records, "selected": selected}


def wrap_label(text: str, max_len: int) -> list[str]:
    if len(text) <= max_len:
        return [text]
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if line and len(candidate) > max_len:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def wrap_profile(text: str) -> list[str]:
    if text == "Metabólico-cardiorrespiratorio":
        return ["Metabólico-", "cardio-", "respiratorio"]
    if text == "Cardiovascular":
        return ["Cardio", "vascular"]
    if "-" in text:
        first, rest = text.split("-", 1)
        return [first + "-", rest]
    return [text]


def write_csv(records: list[dict]) -> None:
    path=OUT/"assets/heatmap_composicion_valores.csv"
    cols=["tipo_fila","bloque","periodo","cluster","perfil_descriptivo","departamentos","causa_visible","causa_generalizada_v2","defunciones_catalogo_v2","promedio_departamental_cluster_pct","valor_mostrado_pct"]
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=cols,extrasaction="ignore")
        writer.writeheader(); writer.writerows(records)


def render_html_heatmap(meta: dict, counts_map: dict[tuple[str, int], int]) -> str:
    values = meta["values"]
    vmax = meta["vmax"]
    pieces = ['<div class="heatmap-grid" role="grid" aria-label="Composición porcentual de enfermedades por período y perfil">']
    pieces.append('<div class="period-corner">Causas</div>')
    for period, period_title, years in PERIODS:
        pieces.append(f'<div class="period-band" style="grid-column:span 3">{esc(period_title)} <span>{esc(years)}</span></div>')
    pieces.append('<div class="cluster-corner">Causa</div>')
    for period, _, _ in PERIODS:
        for cluster in (1, 2, 3):
            name = PROFILE_NAMES[(period, cluster)]
            n = counts_map[(period, cluster)]
            # Add a soft break inside the longest compound while preserving its visible wording.
            safe_name = esc(name).replace("Cardiovascular", "Cardio<wbr>vascular").replace("cardiorrespiratorio", "cardio<wbr>respiratorio")
            pieces.append(
                f'<div class="cluster-head" style="--cluster:{COLORS[cluster]}">'
                f'<b class="cluster-id">C{cluster}</b><span class="profile-name">{safe_name}</span>'
                f'<span class="cluster-count">{n} departamentos</span></div>'
            )

    for display, exact, group in CAUSES:
        if display == "COVID-19":
            pieces.append('<div class="section-row">Causas de interés analítico</div>')
        elif display == "Diabetes mellitus":
            pieces.append('<div class="section-row">Principales causas de mortalidad</div>')
        pieces.append(f'<div class="cause-name" title="{esc(exact)}">{esc(display)}</div>')
        for period, _, _ in PERIODS:
            for cluster in (1, 2, 3):
                value = values[(period, cluster, exact)]
                fill = mix_color(value, vmax)
                fg = INK if luminance(fill) > 0.45 else "#FFFFFF"
                label = f"{value:.1f}%"
                aria = f"{esc(exact)}; {esc(period)}; C{cluster} {esc(PROFILE_NAMES[(period,cluster)])}; {label}"
                pieces.append(f'<div class="value-cell" role="gridcell" aria-label="{aria}" style="--cell:{fill};--cell-text:{fg}">{label}</div>')

    pieces.append('<div class="sum-label">Participación acumulada</div>')
    for period, _, _ in PERIODS:
        for cluster in (1, 2, 3):
            value = sum(values[(period, cluster, exact)] for _, exact, _ in CAUSES)
            pieces.append(f'<div class="sum-cell" role="gridcell" aria-label="Participación acumulada; {esc(period)}; C{cluster}; {value:.1f}%">{value:.1f}%</div>')
    pieces.append('</div>')
    return "\n".join(pieces)


def write_page(svg: str, meta: dict, counts_map: dict[tuple[str, int], int]) -> None:
    svg_path=ASSETS/"heatmap_composicion.svg"
    svg_path.write_text(svg+"\n",encoding="utf-8")
    html_path=OUT/"02_heatmap_composicion.html"
    grid = render_html_heatmap(meta, counts_map)
    html_path.write_text(f'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Composición de los perfiles de mortalidad</title><link rel="stylesheet" href="css/02_heatmap.css"></head>
<body><main class="page"><header class="page-header"><p class="eyebrow">ESTUDIO DE MORTALIDAD · GUATEMALA</p><h1>Composición de los perfiles de mortalidad</h1><p class="subtitle">Participación porcentual promedio de cada causa de muerte dentro de los perfiles departamentales · 2009–2024</p></header>
<div class="heatmap-viewport">{grid}</div>
<p class="figure-note">Las seis causas principales son el conjunto Top 6 por defunciones del catálogo V2 (Neumonía ocupa el segundo lugar e Infarto del miocardio el tercero; se conserva el orden visual solicitado). “Gastroenteritis y colitis” y “Accidente cerebrovascular” son etiquetas de presentación; la tabla conserva sus categorías exactas. Las cuatro causas analíticas también están en las características del Top 20 corregido: COVID-19 promedia 0.0% antes de la pandemia, entre 8.3% y 10.5% durante ella y menos de 1% en la pospandemia.</p>
<section class="scale-row"><div class="scale-title">Participación promedio (%)</div><div class="gradient-wrap"><div class="gradient"></div><div class="scale-ticks"><span>0.0%</span><span>{meta['vmax']*.25:.1f}%</span><span>{meta['vmax']*.50:.1f}%</span><span>{meta['vmax']*.75:.1f}%</span><span>{meta['vmax']:.1f}%</span></div></div><span class="scale-key zero">0.0%</span><span class="scale-key missing">— faltante</span></section>
<section class="notes"><p><strong>Lectura:</strong> cada celda es el promedio de las proporciones departamentales dentro de ese cluster. El denominador es el total de defunciones registradas de cada departamento. Los porcentajes no se reescalaron por fila ni por columna; la participación acumulada suma los diez valores sin redondear y no representa el 100% de las defunciones.</p>
<p><strong>Perfiles:</strong> los nombres descriptivos se basan en causas distintivas de cada período y se conservan los identificadores C1–C3 para referencia. “Departamentos” indica el tamaño del cluster (de 22).</p>
<p><a href="assets/heatmap_composicion_valores.csv">Descargar tabla de respaldo (CSV)</a> · <a href="assets/heatmap_composicion.svg">Abrir figura SVG</a> · <a href="assets/heatmap_composicion.png">Abrir figura PNG</a></p></section>
<footer>Fuente: resultados agregados corregidos en <code>estabilidad_temporal_corregida</code> y características del catálogo V2. No son tasas poblacionales.</footer></main></body></html>''',encoding="utf-8")


def main():
    ASSETS.mkdir(parents=True,exist_ok=True)
    selected, feature_catalog, counts_map=load_values()
    svg, meta=render_svg(selected,feature_catalog,counts_map)
    write_page(svg,meta,counts_map)
    write_csv(meta["records"])
    png_path=ASSETS/"heatmap_composicion.png"
    subprocess.run(["rsvg-convert","-d","300","-p","300","-o",str(png_path),str(ASSETS/"heatmap_composicion.svg")],check=True)
    # Preserve the generated pixels and embed explicit 300 DPI metadata.
    with Image.open(png_path) as rendered:
        rendered.save(png_path,dpi=(300,300))
    # Output checks: 90 cells + 9 unrounded aggregate rows, no missing values.
    records=pd.DataFrame(meta["records"])
    assert len(records)==99 and records["valor_mostrado_pct"].notna().all()
    assert len(meta["values"])==90
    assert set(feature_catalog["causa_generalizada_v2"]).issuperset(c[1] for c in CAUSES)
    print(f"Figura: {ASSETS/'heatmap_composicion.svg'}")
    print(f"PNG: {ASSETS/'heatmap_composicion.png'}")
    print(f"Tabla: {ASSETS/'heatmap_composicion_valores.csv'}")
    print(f"Celdas causa={len(meta['values'])}; columnas=9; escala común 0–{meta['vmax']:.3f}%")
    print("Causas principales Top 6 V2: validado; conteos departamentales: 22 por período.")


if __name__ == "__main__":
    main()

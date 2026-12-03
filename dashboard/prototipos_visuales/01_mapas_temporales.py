#!/usr/bin/env python3
"""Genera el prototipo editorial de mapas desde los resultados corregidos.

No ejecuta modelos ni accede a datos individuales. Los mapas usan únicamente
asignaciones agregadas, la geografía versionada y tablas de estabilidad.
"""

from __future__ import annotations

import html
import json
import math
import shutil
import unicodedata
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "reports/clustering/estabilidad_temporal_corregida"
GEO_PATH = ROOT / "data/geo/departamentos_guatemala.geojson"
OUT = Path(__file__).resolve().parent
ASSETS = OUT / "assets"

PERIODS = [
    {
        "key": "Prepandemia (2009–2019)",
        "title": "Prepandemia",
        "years": "2009–2019",
        "profiles": {
            1: ("Metabólico-renal", 6),
            2: ("Cardiovascular", 12),
            3: ("Infeccioso-nutricional", 4),
        },
    },
    {
        "key": "Pandemia (2020–2021)",
        "title": "Pandemia",
        "years": "2020–2021",
        "profiles": {
            1: ("Metabólico-infeccioso", 14),
            2: ("Cardiovascular", 5),
            3: ("Renal-hipertensivo", 3),
        },
    },
    {
        "key": "Pospandemia (2022–2024)",
        "title": "Pospandemia",
        "years": "2022–2024",
        "profiles": {
            1: ("Cardiorrenal-infeccioso", 5),
            2: ("Metabólico-cardiorrespiratorio", 14),
            3: ("Renal-infeccioso", 3),
        },
    },
]
COLORS = {1: "#3A6EA5", 2: "#C96A4A", 3: "#6B8E5E"}
TEXT = "#16324F"
SECONDARY = "#536579"
BOUNDARY = "#FFFFFF"
PAGE = "#F4F7FA"
CARD_BORDER = "#DCE5ED"
PANEL_W = 2560
PANEL_H = 2040
MAP_BOX = (45, 285, 1500, 1460)
LEGEND_X = 1640
LEGEND_Y = 500
BAR_Y = 1870


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value))
    return "".join(c for c in value if not unicodedata.combining(c)).casefold().strip()


def esc(value: str) -> str:
    return html.escape(str(value), quote=True)


def load_and_validate():
    assignments = pd.read_csv(RESULTS / "asignaciones_cluster_periodo.csv")
    assignments = assignments[assignments["periodo"].isin([p["key"] for p in PERIODS])].copy()
    summaries = pd.read_csv(RESULTS / "departamentos_por_cluster.csv")
    summaries = summaries[(summaries["version"] == "COVID-19 incluido") & summaries["periodo"].isin([p["key"] for p in PERIODS])]
    stability = pd.read_csv(RESULTS / "estabilidad_departamental.csv")
    stability = stability[stability["version"] == "COVID-19 incluido"].copy()
    geo = json.loads(GEO_PATH.read_text(encoding="utf-8"))

    assert len(geo["features"]) == 22
    geo_by_code = {int(f["properties"]["depto_res"]): f for f in geo["features"]}
    assert set(geo_by_code) == set(range(1, 23))
    assert len(assignments) == 66 and assignments.groupby("periodo")["depto_res"].nunique().eq(22).all()
    assert assignments.groupby(["periodo", "depto_res"]).size().eq(1).all()
    assert stability["depto_res"].nunique() == 22
    assert stability["estado"].value_counts().to_dict() == {"Cambió": 13, "Estable": 9}

    for feature in geo["features"]:
        code = int(feature["properties"]["depto_res"])
        geo_name = feature["properties"]["Departamento"]
        for period in PERIODS:
            row = assignments[(assignments.periodo == period["key"]) & (assignments.depto_res == code)]
            assert len(row) == 1
            assert norm(row.iloc[0]["departamento_merge"]) == norm(geo_name), (code, geo_name, row.iloc[0]["departamento_merge"])

        observed = assignments[assignments.periodo == period["key"]]["cluster_alineado"].value_counts().to_dict()
        recorded = summaries[summaries.periodo == period["key"]].set_index("cluster_alineado")["departamentos"].to_dict()
        for cluster, (_, expected) in period["profiles"].items():
            assert int(observed.get(cluster, 0)) == expected
            assert int(recorded.get(cluster, 0)) == expected
        for cluster, (profile_name, _) in list(period["profiles"].items()):
            period["profiles"][cluster] = (profile_name, int(observed[cluster]))
        assert sum(int(observed.get(c, 0)) for c in (1, 2, 3)) == 22

    return assignments, stability, geo, geo_by_code


def geometry_bounds(geo):
    coords = []
    for feature in geo["features"]:
        for polygon in polygon_rings(feature):
            for ring in polygon:
                coords.extend(ring)
    lons = [p[0] for p in coords]
    lats = [p[1] for p in coords]
    mean_lat = sum(lats) / len(lats)
    xscale = math.cos(math.radians(mean_lat))
    return min(lons) * xscale, max(lons) * xscale, min(lats), max(lats), xscale


def polygon_rings(feature):
    geom = feature["geometry"]
    return geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]


def map_paths_svg(geo, assignments_for_period, panel_x=0, panel_y=0, width=PANEL_W, height=PANEL_H):
    minx, maxx, miny, maxy, xscale = geometry_bounds(geo)
    # Área cartográfica fija en todos los paneles: idéntica escala y encuadre.
    mx, my, mw, mh = panel_x + MAP_BOX[0], panel_y + MAP_BOX[1], MAP_BOX[2], MAP_BOX[3]
    scale = min(mw / (maxx - minx), mh / (maxy - miny))
    drawn_w, drawn_h = (maxx - minx) * scale, (maxy - miny) * scale
    left, top = mx + (mw - drawn_w) / 2, my + (mh - drawn_h) / 2

    def project(lon, lat):
        return left + (lon * xscale - minx) * scale, top + (maxy - lat) * scale

    chunks = []
    for feature in geo["features"]:
        code = int(feature["properties"]["depto_res"])
        name = feature["properties"]["Departamento"]
        cluster = int(assignments_for_period[code]["cluster_alineado"])
        profile = PERIOD_BY_KEY[assignments_for_period[code]["periodo"]]["profiles"][cluster][0]
        d = []
        for polygon in polygon_rings(feature):
            for ring in polygon:
                points = [project(lon, lat) for lon, lat in ring]
                if not points:
                    continue
                d.append("M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in points) + " Z")
        chunks.append(
            f'<path class="department" data-cluster="C{cluster}" '
            f'd="{" ".join(d)}" fill="{COLORS[cluster]}" fill-rule="evenodd" '
            f'stroke="{BOUNDARY}" stroke-width="2.2" stroke-linejoin="round"></path>'
        )

    return "\n".join(chunks), (left, top, drawn_w, drawn_h), project


PERIOD_BY_KEY = {p["key"]: p for p in PERIODS}


def wrap_profile_svg(name, max_chars=20):
    if len(name) <= max_chars:
        return [name]
    if "-" in name:
        left, right = name.split("-", 1)
        if len(left) <= max_chars and len(right) <= max_chars:
            return [left + "-", right]
    return [name[i:i + max_chars] for i in range(0, len(name), max_chars)]


def panel_svg(period, assignments, geo, x=0, standalone=False):
    rows = assignments[assignments.periodo == period["key"]].set_index("depto_res").to_dict("index")
    group, bounds, _ = map_paths_svg(geo, rows, panel_x=x)
    title_x = x + 70
    out = [f'<g class="map-panel" transform="translate(0 0)">',
           f'<rect x="{x+10}" y="18" width="2540" height="2010" rx="34" fill="#FFFFFF" stroke="{CARD_BORDER}" stroke-width="3"/>']
    out.append(f'<text x="{title_x}" y="145" class="period-title">{esc(period["title"])}</text>')
    out.append(f'<text x="{title_x}" y="225" class="period-years">{esc(period["years"])}</text>')
    out.append(group)

    # Leyenda independiente, fuera del mapa.
    lx, ly = x + LEGEND_X, LEGEND_Y
    out.append(f'<text x="{lx}" y="{ly}" class="legend-heading">Perfiles del período</text>')
    for i, (cluster, (name, count)) in enumerate(period["profiles"].items()):
        yy = ly + 220 + i * 380
        pct = count / 22 * 100
        out.append(f'<rect x="{lx}" y="{yy-56}" width="68" height="68" rx="8" fill="{COLORS[cluster]}"/>')
        name_x, name_y = lx + 102, yy - 5
        for line_no, line in enumerate(wrap_profile_svg(name)):
            dy = 0 if line_no == 0 else 72
            out.append(f'<text x="{name_x}" y="{name_y + dy}" class="legend-cluster">{esc(line)}</text>')
        out.append(f'<text x="{name_x}" y="{yy+150}" class="legend-count">{count} departamentos</text>')
        out.append(f'<text x="{x+2500}" y="{yy+150}" text-anchor="end" class="legend-pct">{pct:.1f}%</text>')

    # Barra apilada proporcional a los 22 departamentos.
    bx, by, bw, bh = x + 70, BAR_Y, 2420, 42
    out.append(f'<text x="{bx}" y="{by-36}" class="bar-label">Distribución de los 22 departamentos</text>')
    offset = 0
    for cluster, (_, count) in period["profiles"].items():
        seg = bw * count / 22
        out.append(f'<rect x="{bx+offset:.2f}" y="{by}" width="{seg:.2f}" height="{bh}" fill="{COLORS[cluster]}"/>')
        offset += seg
    out.append('</g>')
    return "\n".join(out)


def svg_styles():
    return f'''<defs><style>
text {{ font-family: Arial, Helvetica, sans-serif; fill: {TEXT}; }}
.period-title {{ font-size: 108px; font-weight: 700; }} .period-years {{ font-size: 78px; font-weight: 600; fill:{SECONDARY}; }}
.legend-heading,.bar-label {{ font-size:68px; font-weight:700; }} .legend-cluster {{ font-size:76px; font-weight:700; }} .legend-count {{ font-size:64px; fill:{SECONDARY}; }} .legend-pct {{ font-size:74px; font-weight:700; fill:{TEXT}; }}
.department {{ cursor: pointer; transition: opacity .12s ease; }} .department:hover {{ opacity:.76; stroke:{TEXT}; stroke-width:3.5; }}
</style></defs>'''


def svg_document(content, width, height, viewbox=None):
    vb = viewbox or f"0 0 {width} {height}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="{vb}" role="img" aria-label="Mapas temporales de perfiles de mortalidad">
{svg_styles()}
<rect width="100%" height="100%" fill="{PAGE}"/>
{content}
</svg>'''


def write_html(assignments, geo, stable_count, changed_count):
    embedded = []
    for period in PERIODS:
        panel = panel_svg(period, assignments, geo)
        # Remove the panel group so inline SVG itself uses a clean viewBox.
        inner = panel.removeprefix('<g class="map-panel" transform="translate(0 0)">').removesuffix('</g>')
        embedded.append(f'<section class="period-panel" aria-label="{esc(period["title"])} {esc(period["years"])}"><svg class="period-map" viewBox="0 0 {PANEL_W} {PANEL_H}" role="img" aria-label="Mapa de perfiles de {esc(period["title"])} {esc(period["years"])}">{svg_styles()}{inner}</svg></section>')
    changed_pct = changed_count / (stable_count + changed_count) * 100
    summary = f'''<section class="finding" aria-label="Hallazgo principal"><strong>{changed_pct:.1f}%</strong><p><b>{changed_count} de los {stable_count + changed_count} departamentos</b> cambiaron de agrupamiento al menos una vez.</p><small>El análisis compara agrupamientos territoriales alineados; la composición de causas que distingue cada perfil puede variar entre períodos. Porcentajes calculados sobre los {stable_count + changed_count} departamentos, no sobre defunciones.</small></section>'''
    # The panels share a horizontal grid and retain map-first hierarchy.
    html_doc = f'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Evolución territorial de los perfiles de mortalidad</title><link rel="stylesheet" href="css/styles.css"></head>
<body><main class="page"><header class="page-header"><div><p class="eyebrow">ESTUDIO DE MORTALIDAD · GUATEMALA</p><h1>Evolución territorial de los perfiles de mortalidad</h1><p class="subtitle">Guatemala | 2009–2024</p></div><p class="method-note">Identificadores y colores C1–C3 se mantienen alineados entre períodos para facilitar la lectura; esto no implica que la composición epidemiológica de los perfiles sea idéntica.</p></header>
<div class="map-grid">{''.join(embedded)}</div>
{summary}
<footer>Fuente: resultados corregidos de estabilidad temporal. Geometrías: minfin-bi, Mapas-TopoJSON-Guatemala, deptos.json, commit f7f11ab. La copia de origen consultada no declara licencia. Conteos por departamento de residencia; agrupamientos exploratorios basados en proporciones de mortalidad.</footer></main></body></html>'''
    (OUT / "01_mapas_temporales.html").write_text(html_doc, encoding="utf-8")


def generate_composition_png(assignments, geo, output, stable_count, changed_count):
    # Rasteriza la misma composición SVG con Pillow, sin backend gráfico externo.
    image = Image.new("RGB", (7800, 2600), PAGE)
    draw = ImageDraw.Draw(image)
    font_dir = Path("/System/Library/Fonts/Supplemental")
    regular = font_dir / "Arial.ttf"
    bold = font_dir / "Arial Bold.ttf"
    if not regular.exists():
        regular = Path("/System/Library/Fonts/Helvetica.ttc")
    if not bold.exists():
        bold = regular
    def font(size, is_bold=False):
        try:
            return ImageFont.truetype(str(bold if is_bold else regular), size)
        except OSError:
            return ImageFont.load_default()

    draw.text((100, 28), "Evolución territorial de los perfiles de mortalidad", fill=TEXT, font=font(116, True))
    draw.text((105, 170), "Guatemala | 2009–2024", fill=SECONDARY, font=font(72))
    draw.text((7700, 75), "C1–C3 y colores alineados; composición epidemiológica variable entre períodos", fill=SECONDARY, font=font(42), anchor="ra")
    minx, maxx, miny, maxy, xscale = geometry_bounds(geo)
    mw, mh = MAP_BOX[2], MAP_BOX[3]
    scale = min(mw / (maxx-minx), mh / (maxy-miny))
    draw_w, draw_h = (maxx-minx)*scale, (maxy-miny)*scale
    for i, period in enumerate(PERIODS):
        xbase = i * 2600
        panel_y = 250
        draw.rounded_rectangle((xbase+10, panel_y+18, xbase+2550, panel_y+2028), radius=34, fill="white", outline=CARD_BORDER, width=3)
        draw.text((xbase+70, panel_y+62), period["title"], fill=TEXT, font=font(108, True))
        draw.text((xbase+72, panel_y+165), period["years"], fill=SECONDARY, font=font(78))
        map_x = xbase + MAP_BOX[0] + (mw-draw_w)/2
        map_y = panel_y + MAP_BOX[1] + (mh-draw_h)/2
        rows = assignments[assignments.periodo == period["key"]].set_index("depto_res").to_dict("index")

        def project(lon, lat):
            return (map_x+(lon*xscale-minx)*scale, map_y+(maxy-lat)*scale)

        for feature in geo["features"]:
            code = int(feature["properties"]["depto_res"])
            cluster = int(rows[code]["cluster_alineado"])
            for polygon in polygon_rings(feature):
                for ring in polygon[:1]:
                    points = [project(lon, lat) for lon, lat in ring]
                    draw.polygon(points, fill=COLORS[cluster], outline=BOUNDARY, width=2)
        lx, ly = xbase+LEGEND_X, panel_y+LEGEND_Y
        draw.text((lx, ly-5), "Perfiles del período", fill=TEXT, font=font(68, True))
        for j, (cluster, (name, count)) in enumerate(period["profiles"].items()):
            yy = ly+220+j*380
            draw.rounded_rectangle((lx, yy-56, lx+68, yy+12), radius=8, fill=COLORS[cluster])
            name_x, name_y = lx+102, yy-72
            for line_no, line in enumerate(wrap_profile_svg(name)):
                draw.text((name_x, name_y+line_no*82), line, fill=TEXT, font=font(76, True))
            draw.text((name_x, yy+150), f"{count} departamentos", fill=SECONDARY, font=font(64))
            draw.text((xbase+2500, yy+143), f"{count/22*100:.1f}%", fill=TEXT, font=font(74, True), anchor="ra")

        bx, by, bw, bh = xbase+70, panel_y+BAR_Y, 2420, 42
        draw.text((bx, by-78), "Distribución de los 22 departamentos", fill=TEXT, font=font(68, True))
        dx = 0
        for cluster, (_, count) in period["profiles"].items():
            seg = bw*count/22
            draw.rectangle((bx+dx, by, bx+dx+seg, by+bh), fill=COLORS[cluster])
            dx += seg

    total_departments = stable_count + changed_count
    changed_pct = changed_count / total_departments * 100
    draw.text((100, 2310), f"{changed_pct:.1f}%", fill=COLORS[2], font=font(120, True))
    draw.text((490, 2322), f"{changed_count} de los {total_departments} departamentos cambiaron de agrupamiento al menos una vez", fill=TEXT, font=font(60, True))
    draw.text((490, 2405), f"Agrupamientos alineados; la composición de causas puede variar. Porcentajes sobre {total_departments} departamentos, no defunciones.", fill=SECONDARY, font=font(42))
    draw.text((100, 2520), "Fuente: estabilidad temporal corregida · Geometrías: minfin-bi, Mapas-TopoJSON-Guatemala, deptos.json (f7f11ab) · licencia no declarada", fill=SECONDARY, font=font(32))
    image.save(output.with_suffix(".png"), dpi=(300, 300), optimize=True)


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    assignments, stability, geo, geo_by_code = load_and_validate()
    stable_count = int((stability["estado"] == "Estable").sum())
    changed_count = int((stability["estado"] == "Cambió").sum())

    # Confirmar que los nombres descriptivos propuestos se apoyan en las causas
    # distintivas del archivo corregido y conservar esa evidencia localmente.
    causes = pd.read_csv(RESULTS / "causas_distintivas_por_perfil.csv")
    causes = causes[causes.version.eq("COVID-19 incluido") & causes.periodo.isin([p["key"] for p in PERIODS])]
    profile_evidence = {}
    for period in PERIODS:
        for cluster, (profile_name, _) in period["profiles"].items():
            top = causes[(causes.periodo == period["key"]) & (causes.cluster_alineado == cluster)].sort_values("orden").head(5)
            assert len(top) >= 3
            profile_evidence[f"{period['key']} · C{cluster} · {profile_name}"] = top["causa_generalizada_v2"].tolist()

    # Individual SVGs.
    for period, slug in zip(PERIODS, ["prepandemia", "pandemia", "postpandemia"]):
        body = panel_svg(period, assignments, geo)
        (ASSETS / f"mapa_{slug}.svg").write_text(svg_document(body, PANEL_W, PANEL_H), encoding="utf-8")

    # Composición vectorial completa, con título y síntesis final.
    comp = ['<text x="100" y="125" style="font-size:116px;font-weight:700;fill:#16324F">Evolución territorial de los perfiles de mortalidad</text>',
            '<text x="105" y="205" style="font-size:72px;font-weight:600;fill:#536579">Guatemala | 2009–2024</text>',
            '<text x="7700" y="125" text-anchor="end" style="font-size:42px;fill:#536579">C1–C3 y colores alineados; composición epidemiológica variable entre períodos</text>']
    for i, period in enumerate(PERIODS):
        comp.append(f'<g transform="translate(0 270)">{panel_svg(period, assignments, geo, x=i*2600)}</g>')
    total_departments = stable_count + changed_count
    changed_pct = changed_count / total_departments * 100
    comp.append(f'<text x="100" y="2415" style=\'font-size:120px;font-weight:700;fill:#C96A4A\'>{changed_pct:.1f}%</text>')
    comp.append(f'<text x="490" y="2365" style="font-size:60px;font-weight:700;fill:#16324F">{changed_count} de los {total_departments} departamentos cambiaron de agrupamiento al menos una vez</text>')
    comp.append(f'<text x="490" y="2445" style="font-size:42px;fill:#536579">Agrupamientos territoriales alineados; su composición de causas puede variar entre períodos. Porcentajes sobre {total_departments} departamentos, no defunciones.</text>')
    comp.append('<text x="100" y="2555" style="font-size:32px;fill:#536579">Fuente: estabilidad temporal corregida · Geometrías: minfin-bi, Mapas-TopoJSON-Guatemala, deptos.json (f7f11ab) · licencia no declarada</text>')
    comp_svg = svg_document("\n".join(comp), 7800, 2600, "0 0 7800 2600")
    (ASSETS / "composicion_mapas_temporales.svg").write_text(comp_svg, encoding="utf-8")
    generate_composition_png(assignments, geo, ASSETS / "composicion_mapas_temporales", stable_count, changed_count)

    write_html(assignments, geo, stable_count, changed_count)

    # Replica exclusivamente los artefactos del prototipo bajo el directorio
    # que publica GitHub Pages (rama dev, /docs).
    published = ROOT / "docs/dashboard/prototipos_visuales"
    (published / "css").mkdir(parents=True, exist_ok=True)
    (published / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT / "01_mapas_temporales.html", published / "01_mapas_temporales.html")
    shutil.copy2(OUT / "css/styles.css", published / "css/styles.css")
    for filename in [
        "mapa_prepandemia.svg",
        "mapa_pandemia.svg",
        "mapa_postpandemia.svg",
        "composicion_mapas_temporales.svg",
        "composicion_mapas_temporales.png",
    ]:
        shutil.copy2(ASSETS / filename, published / "assets" / filename)
    changed_pct = changed_count / (stable_count + changed_count) * 100
    print("Validación: 22 departamentos × 3 períodos; conteos y nombres reconciliados.")
    print(f"Estabilidad: {stable_count} estables, {changed_count} con cambio ({changed_pct:.1f}%).")
    print(f"Generados: {OUT} y {published}")


if __name__ == "__main__":
    main()

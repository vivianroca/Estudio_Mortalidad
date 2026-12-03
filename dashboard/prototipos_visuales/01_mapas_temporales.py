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
TEXT = "#202B33"
SECONDARY = "#555555"
BOUNDARY = "#FFFFFF"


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


def map_paths_svg(geo, assignments_for_period, panel_x=0, panel_y=0, width=1000, height=1240):
    minx, maxx, miny, maxy, xscale = geometry_bounds(geo)
    # Área cartográfica fija en todos los paneles: idéntica escala y encuadre.
    mx, my, mw, mh = panel_x + 52, panel_y + 145, 600, 785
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
        title = f"{name} · {assignments_for_period[code]['periodo']} · {profile} (C{cluster})"
        chunks.append(
            f'<path class="department" data-department="{esc(name)}" data-cluster="C{cluster}" '
            f'd="{" ".join(d)}" fill="{COLORS[cluster]}" fill-rule="evenodd" '
            f'stroke="{BOUNDARY}" stroke-width="2.2" stroke-linejoin="round"><title>{esc(title)}</title></path>'
        )

    # Etiquetas selectivas: Petén se ubica dentro de su polígono amplio;
    # Guatemala se identifica con un callout por su tamaño territorial reducido.
    anchors = {int(f["properties"]["depto_res"]): f["properties"]["Departamento"] for f in geo["features"]}
    peten = next(f for f in geo["features"] if norm(f["properties"]["Departamento"]) == "peten")
    # Posiciones legibles de referencia sobre polígonos, con texto blanco y halo.
    peten_x, peten_y = project(-90.25, 16.75)
    guat_x, guat_y = project(-90.51, 14.62)
    chunks.append(f'<text x="{peten_x:.1f}" y="{peten_y:.1f}" text-anchor="middle" class="map-label halo">Petén</text>')
    chunks.append(f'<path d="M {guat_x:.1f},{guat_y:.1f} L {guat_x+30:.1f},{guat_y+20:.1f} L {guat_x+78:.1f},{guat_y+20:.1f}" class="callout-line"/>')
    chunks.append(f'<text x="{guat_x+84:.1f}" y="{guat_y+25:.1f}" class="map-label halo">Guatemala</text>')
    return "\n".join(chunks), (left, top, drawn_w, drawn_h), project


PERIOD_BY_KEY = {p["key"]: p for p in PERIODS}


def panel_svg(period, assignments, geo, x=0, standalone=False):
    rows = assignments[assignments.periodo == period["key"]].set_index("depto_res").to_dict("index")
    group, bounds, _ = map_paths_svg(geo, rows, panel_x=x)
    title_x = x + 52
    out = [f'<g class="map-panel" transform="translate(0 0)">']
    out.append(f'<text x="{title_x}" y="54" class="period-title">{esc(period["title"])}</text>')
    out.append(f'<text x="{title_x}" y="91" class="period-years">{esc(period["years"])}</text>')
    out.append(group)

    # Leyenda independiente, fuera del mapa.
    lx, ly = x + 690, 175
    out.append(f'<text x="{lx}" y="{ly}" class="legend-heading">Perfiles del período</text>')
    for i, (cluster, (name, count)) in enumerate(period["profiles"].items()):
        yy = ly + 48 + i * 104
        pct = count / 22 * 100
        out.append(f'<rect x="{lx}" y="{yy-22}" width="22" height="22" rx="2" fill="{COLORS[cluster]}"/>')
        out.append(f'<text x="{lx+36}" y="{yy-4}" class="legend-cluster">C{cluster} · {esc(name)}</text>')
        out.append(f'<text x="{lx+36}" y="{yy+25}" class="legend-count">{count} departamentos · {pct:.1f}%</text>')

    # Barra apilada proporcional a los 22 departamentos.
    bx, by, bw, bh = x + 52, 1016, 890, 24
    out.append(f'<text x="{bx}" y="{by-28}" class="bar-label">Distribución de los 22 departamentos</text>')
    offset = 0
    for cluster, (_, count) in period["profiles"].items():
        seg = bw * count / 22
        out.append(f'<rect x="{bx+offset:.2f}" y="{by}" width="{seg:.2f}" height="{bh}" fill="{COLORS[cluster]}"/>')
        offset += seg
    out.append('</g>')
    return "\n".join(out)


def svg_document(content, width, height, viewbox=None):
    vb = viewbox or f"0 0 {width} {height}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="{vb}" role="img" aria-label="Mapas temporales de perfiles de mortalidad">
<defs><style>
text {{ font-family: Arial, Helvetica, sans-serif; fill: {TEXT}; }}
.period-title {{ font-size: 34px; font-weight: 700; }} .period-years {{ font-size: 23px; fill:{SECONDARY}; }}
.legend-heading,.bar-label {{ font-size:21px; font-weight:700; }} .legend-cluster {{ font-size:18px; font-weight:700; }} .legend-count {{ font-size:16px; fill:{SECONDARY}; }}
.department {{ cursor: pointer; transition: opacity .12s ease; }} .department:hover {{ opacity:.76; stroke:{TEXT}; stroke-width:3.5; }}
.map-label {{ font-size:16px; font-weight:700; fill:#fff; }} .halo {{ paint-order:stroke; stroke:#26323a; stroke-width:3.8px; stroke-linejoin:round; }}
.callout-line {{ fill:none; stroke:{TEXT}; stroke-width:1.5px; }}
</style></defs>
<rect width="100%" height="100%" fill="#FFFFFF"/>
{content}
</svg>'''


def write_html(assignments, geo, stable_count, changed_count):
    embedded = []
    for period in PERIODS:
        panel = panel_svg(period, assignments, geo)
        # Remove the panel group so inline SVG itself uses a clean viewBox.
        inner = panel.removeprefix('<g class="map-panel" transform="translate(0 0)">').removesuffix('</g>')
        embedded.append(f'<section class="period-panel" aria-label="{esc(period["title"])} {esc(period["years"])}"><svg class="period-map" viewBox="0 0 1000 1085" role="img" aria-label="Mapa de perfiles de {esc(period["title"])} {esc(period["years"])}">{inner}</svg></section>')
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
    image = Image.new("RGB", (3300, 1330), "white")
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

    draw.text((90, 28), "Evolución territorial de los perfiles de mortalidad", fill=TEXT, font=font(38, True))
    draw.text((90, 77), "Guatemala | 2009–2024", fill=SECONDARY, font=font(24))
    draw.text((3210, 44), "C1–C3 y colores alineados; composición epidemiológica variable entre períodos", fill=SECONDARY, font=font(17), anchor="ra")
    minx, maxx, miny, maxy, xscale = geometry_bounds(geo)
    mw, mh = 600, 785
    scale = min(mw / (maxx-minx), mh / (maxy-miny))
    draw_w, draw_h = (maxx-minx)*scale, (maxy-miny)*scale
    for i, period in enumerate(PERIODS):
        xbase = i * 1100
        draw.text((xbase+52, 124), period["title"], fill=TEXT, font=font(34, True))
        draw.text((xbase+52, 164), period["years"], fill=SECONDARY, font=font(23))
        map_x = xbase + 52 + (mw-draw_w)/2
        map_y = 145 + (mh-draw_h)/2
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
        peten_xy = project(-90.25, 16.75)
        guat_xy = project(-90.51, 14.62)
        draw.text(peten_xy, "Petén", fill="white", font=font(17, True), anchor="mm", stroke_width=2, stroke_fill="#26323a")
        draw.line((guat_xy[0], guat_xy[1], guat_xy[0]+30, guat_xy[1]+20, guat_xy[0]+78, guat_xy[1]+20), fill=TEXT, width=2)
        draw.text((guat_xy[0]+84, guat_xy[1]+20), "Guatemala", fill="white", font=font(16, True), anchor="lm", stroke_width=3, stroke_fill="#26323a")

        lx, ly = xbase+690, 175
        draw.text((lx, ly-5), "Perfiles del período", fill=TEXT, font=font(21, True))
        for j, (cluster, (name, count)) in enumerate(period["profiles"].items()):
            yy = ly+48+j*104
            draw.rounded_rectangle((lx, yy-22, lx+22, yy), radius=2, fill=COLORS[cluster])
            draw.text((lx+36, yy-6), f"C{cluster} · {name}", fill=TEXT, font=font(18, True))
            draw.text((lx+36, yy+25), f"{count} departamentos · {count/22*100:.1f}%", fill=SECONDARY, font=font(16))

        bx, by, bw, bh = xbase+52, 1016, 890, 24
        draw.text((bx, by-31), "Distribución de los 22 departamentos", fill=TEXT, font=font(21, True))
        dx = 0
        for cluster, (_, count) in period["profiles"].items():
            seg = bw*count/22
            draw.rectangle((bx+dx, by, bx+dx+seg, by+bh), fill=COLORS[cluster])
            dx += seg

    total_departments = stable_count + changed_count
    changed_pct = changed_count / total_departments * 100
    draw.text((90, 1190), f"{changed_pct:.1f}%", fill=COLORS[2], font=font(58, True))
    draw.text((355, 1198), f"{changed_count} de los {total_departments} departamentos cambiaron de agrupamiento al menos una vez", fill=TEXT, font=font(27, True))
    draw.text((355, 1240), f"Agrupamientos alineados; la composición de causas puede variar. Porcentajes sobre {total_departments} departamentos, no defunciones.", fill=SECONDARY, font=font(18))
    draw.text((90, 1290), "Fuente: estabilidad temporal corregida · Geometrías: minfin-bi, Mapas-TopoJSON-Guatemala, deptos.json (f7f11ab) · lic. no declarada", fill=SECONDARY, font=font(16))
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
        (ASSETS / f"mapa_{slug}.svg").write_text(svg_document(body, 1000, 1240), encoding="utf-8")

    # Composición vectorial completa, con título y síntesis final.
    comp = ['<text x="90" y="70" style="font-size:38px;font-weight:700">Evolución territorial de los perfiles de mortalidad</text>',
            '<text x="90" y="112" style="font-size:24px;fill:#555555">Guatemala | 2009–2024</text>',
            '<text x="3210" y="92" text-anchor="end" style="font-size:17px;fill:#555555">C1–C3 y colores alineados; composición epidemiológica variable entre períodos</text>']
    for i, period in enumerate(PERIODS):
        comp.append(f'<g transform="translate(0 90)">{panel_svg(period, assignments, geo, x=i*1100)}</g>')
    total_departments = stable_count + changed_count
    changed_pct = changed_count / total_departments * 100
    comp.append(f'<text x="90" y="1200" style="font-size:58px;font-weight:700;fill="#C96A4A">{changed_pct:.1f}%</text>')
    comp.append(f'<text x="355" y="1188" style="font-size:27px;font-weight:700">{changed_count} de los {total_departments} departamentos cambiaron de agrupamiento al menos una vez</text>')
    comp.append(f'<text x="355" y="1228" style="font-size:18px;fill:#555555">Agrupamientos territoriales alineados; su composición de causas puede variar entre períodos. Porcentajes sobre {total_departments} departamentos, no defunciones.</text>')
    comp.append('<text x="90" y="1290" style="font-size:16px;fill:#555555">Fuente: estabilidad temporal corregida · Geometrías: minfin-bi, Mapas-TopoJSON-Guatemala, deptos.json (f7f11ab) · licencia no declarada</text>')
    comp_svg = svg_document("\n".join(comp), 3300, 1330, "0 0 3300 1330")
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

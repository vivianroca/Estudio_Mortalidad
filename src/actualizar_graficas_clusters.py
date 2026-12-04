"""Redibuja figuras de clustering a partir de resultados ya guardados; no ajusta modelos."""
from __future__ import annotations

import json
import re
import subprocess
import textwrap
from io import BytesIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.patches import Patch, Polygon
import numpy as np
import pandas as pd
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/clustering"
FIG = OUT / "figuras"
REFERENCE = json.loads((OUT / "resumen_experimentacion.json").read_text(encoding="utf-8"))["referencia_visual"]
COLORS = {1: "#1f77b4", 2: "#ff7f0e", 3: "#2ca02c"}
PROFILE_NAMES = {
    1: "Respiratorio–metabólico (C1)",
    2: "Cardiovascular–cerebrovascular (C2)",
    3: "Renal–hepático (C3)",
}
PROFILE_DETAILS = {
    1: "Neumonía · diabetes mellitus · desnutrición proteicocalórica",
    2: "Infarto del miocardio · accidente vascular encefálico · tumor gástrico",
    3: "Insuficiencia renal · fibrosis y cirrosis · enfermedad renal crónica",
}
WHITE = "#ffffff"
plt.rcParams.update({"figure.facecolor": WHITE, "axes.facecolor": WHITE,
                     "font.family": "DejaVu Sans", "svg.fonttype": "none", "font.size": 10})


def export(fig: plt.Figure, stem: str) -> None:
    svg = FIG / f"{stem}.svg"
    png = FIG / f"{stem}.png"
    fig.savefig(svg, format="svg", bbox_inches="tight", facecolor=WHITE)
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n",
                   encoding="utf-8")
    fig.savefig(png, format="png", dpi=300, bbox_inches="tight", facecolor=WHITE)
    plt.close(fig)


def geometry_rings(geometry: dict) -> list[np.ndarray]:
    kind, coordinates = geometry["type"], geometry["coordinates"]
    if kind == "Polygon":
        return [np.asarray(ring) for ring in coordinates[:1]]
    if kind == "MultiPolygon":
        return [np.asarray(polygon[0]) for polygon in coordinates]
    raise ValueError(f"Geometría no soportada: {kind}")


def render_reference_map() -> None:
    assignment_file = OUT / "asignaciones_departamentales.csv"
    geo_file = ROOT / "data/geo/departamentos_guatemala.geojson"
    assignments = pd.read_csv(assignment_file, encoding="utf-8-sig")
    assigned = assignments.loc[assignments.experimento.eq(REFERENCE), ["depto_res", "cluster_id"]]
    if assigned.depto_res.nunique() != 22 or set(assigned.cluster_id.astype(int)) != {1, 2, 3}:
        raise ValueError("Las asignaciones guardadas no corresponden a la referencia Ward Top 20, k=3.")
    labels = assigned.set_index("depto_res").cluster_id.astype(int)
    dept_names = pd.read_csv(ROOT / "data/geo/correspondencia_departamentos.csv", encoding="utf-8-sig")
    dept_names = dept_names.drop_duplicates("depto_res").set_index("depto_res").departamento_merge.astype(str)
    matrix = pd.read_csv(OUT / "matriz_top20_covid_incluido.csv", encoding="utf-8-sig").set_index("depto_res")
    matrix = matrix.drop(columns=["defunciones_departamento"], errors="ignore")
    geo = json.loads(geo_file.read_text(encoding="utf-8"))
    features = geo["features"]
    codes = {int(f["properties"]["depto_res"]) for f in features}
    if len(features) != 22 or codes != set(range(1, 23)):
        raise ValueError("El GeoJSON no contiene los 22 códigos departamentales validados.")

    fig, ax = plt.subplots(figsize=(12.8, 9.3))
    ax.set_position([.015, .055, .60, .85])
    polygons, colors = [], []
    centers = {}
    for feature in features:
        code = int(feature["properties"]["depto_res"])
        for ring in geometry_rings(feature["geometry"]):
            polygons.append(Polygon(ring[:, :2], closed=True))
            colors.append(COLORS[int(labels.loc[code])])
        ring = max(geometry_rings(feature["geometry"]),
                   key=lambda p: abs(np.ptp(p[:, 0]) * np.ptp(p[:, 1])))
        centers[code] = ring[:-1, :2].mean(axis=0)
    ax.add_collection(PatchCollection(polygons, facecolor=colors, edgecolor=WHITE, linewidth=.75))
    points = np.vstack([polygon.get_xy() for polygon in polygons])
    xmin, ymin = points.min(axis=0)
    xmax, ymax = points.max(axis=0)
    ax.set_xlim(xmin - .2, xmax + .2)
    ax.set_ylim(ymin - .2, ymax + .2)
    ax.set_aspect("equal")
    representatives = []
    for cluster in (1, 2, 3):
        members = labels.index[labels.eq(cluster)]
        centroid = matrix.loc[members].mean(axis=0)
        representatives.append(int(((matrix.loc[members] - centroid) ** 2).sum(axis=1).idxmin()))
    for cluster, code, offset in zip((1, 2, 3), representatives, [(24, 28), (26, -2), (24, -32)]):
        ax.annotate(dept_names.loc[code], xy=centers[code], xycoords="data", xytext=offset,
                    textcoords="offset points", fontsize=9, fontweight="bold", color="#111827",
                    bbox={"boxstyle":"round,pad=.22", "fc":"white", "ec":COLORS[cluster], "lw":1.3, "alpha":.98},
                    arrowprops={"arrowstyle":"-", "color":COLORS[cluster], "lw":1.2}, zorder=8)
    handles = [Patch(facecolor=COLORS[c], label=f"{PROFILE_NAMES[c]}\n{PROFILE_DETAILS[c]}") for c in (1, 2, 3)]
    fig.legend(handles=handles, title="Perfil y causas que más lo distinguen", loc="center left",
               bbox_to_anchor=(.64, .52), frameon=True, fontsize=9, title_fontsize=10,
               labelspacing=1.55, handlelength=1.5)
    fig.suptitle("Perfiles departamentales de mortalidad registrada\nWard · Top 20 · k=3 · referencia descriptiva",
                 fontsize=15, fontweight="bold", y=.975)
    fig.text(.64, .13, "Las etiquetas identifican departamentos\nrepresentativos de cada perfil.\n\nEl color muestra la asignación;\nno representa tasas poblacionales.", fontsize=9,
             color="#374151", ha="left", va="bottom")
    ax.axis("off")
    export(fig, "mapa_guatemala_clusters_ward_top20_k3")


def render_profile_bars() -> None:
    top = pd.read_csv(OUT / "top5_causas_distintivas_por_cluster.csv", encoding="utf-8-sig")
    top = top.loc[top.experimento.eq(REFERENCE)].copy()
    if len(top) != 15 or set(top.cluster.astype(int)) != {1, 2, 3}:
        raise ValueError("Se esperaban las cinco causas guardadas para cada uno de los tres perfiles de referencia.")
    top["feature"] = top.feature.str.removeprefix("causa__")
    fig, axes = plt.subplots(1, 3, figsize=(19, 8.2), sharex=True)
    common_max = max(float(top.media_cluster.max()), float(top.media_departamentos.max())) * 100
    common_max = max(1.0, common_max)
    for cluster, ax in zip((1, 2, 3), axes):
        part = top.loc[top.cluster.astype(int).eq(cluster)].sort_values(
            "diferencia_vs_promedio_departamental", ascending=True).copy()
        y = np.arange(len(part))
        ax.barh(y - .17, part.media_cluster * 100, height=.32, color=COLORS[cluster],
                label="Promedio del perfil")
        ax.barh(y + .17, part.media_departamentos * 100, height=.32, color="#8b95a5",
                label="Promedio de los 22 departamentos")
        labels = ["\n".join(textwrap.wrap(str(name), width=30)) for name in part.feature]
        ax.set_yticks(y, labels, fontsize=8.5)
        ax.set_title(PROFILE_NAMES[cluster], fontsize=11, fontweight="bold", pad=13)
        ax.grid(axis="x", color="#e5e7eb", linewidth=.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(axis="y", length=0, pad=6)
        ax.set_xlim(0, common_max * 1.36)
        for yi, item in enumerate(part.itertuples()):
            delta = (item.media_cluster - item.media_departamentos) * 100
            ax.text(common_max * 1.04, yi, f"Δ {delta:+.2f} pp", va="center", ha="left",
                    fontsize=7.8, color="#334155")
    fig.supxlabel("Proporción media de defunciones registradas (%)", fontsize=11, y=.09)
    handles = [Patch(facecolor="#1f77b4", label="Promedio del perfil (color identificador del cluster)"),
               Patch(facecolor="#8b95a5", label="Promedio de los 22 departamentos")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, .015), ncol=2,
               frameon=False, fontsize=9.5)
    fig.suptitle("Cinco causas que más distinguen cada perfil", fontsize=16, fontweight="bold", y=.99)
    fig.subplots_adjust(left=.16, right=.99, top=.82, bottom=.20, wspace=.52)
    export(fig, "perfil_enfermedades_clusters_ward_top20_k3")


def relabel_scatter_legend() -> None:
    path = FIG / "scatter_pca_ward_top20_k3.svg"
    svg = path.read_text(encoding="utf-8")
    # La leyenda queda como una sola columna debajo del gráfico para evitar
    # superposiciones de etiquetas largas en el SVG exportado.
    for cluster in (1, 2, 3):
        svg = svg.replace(f">Cluster {cluster}</text>", f">{PROFILE_NAMES[cluster]}</text>")
    # Mueve la leyenda debajo del área de datos y separa sus etiquetas en filas.
    svg = svg.replace('height="526.79952pt" viewBox="0 0 692.39952 526.79952"',
                      'height="600pt" viewBox="0 0 692.39952 600"')
    svg = svg.replace('height="568pt" viewBox="0 0 692.39952 568"',
                      'height="600pt" viewBox="0 0 692.39952 600"')
    svg = svg.replace("M 0 526.79952\nL 692.39952 526.79952",
                      "M 0 600\nL 692.39952 600")
    for i in (1, 2, 3):
        y = 545 + (i - 1) * 18
        symbol_x, text_x = 220, 236.2
        svg = re.sub(
            rf'(<g id="PathCollection_{i + 3}">.*?<use xlink:href="#[^"]+" x=")[^"]+(" y=")[^"]+',
            rf'\g<1>{symbol_x}\g<2>{y}', svg, count=1, flags=re.S)
        svg = re.sub(
            rf'(<g id="text_{i + 38}">\s*<text[^>]*? )x="[^"]+" y="[^"]+" transform="rotate\(-0 [^"]+"',
            rf'\g<1>x="{text_x}" y="{y + 2.36}" transform="rotate(-0 {text_x} {y + 2.36})"',
            svg, count=1)
    path.write_text("\n".join(line.rstrip() for line in svg.splitlines()) + "\n", encoding="utf-8")
    rendered = subprocess.run(["rsvg-convert", "-d", "300", "-p", "300", str(path)],
                              check=True, capture_output=True).stdout
    raster = Image.open(BytesIO(rendered)).convert("RGBA")
    background = Image.new("RGBA", raster.size, WHITE)
    background.alpha_composite(raster)
    background.convert("RGB").save(FIG / "scatter_pca_ward_top20_k3.png", dpi=(300, 300))


def run() -> None:
    render_reference_map()
    render_profile_bars()
    relabel_scatter_legend()
    print("Actualizadas solo las figuras de mapa, perfiles y proyección PCA desde archivos guardados; sin recalcular modelos.")


if __name__ == "__main__":
    run()

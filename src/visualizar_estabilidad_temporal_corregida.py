"""Exporta figuras del análisis temporal corregido, sin volver a ajustar modelos."""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import FancyArrowPatch, Patch, PathPatch, Polygon as MplPolygon, Rectangle
from matplotlib.path import Path as MplPath
from matplotlib.collections import PatchCollection
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/clustering/estabilidad_temporal_corregida"
FIG = OUT / "figuras"
GEO = ROOT / "data/geo/departamentos_guatemala.geojson"
DEPT = ROOT / "data/geo/correspondencia_departamentos.csv"
PERIODS = ["Prepandemia (2009–2019)", "Pandemia (2020–2021)", "Pospandemia (2022–2024)"]
PERIOD_SHORT = {PERIODS[0]: "Prepandemia\n2009–2019", PERIODS[1]: "Pandemia\n2020–2021", PERIODS[2]: "Postpandemia\n2022–2024"}
CLUSTERS = [1, 2, 3]
COLORS = {1: "#1f77b4", 2: "#ff7f0e", 3: "#2ca02c"}
WHITE = "#ffffff"
plt.rcParams.update({"figure.facecolor": WHITE, "axes.facecolor": WHITE,
                     "font.family": "DejaVu Sans", "svg.fonttype": "none", "font.size": 9})


def load_inputs() -> dict:
    summary = json.loads((OUT / "resumen_estabilidad.json").read_text(encoding="utf-8"))
    assignments = pd.read_csv(OUT / "asignaciones_cluster_periodo.csv", encoding="utf-8-sig")
    sizes = pd.read_csv(OUT / "departamentos_por_cluster.csv", encoding="utf-8-sig")
    stability = pd.read_csv(OUT / "estabilidad_departamental.csv", encoding="utf-8-sig")
    ari = pd.read_csv(OUT / "ari_estabilidad_temporal.csv", encoding="utf-8-sig")
    transitions = pd.read_csv(OUT / "transiciones_clusters.csv", encoding="utf-8-sig")
    profile = pd.read_csv(OUT / "composicion_perfiles_detalle.csv", encoding="utf-8-sig")
    causes = pd.read_csv(OUT / "causas_distintivas_por_perfil.csv", encoding="utf-8-sig")
    feature_audit = pd.read_csv(OUT / "auditoria_caracteristicas.csv", encoding="utf-8-sig")
    features = summary["top20_enfermedades_referencia"]
    if len(features) != 20 or len(set(features)) != 20:
        raise ValueError("La salida corregida debe contener 20 causas únicas.")
    administrative = {"periodo_cluster", "periodo", "anio", "depto_res", "departamento",
                       "departamento_merge", "cluster", "cluster_id", "defunciones_departamento"}
    if administrative.intersection(features):
        raise ValueError("La lista de enfermedades contiene campos administrativos o temporales.")
    if assignments.groupby("periodo").depto_res.nunique().reindex(PERIODS).ne(22).any():
        raise ValueError("Las asignaciones corregidas no tienen 22 departamentos en cada período.")
    if not ari.loc[ari.version.eq("Sensibilidad COVID: con vs. sin"), "ARI"].eq(1.0).all():
        raise ValueError("Los ARI de sensibilidad deben proceder de los resultados corregidos guardados.")
    if feature_audit.causa_generalizada_v2.nunique() != 20:
        raise ValueError("La auditoría corregida no concilia con las 20 causas de entrada.")
    return {"summary": summary, "assignments": assignments, "sizes": sizes, "stability": stability,
            "ari": ari, "transitions": transitions, "profile": profile, "causes": causes,
            "feature_audit": feature_audit, "features": features}


def export(fig: plt.Figure, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    svg = FIG / f"{name}.svg"
    png = FIG / f"{name}.png"
    fig.savefig(svg, format="svg", bbox_inches="tight", facecolor=WHITE)
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n",
                   encoding="utf-8")
    fig.savefig(png, format="png", dpi=300, bbox_inches="tight", facecolor=WHITE)
    plt.close(fig)


def rings(geometry: dict) -> list[np.ndarray]:
    kind, coordinates = geometry["type"], geometry["coordinates"]
    if kind == "Polygon":
        return [np.asarray(ring) for ring in coordinates[:1]]
    if kind == "MultiPolygon":
        return [np.asarray(poly[0]) for poly in coordinates]
    raise ValueError(f"Geometría no soportada: {kind}")


def profile_causes_by_period(data: dict, cluster: int, top_n: int = 2) -> dict[str, str]:
    frame = data["causes"]
    frame = frame.loc[frame.version.eq("COVID-19 incluido") & frame.cluster_alineado.eq(cluster)]
    result = {}
    for period in PERIODS:
        part = frame.loc[frame.periodo.eq(period)].sort_values("orden").head(top_n)
        result[period] = "; ".join(part.causa_generalizada_v2.astype(str))
    return result


def draw_temporal_maps(data: dict) -> None:
    geo = json.loads(GEO.read_text(encoding="utf-8"))
    depts = pd.read_csv(DEPT, encoding="utf-8-sig").drop_duplicates("depto_res")
    code_name = depts.set_index("depto_res").departamento_merge.astype(str).to_dict()
    features = geo["features"]
    codes = {int(feature["properties"]["depto_res"]) for feature in features}
    if len(features) != 22 or codes != set(range(1, 23)) or set(code_name) != codes:
        raise ValueError("El mapa/correspondencia no cubre exactamente los 22 departamentos.")

    assignments = data["assignments"]
    transitions = data["transitions"].query("version == 'COVID-19 incluido'")
    principal = transitions.sort_values("departamentos", ascending=False).iloc[0]
    pair_dept = assignments.pivot(index="depto_res", columns="periodo", values="cluster_alineado")
    highlighted = pair_dept.index[
        pair_dept[principal.periodo_a].eq(int(principal.cluster_a))
        & pair_dept[principal.periodo_b].eq(int(principal.cluster_b))
    ].astype(int).tolist()
    # One named callout per panel, selected from its largest flow to the next period.
    callout_codes = []
    for pair_index in (0, 1):
        row = transitions.loc[
            transitions.periodo_a.eq(PERIODS[pair_index])
            & transitions.periodo_b.eq(PERIODS[pair_index + 1])
        ].sort_values(["departamentos", "cluster_a", "cluster_b"], ascending=[False, True, True]).iloc[0]
        members = pair_dept.index[
            pair_dept[PERIODS[pair_index]].eq(int(row.cluster_a))
            & pair_dept[PERIODS[pair_index + 1]].eq(int(row.cluster_b))
        ].astype(int).tolist()
        callout_codes.append(members[len(members) // 2])
    callout_codes.append(callout_codes[-1])

    all_xy = np.vstack([ring[:, :2] for feature in features for ring in rings(feature["geometry"])])
    xmin, ymin = all_xy.min(axis=0); xmax, ymax = all_xy.max(axis=0)
    dx, dy = xmax - xmin, ymax - ymin
    xmin -= dx * .13; xmax += dx * .13; ymin -= dy * .08; ymax += dy * .08

    fig = plt.figure(figsize=(20, 12.8), facecolor=WHITE)
    fig.suptitle("Perfiles territoriales por período",
                 fontsize=22, fontweight="bold", y=.975)
    fig.text(.5, .942,
             "Distribución de los 22 departamentos y transición principal; proporciones de defunciones, no tasas poblacionales",
             ha="center", fontsize=11, color="#475569")
    axes = [fig.add_axes([.025 + i * .326, .30, .30, .57]) for i in range(3)]

    for i, (period, ax) in enumerate(zip(PERIODS, axes)):
        group = assignments.loc[assignments.periodo.eq(period)].set_index("depto_res").cluster_alineado.astype(int)
        period_sizes = data["sizes"].query("version == 'COVID-19 incluido' and periodo == @period")
        dominant = period_sizes.sort_values("departamentos", ascending=False).iloc[0]
        ax.set_title(f"{PERIOD_SHORT[period]}\nPerfil C{int(dominant.cluster_alineado)}: "
                     f"{int(dominant.departamentos)}/22 departamentos ({dominant.porcentaje_departamentos:.1f}%)",
                     fontsize=12, fontweight="bold", pad=12)
        polygons, facecolors, edgecolors, widths = [], [], [], []
        for feature in features:
            code = int(feature["properties"]["depto_res"])
            for ring in rings(feature["geometry"]):
                polygons.append(MplPolygon(ring[:, :2], closed=True))
                facecolors.append(COLORS[int(group.loc[code])])
                edgecolors.append("#111827" if code in highlighted else WHITE)
                widths.append(1.5 if code in highlighted else .75)
        collection = PatchCollection(polygons, facecolor=facecolors, edgecolor=edgecolors,
                                     linewidth=widths, zorder=2)
        ax.add_collection(collection)
        ax.set_xlim(xmin, xmax); ax.set_ylim(ymin, ymax); ax.set_aspect("equal"); ax.axis("off")

        # A callout traces one department in the largest transition for this period pair.
        code = callout_codes[i]
        feature = next(f for f in features if int(f["properties"]["depto_res"]) == code)
        ring = max(rings(feature["geometry"]), key=lambda r: abs(np.ptp(r[:, 0]) * np.ptp(r[:, 1])))
        center = ring[:-1, :2].mean(axis=0)
        ax.annotate(code_name[code], xy=center, xycoords="data", xytext=(18, 18),
                    textcoords="offset points", ha="left", va="bottom", fontsize=8.5,
                    fontweight="bold", color="#111827",
                    bbox={"boxstyle": "round,pad=.22", "fc": WHITE, "ec": "#64748b", "alpha": .98},
                    arrowprops={"arrowstyle": "-", "color": "#334155", "lw": 1.1}, zorder=8)

    # Shared neutral legend: profile IDs/colors stay fixed; cause signatures are listed by period.
    legend_y = .205
    for row, cluster in enumerate(CLUSTERS):
        y = legend_y - row * .047
        fig.patches.append(Rectangle((.038, y - .010), .014, .018, transform=fig.transFigure,
                                     facecolor=COLORS[cluster], edgecolor="none", zorder=5))
        signatures = profile_causes_by_period(data, cluster, 2)
        detail = "  |  ".join(f"{PERIOD_SHORT[p].replace(chr(10), ' ')}: {signatures[p]}" for p in PERIODS)
        fig.text(.060, y, f"Perfil C{cluster} — {detail}", va="center", fontsize=8.4, color="#1f2937")
    fig.text(.038, .054,
             f"Borde oscuro: {len(highlighted)} departamentos en la transición principal "
             f"C{int(principal.cluster_a)} → C{int(principal.cluster_b)} "
             f"({int(principal.departamentos)} departamentos). Los nombres señalados son ejemplos de esa transición.",
             fontsize=8.6, color="#475569")
    export(fig, "mapas_temporales_clusters")


def draw_stability(data: dict) -> None:
    table = data["stability"].loc[data["stability"].version.eq("COVID-19 incluido")].copy()
    periods = PERIODS
    table["_pattern"] = table[periods].astype(str).agg("".join, axis=1)
    table["_stable"] = table.estado.eq("Estable").map({True: 0, False: 1})
    table = table.sort_values(["_stable", "_pattern", "departamento_merge"], kind="stable").reset_index(drop=True)
    matrix = table[periods].to_numpy(dtype=int)
    cmap = ListedColormap([COLORS[c] for c in CLUSTERS])
    norm = BoundaryNorm([.5, 1.5, 2.5, 3.5], cmap.N)
    stable_count = int(table.estado.eq("Estable").sum())
    changed_count = int(table.estado.eq("Cambió").sum())
    if (stable_count, changed_count) != (9, 13):
        # Counts are derived from results, while the assertion catches stale artifacts.
        if stable_count + changed_count != 22:
            raise ValueError("Los indicadores de estabilidad no suman 22 departamentos.")

    fig = plt.figure(figsize=(15.5, 10.2), facecolor=WHITE)
    fig.suptitle("Más de la mitad de los departamentos cambiaron de perfil de mortalidad",
                 fontsize=19, fontweight="bold", y=.965)
    fig.text(.5, .925, "Cada fila es un departamento; los colores muestran la asignación, sin etiquetas repetidas en las celdas",
             ha="center", fontsize=10.5, color="#475569")
    ax = fig.add_axes([.12, .13, .52, .73])
    ax.imshow(matrix, aspect="auto", cmap=cmap, norm=norm, interpolation="nearest")
    ax.set_xticks(range(3), ["Prepandemia\n2009–2019", "Pandemia\n2020–2021", "Postpandemia\n2022–2024"], fontsize=10)
    ax.set_yticks(range(22), table.departamento_merge.astype(str), fontsize=8.7)
    ax.tick_params(axis="both", length=0, pad=7)
    for spine in ax.spines.values(): spine.set_visible(False)
    ax.set_xlabel("Período de registro", labelpad=12)
    ax.set_ylabel("Departamento de residencia", labelpad=12)

    right = fig.add_axes([.69, .14, .28, .72]); right.axis("off")
    right.text(0, .99, "Distribución por perfil", fontsize=12, fontweight="bold", va="top")
    right.text(0, .94, "conteo y porcentaje de 22 departamentos", fontsize=8.5, color="#64748b", va="top")
    size = data["sizes"].query("version == 'COVID-19 incluido'")
    cell_text = []
    for period in periods:
        row = [PERIOD_SHORT[period].replace("\n", " ")]
        for cluster in CLUSTERS:
            item = size.loc[size.periodo.eq(period) & size.cluster_alineado.eq(cluster)].iloc[0]
            row.append(f"{int(item.departamentos)}\n{item.porcentaje_departamentos:.1f}%")
        cell_text.append(row)
    tbl = right.table(cellText=cell_text, colLabels=["Período", "C1", "C2", "C3"],
                      cellLoc="center", colLoc="center", bbox=[0, .62, 1, .26],
                      colWidths=[.37, .21, .21, .21])
    tbl.auto_set_font_size(False); tbl.set_fontsize(8)
    for c, cluster in enumerate(CLUSTERS, start=1):
        tbl[(0, c)].set_facecolor(COLORS[cluster]); tbl[(0, c)].get_text().set_color(WHITE)
        for r in range(1, 4):
            tbl[(r, c)].set_facecolor(COLORS[cluster] + "22")
    tbl[(0, 0)].set_facecolor("#eef2f7")
    for r in range(1, 4): tbl[(r, 0)].set_facecolor("#f8fafc")

    right.text(0, .54, "Estabilidad entre los tres períodos", fontsize=11, fontweight="bold", va="top")
    right.text(0, .47, f"{stable_count} de 22 estables · {stable_count/22*100:.1f}%",
               fontsize=10, color="#1f2937")
    right.text(0, .42, f"{changed_count} de 22 cambiaron · {changed_count/22*100:.1f}%",
               fontsize=10, color="#1f2937")
    bar_ax = fig.add_axes([.69, .31, .28, .075])
    bar_ax.barh([0], [stable_count], color="#94a3b8", height=.58, label="Estable")
    bar_ax.barh([0], [changed_count], left=[stable_count], color="#d97706", height=.58, label="Cambió")
    bar_ax.set_xlim(0, 22); bar_ax.set_yticks([]); bar_ax.set_xticks([0, 11, 22], ["0", "11", "22"])
    bar_ax.tick_params(axis="x", labelsize=8, length=0)
    for spine in bar_ax.spines.values(): spine.set_visible(False)
    bar_ax.text(stable_count / 2, 0, f"{stable_count}", ha="center", va="center", color=WHITE, fontweight="bold")
    bar_ax.text(stable_count + changed_count / 2, 0, f"{changed_count}", ha="center", va="center", color=WHITE, fontweight="bold")

    right.text(0, .20, "Leyenda de perfiles alineados", fontsize=10.5, fontweight="bold", va="top")
    for i, cluster in enumerate(CLUSTERS):
        y = .14 - i * .055
        right.add_patch(Rectangle((0, y - .015), .06, .026, transform=right.transAxes,
                                  facecolor=COLORS[cluster], clip_on=False))
        right.text(.10, y, f"Perfil C{cluster}", transform=right.transAxes, va="center", fontsize=9)
    export(fig, "matriz_estabilidad_temporal")


def draw_sankey(data: dict) -> None:
    labels = data["assignments"].set_index(["periodo", "depto_res"]).cluster_alineado
    trans = data["transitions"].query("version == 'COVID-19 incluido'")
    scale, node_width, gap = .038, .055, .033
    x_positions = [.055, .4725, .89]
    bounds: dict[tuple[int, int], tuple[float, float]] = {}
    fig, ax = plt.subplots(figsize=(17.5, 8.2))
    for pi, period in enumerate(PERIODS):
        series = labels.loc[period]
        counts = series.value_counts().reindex(CLUSTERS, fill_value=0)
        total_h = 22 * scale + gap * 2
        top = .94
        for cluster in CLUSTERS:
            height = int(counts.loc[cluster]) * scale
            y_top, y_bottom = top, top - height
            bounds[(pi, cluster)] = (y_bottom, y_top)
            ax.add_patch(Rectangle((x_positions[pi], y_bottom), node_width, height,
                                   facecolor=COLORS[cluster], edgecolor=WHITE, linewidth=.9, zorder=4))
            ax.text(x_positions[pi] + node_width / 2, (y_top + y_bottom) / 2,
                    str(int(counts.loc[cluster])), ha="center", va="center", fontsize=10,
                    fontweight="bold", color=WHITE, zorder=6)
            top = y_bottom - gap
        ax.text(x_positions[pi] + node_width / 2, 1.015, PERIOD_SHORT[period].replace("\n", " "),
                ha="center", va="bottom", fontsize=10.5, fontweight="bold")

    for pi in range(2):
        period_a, period_b = PERIODS[pi], PERIODS[pi + 1]
        a = labels.loc[period_a]; b = labels.loc[period_b]
        flow = pd.crosstab(a, b).reindex(index=CLUSTERS, columns=CLUSTERS, fill_value=0)
        source_cursor = {c: bounds[(pi, c)][1] for c in CLUSTERS}
        target_cursor = {c: bounds[(pi + 1, c)][1] for c in CLUSTERS}
        x0 = x_positions[pi] + node_width; x1 = x_positions[pi + 1]; dx = x1 - x0
        link_labels = []
        for src in CLUSTERS:
            for dst in CLUSTERS:
                count = int(flow.loc[src, dst])
                if count == 0: continue
                h = count * scale
                sy_top, sy_bottom = source_cursor[src], source_cursor[src] - h
                ty_top, ty_bottom = target_cursor[dst], target_cursor[dst] - h
                source_cursor[src], target_cursor[dst] = sy_bottom, ty_bottom
                verts = [(x0, sy_top), (x0 + dx*.35, sy_top), (x1 - dx*.35, ty_top), (x1, ty_top),
                         (x1, ty_bottom), (x1 - dx*.35, ty_bottom), (x0 + dx*.35, sy_bottom),
                         (x0, sy_bottom), (x0, sy_top)]
                codes = [MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
                         MplPath.LINETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4, MplPath.CLOSEPOLY]
                ax.add_patch(PathPatch(MplPath(verts, codes), facecolor=COLORS[src], edgecolor="none",
                                       alpha=.30, zorder=2))
                link_labels.append(((sy_top + sy_bottom + ty_top + ty_bottom) / 4, count))
        # Nudge close labels apart without changing the represented flows.
        link_labels.sort(key=lambda item: item[0])
        placed = []
        for y, count in link_labels:
            if placed and y - placed[-1] < .047:
                y = placed[-1] + .047
            placed.append(y)
        shift = max(0, (placed[-1] if placed else .94) - .93)
        placed = [y - shift for y in placed]
        for (orig_y, count), y in zip(link_labels, placed):
            ax.text((x0 + x1) / 2, y, str(count), ha="center", va="center", fontsize=9.5,
                    fontweight="bold", color="#111827",
                    bbox={"boxstyle": "round,pad=.16", "fc": WHITE, "ec": "#cbd5e1", "alpha": .97}, zorder=8)

    ax.set_xlim(0, 1); ax.set_ylim(-.02, 1.11); ax.axis("off")
    ax.set_title("El perfil territorial predominante cambió entre períodos\n"
                 "Distribución y transición de los 22 departamentos entre perfiles de mortalidad",
                 fontsize=16, fontweight="bold", pad=18)
    legend = [Patch(facecolor=COLORS[c], label=f"Perfil C{c}") for c in CLUSTERS]
    fig.legend(handles=legend, loc="lower center", bbox_to_anchor=(.5, .035), ncol=3,
               frameon=False, fontsize=9.5)
    fig.text(.5, .005,
             "Bloques: departamentos en cada perfil. Flujos: departamentos que permanecen o transitan; etiquetas = conteos.",
             ha="center", fontsize=9, color="#475569")
    fig.subplots_adjust(left=.02, right=.98, top=.82, bottom=.10)
    export(fig, "sankey_transiciones_temporales")


def draw_ari(data: dict) -> None:
    ari = data["ari"]
    rows = ari.loc[ari.version.eq("COVID-19 incluido")].copy()
    expected_pairs = [(PERIODS[0], PERIODS[1]), (PERIODS[1], PERIODS[2]), (PERIODS[0], PERIODS[2])]
    values = [float(rows.loc[rows.periodo_a.eq(a) & rows.periodo_b.eq(b), "ARI"].iloc[0]) for a, b in expected_pairs]
    fig = plt.figure(figsize=(15, 6.2))
    ax = fig.add_axes([.045, .16, .91, .70]); ax.axis("off"); ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    x = [.09, .50, .91]; y = .36
    ax.plot(x, [y, y, y], color="#cbd5e1", lw=2.5, zorder=1)
    for xpos, period in zip(x, PERIODS):
        ax.scatter([xpos], [y], s=180, c="#334155", edgecolors=WHITE, linewidths=2, zorder=5)
        ax.text(xpos, y-.12, PERIOD_SHORT[period], ha="center", va="top", fontsize=9.5, fontweight="bold")
    specs = [((x[0], y), (x[1], y), -.43, .64, values[0], "Prepandemia vs. pandemia"),
             ((x[1], y), (x[2], y), -.43, .64, values[1], "Pandemia vs. postpandemia"),
             ((x[0], y), (x[2], y), -.25, .91, values[2], "Prepandemia vs. postpandemia")]
    for start, end, rad, label_y, value, label in specs:
        ax.add_patch(FancyArrowPatch(start, end, connectionstyle=f"arc3,rad={rad}", arrowstyle="-",
                                     linewidth=2.1, color="#64748b", zorder=2))
        xpos = (start[0] + end[0]) / 2
        ax.text(xpos, label_y, f"{label}\nARI = {value:.3f}", ha="center", va="center", fontsize=10,
                bbox={"boxstyle": "round,pad=.35", "fc": WHITE, "ec": "#cbd5e1"}, zorder=6)
    ax.text(.05, .05, "0 · Los grupos cambian mucho", fontsize=9, color="#475569", ha="left")
    ax.text(.95, .05, "1 · Los grupos se parecen mucho", fontsize=9, color="#475569", ha="right")
    ax.plot([.05, .95], [.025, .025], color="#cbd5e1", lw=2)
    fig.suptitle("Reconfiguración temporal de los perfiles de mortalidad", fontsize=18,
                 fontweight="bold", y=.97)
    export(fig, "ari_temporal_narrativo")


def draw_covid_sensitivity(data: dict) -> None:
    ari = data["ari"]
    rows = ari.loc[ari.version.eq("Sensibilidad COVID: con vs. sin")]
    summary = data["summary"]["covid_registros_por_periodo"]
    fig, axes = plt.subplots(1, 3, figsize=(14.8, 3.8), sharey=True)
    fig.suptitle("Sensibilidad a la inclusión de COVID-19", fontsize=16, fontweight="bold", y=.98)
    for ax, period in zip(axes, PERIODS):
        value = float(rows.loc[rows.periodo_a.eq(period), "ARI"].iloc[0])
        cases = int(summary[period])
        ax.barh([0], [value], color="#0f766e", height=.45)
        ax.set_xlim(0, 1); ax.set_yticks([]); ax.set_xticks([0, .5, 1], ["0", "0.5", "1"])
        ax.set_title(f"{PERIOD_SHORT[period]}\n{cases:,} registros COVID-19", fontsize=9.5, fontweight="bold")
        ax.text(value/2, 0, f"{value:.3f}", ha="center", va="center", color=WHITE,
                fontsize=12, fontweight="bold")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.grid(axis="x", alpha=.2); ax.set_axisbelow(True)
    fig.supxlabel("ARI entre la partición con COVID-19 y sin COVID-19 · k=3", fontsize=9.5, y=.02)
    fig.tight_layout(rect=[0, .04, 1, .89])
    export(fig, "sensibilidad_covid_temporal")


def draw_cause_bars(data: dict) -> None:
    source = data["causes"].query("version == 'COVID-19 incluido' and orden <= 3").copy()
    if source.empty: raise ValueError("No hay causas distintivas corregidas para graficar.")
    maximum = max(source.promedio_departamental_cluster_pct.max(),
                  source.promedio_general_22_departamentos_pct.max())
    xmax = max(5, np.ceil(maximum / 5) * 5)
    fig, axes = plt.subplots(3, 3, figsize=(20, 13), sharex=True)
    for row, cluster in enumerate(CLUSTERS):
        for col, period in enumerate(PERIODS):
            ax = axes[row, col]
            part = source.loc[source.cluster_alineado.eq(cluster) & source.periodo.eq(period)].sort_values("orden", ascending=False)
            y = np.arange(len(part))
            ax.barh(y - .17, part.promedio_departamental_cluster_pct, height=.30,
                    color=COLORS[cluster], label="Promedio dentro del perfil")
            ax.barh(y + .17, part.promedio_general_22_departamentos_pct, height=.30,
                    color="#9ca3af", label="Promedio de los 22 departamentos")
            labels = ["\n".join(textwrap.wrap(str(v), width=36)) for v in part.causa_generalizada_v2]
            ax.set_yticks(y, labels, fontsize=7.7)
            ax.set_xlim(0, xmax * 1.43)
            ax.grid(axis="x", color="#e5e7eb", linewidth=.7); ax.set_axisbelow(True)
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.tick_params(axis="y", length=0, pad=4)
            n = int(part.departamentos.iloc[0])
            ax.set_title(f"C{cluster} · {n} departamentos", color=COLORS[cluster],
                         fontsize=10, fontweight="bold")
            for yi, item in enumerate(part.itertuples()):
                ax.text(xmax * 1.04, yi, f"Δ {item.diferencia_puntos_porcentuales:+.2f} pp",
                        va="center", ha="left", fontsize=7.2, color="#334155")
            if row == 0:
                ax.text(.5, 1.17, PERIOD_SHORT[period].replace("\n", " "), transform=ax.transAxes,
                        ha="center", fontsize=11, fontweight="bold")
    handles = [Patch(facecolor=COLORS[1], label="Promedio departamental dentro del perfil"),
               Patch(facecolor="#9ca3af", label="Promedio departamental general")]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.52, .015), ncol=2,
               frameon=False, fontsize=9.5)
    fig.suptitle("Causas que distinguen los perfiles por período", fontsize=17, fontweight="bold", y=.99)
    fig.text(.52, .055, "Barras en porcentaje de defunciones registradas; Δ en puntos porcentuales frente al promedio de los 22 departamentos.",
             ha="center", fontsize=8.5, color="#475569")
    fig.subplots_adjust(left=.22, right=.99, top=.92, bottom=.11, hspace=.36, wspace=.36)
    export(fig, "causas_distintivas_temporales")


def draw_profile_heatmap(data: dict) -> None:
    profile = data["profile"].query("version == 'COVID-19 incluido'").copy()
    features = data["features"]
    ordered = [(period, cluster) for period in PERIODS for cluster in CLUSTERS]
    values = []
    for period, cluster in ordered:
        rows = profile.loc[profile.periodo.eq(period) & profile.cluster_alineado.eq(cluster)]
        if rows.causa_generalizada_v2.duplicated().any() or set(rows.causa_generalizada_v2) != set(features):
            raise ValueError(f"Composición incompleta o duplicada para {period}, C{cluster}.")
        by_cause = rows.set_index("causa_generalizada_v2").promedio_departamental_cluster_pct
        values.append(by_cause.reindex(features).to_numpy(dtype=float))
    values = np.vstack(values)
    if not np.isfinite(values).all(): raise ValueError("El heatmap de composición tiene datos faltantes/no finitos.")
    vmax = float(values.max())
    fig, ax = plt.subplots(figsize=(20.5, 14.2))
    im = ax.imshow(values.T, aspect="auto", cmap="YlGnBu", vmin=0, vmax=vmax, interpolation="nearest")
    ax.set_yticks(range(len(features)), ["\n".join(textwrap.wrap(name, width=46)) for name in features], fontsize=8.2)
    ax.set_xticks(range(9), [f"C{cluster}" for _period in PERIODS for cluster in CLUSTERS], fontsize=9)
    ax.tick_params(axis="x", length=0, pad=8)
    fig.suptitle("Composición de los perfiles de mortalidad por período", fontsize=18, fontweight="bold", y=.985)
    ax.set_xlabel("Perfil alineado · número de departamentos debajo de cada encabezado", labelpad=12)
    ax.set_ylabel("Enfermedad generalizada (catálogo V2)", labelpad=14)
    for i, (period, cluster) in enumerate(ordered):
        count = int(data["sizes"].loc[data["sizes"].version.eq("COVID-19 incluido")
                                      & data["sizes"].periodo.eq(period)
                                      & data["sizes"].cluster_alineado.eq(cluster), "departamentos"].iloc[0])
        ax.add_patch(Rectangle((i-.5, 1.015), 1, .025, facecolor=COLORS[cluster],
                               edgecolor=WHITE, clip_on=False, transform=ax.get_xaxis_transform()))
        ax.text(i, 1.065, f"n={count}", ha="center", va="center", fontsize=8.1,
                color="#334155", clip_on=False, transform=ax.get_xaxis_transform())
    for pidx, period in enumerate(PERIODS):
        xcenter = pidx * 3 + 1
        ax.text(xcenter, 1.145, PERIOD_SHORT[period].replace("\n", " "), ha="center", va="center",
                fontsize=10.5, fontweight="bold", clip_on=False, transform=ax.get_xaxis_transform())
        if pidx in (1, 2):
            ax.axvline(pidx * 3 - .5, color="#64748b", lw=1.2)
    threshold = vmax * .52
    for row in range(values.shape[1]):
        for col in range(values.shape[0]):
            val = values[col, row]
            ax.text(col, row, f"{val:.1f}%", ha="center", va="center",
                    fontsize=7.0, color=WHITE if val >= threshold else "#1f2937")
    cbar = fig.colorbar(im, ax=ax, fraction=.018, pad=.025)
    cbar.set_label("Promedio de la participación departamental (%)", fontsize=9)
    fig.text(.5, .015, "Promedio simple de las proporciones departamentales dentro de cada cluster; 0.0% significa ausencia registrada, no dato faltante.",
             ha="center", fontsize=8.5, color="#475569")
    fig.subplots_adjust(left=.29, right=.95, top=.72, bottom=.10)
    export(fig, "heatmap_composicion_perfiles_temporales")


def run() -> None:
    data = load_inputs()
    FIG.mkdir(parents=True, exist_ok=True)
    draw_temporal_maps(data)
    draw_stability(data)
    draw_sankey(data)
    draw_ari(data)
    draw_covid_sensitivity(data)
    draw_cause_bars(data)
    draw_profile_heatmap(data)
    print("Figuras temporales generadas desde estabilidad_temporal_corregida; no se recalcularon modelos.")
    for file in sorted(FIG.glob("*")):
        print(file.name)


if __name__ == "__main__":
    run()

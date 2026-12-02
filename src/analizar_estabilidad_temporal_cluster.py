"""Clustering departamental por períodos, sin alterar resultados anteriores."""
from __future__ import annotations

import json
import os
import argparse
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "estudio_mortalidad_mplconfig"))
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.patches import PathPatch, Patch, Polygon as MplPolygon
from matplotlib.path import Path as MplPath
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import cut_tree, linkage
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import adjusted_rand_score
from sklearn.preprocessing import StandardScaler


PARQUET = ROOT / "data/processed/merge_final.parquet"
REFERENCE_MATRIX = ROOT / "reports/clustering/matriz_top20_covid_incluido.csv"
GEO_FILE = ROOT / "data/geo/departamentos_guatemala.geojson"
DEPT_FILE = ROOT / "data/geo/correspondencia_departamentos.csv"
OUT = ROOT / "reports/clustering/estabilidad_temporal"
FIG = OUT / "figuras"
PERIODS = {
    "Prepandemia (2009–2019)": (2009, 2019),
    "Pandemia (2020–2021)": (2020, 2021),
    "Pospandemia (2022–2024)": (2022, 2024),
}
PERIOD_ORDER = list(PERIODS)
CLUSTERS = (1, 2, 3)
CLUSTER_COLORS = {1: "#1f77b4", 2: "#ff7f0e", 3: "#2ca02c"}
PROFILE_NAMES = {
    1: "Digestivo–hepático",
    2: "Cerebrovascular",
    3: "Hepático–cardíaco",
}
PROFILE_SHORT = {1: "D–H", 2: "C–V", 3: "H–C"}
PROFILE_DETAILS = {
    1: "Otras gastroenteritis y colitis; fibrosis y cirrosis del hígado.",
    2: "Accidente vascular encefálico; tumor maligno del estómago.",
    3: "Enfermedad alcohólica del hígado; cirrosis; insuficiencia cardíaca.",
}
DISPLAY_PERIODS = {
    PERIOD_ORDER[0]: "Prepandemia (2009–2019)",
    PERIOD_ORDER[1]: "Pandemia (2020–2021)",
    PERIOD_ORDER[2]: "Postpandemia (2022–2024)",
}
WHITE = "#ffffff"
plt.rcParams.update({"figure.facecolor": WHITE, "axes.facecolor": WHITE,
                     "font.family": "DejaVu Sans", "svg.fonttype": "none", "font.size": 9})


def export_figure(fig: plt.Figure, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    svg = FIG / f"{name}.svg"
    fig.savefig(svg, format="svg", bbox_inches="tight", facecolor=WHITE)
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n",
                   encoding="utf-8")
    fig.savefig(FIG / f"{name}.png", format="png", dpi=300, bbox_inches="tight", facecolor=WHITE)
    plt.close(fig)


def geometry_rings(geometry: dict) -> list[np.ndarray]:
    kind, coords = geometry["type"], geometry["coordinates"]
    if kind == "Polygon":
        return [np.asarray(ring) for ring in coords[:1]]
    if kind == "MultiPolygon":
        return [np.asarray(poly[0]) for poly in coords]
    raise ValueError(f"Geometría geográfica no soportada: {kind}")


def read_inputs() -> tuple[pd.DataFrame, list[str], pd.DataFrame, dict]:
    if not PARQUET.exists() or not REFERENCE_MATRIX.exists():
        raise FileNotFoundError("Falta merge_final.parquet o la matriz Top 20 de referencia.")
    top20 = pd.read_csv(REFERENCE_MATRIX, encoding="utf-8-sig")
    features = [column for column in top20 if column not in {"depto_res", "defunciones_departamento"}]
    non_disease_fields = {"periodo_cluster", "periodo", "anio", "depto_res", "departamento",
                          "departamento_merge", "cluster", "cluster_id", "defunciones_departamento"}
    if (len(features) != 20 or "COVID-19" not in features
            or non_disease_fields.intersection(features)):
        raise ValueError("La matriz de referencia no contiene las 20 enfermedades esperadas, incluida COVID-19.")

    events = pd.read_parquet(PARQUET, columns=["anio", "depto_res", "enfermedad_normalizada"])
    events = events.loc[events.depto_res.between(1, 22) & events.anio.between(2009, 2024)].copy()
    events["depto_res"] = events.depto_res.astype(int)
    events["anio"] = events.anio.astype(int)
    events["enfermedad_normalizada"] = events.enfermedad_normalizada.astype("string")

    departments = pd.read_csv(DEPT_FILE, encoding="utf-8-sig")[["depto_res", "departamento_merge"]].drop_duplicates()
    departments["depto_res"] = departments.depto_res.astype(int)
    if departments.depto_res.nunique() != 22 or set(departments.depto_res) != set(range(1, 23)):
        raise ValueError("La correspondencia departamental no cubre los códigos 1–22.")
    geo = json.loads(GEO_FILE.read_text(encoding="utf-8"))
    geo_codes = {int(feature["properties"]["depto_res"]) for feature in geo["features"]}
    if len(geo["features"]) != 22 or geo_codes != set(range(1, 23)):
        raise ValueError("El GeoJSON existente no tiene una correspondencia exacta de 22 departamentos.")
    return events, features, departments, geo


def period_matrices(events: pd.DataFrame, features: list[str]) -> tuple[dict[str, pd.DataFrame], dict[str, pd.Series], dict]:
    periods: dict[str, pd.DataFrame] = {}
    denominators: dict[str, pd.Series] = {}
    coverage: dict[str, dict] = {}
    for name, (start, end) in PERIODS.items():
        part = events.loc[events.anio.between(start, end)]
        denominator = part.groupby("depto_res", observed=True).size().reindex(range(1, 23), fill_value=0)
        if denominator.eq(0).any():
            raise ValueError(f"Hay departamentos sin registros para {name}: {denominator[denominator.eq(0)].index.tolist()}")
        num = (part.loc[part.enfermedad_normalizada.isin(features)]
               .groupby(["depto_res", "enfermedad_normalizada"], observed=True).size()
               .unstack(fill_value=0).reindex(index=range(1, 23), columns=features, fill_value=0))
        matrix = num.div(denominator, axis=0)
        if matrix.isna().any().any() or not np.isfinite(matrix.to_numpy()).all():
            raise ValueError(f"La matriz contiene proporciones nulas o no finitas: {name}")
        periods[name] = matrix.astype(float)
        denominators[name] = denominator.astype(int)
        coverage[name] = {"registros_22_departamentos": int(denominator.sum()),
                          "departamentos": int(denominator.gt(0).sum()),
                          "anios_presentes": sorted(map(int, part.anio.unique())),
                          "min_registros_departamento_periodo": int(denominator.min())}
    return periods, denominators, coverage


def standardize_and_cluster(matrices: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.Series], dict[str, pd.DataFrame], StandardScaler]:
    pooled = pd.concat([matrices[name] for name in PERIOD_ORDER], keys=PERIOD_ORDER, names=["periodo", "depto_res"])
    scaler = StandardScaler()
    z = scaler.fit_transform(pooled.to_numpy())
    z_by_period: dict[str, pd.DataFrame] = {}
    labels: dict[str, pd.Series] = {}
    start = 0
    for period in PERIOD_ORDER:
        values = z[start:start + 22]
        start += 22
        z_by_period[period] = pd.DataFrame(values, index=range(1, 23), columns=matrices[period].columns)
        tree = linkage(values, method="ward", metric="euclidean", optimal_ordering=True)
        raw = cut_tree(tree, n_clusters=[3]).reshape(-1).astype(int) + 1
        labels[period] = pd.Series(raw, index=range(1, 23), name="cluster")
        if len(np.unique(raw)) != 3:
            raise ValueError(f"Ward no produjo tres clusters en {period}.")
    return labels, z_by_period, scaler


def align_labels(labels: dict[str, pd.Series], matrices: dict[str, pd.DataFrame], z_matrices: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.Series], dict]:
    aligned = {PERIOD_ORDER[0]: labels[PERIOD_ORDER[0]].copy()}
    mappings: dict[str, dict] = {PERIOD_ORDER[0]: {str(c): int(c) for c in CLUSTERS}}
    anchor = z_matrices[PERIOD_ORDER[0]].groupby(labels[PERIOD_ORDER[0]]).mean().reindex(CLUSTERS).to_numpy()
    for period in PERIOD_ORDER[1:]:
        current_centroids = z_matrices[period].groupby(labels[period]).mean().reindex(CLUSTERS).to_numpy()
        distances = np.linalg.norm(anchor[:, None, :] - current_centroids[None, :, :], axis=2)
        rows, cols = linear_sum_assignment(distances)
        mapping = {int(current): int(reference) for reference, current in zip(rows + 1, cols + 1)}
        aligned[period] = labels[period].map(mapping).astype(int)
        mappings[period] = {str(k): v for k, v in mapping.items()}
    return aligned, mappings


def render_map(period: str, labels: pd.Series, geo: dict) -> None:
    fig, ax = plt.subplots(figsize=(12.5, 9.5))
    ax.set_position([.025, .06, .59, .84])
    patches, colors = [], []
    for feature in geo["features"]:
        code = int(feature["properties"]["depto_res"])
        for ring in geometry_rings(feature["geometry"]):
            patches.append(MplPolygon(ring[:, :2], closed=True))
            colors.append(CLUSTER_COLORS[int(labels.loc[code])])
    collection = PatchCollection(patches, facecolor=colors, edgecolor=WHITE, linewidth=.7)
    ax.add_collection(collection)
    all_points = np.vstack([patch.get_xy() for patch in patches])
    xmin, ymin = all_points.min(axis=0); xmax, ymax = all_points.max(axis=0)
    ax.set_xlim(xmin - .2, xmax + .2); ax.set_ylim(ymin - .2, ymax + .2); ax.set_aspect("equal")
    for feature in geo["features"]:
        code = int(feature["properties"]["depto_res"])
        rings = geometry_rings(feature["geometry"])
        ring = max(rings, key=lambda p: abs(np.ptp(p[:, 0]) * np.ptp(p[:, 1])))
        center = ring[:-1, :2].mean(axis=0)
        ax.text(center[0], center[1], str(code), ha="center", va="center", fontsize=8,
                fontweight="bold", color="#111827",
                bbox={"boxstyle": "circle,pad=.18", "fc": "white", "ec": "#ffffff", "alpha": .9})
    handles = [Patch(facecolor=CLUSTER_COLORS[c],
                     label=f"{PROFILE_NAMES[c]} (C{c})\n{PROFILE_DETAILS[c]}") for c in CLUSTERS]
    fig.legend(handles=handles, title="Perfiles y causas distintivas", loc="center left",
               bbox_to_anchor=(.64, .53), frameon=True, fontsize=9, title_fontsize=10,
               labelspacing=1.4, handlelength=1.4)
    display_period = DISPLAY_PERIODS[period]
    fig.suptitle(f"Perfiles departamentales · {display_period}\nWard · Top 20 · k=3",
                 fontsize=15, fontweight="bold", y=.97)
    fig.text(.64, .14, "Cada color representa el perfil asignado.\n\nLas etiquetas numéricas son códigos\ndepartamentales (depto_res 1–22).\n\nSe muestran proporciones de defunciones\nregistradas; no son tasas poblacionales.",
             ha="left", va="bottom", fontsize=9, color="#374151")
    ax.axis("off")
    fig.subplots_adjust(top=.88)
    name = {PERIOD_ORDER[0]: "prepandemia", PERIOD_ORDER[1]: "pandemia", PERIOD_ORDER[2]: "pospandemia"}[period]
    export_figure(fig, f"mapa_cluster_{name}")


def make_map(period: str, labels: pd.Series, geo: dict, departments: pd.DataFrame) -> None:
    render_map(period, labels, geo)


def make_sankey(labels: dict[str, pd.Series]) -> None:
    scale, node_width, gap = .031, .19, .032
    fig, ax = plt.subplots(figsize=(18, 9))
    x_positions = [.025, .405, .785]
    node_bounds: dict[tuple[int, int], tuple[float, float]] = {}
    for pi, period in enumerate(PERIOD_ORDER):
        sizes = labels[period].value_counts().reindex(CLUSTERS, fill_value=0)
        total = float((sizes * scale).sum() + gap * 2)
        top = (1 + total) / 2
        for cluster in CLUSTERS:
            height = int(sizes.loc[cluster]) * scale
            y_top, y_bottom = top, top - height
            node_bounds[(pi, cluster)] = (y_bottom, y_top)
            ax.add_patch(plt.Rectangle((x_positions[pi], y_bottom), node_width, height,
                                       facecolor=CLUSTER_COLORS[cluster], edgecolor=WHITE, linewidth=1.2, zorder=4))
            name = "\n".join(textwrap.wrap(PROFILE_NAMES[cluster], width=24))
            ax.text(x_positions[pi] + node_width / 2, (y_top + y_bottom) / 2,
                    f"{name}\n{int(sizes.loc[cluster])} departamentos", ha="center", va="center",
                    color="white", fontsize=8.2, fontweight="bold", zorder=5)
            top = y_bottom - gap
        ax.text(x_positions[pi] + node_width / 2, 1.055, DISPLAY_PERIODS[period], ha="center", va="bottom",
                fontsize=10.5, fontweight="bold", wrap=True)

    for pi in (0, 1):
        source_period, target_period = PERIOD_ORDER[pi], PERIOD_ORDER[pi + 1]
        source = labels[source_period]
        target = labels[target_period]
        flows = pd.crosstab(source, target).reindex(index=CLUSTERS, columns=CLUSTERS, fill_value=0)
        source_cursor = {c: node_bounds[(pi, c)][1] for c in CLUSTERS}
        target_cursor = {c: node_bounds[(pi + 1, c)][1] for c in CLUSTERS}
        x0 = x_positions[pi] + node_width
        x1 = x_positions[pi + 1]
        dx = x1 - x0
        for src in CLUSTERS:
            for dst in CLUSTERS:
                count = int(flows.loc[src, dst])
                if count == 0:
                    continue
                height = count * scale
                sy_top, sy_bottom = source_cursor[src], source_cursor[src] - height
                ty_top, ty_bottom = target_cursor[dst], target_cursor[dst] - height
                source_cursor[src], target_cursor[dst] = sy_bottom, ty_bottom
                vertices = [
                    (x0, sy_top), (x0 + dx * .38, sy_top), (x1 - dx * .38, ty_top), (x1, ty_top),
                    (x1, ty_bottom), (x1 - dx * .38, ty_bottom), (x0 + dx * .38, sy_bottom), (x0, sy_bottom),
                    (x0, sy_top),
                ]
                codes = [MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
                         MplPath.LINETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
                         MplPath.CLOSEPOLY]
                ax.add_patch(PathPatch(MplPath(vertices, codes), facecolor=CLUSTER_COLORS[src],
                                       edgecolor="none", alpha=.32, zorder=2))
                label_x = (x0 + x1) / 2
                label_y = (sy_top + sy_bottom + ty_top + ty_bottom) / 4
                ax.text(label_x, label_y, str(count), ha="center", va="center", fontsize=8,
                        fontweight="bold", color="#111827",
                        bbox={"boxstyle": "round,pad=.18", "facecolor": WHITE,
                              "edgecolor": "#cbd5e1", "alpha": .96}, zorder=6)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1.18); ax.axis("off")
    ax.set_title("Transición de departamentos entre perfiles\nLas etiquetas sobre los flujos indican departamentos que transitan",
                 fontsize=14, fontweight="bold", pad=16)
    fig.subplots_adjust(left=.025, right=.985, top=.87, bottom=.06)
    export_figure(fig, "sankey_transicion_clusters")


def make_stability_heatmap(labels: dict[str, pd.Series], departments: pd.DataFrame) -> pd.DataFrame:
    table = pd.DataFrame({period: labels[period] for period in PERIOD_ORDER})
    table.index.name = "depto_res"
    table = table.join(departments.set_index("depto_res").departamento_merge)
    table["estado"] = np.where(table[PERIOD_ORDER].nunique(axis=1).eq(1), "Estable", "Cambió")
    table.to_csv(OUT / "estabilidad_departamental.csv", encoding="utf-8-sig", index_label="depto_res")

    render_stability_heatmap(table)
    return table


def render_stability_heatmap(table: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(16, 10.5))
    from matplotlib.colors import ListedColormap, BoundaryNorm
    cmap = ListedColormap([CLUSTER_COLORS[1], CLUSTER_COLORS[2], CLUSTER_COLORS[3]])
    values = table[PERIOD_ORDER].to_numpy(dtype=int) - 1
    ax.imshow(values, aspect="auto", cmap=cmap, norm=BoundaryNorm([-.5, .5, 1.5, 2.5], cmap.N))
    ax.set_xticks(range(3), [DISPLAY_PERIODS[p] for p in PERIOD_ORDER])
    ax.set_yticks(range(22), [f"{code:02d} · {name}" for code, name in zip(table.index, table.departamento_merge)])
    ax.tick_params(axis="y", labelsize=9); ax.tick_params(axis="x", labelsize=10)
    for row in range(22):
        for col in range(3):
            cluster = int(values[row, col] + 1)
            ax.text(col, row, f"{PROFILE_SHORT[cluster]} (C{cluster})", ha="center", va="center",
                    color="white", fontsize=8, fontweight="bold")
    ax.set_title("Perfil asignado a cada departamento por período", fontsize=15, fontweight="bold", pad=16)
    ax.set_xlabel("Período de registro · misma paleta en mapas y transiciones", labelpad=10)
    ax.set_xticks(np.arange(-.5, 3, 1), minor=True); ax.set_yticks(np.arange(-.5, 22, 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=2); ax.tick_params(which="minor", bottom=False, left=False)
    for spine in ax.spines.values(): spine.set_visible(False)
    handles = [Patch(facecolor=CLUSTER_COLORS[c],
                     label=f"{PROFILE_NAMES[c]} (C{c}): {PROFILE_DETAILS[c]}") for c in CLUSTERS]
    fig.legend(handles=handles, title="Lectura de perfiles (descripción basada en causas distintivas)",
               loc="center left", bbox_to_anchor=(.77, .5), frameon=True,
               fontsize=8.5, title_fontsize=9.5, labelspacing=1.5, handlelength=1.3)
    ax.set_position([.27, .12, .46, .76])
    fig.text(.77, .11, "Las etiquetas C1–C3 se alinean\ncon la solución prepandémica.\n\nD–H = digestivo–hepático\nC–V = cerebrovascular\nH–C = hepático–cardíaco", fontsize=8.5,
             color="#374151", ha="left", va="bottom")
    export_figure(fig, "heatmap_estabilidad_departamental")


def make_profile_heatmap(matrices: dict[str, pd.DataFrame], labels: dict[str, pd.Series]) -> pd.DataFrame:
    rows, row_names = [], []
    for period in PERIOD_ORDER:
        for cluster in CLUSTERS:
            members = labels[period].index[labels[period].eq(cluster)]
            avg = matrices[period].loc[members].mean(axis=0) * 100
            rows.append(avg)
            row_names.append(f"{period.split(' ')[0]} · {PROFILE_NAMES[cluster]} (C{cluster}) (n={len(members)})")
    frame = pd.DataFrame(rows, index=row_names, columns=matrices[PERIOD_ORDER[0]].columns)
    frame.rename_axis("periodo_cluster").to_csv(OUT / "perfiles_epidemiologicos_periodo.csv", encoding="utf-8-sig")

    render_profile_heatmap(frame)
    return frame


def render_profile_heatmap(frame: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(18, 8.5))
    values = frame.to_numpy()
    image = ax.imshow(values, aspect="auto", cmap="YlGnBu", vmin=0, vmax=max(1.0, float(values.max())))
    cause_labels = [f"{i:02d}" for i in range(1, len(frame.columns) + 1)]
    ax.set_xticks(range(len(cause_labels)), cause_labels, fontsize=9)
    display_rows = []
    for row_name in frame.index:
        period = next((p for p in PERIOD_ORDER if row_name.startswith(p.split(" ")[0])), "")
        cluster = next((c for c in CLUSTERS if f"Cluster {c}" in row_name or f"(C{c})" in row_name), None)
        match = __import__("re").search(r"n=(\d+)", row_name)
        n = match.group(1) if match else "?"
        period_label = "Postpandemia" if period.startswith("Pospandemia") else period.split(" ")[0]
        if cluster is None:
            display_rows.append(row_name)
        else:
            display_rows.append(f"{period_label} · {PROFILE_NAMES[cluster]} (C{cluster})\nn={n}")
    ax.set_yticks(range(len(frame.index)), display_rows, fontsize=8.5)
    ax.tick_params(axis="x", labelrotation=0, pad=8)
    ax.set_title("Composición de causas por perfil y período", fontsize=15, fontweight="bold", pad=14)
    ax.set_xlabel("Clave de enfermedad (véase tabla) · composición porcentual")
    colorbar = fig.colorbar(image, ax=ax, fraction=.018, pad=.012)
    colorbar.set_label("Promedio departamental dentro del cluster (%)")
    ax.set_xticks(np.arange(-.5, len(frame.columns), 1), minor=True)
    ax.set_yticks(np.arange(-.5, len(frame.index), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=.8); ax.tick_params(which="minor", bottom=False, left=False)
    for tick, row_name in zip(ax.get_yticklabels(), frame.index):
        cluster = next((c for c in CLUSTERS if f"Cluster {c}" in row_name or f"(C{c})" in row_name), None)
        if cluster is not None:
            tick.set_color(CLUSTER_COLORS[cluster])
            tick.set_fontweight("bold")
    fig.subplots_adjust(left=.34, right=.96, top=.90, bottom=.14)
    export_figure(fig, "perfiles_epidemiologicos_por_periodo")


def run() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    events, features, departments, geo = read_inputs()
    matrices, denominators, coverage = period_matrices(events, features)
    labels_raw, z_by_period, scaler = standardize_and_cluster(matrices)
    labels, mappings = align_labels(labels_raw, matrices, z_by_period)

    sensitivity_features = [f for f in features if f != "COVID-19"]
    sensitivity_matrices = {period: matrices[period][sensitivity_features] for period in PERIOD_ORDER}
    sensitivity_raw, sensitivity_z, sensitivity_scaler = standardize_and_cluster(sensitivity_matrices)
    sensitivity_labels, sensitivity_mappings = align_labels(sensitivity_raw, sensitivity_matrices, sensitivity_z)

    assignments = []
    for period in PERIOD_ORDER:
        for dept in range(1, 23):
            assignments.append({"periodo": period, "depto_res": dept,
                                "cluster_sin_alinear": int(labels_raw[period].loc[dept]),
                                "cluster_alineado": int(labels[period].loc[dept]),
                                "cluster_sin_covid_sin_alinear": int(sensitivity_raw[period].loc[dept]),
                                "cluster_sin_covid_alineado": int(sensitivity_labels[period].loc[dept])})
    assignment_df = pd.DataFrame(assignments).merge(departments, on="depto_res", validate="many_to_one")
    assignment_df.to_csv(OUT / "asignaciones_cluster_periodo.csv", encoding="utf-8-sig", index=False)

    ari_rows = []
    for version, assigned in [("COVID-19 incluido", labels), ("COVID-19 excluido", sensitivity_labels)]:
        for i in range(len(PERIOD_ORDER) - 1):
            a, b = PERIOD_ORDER[i], PERIOD_ORDER[i + 1]
            ari_rows.append({"version": version, "periodo_a": a, "periodo_b": b,
                             "ARI": adjusted_rand_score(assigned[a], assigned[b])})
        ari_rows.append({"version": version, "periodo_a": PERIOD_ORDER[0], "periodo_b": PERIOD_ORDER[2],
                         "ARI": adjusted_rand_score(assigned[PERIOD_ORDER[0]], assigned[PERIOD_ORDER[2]])})
    for period in PERIOD_ORDER:
        ari_rows.append({"version": "Sensibilidad COVID: con vs. sin", "periodo_a": period,
                         "periodo_b": period, "ARI": adjusted_rand_score(labels[period], sensitivity_labels[period])})
    ari = pd.DataFrame(ari_rows)
    ari.to_csv(OUT / "ari_estabilidad_temporal.csv", encoding="utf-8-sig", index=False)

    transitions = []
    for i in range(len(PERIOD_ORDER) - 1):
        a, b = PERIOD_ORDER[i], PERIOD_ORDER[i + 1]
        pair = pd.DataFrame({"cluster_a": labels[a], "cluster_b": labels[b]})
        counts = pair.groupby(["cluster_a", "cluster_b"]).size()
        for (ca, cb), count in counts.items():
            transitions.append({"periodo_a": a, "periodo_b": b, "cluster_a": int(ca), "cluster_b": int(cb),
                                "departamentos": int(count)})
    pd.DataFrame(transitions).to_csv(OUT / "transiciones_clusters.csv", encoding="utf-8-sig", index=False)

    for period in PERIOD_ORDER:
        make_map(period, labels[period], geo, departments)
    make_sankey(labels)
    stability = make_stability_heatmap(labels, departments)
    profiles = make_profile_heatmap(matrices, labels)

    summary = {
        "periodos": PERIODS,
        "top20_enfermedades_referencia": features,
        "caracteristicas_sin_covid": sensitivity_features,
        "metodo": "Ward sobre proporciones departamentales; k=3; sin PCA",
        "estandarizacion": "Un StandardScaler común ajustado sobre las 66 filas departamento-período; se reutiliza en los tres períodos.",
        "alineacion": "Etiquetas 2020–2021 y 2022–2024 asignadas al cluster prepandemia de perfil estandarizado más cercano mediante asignación húngara.",
        "cobertura": coverage,
        "cluster_mappings": mappings,
        "cluster_mappings_sin_covid": sensitivity_mappings,
        "scaler_mean": scaler.mean_.tolist(),
        "scaler_scale": scaler.scale_.tolist(),
        "scaler_mean_sin_covid": sensitivity_scaler.mean_.tolist(),
        "scaler_scale_sin_covid": sensitivity_scaler.scale_.tolist(),
        "departamentos_estables_tres_periodos": int(stability.estado.eq("Estable").sum()),
        "departamentos_con_cambio": int(stability.estado.eq("Cambió").sum()),
        "interpretacion": "Proporciones dentro de defunciones registradas por departamento y período; no son tasas poblacionales. El clustering es exploratorio.",
        "artefactos": [
            "asignaciones_cluster_periodo.csv", "ari_estabilidad_temporal.csv", "transiciones_clusters.csv",
            "estabilidad_departamental.csv", "perfiles_epidemiologicos_periodo.csv"
        ],
    }
    (OUT / "resumen_estabilidad.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Registros de entrada (depto_res 1–22):", len(events))
    print("Top 20 enfermedades fijas:", len(features), "| sensibilidad sin COVID-19:", len(sensitivity_features))
    print("Cobertura por período:", json.dumps(coverage, ensure_ascii=False))
    print("ARI:", ari.to_string(index=False))
    print("Departamentos estables/cambiaron:", summary["departamentos_estables_tres_periodos"], "/", summary["departamentos_con_cambio"])
    print("Resultados nuevos en:", OUT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plots-only", action="store_true", help="Regenera figuras desde asignaciones y perfiles guardados; no vuelve a ejecutar Ward.")
    args = parser.parse_args()
    if args.plots_only:
        saved_assignments = pd.read_csv(OUT / "asignaciones_cluster_periodo.csv", encoding="utf-8-sig")
        saved_departments = pd.read_csv(DEPT_FILE, encoding="utf-8-sig")[ ["depto_res", "departamento_merge"] ]
        saved_geo = json.loads(GEO_FILE.read_text(encoding="utf-8"))
        saved_labels = {
            period: (saved_assignments.loc[saved_assignments.periodo.eq(period)]
                     .set_index("depto_res").cluster_alineado.astype(int).reindex(range(1, 23)))
            for period in PERIOD_ORDER
        }
        for period in PERIOD_ORDER:
            render_map(period, saved_labels[period], saved_geo)
        make_sankey(saved_labels)
        saved_stability = pd.read_csv(OUT / "estabilidad_departamental.csv", encoding="utf-8-sig", index_col="depto_res")
        render_stability_heatmap(saved_stability)
        saved_profiles = pd.read_csv(OUT / "perfiles_epidemiologicos_periodo.csv", encoding="utf-8-sig", index_col=0)
        render_profile_heatmap(saved_profiles)
        print("Se regeneraron seis figuras desde resultados existentes; no se ejecutó clustering ni se reescribieron asignaciones.")
    else:
        run()

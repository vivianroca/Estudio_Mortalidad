"""Sensitivity of departmental mortality clusters to temporal segmentation.

Reuses the corrected temporal-clustering input and matrix pipeline. It creates
new reports only under reports/clustering/sensibilidad_temporal/.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "sensibilidad_mplconfig"))
os.environ.setdefault("XDG_CACHE_HOME", str(Path(tempfile.gettempdir()) / "sensibilidad_cache"))
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)
Path(os.environ["XDG_CACHE_HOME"]).mkdir(parents=True, exist_ok=True)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import PathPatch, Patch, Polygon as MplPolygon
from matplotlib.collections import PatchCollection
from matplotlib.path import Path as MplPath
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import cut_tree, linkage
from scipy.optimize import linear_sum_assignment
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import analizar_estabilidad_temporal_cluster as pipeline  # noqa: E402

OUT = ROOT / "reports/clustering/sensibilidad_temporal"
FIG = OUT / "figuras"
CLUSTERS = (1, 2, 3)
DEPARTMENTS = tuple(range(1, 23))
CLUSTER_COLORS = {1: "#0072B2", 2: "#D55E00", 3: "#6B6B6B"}
TEAL_RAMP = ["#F4F4F4", "#BCD2D2", "#8CB3B3", "#508989", "#1B6B6B"]
TEAL = LinearSegmentedColormap.from_list("sensitivity_teal", TEAL_RAMP)

PERIODS_A = {
    "P1 (2009–2012)": (2009, 2012),
    "P2 (2013–2016)": (2013, 2016),
    "P3 (2017–2020)": (2017, 2020),
    "P4 (2021–2024)": (2021, 2024),
}
WINDOWS_B = {
    f"{start}–{start + 3}": (start, start + 3)
    for start in range(2009, 2022)
}
ORIGINAL_PERIODS = dict(pipeline.PERIODS)
ORIGINAL_ORDER = list(pipeline.PERIOD_ORDER)

plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white",
    "font.family": "DejaVu Sans", "font.size": 9,
    "svg.fonttype": "none", "axes.titleweight": "bold",
})


def save_figure(fig: plt.Figure, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / f"{name}.svg", bbox_inches="tight", facecolor="white")
    fig.savefig(FIG / f"{name}.png", dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def build_matrices(events: pd.DataFrame, features: list[str], windows: dict[str, tuple[int, int]]):
    """Call the corrected pipeline matrix builder with only its period keys changed."""
    old_periods, old_order = pipeline.PERIODS, pipeline.PERIOD_ORDER
    try:
        pipeline.PERIODS = windows
        pipeline.PERIOD_ORDER = list(windows)
        return pipeline.period_matrices(events, features)
    finally:
        pipeline.PERIODS, pipeline.PERIOD_ORDER = old_periods, old_order


def cluster_from_matrices(matrices: dict[str, pd.DataFrame], scaler: StandardScaler | None = None):
    names = list(matrices)
    pooled = pd.concat([matrices[name] for name in names], keys=names,
                       names=["periodo", "depto_res"])
    if scaler is None:
        scaler = StandardScaler().fit(pooled.to_numpy())
    z = scaler.transform(pooled.to_numpy())
    z_by: dict[str, pd.DataFrame] = {}
    raw: dict[str, pd.Series] = {}
    cursor = 0
    for name in names:
        values = z[cursor:cursor + len(DEPARTMENTS)]
        cursor += len(DEPARTMENTS)
        if len(values) != 22 or not np.isfinite(values).all():
            raise ValueError(f"Matriz escalada inválida en {name}.")
        z_by[name] = pd.DataFrame(values, index=DEPARTMENTS,
                                  columns=matrices[name].columns)
        tree = linkage(values, method="ward", metric="euclidean", optimal_ordering=True)
        raw_values = cut_tree(tree, n_clusters=[3]).reshape(-1).astype(int) + 1
        if set(raw_values) != set(CLUSTERS):
            raise ValueError(f"Ward no produjo tres clusters en {name}.")
        raw[name] = pd.Series(raw_values, index=DEPARTMENTS, name="cluster_raw")
    return raw, z_by, scaler


def align_by_department_overlap(raw: dict[str, pd.Series]) -> tuple[dict[str, pd.Series], dict]:
    """Align each solution to the first one by maximizing shared-department counts."""
    names = list(raw)
    aligned = {names[0]: raw[names[0]].copy()}
    mappings = {names[0]: {str(k): int(k) for k in CLUSTERS}}
    anchor = raw[names[0]]
    for name in names[1:]:
        overlap = pd.crosstab(anchor, raw[name]).reindex(
            index=CLUSTERS, columns=CLUSTERS, fill_value=0)
        rows, cols = linear_sum_assignment(-overlap.to_numpy())
        mapping = {int(cols[i] + 1): int(rows[i] + 1) for i in range(3)}
        aligned[name] = raw[name].map(mapping).astype(int)
        mappings[name] = {str(k): v for k, v in mapping.items()}
    return aligned, mappings


def evaluate_experiment(label: str, windows: dict[str, tuple[int, int]], events: pd.DataFrame,
                        features: list[str], departments: pd.DataFrame,
                        scaler_original: StandardScaler, config: str):
    matrices, denominators, coverage = build_matrices(events, features, windows)
    if len(matrices) != len(windows):
        raise ValueError(f"No se construyeron todos los perfiles para {label}.")
    for name, matrix in matrices.items():
        if list(matrix.index) != list(DEPARTMENTS) or list(matrix.columns) != features:
            raise ValueError(f"Índices o causas incorrectos en {name}.")
        if matrix.isna().any().any() or not np.isfinite(matrix.to_numpy()).all():
            raise ValueError(f"Hay valores faltantes/no finitos en {name}.")
        if len(matrix) != 22 or denominators[name].eq(0).any():
            raise ValueError(f"No hay 22 departamentos observados en {name}.")

    if config == "escalador_ajustado_experimento":
        raw, z_by, scaler = cluster_from_matrices(matrices)
    elif config == "escalador_temporal_original":
        raw, z_by, scaler = cluster_from_matrices(matrices, scaler_original)
    else:
        raise ValueError(config)
    aligned, mappings = align_by_department_overlap(raw)
    names = list(windows)

    assignments = []
    sizes = []
    compositions = []
    silhouettes = []
    feature_audit = []
    for name in names:
        start, end = windows[name]
        for dept in DEPARTMENTS:
            assignments.append({
                "experimento": label, "configuracion": config,
                "ventana": name, "inicio": start, "fin": end,
                "depto_res": dept,
                "departamento_merge": departments.set_index("depto_res").loc[dept, "departamento_merge"],
                "cluster_sin_alinear": int(raw[name].loc[dept]),
                "cluster_alineado": int(aligned[name].loc[dept]),
            })
        silhouettes.append({
            "experimento": label, "configuracion": config,
            "ventana": name, "inicio": start, "fin": end,
            "silhouette": float(silhouette_score(z_by[name], raw[name])),
            "n_departamentos": 22,
        })
        for cluster in CLUSTERS:
            members = raw[name].index[raw[name].eq(cluster)]
            sizes.append({
                "experimento": label, "configuracion": config,
                "ventana": name, "inicio": start, "fin": end,
                "cluster_sin_alinear": cluster,
                "cluster_alineado": int(aligned[name].loc[members].mode().iloc[0]),
                "departamentos": int(len(members)),
                "porcentaje_departamentos": float(len(members) / 22 * 100),
            })
            avg = matrices[name].loc[members].mean(axis=0) * 100
            for cause in features:
                compositions.append({
                    "experimento": label, "configuracion": config,
                    "ventana": name, "inicio": start, "fin": end,
                    "cluster_sin_alinear": cluster,
                    "cluster_alineado": int(aligned[name].loc[members].mode().iloc[0]),
                    "departamentos": int(len(members)),
                    "causa_generalizada_v2": cause,
                    "promedio_departamental_cluster_pct": float(avg[cause]),
                })
        # Audit counts from the mapped event-level source independently of the feature matrix.
        part = events.loc[events.anio.between(start, end)]
        observed = part.causa_generalizada_v2.value_counts()
        for cause in features:
            matrix_total = int(round(matrices[name][cause].mul(denominators[name]).sum()))
            raw_total = int(observed.get(cause, 0))
            if matrix_total != raw_total:
                raise ValueError(f"La causa {cause} no concilia con eventos fuente en {name}: {matrix_total} vs {raw_total}.")
            feature_audit.append({
                "experimento": label, "configuracion": config,
                "ventana": name, "inicio": start, "fin": end,
                "causa_generalizada_v2": cause,
                "registros_causa": raw_total,
                "departamentos_con_proporcion_cero": int(matrices[name][cause].eq(0).sum()),
                "proporcion_min": float(matrices[name][cause].min()),
                "proporcion_max": float(matrices[name][cause].max()),
                "promedio_departamental_pct": float(matrices[name][cause].mean() * 100),
                "denominador_total": int(denominators[name].sum()),
            })

    ari_rows = []
    matrix = pd.DataFrame(index=names, columns=names, dtype=float)
    for name in names:
        matrix.loc[name, name] = 1.0
    for i, a in enumerate(names):
        for j in range(i + 1, len(names)):
            b = names[j]
            ari_value = float(adjusted_rand_score(raw[a], raw[b]))
            matrix.loc[a, b] = matrix.loc[b, a] = ari_value
            gap = windows[b][0] - windows[a][0]
            overlap_years = max(0, min(windows[a][1], windows[b][1]) -
                                max(windows[a][0], windows[b][0]) + 1)
            ari_rows.append({
                "experimento": label, "configuracion": config,
                "ventana_a": a, "inicio_a": windows[a][0], "fin_a": windows[a][1],
                "ventana_b": b, "inicio_b": windows[b][0], "fin_b": windows[b][1],
                "separacion_inicio_anios": gap,
                "anios_compartidos": overlap_years,
                "es_consecutiva": bool(j == i + 1),
                "sin_superposicion_4_anios": bool(gap == 4 and overlap_years == 0),
                "ARI": ari_value,
            })
    for a in names:
        for b in names:
            if pd.isna(matrix.loc[a, b]):
                raise ValueError("La matriz ARI no quedó completa y simétrica.")

    scale_rows = [{
        "experimento": label, "configuracion": config,
        "causa_generalizada_v2": cause,
        "media_escalador": float(mean), "escala_escalador": float(scale),
        "escalador_ajustado_sobre": "observaciones departamento-ventana de este experimento"
            if config == "escalador_ajustado_experimento" else "66 observaciones de la segmentación original",
    } for cause, mean, scale in zip(features, scaler.mean_, scaler.scale_)]

    return {
        "matrices": matrices, "raw": raw, "aligned": aligned, "z": z_by,
        "mappings": mappings, "coverage": coverage,
        "assignments": pd.DataFrame(assignments), "sizes": pd.DataFrame(sizes),
        "compositions": pd.DataFrame(compositions),
        "silhouette": pd.DataFrame(silhouettes), "ari_pairs": pd.DataFrame(ari_rows),
        "ari_matrix": matrix, "feature_audit": pd.DataFrame(feature_audit),
        "scaler_audit": pd.DataFrame(scale_rows),
    }


def save_matrix_csv(result: dict, label: str, config: str) -> None:
    target = OUT / "matrices_ari" / label
    target.mkdir(parents=True, exist_ok=True)
    result["ari_matrix"].to_csv(target / f"ari_{config}.csv", encoding="utf-8-sig", index_label="ventana")


def plot_ari_matrix(matrix: pd.DataFrame, title: str, filename: str, triangular: bool = False) -> None:
    n = len(matrix)
    fig, ax = plt.subplots(figsize=(max(8, n * .62), max(6, n * .52)))
    values = matrix.to_numpy(dtype=float).copy()
    if triangular:
        values[np.triu_indices(n)] = np.nan
        # Keep only the distinct comparisons below the diagonal; diagonal is intentionally blank.
    cmap = TEAL.copy(); cmap.set_bad("white")
    im = ax.imshow(values, vmin=-1 if np.nanmin(values) < 0 else 0, vmax=1,
                   cmap=cmap, aspect="auto")
    ax.set_xticks(range(n), matrix.columns, rotation=45, ha="right")
    ax.set_yticks(range(n), matrix.index)
    for i in range(n):
        for j in range(n):
            if np.isfinite(values[i, j]):
                color = "white" if values[i, j] > .62 else "#202B33"
                ax.text(j, i, f"{values[i,j]:.3f}", ha="center", va="center", fontsize=7, color=color)
    ax.set_title(title, loc="left", color="#1F4E79", pad=12)
    fig.colorbar(im, ax=ax, fraction=.035, pad=.03, label="Adjusted Rand Index")
    fig.tight_layout()
    save_figure(fig, filename)


def plot_silhouette(result: dict, title: str, filename: str) -> None:
    df = result["silhouette"].copy()
    names = list(result["matrices"])
    y = [float(df.loc[df.ventana.eq(name), "silhouette"].iloc[0]) for name in names]
    x = [sum(result["matrices"][name].index[:0]) + i for i, name in enumerate(names)]
    labels = [f"{a}–{b}" for a, b in [
        (int(df.loc[df.ventana.eq(name), "inicio"].iloc[0]),
         int(df.loc[df.ventana.eq(name), "fin"].iloc[0])) for name in names]]
    fig, ax = plt.subplots(figsize=(max(8, len(names) * .62), 4.4))
    ax.plot(x, y, marker="o", linewidth=1.8, markersize=5, color="#1B6B6B")
    ax.axhline(0, color="#888888", linewidth=.8)
    for xi, yi in zip(x, y): ax.annotate(f"{yi:.3f}", (xi, yi), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=7)
    ax.set_xticks(x, labels, rotation=45, ha="right")
    ax.set_ylabel("Silhouette")
    ax.set_title(title, loc="left", color="#1F4E79")
    ax.grid(axis="y", color="#D7DFE6", linewidth=.7)
    fig.tight_layout(); save_figure(fig, filename)


def plot_ari_lines(results: dict[str, dict], filename: str, gap_four: bool = False) -> None:
    fig, ax = plt.subplots(figsize=(12, 4.8))
    colors = {"escalador_ajustado_experimento": "#0072B2", "escalador_temporal_original": "#D55E00"}
    for config, result in results.items():
        pairs = result["ari_pairs"]
        if gap_four:
            pairs = pairs.loc[pairs.sin_superposicion_4_anios]
        else:
            pairs = pairs.loc[pairs.es_consecutiva]
        pairs = pairs.sort_values("inicio_a")
        x = np.arange(len(pairs))
        ax.plot(x, pairs.ARI, marker="o", color=colors[config], linewidth=1.8,
                label="Escalador del experimento" if config.endswith("experimento") else "Escalador original")
    pairs0 = next(iter(results.values()))["ari_pairs"]
    pairs0 = pairs0.loc[pairs0.sin_superposicion_4_anios if gap_four else pairs0.es_consecutiva].sort_values("inicio_a")
    labels = [f"{a}–{b} → {c}–{d}" for a,b,c,d in zip(pairs0.inicio_a,pairs0.fin_a,pairs0.inicio_b,pairs0.fin_b)]
    ax.set_xticks(np.arange(len(labels)), labels, rotation=55, ha="right")
    ax.set_ylabel("ARI")
    ax.set_ylim(-1.05, 1.05)
    ax.axhline(0, color="#8A969F", linewidth=.8)
    ax.grid(axis="y", color="#D7DFE6", linewidth=.7)
    ax.set_title("ARI entre ventanas sin superposición (separación de 4 años)" if gap_four else
                 "ARI entre ventanas consecutivas (comparten 3 años)", loc="left", color="#1F4E79")
    ax.legend(frameon=False, ncols=2, loc="best")
    fig.tight_layout(); save_figure(fig, filename)


def plot_membership(results: dict[str, dict], names: list[str], departments: pd.DataFrame, filename: str) -> None:
    fig, axes = plt.subplots(2, 1, figsize=(max(12, len(names) * .68), 9), sharex=True)
    cmap = matplotlib.colors.ListedColormap([CLUSTER_COLORS[c] for c in CLUSTERS])
    dept_names = departments.set_index("depto_res").reindex(DEPARTMENTS).departamento_merge.tolist()
    for ax, (config, result) in zip(axes, results.items()):
        values = np.column_stack([result["aligned"][name].to_numpy() for name in names])
        ax.imshow(values - 1, aspect="auto", interpolation="nearest", cmap=cmap,
                  vmin=-.5, vmax=2.5)
        ax.set_yticks(range(22), dept_names, fontsize=7)
        ax.set_ylabel("Departamento")
        ax.set_title("Etiquetas alineadas por coincidencia departamental · " +
                     ("escalador del experimento" if config.endswith("experimento") else "escalador original"),
                     loc="left", color="#1F4E79")
    axes[-1].set_xticks(range(len(names)), names, rotation=55, ha="right", fontsize=7)
    handles=[Patch(facecolor=CLUSTER_COLORS[c], label=f"C{c}") for c in CLUSTERS]
    fig.legend(handles=handles, loc="lower center", ncols=3, frameon=False)
    fig.tight_layout(rect=(0, .04, 1, 1)); save_figure(fig, filename)


def plot_composition(result: dict, title: str, filename: str) -> None:
    rows=[]; labels=[]
    for name in result["matrices"]:
        for cluster in CLUSTERS:
            members=result["raw"][name].index[result["raw"][name].eq(cluster)]
            rows.append((result["matrices"][name].loc[members].mean(axis=0)*100).to_numpy())
            labels.append(f"{name} · C{cluster} (n={len(members)})")
    data=np.vstack(rows)
    fig, ax=plt.subplots(figsize=(14, max(6, len(labels)*.34)))
    im=ax.imshow(data,aspect="auto",cmap=TEAL,vmin=0,vmax=float(np.nanmax(data)))
    ax.set_xticks(range(len(result["matrices"][next(iter(result["matrices"]))].columns)),
                  result["matrices"][next(iter(result["matrices"]))].columns,rotation=55,ha="right",fontsize=7)
    ax.set_yticks(range(len(labels)),labels,fontsize=7)
    ax.set_title(title,loc="left",color="#1F4E79")
    fig.colorbar(im,ax=ax,fraction=.025,pad=.02,label="Promedio departamental de participación (%)")
    fig.tight_layout(); save_figure(fig,filename)


def plot_map(period: str, window: tuple[int, int], assigned: pd.Series, geo: dict, filename: str) -> None:
    fig,ax=plt.subplots(figsize=(7.2,6.6))
    patches=[];colors=[]
    for feature in geo["features"]:
        code=int(feature["properties"]["depto_res"])
        for ring in pipeline.geometry_rings(feature["geometry"]):
            patches.append(MplPolygon(ring[:,:2],closed=True))
            colors.append(CLUSTER_COLORS[int(assigned.loc[code])])
    ax.add_collection(PatchCollection(patches,facecolor=colors,edgecolor="white",linewidth=.7))
    xy=np.vstack([patch.get_xy() for patch in patches]); xmin,ymin=xy.min(axis=0);xmax,ymax=xy.max(axis=0)
    ax.set_xlim(xmin-.2,xmax+.2);ax.set_ylim(ymin-.2,ymax+.2);ax.set_aspect("equal")
    for feature in geo["features"]:
        code=int(feature["properties"]["depto_res"])
        ring=pipeline.geometry_rings(feature["geometry"])
        main=max(ring,key=lambda p:abs(np.ptp(p[:,0])*np.ptp(p[:,1])))
        center=main[:-1,:2].mean(axis=0)
        ax.text(*center,f"{code:02d}",ha="center",va="center",fontsize=6,color="#111827",
                bbox={"boxstyle":"circle,pad=.15","fc":"white","ec":"white","alpha":.9})
    handles=[Patch(facecolor=CLUSTER_COLORS[c],label=f"C{c} · {int(assigned.eq(c).sum())} departamentos") for c in CLUSTERS]
    ax.legend(handles=handles,loc="lower left",frameon=True,fontsize=8)
    ax.set_title(f"{period}\nWard · Top 20 · k=3",loc="left",color="#1F4E79")
    ax.axis("off");fig.tight_layout();save_figure(fig,filename)


def plot_sankey(result: dict, windows: dict[str, tuple[int,int]], filename: str) -> None:
    names=list(windows); nstage=len(names)
    fig,ax=plt.subplots(figsize=(13,6.4))
    x_positions=np.linspace(.03,.87,nstage); node_w=.075; scale=.031; gap=.035
    bounds={}
    for i,name in enumerate(names):
        labs=result["aligned"][name]
        sizes=labs.value_counts().reindex(CLUSTERS,fill_value=0)
        total=float((sizes*scale).sum()+gap*2); top=(1+total)/2
        for cluster in CLUSTERS:
            h=int(sizes.loc[cluster])*scale; ytop=top; ybot=top-h
            bounds[(i,cluster)]=(ybot,ytop)
            ax.add_patch(plt.Rectangle((x_positions[i],ybot),node_w,h,facecolor=CLUSTER_COLORS[cluster],edgecolor="white",linewidth=.8,zorder=4))
            ax.text(x_positions[i]+node_w/2,(ytop+ybot)/2,f"C{cluster}\n{int(sizes.loc[cluster])}",ha="center",va="center",fontsize=6.5,color="white",fontweight="bold",zorder=5)
            top=ybot-gap
        ax.text(x_positions[i]+node_w/2,1.06,name.replace(" (", "\n(").replace("–", "–"),ha="center",va="bottom",fontsize=7.5,color="#1F4E79",rotation=0)
    for i in range(nstage-1):
        a,b=names[i],names[i+1]
        flow=pd.crosstab(result["aligned"][a],result["aligned"][b]).reindex(index=CLUSTERS,columns=CLUSTERS,fill_value=0)
        sc={c:bounds[(i,c)][1] for c in CLUSTERS};tc={c:bounds[(i+1,c)][1] for c in CLUSTERS}
        x0=x_positions[i]+node_w;x1=x_positions[i+1];dx=x1-x0
        for src in CLUSTERS:
            for dst in CLUSTERS:
                count=int(flow.loc[src,dst])
                if not count:continue
                h=count*scale; sy1=sc[src];sy0=sy1-h;ty1=tc[dst];ty0=ty1-h;sc[src]=sy0;tc[dst]=ty0
                vertices=[(x0,sy1),(x0+dx*.35,sy1),(x1-dx*.35,ty1),(x1,ty1),(x1,ty0),(x1-dx*.35,ty0),(x0+dx*.35,sy0),(x0,sy0),(x0,sy1)]
                codes=[MplPath.MOVETO,MplPath.CURVE4,MplPath.CURVE4,MplPath.CURVE4,MplPath.LINETO,MplPath.CURVE4,MplPath.CURVE4,MplPath.CURVE4,MplPath.CLOSEPOLY]
                ax.add_patch(PathPatch(MplPath(vertices,codes),facecolor=CLUSTER_COLORS[src],edgecolor="none",alpha=.28,zorder=2))
    ax.set_xlim(0,1);ax.set_ylim(0,1.2);ax.axis("off")
    ax.set_title("Transiciones entre perfiles; etiquetas alineadas por coincidencia territorial",loc="left",color="#1F4E79")
    fig.tight_layout();save_figure(fig,filename)


def export_result(label: str, config: str, result: dict, windows: dict[str,tuple[int,int]]) -> None:
    result["assignments"].to_csv(OUT/f"asignaciones_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    result["sizes"].to_csv(OUT/f"tamano_clusters_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    result["compositions"].to_csv(OUT/f"composicion_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    result["silhouette"].to_csv(OUT/f"silhouette_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    result["ari_pairs"].to_csv(OUT/f"ari_pares_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    result["feature_audit"].to_csv(OUT/f"auditoria_caracteristicas_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    result["scaler_audit"].to_csv(OUT/f"escalador_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    alignment_rows = []
    transition_rows = []
    for name, mapping in result["mappings"].items():
        for raw_cluster, aligned_cluster in mapping.items():
            alignment_rows.append({
                "experimento": label, "configuracion": config, "ventana": name,
                "cluster_sin_alinear": int(raw_cluster),
                "cluster_alineado": int(aligned_cluster),
                "ancla": list(windows)[0],
                "metodo": "Asignación húngara que maximiza coincidencias de departamentos con la primera partición",
            })
    for source, target in zip(list(windows)[:-1], list(windows)[1:]):
        flow = pd.crosstab(result["aligned"][source], result["aligned"][target]).reindex(
            index=CLUSTERS, columns=CLUSTERS, fill_value=0)
        if int(flow.to_numpy().sum()) != 22:
            raise ValueError(f"La transición {source} → {target} no suma 22 departamentos.")
        for source_cluster in CLUSTERS:
            for target_cluster in CLUSTERS:
                transition_rows.append({
                    "experimento": label, "configuracion": config,
                    "ventana_origen": source, "ventana_destino": target,
                    "cluster_origen_alineado": source_cluster,
                    "cluster_destino_alineado": target_cluster,
                    "departamentos": int(flow.loc[source_cluster, target_cluster]),
                })
    result["alignment_table"] = pd.DataFrame(alignment_rows)
    result["transitions"] = pd.DataFrame(transition_rows)
    result["alignment_table"].to_csv(OUT/f"alineacion_etiquetas_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    result["transitions"].to_csv(OUT/f"transiciones_{label}_{config}.csv",index=False,encoding="utf-8-sig")
    save_matrix_csv(result,label,config)


def make_experiment_figures_a(results: dict[str,dict], departments: pd.DataFrame, geo: dict) -> None:
    for config,result in results.items():
        suffix="ajuste_experimento" if config.endswith("experimento") else "escalador_original"
        for period,window in PERIODS_A.items():
            plot_map(period,window,result["aligned"][period],geo,f"A_mapa_{suffix}_{period[:2].lower()}")
        plot_ari_matrix(result["ari_matrix"],f"ARI entre los cuatro períodos · {suffix}",f"A_ari_{suffix}",triangular=True)
        plot_silhouette(result,f"Silhouette por período · {suffix}",f"A_silhouette_{suffix}")
        plot_composition(result,f"Composición de causas por perfil · {suffix}",f"A_composicion_{suffix}")
        plot_sankey(result,PERIODS_A,f"A_sankey_{suffix}")


def make_experiment_figures_b(results: dict[str,dict], departments: pd.DataFrame) -> None:
    plot_ari_lines(results,"B_ari_consecutivas")
    plot_ari_lines(results,"B_ari_no_superpuestas_4_anios",gap_four=True)
    first=next(iter(results.values()))
    plot_ari_matrix(first["ari_matrix"],"ARI completo entre ventanas · escalador del experimento","B_matriz_ari_escalador_experimento")
    second=results["escalador_temporal_original"]
    plot_ari_matrix(second["ari_matrix"],"ARI completo entre ventanas · escalador original","B_matriz_ari_escalador_original")
    fig,ax=plt.subplots(figsize=(12,4.6))
    colors={"escalador_ajustado_experimento":"#0072B2","escalador_temporal_original":"#D55E00"}
    for config,result in results.items():
        s=result["silhouette"].sort_values("inicio")
        ax.plot(np.arange(len(s)),s.silhouette,marker="o",linewidth=1.8,color=colors[config],
                label="Escalador del experimento" if config.endswith("experimento") else "Escalador original")
    names=list(WINDOWS_B)
    ax.set_xticks(np.arange(len(names)),[n.replace("–","–\n") for n in names],fontsize=7)
    ax.set_ylabel("Silhouette");ax.set_title("Silhouette en ventanas móviles de cuatro años",loc="left",color="#1F4E79")
    ax.grid(axis="y",color="#D7DFE6",linewidth=.7);ax.legend(frameon=False,ncols=2)
    fig.tight_layout();save_figure(fig,"B_silhouette_ventanas")
    plot_membership(results,names,departments,"B_pertenencia_departamental")


def validate_reproduction(events,features,corrected_dir):
    matrices,_,coverage=build_matrices(events,features,ORIGINAL_PERIODS)
    raw,z,scaler=cluster_from_matrices(matrices)
    saved=pd.read_csv(corrected_dir/"asignaciones_cluster_periodo.csv",encoding="utf-8-sig")
    if len(saved)!=66 or saved.duplicated(["periodo","depto_res"]).any():
        raise ValueError("Asignaciones originales corregidas incompletas o duplicadas.")
    sil_saved=pd.read_csv(corrected_dir/"silhouette_por_periodo.csv",encoding="utf-8-sig")
    sil_saved=sil_saved.loc[sil_saved.version.eq("COVID-19 incluido")].set_index("periodo").silhouette
    rows=[]
    for name in ORIGINAL_ORDER:
        s=saved.loc[saved.periodo.eq(name)].set_index("depto_res").cluster_sin_alinear.reindex(DEPARTMENTS)
        ari=float(adjusted_rand_score(raw[name],s))
        silhouette=float(silhouette_score(z[name],raw[name]))
        expected=float(sil_saved.loc[name])
        rows.append({"periodo_original":name,"ARI_vs_asignacion_corregida":ari,
                     "silhouette_reproducido":silhouette,"silhouette_guardado":expected,
                     "diferencia_silhouette":silhouette-expected})
        if ari!=1.0 or not np.isclose(silhouette,expected,atol=1e-10):
            raise ValueError(f"La reproducción original no coincide con resultados corregidos para {name}: ARI {ari}, silhouette {silhouette} vs {expected}.")
    return scaler,pd.DataFrame(rows),coverage


def main() -> None:
    OUT.mkdir(parents=True,exist_ok=True);FIG.mkdir(parents=True,exist_ok=True)
    events,features,departments,geo,join_audit=pipeline.read_inputs()
    if len(features)!=20:raise ValueError(f"Se esperaban 20 causas V2, se encontraron {len(features)}.")
    scaler_original,baseline_check,baseline_coverage=validate_reproduction(
        events,features,ROOT/"reports/clustering/estabilidad_temporal_corregida")
    baseline_check.to_csv(OUT/"verificacion_reproduccion_base.csv",index=False,encoding="utf-8-sig")
    config_results={"A":{},"B":{}}
    all_assign=[];all_sizes=[];all_compositions=[];all_sil=[];all_ari=[];all_audits=[];all_scalers=[];all_alignment=[];all_transitions=[]
    for experiment,windows in [("A",PERIODS_A),("B",WINDOWS_B)]:
        expected_obs=88 if experiment=="A" else 286
        if len(windows)*22!=expected_obs:raise ValueError(f"Número esperado de observaciones incorrecto para {experiment}.")
        for config in ("escalador_ajustado_experimento","escalador_temporal_original"):
            result=evaluate_experiment(experiment,windows,events,features,departments,scaler_original,config)
            config_results[experiment][config]=result
            export_result(experiment,config,result,windows)
            all_assign.append(result["assignments"]);all_sizes.append(result["sizes"])
            all_compositions.append(result["compositions"]);all_sil.append(result["silhouette"])
            all_ari.append(result["ari_pairs"]);all_audits.append(result["feature_audit"])
            all_scalers.append(result["scaler_audit"])
            all_alignment.append(result["alignment_table"]);all_transitions.append(result["transitions"])
    pd.concat(all_assign,ignore_index=True).to_csv(OUT/"asignaciones_departamentales.csv",index=False,encoding="utf-8-sig")
    pd.concat(all_sizes,ignore_index=True).to_csv(OUT/"tamano_clusters.csv",index=False,encoding="utf-8-sig")
    pd.concat(all_compositions,ignore_index=True).to_csv(OUT/"composicion_clusters.csv",index=False,encoding="utf-8-sig")
    pd.concat(all_sil,ignore_index=True).to_csv(OUT/"silhouette.csv",index=False,encoding="utf-8-sig")
    pd.concat(all_ari,ignore_index=True).to_csv(OUT/"ari_comparaciones.csv",index=False,encoding="utf-8-sig")
    pd.concat(all_audits,ignore_index=True).to_csv(OUT/"auditoria_caracteristicas.csv",index=False,encoding="utf-8-sig")
    pd.concat(all_scalers,ignore_index=True).to_csv(OUT/"auditoria_escaladores.csv",index=False,encoding="utf-8-sig")
    pd.concat(all_alignment,ignore_index=True).to_csv(OUT/"alineacion_etiquetas.csv",index=False,encoding="utf-8-sig")
    pd.concat(all_transitions,ignore_index=True).to_csv(OUT/"transiciones_departamentales.csv",index=False,encoding="utf-8-sig")
    make_experiment_figures_a(config_results["A"],departments,geo)
    make_experiment_figures_b(config_results["B"],departments)
    summary={
      "fuente":str(pipeline.PARQUET.relative_to(ROOT)),"catalogo_v2":"category_group_map() reutilizado desde src/clusterizacion_departamental.py",
      "validacion_cruce_v2":join_audit,"criterios":"depto_res 1–22; años 2009–2024; denominador: todas las defunciones registradas de cada departamento dentro de la ventana; 20 características V2 incl. COVID-19",
      "metodo":"Ward; distancia euclidiana; k=3; una estandarización común por experimento, no una por período",
      "configuraciones":{"escalador_ajustado_experimento":"StandardScaler ajustado a todas las observaciones depto-período o depto-ventana del experimento.","escalador_temporal_original":"Transformación con el StandardScaler reproducido sobre las 66 observaciones de los tres períodos originales."},
      "alineacion":"Para visualizaciones, el cluster de cada corte se asigna al cluster con máxima coincidencia de departamentos respecto a la primera partición del experimento, mediante asignación húngara. ARI se calcula con etiquetas sin alinear.",
      "validacion_base":baseline_check.to_dict("records"),"periodos_A":PERIODS_A,"ventanas_B":WINDOWS_B,
      "n_observaciones":{"A":88,"B":286},"departamentos_por_corte":22,"caracteristicas":features,
      "cobertura_base":baseline_coverage,"artefactos":"CSV agregados y por configuración, matrices ARI, mapas A, Sankey A, composiciones, figuras SVG y PNG a 300 DPI.",
      "cautela_B":"Ventanas consecutivas comparten tres de sus cuatro años, lo que puede aumentar el ARI observado. Un ARI no establece significancia estadística ni causalidad."}
    assignment_table = pd.concat(all_assign, ignore_index=True)
    composition_table = pd.concat(all_compositions, ignore_index=True)
    feature_table = pd.concat(all_audits, ignore_index=True)
    checks = {}
    for experiment, expected_rows in [("A", 88), ("B", 286)]:
        for config in ("escalador_ajustado_experimento", "escalador_temporal_original"):
            subset = assignment_table.loc[
                assignment_table.experimento.eq(experiment) & assignment_table.configuracion.eq(config)]
            if len(subset) != expected_rows or subset.duplicated(["ventana", "depto_res"]).any():
                raise ValueError(f"Asignaciones duplicadas o incompletas para {experiment}/{config}.")
            if subset.groupby("ventana").depto_res.nunique().ne(22).any():
                raise ValueError(f"Un corte de {experiment}/{config} no contiene los 22 departamentos.")
            checks[f"{experiment}_{config}"] = {
                "observaciones": int(len(subset)), "cortes": int(subset.ventana.nunique()),
                "departamentos_por_corte": 22, "sin_duplicados": True,
                "sin_clusters_vacios": bool(subset.cluster_sin_alinear.isin(CLUSTERS).all()),
            }
    if composition_table.duplicated(["experimento", "configuracion", "ventana", "cluster_sin_alinear", "causa_generalizada_v2"]).any():
        raise ValueError("Hay filas duplicadas en composición de clusters.")
    if feature_table.causa_generalizada_v2.nunique() != 20 or feature_table.isna().any().any():
        raise ValueError("Auditoría de causas incompleta, faltante o con número de variables incorrecto.")
    summary["verificaciones"] = {
        "observaciones_y_unicidad": checks,
        "20_caracteristicas_v2": True,
        "valores_de_perfil_finitos_y_sin_faltantes": True,
        "conteos_de_causas_conciliados_con_registros_fuente": True,
        "filas_sin_correspondencia_v2": int(join_audit["v2_unmatched_rows"]),
        "notas_sobre_ceros": "Los ceros registrados antes de 2020 para COVID-19 corresponden a ausencia temporal de registros; no son ceros por una unión fallida.",
        "composiciones_sin_duplicados": True,
    }
    (OUT/"auditoria_metodologica.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Reproducción original verificada:\n",baseline_check.to_string(index=False))
    print("A observations:",len(PERIODS_A)*22,"B observations:",len(WINDOWS_B)*22)
    print("Results:",OUT)


if __name__=="__main__":main()

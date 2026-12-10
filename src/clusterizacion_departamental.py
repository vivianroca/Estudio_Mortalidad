"""Experimentación exploratoria de clustering departamental (sin seleccionar ganador).

Parte de los registros y catálogo v2 existentes. Las características son
proporciones dentro de las defunciones registradas de cada departamento.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "estudio_mortalidad_mplconfig"))
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon
from matplotlib.collections import PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram, linkage
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score, davies_bouldin_score, calinski_harabasz_score
from sklearn.preprocessing import StandardScaler

PARQUET = ROOT / "data/processed/merge_final.parquet"
V2_FILE = ROOT / "reports/catalogo_causas_generalizadas_v2.xlsx"
CATALOG_FILE = ROOT / "reports/catalogo_cie10_utilizado.xlsx"
DEPT_FILE = ROOT / "data/geo/correspondencia_departamentos.csv"
GEO_FILE = ROOT / "data/geo/departamentos_guatemala.geojson"
OUT = ROOT / "reports/clustering"
FIG = OUT / "figuras"
ILL_DEFINED = "Signos y Causas Mal Definidas"
EXTERNAL_PREFIX = "Causas Externas"
KS = range(2, 7)
TOP_NS = (10, 20, 30)
COVID_FLAGS = (True, False)
PCA_FLAGS = (False, True)
METHODS = ("KMeans", "Ward")

plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white", "font.size": 9,
    "axes.titleweight": "bold", "svg.fonttype": "none",
})


def category_group_map() -> pd.DataFrame:
    cat = pd.read_excel(CATALOG_FILE, sheet_name=0)
    v2 = pd.read_excel(V2_FILE, sheet_name=0)
    cats = cat.groupby("enfermedad_normalizada").agg(
        grupo_epidemiologico=("grupo_epidemiologico", "first"),
        grupo_n=("grupo_epidemiologico", "nunique"),
        bloque_nombre=("bloque_nombre", "first"),
        bloque_n=("bloque_nombre", "nunique"),
    ).reset_index()
    if cats.grupo_n.ne(1).any() or cats.bloque_n.ne(1).any():
        raise ValueError("Hay categorías de origen con clasificación contradictoria.")
    joined = v2.merge(cats.drop(columns=["grupo_n", "bloque_n"]), on="enfermedad_normalizada", validate="one_to_one")
    if len(joined) != 1217 or joined.causa_generalizada_v2.isna().any():
        raise ValueError("El catálogo v2 no tiene cobertura completa o contiene nulos.")
    return joined


def is_excluded_group(group_text: str) -> bool:
    groups = [g.strip() for g in str(group_text).split("|")]
    return any(g == ILL_DEFINED or g.startswith(EXTERNAL_PREFIX) for g in groups)


def export_figure(fig: plt.Figure, stem: str) -> None:
    fig.savefig(FIG / f"{stem}.svg", format="svg", bbox_inches="tight")
    fig.savefig(FIG / f"{stem}.png", format="png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def metrics_figures(metrics: pd.DataFrame) -> None:
    line_specs = [("KMeans", False, "K-Means · sin PCA", "o"),
                  ("Ward", False, "Ward · sin PCA", "s"),
                  ("KMeans", True, "K-Means · con PCA", "^"),
                  ("Ward", True, "Ward · con PCA", "D")]
    for metric, title, filename in [
        ("silhouette", "Silhouette Score", "metricas_silhouette"),
        ("davies_bouldin", "Davies–Bouldin Index", "metricas_davies_bouldin"),
        ("calinski_harabasz", "Calinski–Harabasz Index", "metricas_calinski_harabasz"),
    ]:
        fig, axes = plt.subplots(3, 2, figsize=(13.5, 13), sharex=True, constrained_layout=True)
        for i, n in enumerate(TOP_NS):
            for j, covid in enumerate(COVID_FLAGS):
                ax = axes[i, j]
                part = metrics[(metrics.top_n == n) & (metrics.covid_included == covid)]
                for method, pca, label, marker in line_specs:
                    line = part[(part.metodo == method) & (part.pca == pca)].sort_values("k")
                    ax.plot(line.k, line[metric], marker=marker, linewidth=1.7, label=label)
                ax.set_title(f"Top {n} · COVID-19 {'incluido' if covid else 'excluido'}")
                ax.set_xlabel("Número de clusters (k)")
                ax.set_ylabel(title)
                ax.set_xticks(list(KS))
                ax.grid(alpha=.25)
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", ncol=4, bbox_to_anchor=(.5, 1.025), frameon=False)
        fig.suptitle(f"Comparación experimental · {title}", y=1.06, fontsize=14, fontweight="bold")
        export_figure(fig, filename)


def _geometry_polygons(geometry: dict) -> list[np.ndarray]:
    typ, coords = geometry["type"], geometry["coordinates"]
    if typ == "Polygon":
        return [np.asarray(ring) for ring in coords[:1]]
    if typ == "MultiPolygon":
        return [np.asarray(poly[0]) for poly in coords]
    raise ValueError(f"Geometría no soportada: {typ}")


def static_exploration_figures(
    matrix: pd.DataFrame, departments: pd.DataFrame, base_labels: pd.DataFrame,
    pca_xy: np.ndarray, pca_variance: np.ndarray, profiles: pd.DataFrame,
) -> None:
    # Hierarchical dendrogram, reference specification Top 20, COVID included, Ward, k=3.
    xcols = [c for c in matrix.columns if c.startswith("causa__")]
    X = matrix[xcols].to_numpy()
    Xs = StandardScaler().fit_transform(X)
    dept_names = matrix["departamento_merge"].tolist()
    tree = linkage(Xs, method="ward", metric="euclidean", optimal_ordering=True)
    fig, ax = plt.subplots(figsize=(12, 5.8), constrained_layout=True)
    dendrogram(tree, labels=dept_names, leaf_rotation=75, leaf_font_size=7, ax=ax,
               color_threshold=None, above_threshold_color="#334155")
    ax.set_title("Dendrograma Ward · Top 20, COVID-19 incluido, sin PCA")
    ax.set_ylabel("Distancia euclidiana en características estandarizadas")
    ax.grid(axis="y", alpha=.2)
    export_figure(fig, "dendrograma_ward_top20")

    # Heatmap of the Top 20 proportion matrix.
    fig, ax = plt.subplots(figsize=(15, 8.2), constrained_layout=True)
    image = ax.imshow(X * 100, aspect="auto", cmap="YlGnBu", interpolation="nearest")
    ax.set_xticks(range(len(xcols)), [x.removeprefix("causa__") for x in xcols], rotation=65, ha="right", fontsize=7)
    ax.set_yticks(range(len(dept_names)), dept_names, fontsize=8)
    ax.set_title("Proporción de defunciones por causa · Top 20")
    cb = fig.colorbar(image, ax=ax, pad=.01); cb.set_label("Porcentaje del total departamental")
    export_figure(fig, "heatmap_enfermedades_departamento_top20")

    # PCA projection colored by reference Ward assignments from original standardized space.
    fig, ax = plt.subplots(figsize=(9.5, 7.2), constrained_layout=True)
    palette = plt.get_cmap("tab10")
    for cluster in sorted(base_labels.cluster.unique()):
        mask = base_labels.cluster.to_numpy() == cluster
        ax.scatter(pca_xy[mask, 0], pca_xy[mask, 1], s=75, color=palette(cluster), edgecolor="white",
                   linewidth=.8, label=f"Cluster {cluster + 1}", zorder=3)
        for idx in np.flatnonzero(mask):
            ax.annotate(str(int(base_labels.iloc[idx].depto_res)), pca_xy[idx], xytext=(4, 3),
                        textcoords="offset points", fontsize=7)
    ax.set_xlabel(f"PC1 ({pca_variance[0]*100:.1f}% varianza)")
    ax.set_ylabel(f"PC2 ({pca_variance[1]*100:.1f}% varianza)")
    ax.set_title("Proyección PCA de departamentos, coloreada por Ward (k=3)\nPCA solo para visualización; agrupación de referencia sin PCA")
    ax.grid(alpha=.2); ax.legend(frameon=False, ncol=3)
    export_figure(fig, "scatter_pca_ward_top20_k3")

    # Department map based on the already prepared GeoJSON, keyed with validated dept codes.
    geo = json.loads((ROOT / "data/geo/departamentos_guatemala.geojson").read_text(encoding="utf-8"))
    features = geo["features"]
    geo_codes = {int(f["properties"]["depto_res"]) for f in features}
    if len(features) != 22 or geo_codes != set(range(1, 23)):
        raise ValueError("GeoJSON existente no tiene correspondencia exacta para códigos 1–22.")
    cluster_by_dept = base_labels.set_index("depto_res").cluster.to_dict()
    if set(cluster_by_dept) != set(range(1, 23)):
        raise ValueError("Asignación cartográfica incompleta.")
    fig, ax = plt.subplots(figsize=(9.5, 10), constrained_layout=True)
    patches, colors = [], []
    for feature in features:
        code = int(feature["properties"]["depto_res"])
        for coords in _geometry_polygons(feature["geometry"]):
            patches.append(MplPolygon(coords[:, :2], closed=True))
            colors.append(cluster_by_dept[code])
    n_clusters=int(base_labels.cluster.nunique())
    cmap=ListedColormap([plt.get_cmap("tab10")(i) for i in range(n_clusters)])
    norm=BoundaryNorm(np.arange(-.5, n_clusters+.5, 1), cmap.N)
    collection = PatchCollection(patches, cmap=cmap, norm=norm, edgecolor="white", linewidth=.8)
    collection.set_array(np.asarray(colors))
    ax.add_collection(collection)
    all_points = np.vstack([p.get_xy() for p in patches])
    xmin, ymin = all_points.min(axis=0); xmax, ymax = all_points.max(axis=0)
    ax.set_xlim(xmin-.2, xmax+.2); ax.set_ylim(ymin-.2, ymax+.2); ax.set_aspect("equal")
    # Use centroids computed from the largest polygon for concise numeric labels.
    for feature in features:
        code=int(feature["properties"]["depto_res"]); polygons=_geometry_polygons(feature["geometry"])
        coords=max(polygons,key=lambda p: abs(np.ptp(p[:,0])*np.ptp(p[:,1])))
        center=coords[:-1,:2].mean(axis=0)
        ax.text(center[0],center[1],str(code),ha="center",va="center",fontsize=7,color="#111827",
                bbox={"boxstyle":"circle,pad=0.15","fc":"white","ec":"none","alpha":.75})
    handles=[]
    for cluster in sorted(base_labels.cluster.unique()):
        handles.append(plt.Line2D([0],[0],marker="s",linestyle="",color=plt.get_cmap("tab10")(cluster),label=f"Cluster {cluster+1}"))
    ax.legend(handles=handles,loc="lower left",frameon=True)
    ax.set_title("Departamentos por cluster · Ward (k=3)\nAsignación de referencia; no representa tasas poblacionales")
    ax.axis("off")
    export_figure(fig,"mapa_guatemala_clusters_ward_top20_k3")

    # Cluster profiles: causes with largest positive difference vs all-department mean.
    n_clusters=base_labels.cluster.nunique()
    fig, axes=plt.subplots(1,n_clusters,figsize=(6*n_clusters,7),squeeze=False,constrained_layout=True)
    for cluster, ax in enumerate(axes[0]):
        part=profiles[(profiles.cluster==cluster)&(profiles.top_n==20)&profiles.covid_included&(~profiles.pca)&(profiles.metodo=="Ward")&(profiles.k==3)]
        top=part.nlargest(7,"diferencia_vs_promedio_departamental").sort_values("diferencia_vs_promedio_departamental")
        labels=[x.removeprefix("causa__") for x in top.feature]
        ax.barh(labels,top.media_cluster*100,color=palette(cluster))
        ax.set_title(f"Cluster {cluster+1} · {int((base_labels.cluster==cluster).sum())} departamentos")
        ax.set_xlabel("Promedio de proporción (%)")
        ax.grid(axis="x",alpha=.2)
    fig.suptitle("Causas que más distinguen cada cluster · referencia Ward, Top 20, k=3",fontweight="bold")
    export_figure(fig,"perfil_enfermedades_clusters_ward_top20_k3")


def run_experiments() -> dict:
    OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
    mapping=category_group_map()
    events=pd.read_parquet(PARQUET,columns=["depto_res","enfermedad_normalizada"])
    events=events[events.depto_res.between(1,22)].copy()
    deaths_by_dept=events.groupby("depto_res").size().reindex(range(1,23),fill_value=0).rename("defunciones_departamento")
    enriched=events.merge(mapping[["enfermedad_normalizada","causa_generalizada_v2","grupo_epidemiologico"]],
                          on="enfermedad_normalizada",how="left",validate="many_to_one",indicator=True)
    if len(enriched)!=len(events) or enriched._merge.ne("both").any() or enriched.causa_generalizada_v2.isna().any():
        raise ValueError("Merge incompleto o duplicado durante el clustering.")
    enriched=enriched.drop(columns="_merge")
    national=enriched.groupby("causa_generalizada_v2").size().sort_values(ascending=False)
    label_groups=enriched.groupby("causa_generalizada_v2").grupo_epidemiologico.agg(lambda s:" | ".join(sorted(set(s.astype(str))))).to_dict()
    exclusion_rows=[]
    for label,count in national.items():
        groups=label_groups[label]
        if is_excluded_group(groups):
            exclusion_rows.append({"causa_generalizada_v2":label,"grupos_epidemiologicos":groups,
                                  "defunciones_22_departamentos":int(count),"motivo_exclusion":"Causa externa o signos/causa mal definida"})
    (OUT/"categorias_excluidas_modelo_principal.csv").write_text(pd.DataFrame(exclusion_rows).to_csv(index=False),encoding="utf-8-sig")
    eligible_labels=[label for label in national.index if not is_excluded_group(label_groups[label])]
    eligible_counts=national.reindex(eligible_labels)
    totals={"registros_departamentos_1_22":int(len(events)),"categorias_generalizadas":int(national.size),
            "categorias_elegibles":int(len(eligible_labels)),"categorias_excluidas":int(len(exclusion_rows)),
            "exclusion_rule":"Se excluyen etiquetas con al menos un grupo epidemiológico Causas Externas o Signos y Causas Mal Definidas.",
            "covid_labels":[str(x) for x in eligible_labels if re.search(r"covid|sars.?cov",str(x),flags=re.I)],
            "departments":22,"department_denominators":{str(k):int(v) for k,v in deaths_by_dept.items()},
            "denominator":"Total de defunciones registradas de residentes del departamento; incluye categorías excluidas del numerador.",
            "feature_scale":"Proporciones 0–1; StandardScaler aplicado por matriz/variante antes del clustering.",
            "pca":"PCA conserva 95% de varianza explicada; comparación contra características estandarizadas sin PCA.",
            "k_values":list(KS),"kmeans":{"random_state":42,"n_init":50},"hierarchical":{"linkage":"Ward","metric":"euclidean"},
            "reference_visualization":"Ward k=3, Top20, COVID incluido, sin PCA. Solo para visualizar; no es modelo ganador."}
    (OUT/"configuracion_experimentos.json").write_text(json.dumps(totals,ensure_ascii=False,indent=2),encoding="utf-8")

    # Feature definitions and matrices (the COVID-excluded scenario replaces it with the next-ranked eligible cause).
    matrix_data={}
    for n in TOP_NS:
        for covid in COVID_FLAGS:
            labels=[str(x) for x in eligible_counts.index if covid or not re.search(r"covid|sars.?cov",str(x),flags=re.I)][:n]
            if len(labels)!=n:
                raise ValueError(f"No hay {n} causas elegibles para covid_included={covid}.")
            counts=(enriched[enriched.causa_generalizada_v2.isin(labels)]
                    .groupby(["depto_res","causa_generalizada_v2"]).size().unstack(fill_value=0)
                    .reindex(index=range(1,23),columns=labels,fill_value=0))
            proportions=counts.div(deaths_by_dept,axis=0).fillna(0)
            proportions.index.name="depto_res"
            matrix_data[(n,covid)]=(labels,proportions)
            output=proportions.reset_index().merge(deaths_by_dept.reset_index(),on="depto_res",validate="one_to_one")
            output.to_csv(OUT/f"matriz_top{n}_covid_{'incluido' if covid else 'excluido'}.csv",index=False,encoding="utf-8-sig")

    metrics_rows=[]; assignment_rows=[]; profile_rows=[]
    for n in TOP_NS:
        for covid in COVID_FLAGS:
            labels,props=matrix_data[(n,covid)]
            scaler=StandardScaler()
            X_scaled=scaler.fit_transform(props.to_numpy())
            pca_model=PCA(n_components=.95,svd_solver="full")
            X_pca=pca_model.fit_transform(X_scaled)
            for use_pca in PCA_FLAGS:
                X=X_pca if use_pca else X_scaled
                variance=float(pca_model.explained_variance_ratio_.sum()) if use_pca else None
                for method in METHODS:
                    for k in KS:
                        if method=="KMeans":
                            model=KMeans(n_clusters=k,random_state=42,n_init=50)
                            labels_cluster=model.fit_predict(X)
                        else:
                            model=AgglomerativeClustering(n_clusters=k,linkage="ward",metric="euclidean")
                            labels_cluster=model.fit_predict(X)
                        sizes=pd.Series(labels_cluster).value_counts().sort_index()
                        key=f"top{n}|covid_{'in' if covid else 'out'}|pca_{'yes' if use_pca else 'no'}|{method}|k{k}"
                        met={"experimento":key,"top_n":n,"covid_included":covid,"pca":use_pca,"pca_variance_retained":variance,
                             "metodo":method,"k":k,"silhouette":float(silhouette_score(X,labels_cluster)),
                             "davies_bouldin":float(davies_bouldin_score(X,labels_cluster)),
                             "calinski_harabasz":float(calinski_harabasz_score(X,labels_cluster)),
                             "clusters_obtenidos":int(len(sizes)),"clusters_unitarios":int((sizes==1).sum()),
                             "departamentos_cluster_min":int(sizes.min()),"departamentos_cluster_max":int(sizes.max())}
                        metrics_rows.append(met)
                        for idx, cluster in enumerate(labels_cluster):
                            assignment_rows.append({"experimento":key,"top_n":n,"covid_included":covid,"pca":use_pca,
                                "metodo":method,"k":k,"depto_res":int(props.index[idx]),"cluster":int(cluster),"cluster_id":int(cluster)+1})
                        frame=pd.DataFrame(props.to_numpy(),columns=[f"causa__{x}" for x in labels],index=props.index)
                        overall=frame.mean(axis=0)
                        for cluster in sorted(set(labels_cluster)):
                            mean=frame.iloc[np.flatnonzero(labels_cluster==cluster)].mean(axis=0)
                            for feature in frame.columns:
                                profile_rows.append({"experimento":key,"top_n":n,"covid_included":covid,"pca":use_pca,
                                    "metodo":method,"k":k,"cluster":int(cluster)+1,"feature":feature,
                                    "media_cluster":float(mean[feature]),"media_departamentos":float(overall[feature]),
                                    "diferencia_vs_promedio_departamental":float(mean[feature]-overall[feature]),
                                    "departamentos_cluster":int((labels_cluster==cluster).sum())})
    metrics=pd.DataFrame(metrics_rows)
    assignments=pd.DataFrame(assignment_rows)
    profiles=pd.DataFrame(profile_rows)
    dept_map=pd.read_csv(DEPT_FILE,encoding="utf-8-sig")[["depto_res","departamento_merge"]].drop_duplicates().sort_values("depto_res")
    if len(dept_map)!=22: raise ValueError("No existe una correspondencia de nombre para los 22 departamentos.")
    metrics.to_csv(OUT/"metricas_experimentos.csv",index=False,encoding="utf-8-sig")
    assignments.to_csv(OUT/"asignaciones_departamentales.csv",index=False,encoding="utf-8-sig")
    profiles.to_csv(OUT/"perfiles_clusters.csv",index=False,encoding="utf-8-sig")
    code_names=dept_map.set_index("depto_res").departamento_merge.to_dict()
    sizes=assignments.groupby(["experimento","top_n","covid_included","pca","metodo","k","cluster_id"],as_index=False).agg(
        departamentos_cluster=("depto_res","size"),
        codigos_departamento=("depto_res",lambda x:";".join(map(str,sorted(x.astype(int))))),
        departamentos=("depto_res",lambda x:"; ".join(code_names[int(i)] for i in sorted(x.astype(int)))))
    sizes["cluster_unitario"]=sizes.departamentos_cluster.eq(1)
    sizes.to_csv(OUT/"tamano_clusters_departamentales.csv",index=False,encoding="utf-8-sig")
    assignment_sizes=assignments.groupby(["experimento","cluster_id"]).depto_res.transform("size")
    singletons=assignments.loc[assignment_sizes.eq(1)].merge(dept_map,on="depto_res",validate="many_to_one")
    singletons.to_csv(OUT/"clusters_unitarios.csv",index=False,encoding="utf-8-sig")
    profiles_sorted=profiles.sort_values("diferencia_vs_promedio_departamental",ascending=False)
    top_profiles=profiles_sorted.groupby(["experimento","cluster"],sort=False).head(5)
    top_profiles.to_csv(OUT/"top5_causas_distintivas_por_cluster.csv",index=False,encoding="utf-8-sig")
    metrics_figures(metrics)

    ref_key="top20|covid_in|pca_no|Ward|k3"
    base=assignments[assignments.experimento.eq(ref_key)].sort_values("depto_res").merge(dept_map,on="depto_res",validate="one_to_one")
    if len(base)!=22: raise ValueError("No se obtuvieron 22 asignaciones para el perfil visual de referencia.")
    labels,props=matrix_data[(20,True)]
    scaled=StandardScaler().fit_transform(props.to_numpy())
    pca_visual=PCA(n_components=2).fit(scaled)
    xy=pca_visual.transform(scaled)
    plot_matrix=props.copy()
    plot_matrix.columns=[f"causa__{x}" for x in plot_matrix.columns]
    static_exploration_figures(plot_matrix.reset_index().merge(dept_map,on="depto_res",validate="one_to_one"),dept_map,base,xy,
                               pca_visual.explained_variance_ratio_,profiles)

    # A compact list of the most distinguishing diseases for each experiment cluster.
    # Summary records settings, validation counts and explicit decision caveat.
    result={**totals,"experimentos_evaluados":int(len(metrics)),"asignaciones":int(len(assignments)),
        "perfiles":int(len(profiles)),"matrices_22_departamentos":True,"referencia_visual":ref_key,
        "metrics_range":{"silhouette":[float(metrics.silhouette.min()),float(metrics.silhouette.max())],
                         "davies_bouldin":[float(metrics.davies_bouldin.min()),float(metrics.davies_bouldin.max())],
                         "calinski_harabasz":[float(metrics.calinski_harabasz.min()),float(metrics.calinski_harabasz.max())]},
        "cluster_unitarios_total_configuraciones":int((metrics.clusters_unitarios>0).sum()),
        "aviso":"No se selecciona modelo ganador automáticamente. Las métricas son criterios complementarios; evaluar estabilidad, tamaños, perfiles, sensibilidad COVID-19 y fundamento epidemiológico.",
        "outputs": sorted(str((OUT / name).relative_to(ROOT)) for name in [
            "categorias_excluidas_modelo_principal.csv",
            "matriz_top10_covid_incluido.csv", "matriz_top10_covid_excluido.csv",
            "matriz_top20_covid_incluido.csv", "matriz_top20_covid_excluido.csv",
            "matriz_top30_covid_incluido.csv", "matriz_top30_covid_excluido.csv",
            "metricas_experimentos.csv", "asignaciones_departamentales.csv",
            "tamano_clusters_departamentales.csv", "clusters_unitarios.csv",
            "perfiles_clusters.csv", "top5_causas_distintivas_por_cluster.csv",
            "configuracion_experimentos.json", "resumen_experimentacion.json",
            *[f"figuras/{name}.{ext}" for name in [
                "metricas_silhouette", "metricas_davies_bouldin", "metricas_calinski_harabasz",
                "dendrograma_ward_top20", "heatmap_enfermedades_departamento_top20",
                "scatter_pca_ward_top20_k3", "mapa_guatemala_clusters_ward_top20_k3",
                "perfil_enfermedades_clusters_ward_top20_k3"] for ext in ("svg", "png")]
        ])}
    (OUT/"resumen_experimentacion.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


def main() -> None:
    summary=run_experiments()
    print(json.dumps({k:summary[k] for k in ["experimentos_evaluados","asignaciones","perfiles","cluster_unitarios_total_configuraciones","metrics_range","referencia_visual","outputs"]},ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()

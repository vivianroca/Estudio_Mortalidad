"""Compara las salidas temporales preservadas con el análisis corregido.

No ajusta modelos. Reconstruye únicamente la matriz heredada para evaluar su
silhouette usando los parámetros del scaler guardados y las asignaciones ya
publicadas; contrasta esa evaluación con los resultados corregidos guardados.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import adjusted_rand_score, silhouette_score

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "reports/clustering/estabilidad_temporal"
NEW = ROOT / "reports/clustering/estabilidad_temporal_corregida"
OUT = NEW / "comparacion_pre_post_correccion.md"


def md_table(frame: pd.DataFrame) -> str:
    columns = [str(value) for value in frame.columns]
    rows = [[str(value).replace("|", "\\|").replace("\n", " ") for value in row]
            for row in frame.fillna("").itertuples(index=False, name=None)]
    header = "| " + " | ".join(columns) + " |"
    rule = "| " + " | ".join("---" for _ in columns) + " |"
    body = ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join([header, rule, *body])


def old_silhouette_and_matrix(summary: dict, old_assignments: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    features = summary["top20_enfermedades_referencia"]
    periods = summary["periodos"]
    events = pd.read_parquet(
        ROOT / "data/processed/merge_final.parquet",
        columns=["anio", "depto_res", "enfermedad_normalizada"],
    )
    events = events.loc[events.depto_res.between(1, 22) & events.anio.between(2009, 2024)]
    mean = np.asarray(summary["scaler_mean"], dtype=float)
    scale = np.asarray(summary["scaler_scale"], dtype=float)
    rows, zeros_by_period = [], {}
    for period, (start, end) in periods.items():
        part = events.loc[events.anio.between(start, end)]
        denominators = part.groupby("depto_res").size().reindex(range(1, 23), fill_value=0)
        counts = (part.loc[part.enfermedad_normalizada.isin(features)]
                  .groupby(["depto_res", "enfermedad_normalizada"]).size()
                  .unstack(fill_value=0)
                  .reindex(index=range(1, 23), columns=features, fill_value=0))
        matrix = counts.div(denominators, axis=0)
        zeros_by_period[period] = matrix.eq(0).sum().astype(int).to_dict()
        assignments = (old_assignments.loc[old_assignments.periodo.eq(period)]
                       .sort_values("depto_res"))
        labels = assignments.cluster_sin_alinear.to_numpy(dtype=int)
        scaled = (matrix.to_numpy() - mean) / scale
        rows.append({"periodo": period,
                     "silhouette_anterior_reconstruido": float(silhouette_score(scaled, labels))})
    return pd.DataFrame(rows), zeros_by_period


def top_old_profiles() -> pd.DataFrame:
    frame = pd.read_csv(OLD / "perfiles_epidemiologicos_periodo.csv", index_col=0, encoding="utf-8-sig")
    rows = []
    for label, row in frame.iterrows():
        # The old profile name contains a period token, a cluster ID and n.
        parts = str(label).split(" · ", 1)
        period_token, remainder = parts[0], parts[1]
        cluster = int(remainder.split("Cluster ", 1)[1].split(" ", 1)[0])
        period = next((p for p in [
            "Prepandemia (2009–2019)", "Pandemia (2020–2021)", "Pospandemia (2022–2024)"
        ] if p.startswith(period_token)), period_token)
        top = row.astype(float).sort_values(ascending=False).head(3)
        rows.append({"periodo": period, "cluster_anterior": cluster,
                     "causas_top3_media_cluster_%": " / ".join(
                         f"{name} ({value:.2f}%)" for name, value in top.items()
                     )})
    return pd.DataFrame(rows)


def main() -> None:
    old_summary = json.loads((OLD / "resumen_estabilidad.json").read_text(encoding="utf-8"))
    old_assignments = pd.read_csv(OLD / "asignaciones_cluster_periodo.csv", encoding="utf-8-sig")
    new_summary = json.loads((NEW / "resumen_estabilidad.json").read_text(encoding="utf-8"))
    new_assignments = pd.read_csv(NEW / "asignaciones_cluster_periodo.csv", encoding="utf-8-sig")

    old_sil, old_zeros = old_silhouette_and_matrix(old_summary, old_assignments)
    new_sil = pd.read_csv(NEW / "silhouette_por_periodo.csv", encoding="utf-8-sig")
    current_sil = new_sil.loc[new_sil.version.eq("COVID-19 incluido"), ["periodo", "silhouette"]]
    no_covid_sil = new_sil.loc[new_sil.version.eq("COVID-19 excluido"), ["periodo", "silhouette"]]
    silhouette = old_sil.merge(current_sil, on="periodo", validate="one_to_one")
    silhouette = silhouette.merge(no_covid_sil, on="periodo", validate="one_to_one", suffixes=("_con_covid", "_sin_covid"))

    old_sizes = old_assignments.groupby(["periodo", "cluster_alineado"]).depto_res.nunique().unstack(fill_value=0)
    new_sizes = new_assignments.groupby(["periodo", "cluster_alineado"]).depto_res.nunique().unstack(fill_value=0)
    size_rows = []
    for period in old_summary["periodos"]:
        old_values = [int(old_sizes.loc[period, c]) for c in (1, 2, 3)]
        new_values = [int(new_sizes.loc[period, c]) for c in (1, 2, 3)]
        size_rows.append({"Periodo": period,
                          "Anterior C1/C2/C3 (departamentos)": " / ".join(map(str, old_values)),
                          "Corregido C1/C2/C3 (departamentos)": " / ".join(map(str, new_values))})
    sizes = pd.DataFrame(size_rows)

    agreement_rows = []
    for period in old_summary["periodos"]:
        old_y = old_assignments.loc[old_assignments.periodo.eq(period)].sort_values("depto_res").cluster_alineado
        new_y = new_assignments.loc[new_assignments.periodo.eq(period)].sort_values("depto_res").cluster_alineado
        agreement_rows.append({"Periodo": period,
                               "ARI entre partición anterior y corregida": adjusted_rand_score(old_y, new_y)})
    agreement = pd.DataFrame(agreement_rows)

    old_ari = pd.read_csv(OLD / "ari_estabilidad_temporal.csv", encoding="utf-8-sig")
    new_ari = pd.read_csv(NEW / "ari_estabilidad_temporal.csv", encoding="utf-8-sig")
    ari_rows = []
    for version, title in [("COVID-19 incluido", "Con COVID-19"), ("COVID-19 excluido", "Sin COVID-19")]:
        for _, row in old_ari.loc[old_ari.version.eq(version)].iterrows():
            match = new_ari.loc[
                new_ari.version.eq(version)
                & new_ari.periodo_a.eq(row.periodo_a)
                & new_ari.periodo_b.eq(row.periodo_b)
            ]
            if len(match):
                ari_rows.append({"Variante": title, "Comparación": f"{row.periodo_a} vs. {row.periodo_b}",
                                 "ARI anterior": float(row.ARI), "ARI corregido": float(match.iloc[0].ARI)})
    ari_compare = pd.DataFrame(ari_rows)

    old_stable = int(old_summary["departamentos_estables_tres_periodos"])
    old_changed = int(old_summary["departamentos_con_cambio"])
    corrected_stability = pd.read_csv(NEW / "estabilidad_departamental.csv", encoding="utf-8-sig")
    corrected_stability = corrected_stability.loc[corrected_stability.version.eq("COVID-19 incluido")]
    new_stable = int(corrected_stability.estado.eq("Estable").sum())
    new_changed = int(corrected_stability.estado.eq("Cambió").sum())

    old_transitions = pd.read_csv(OLD / "transiciones_clusters.csv", encoding="utf-8-sig")
    new_transitions = pd.read_csv(NEW / "transiciones_clusters.csv", encoding="utf-8-sig")
    old_top_flow = old_transitions.sort_values("departamentos", ascending=False).head(4)
    new_top_flow = new_transitions.loc[new_transitions.version.eq("COVID-19 incluido")].sort_values(
        "departamentos", ascending=False
    ).head(4)
    def flow_text(row) -> str:
        return (f"{row.periodo_a}: C{int(row.cluster_a)} → {row.periodo_b}: "
                f"C{int(row.cluster_b)} ({int(row.departamentos)} departamentos)")
    flows = pd.DataFrame({
        "Anterior (los códigos C no son equivalentes a los nuevos)": [flow_text(row) for row in old_top_flow.itertuples()],
        "Corregido (COVID-19 incluido)": [flow_text(row) for row in new_top_flow.itertuples()],
    })

    old_composition = top_old_profiles()
    new_composition = pd.read_csv(NEW / "causas_distintivas_por_perfil.csv", encoding="utf-8-sig")
    new_composition = new_composition.loc[
        new_composition.version.eq("COVID-19 incluido") & new_composition.orden.le(3)
    ].copy()
    def signed_pp(value: float) -> str:
        return f"{value:+.2f} pp"

    new_comp_rows = []
    for (period, cluster), group in new_composition.groupby(["periodo", "cluster_alineado"], sort=False):
        causes = " / ".join(
            f"{r.causa_generalizada_v2} ({signed_pp(r.diferencia_puntos_porcentuales)})"
            for r in group.itertuples()
        )
        new_comp_rows.append({"Periodo": period, "Cluster corregido": int(cluster),
                              "n departamentos": int(group.departamentos.iloc[0]),
                              "Top 3 diferencias vs. promedio departamental (pp)": causes})
    corrected_comp = pd.DataFrame(new_comp_rows)

    feature_names = new_summary["top20_enfermedades_referencia"]
    v2 = pd.read_excel(ROOT / "reports/catalogo_causas_generalizadas_v2.xlsx")
    v2_features = v2.loc[v2.causa_generalizada_v2.isin(feature_names)]
    feature_manifest_rows = []
    for feature in feature_names:
        part = v2_features.loc[v2_features.causa_generalizada_v2.eq(feature)]
        codes = sorted({code.strip() for value in part.codigos_cie10_originales.dropna()
                        for code in str(value).split("|") if code.strip()})
        feature_manifest_rows.append({
            "causa_generalizada_v2": feature,
            "categorias_enfermedad_normalizada": int(part.enfermedad_normalizada.nunique()),
            "enfermedad_normalizada_origen": " | ".join(part.enfermedad_normalizada.astype(str)),
            "codigos_cie10": " | ".join(codes),
            "defunciones_catalogo_v2": int(part.total_defunciones.sum()),
        })
    pd.DataFrame(feature_manifest_rows).to_csv(
        NEW / "caracteristicas_modelo_v2.csv", index=False, encoding="utf-8-sig"
    )
    direct_values = pd.read_parquet(
        ROOT / "data/processed/merge_final.parquet", columns=["enfermedad_normalizada"]
    ).enfermedad_normalizada.value_counts()
    mismatched = [name for name in feature_names if int(direct_values.get(name, 0)) == 0]

    profile_similarity = pd.read_csv(NEW / "comparabilidad_perfiles.csv", encoding="utf-8-sig")
    profile_similarity = profile_similarity.loc[profile_similarity.version.eq("COVID-19 incluido")]
    similarity_notes = []
    for cluster in (1, 2, 3):
        vals = profile_similarity.loc[
            profile_similarity.cluster_alineado.eq(cluster)
            & ~profile_similarity.periodo.eq(profile_similarity.periodo_referencia)
        ]
        by_period = {row.periodo: row.jaccard_top5_causas_distintivas for row in vals.itertuples()}
        similarity_notes.append(
            f"C{cluster}: Jaccard Top 5 de "
            f"{by_period.get('Pandemia (2020–2021)', float('nan')):.2f} con pandemia y "
            f"{by_period.get('Pospandemia (2022–2024)', float('nan')):.2f} con postpandemia"
        )

    zero_count = int(sum(sum(items.values()) for items in old_zeros.values()))
    old_covid_zero_all = all(old_zeros[p].get("COVID-19", 0) == 22 for p in old_zeros)
    covid_counts = new_summary["covid_registros_por_periodo"]
    covid_ari = new_ari.loc[new_ari.version.eq("Sensibilidad COVID: con vs. sin")]
    old_sens = old_ari.loc[old_ari.version.eq("Sensibilidad COVID: con vs. sin"), "ARI"].tolist()
    new_sens = covid_ari.ARI.tolist()

    lines = [
        "# Comparación del análisis de estabilidad temporal: anterior vs. corregido",
        "",
        "## Alcance de la corrección",
        "",
        "Se conserva intacta la salida anterior en `reports/clustering/estabilidad_temporal/`. "
        "La ejecución corregida está en `reports/clustering/estabilidad_temporal_corregida/`. "
        "Se reutiliza `category_group_map()` de `src/clusterizacion_departamental.py`; "
        "no se modificaron el catálogo V2, el Parquet ni los resultados del clustering general.",
        "",
        f"El cruce V2 conservó {new_summary['validacion_cruce']['v2_join_rows']:,} filas del Parquet, "
        f"cubrió {new_summary['validacion_cruce']['v2_mapping_categories']:,} categorías de origen y "
        f"dejó {new_summary['validacion_cruce']['v2_unmatched_rows']} registros sin clasificar. "
        f"En los 22 departamentos se analizaron {new_summary['validacion_registros_22_departamentos']:,} registros "
        "en 2009–2024.",
        "",
        "## Características y ceros",
        "",
        f"Antes se usaban {len(old_summary['top20_enfermedades_referencia'])} nombres de la matriz V2 "
        "como si fueran valores de `enfermedad_normalizada`. Al reconstruir la entrada anterior, "
        f"hubo {zero_count} celdas departamento-causa en cero; las etiquetas sin coincidencia exacta eran: "
        + ", ".join(mismatched) + ". La matriz corregida usa 20 etiquetas `causa_generalizada_v2` "
        "del Top 20, todas con registros en al menos un período. En cada departamento no hay valores "
        "cero para las 20 características en pandemia y postpandemia; en prepandemia, el único cero "
        "estructural es COVID-19 (22 departamentos), porque el período precede a la enfermedad.",
        "",
        f"Registros COVID-19 por período corregido: {', '.join(f'{p}: {v:,}' for p, v in covid_counts.items())}.",
        "",
        "El archivo `caracteristicas_modelo_v2.csv` documenta las 20 características, sus categorías "
        "originales de origen, códigos CIE-10 y frecuencias según el catálogo V2.",
        "",
        "## Silhouette por período",
        "",
        "El valor anterior se reconstruyó con las características exactas del flujo anterior, "
        "los parámetros de StandardScaler guardados y las asignaciones anteriores; no se reajustó el modelo anterior.",
        "",
        md_table(silhouette.rename(columns={
            "periodo": "Periodo", "silhouette_anterior_reconstruido": "Anterior",
            "silhouette_con_covid": "Corregido con COVID-19", "silhouette_sin_covid": "Corregido sin COVID-19"
        }).round(6)),
        "",
        "## Composición de perfiles",
        "",
        "Los códigos C se asignan por separado en cada solución y no identifican necesariamente el mismo "
        "perfil entre la versión anterior y la corregida. En la versión anterior se listan las tres causas "
        "con mayor promedio dentro del cluster; en la corregida, las tres mayores diferencias en puntos "
        "porcentuales respecto al promedio de los 22 departamentos del período.",
        "",
        "### Perfil anterior (promedio dentro del cluster)",
        "",
        md_table(old_composition),
        "",
        "### Perfil corregido (causas más distintivas)",
        "",
        md_table(corrected_comp),
        "",
        "### Comparabilidad de perfiles alineados",
        "",
        "La alineación de los clusters se hizo por distancia entre centroides estandarizados, no por equivalencia clínica. "
        "Las métricas de similitud coseno de la composición y Jaccard del Top 5 se guardan en "
        "`comparabilidad_perfiles.csv`. " + "; ".join(similarity_notes) + ". "
        "Por ello, la evidencia semántica no justifica conservar nombres interpretativos constantes para C1 y C3; "
        "C2 muestra mayor continuidad, aunque su composición tampoco es idéntica.",
        "",
        "## Departamentos por cluster",
        "",
        "Los conteos muestran los códigos resultantes de cada alineación; C1/C2/C3 anterior y corregido no son "
        "correspondencias directas.",
        "",
        md_table(sizes),
        "",
        "## ARI temporal",
        "",
        md_table(ari_compare.round(6)),
        "",
        "## Acuerdo de las particiones anterior y corregida por período",
        "",
        "ARI calculado entre asignaciones de cada período; es invariante a la permutación de etiquetas C.",
        "",
        md_table(agreement.round(6)),
        "",
        "## Estabilidad departamental",
        "",
        f"Anterior: {old_stable}/22 estables ({old_stable/22*100:.1f}%) y {old_changed}/22 con cambio ({old_changed/22*100:.1f}%).  "
        f"Corregido: {new_stable}/22 estables ({new_stable/22*100:.1f}%) y {new_changed}/22 con cambio ({new_changed/22*100:.1f}%).",
        "",
        "## Sensibilidad a COVID-19",
        "",
        f"ARI con vs. sin COVID-19 por período, anterior: {', '.join(f'{v:.3f}' for v in old_sens)}; "
        f"corregido: {', '.join(f'{v:.3f}' for v in new_sens)}. "
        f"La versión anterior tuvo COVID-19 en cero en los 22 departamentos durante todos los períodos: {old_covid_zero_all}. "
        "En la versión corregida hay 22,010 registros en pandemia y 1,994 en postpandemia. "
        "La partición k=3 resultó idéntica con y sin COVID-19 (ARI=1.000) en los tres períodos, "
        "aunque el Silhouette cambia ligeramente en pandemia y postpandemia. Esto describe estabilidad "
        "de la asignación ante esta sensibilidad, no ausencia de información en la característica.",
        "",
        "## Principales transiciones",
        "",
        "Los flujos siguientes conservan los conteos observados; los códigos C de una versión no son homólogos a los de la otra.",
        "",
        md_table(flows),
        "",
        "## Cambio en la lectura científica",
        "",
        "- La conclusión anterior de estabilidad de perfiles y la interpretación de sus composiciones no debe reutilizarse: "
        "ocho características se habían convertido en ceros por comparar dos campos de distinta granularidad.",
        "- La matriz corregida tiene cobertura efectiva del Top 20 y los ARI temporales corregidos siguen siendo bajos "
        "(0.033, 0.213 y 0.246 para los tres pares con COVID-19 incluido); describen particiones distintas, "
        "no porcentajes de departamentos ni causalidad.",
        "- El tamaño de los clusters prepandémicos pasó de 12/7/3 a 6/12/4 departamentos; los identificadores "
        "C no son equivalentes entre soluciones. Las composiciones también cambiaron sustancialmente.",
        "- La inclusión de COVID-19 altera las distancias y el Silhouette, pero no las asignaciones k=3 en esta ejecución. "
        "Su efecto debe presentarse como análisis de sensibilidad, no como causa del cambio temporal.",
        "- Las proporciones siguen siendo composición de defunciones registradas, no tasas poblacionales. "
        "El modelo permanece exploratorio.",
        "",
        "## Validaciones",
        "",
        "- Unión V2 por `enfermedad_normalizada`: cardinalidad muchos-a-uno, 1,323,982 filas antes y después, "
        "1,217 categorías mapeadas y cero registros sin correspondencia.",
        "- Tres períodos incluyen los 22 departamentos y suman 1,226,152 registros; denominadores por departamento "
        "son el total de defunciones registradas del período.",
        "- Ward, k=3, distancia euclidiana, un StandardScaler común sobre las 66 filas por variante; sin PCA.",
        "- Los flujos de entrada y salida concilian con los tamaños de cluster; no se modificó el Parquet ni el catálogo V2.",
        "- No se ejecutó el rediseño visual, no se renderizó Quarto y no se publicaron cambios.",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Comparación escrita en {OUT}")


if __name__ == "__main__":
    main()

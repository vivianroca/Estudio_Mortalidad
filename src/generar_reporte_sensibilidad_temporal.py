"""Build the Markdown/HTML report and sync sensitivity outputs to docs/."""
from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/clustering/sensibilidad_temporal"
PAGE = ROOT / "dashboard/03_sensibilidad_temporal.html"
DOCS_REPORT = ROOT / "docs/reports/clustering/sensibilidad_temporal"
DOCS_PAGE = ROOT / "docs/dashboard/03_sensibilidad_temporal.html"
FIGURES = OUT / "figuras"
CONFIGS = ["escalador_ajustado_experimento", "escalador_temporal_original"]
CONFIG_LABELS = {
    CONFIGS[0]: "Escalador ajustado en cada experimento",
    CONFIGS[1]: "Escalador original (66 observaciones)",
}


def read_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / name, encoding="utf-8-sig")


def fmt(value: float, digits: int = 3) -> str:
    return f"{float(value):.{digits}f}"


def esc(value: object) -> str:
    return html.escape(str(value))


def figure(file: str, caption: str, width: str = "") -> str:
    style = f' style="max-width:{width}"' if width else ""
    src = f"../reports/clustering/sensibilidad_temporal/figuras/{file}.svg"
    return (f'<figure><img src="{src}" alt="{esc(caption)}"{style} '
            f'loading="lazy"><figcaption>{esc(caption)}</figcaption></figure>')


def table(headers: list[str], rows: list[list[object]], klass: str = "") -> str:
    cls = f' class="{klass}"' if klass else ""
    head = "".join(f"<th>{esc(cell)}</th>" for cell in headers)
    body = "".join("<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<div class=table-wrap><table{cls}><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def artifact_link(path: str, label: str) -> str:
    return f'<a href="../reports/clustering/sensibilidad_temporal/{path}">{esc(label)}</a>'


def build_content() -> tuple[str, str]:
    audit = json.loads((OUT / "auditoria_metodologica.json").read_text(encoding="utf-8"))
    baseline = read_csv("verificacion_reproduccion_base.csv")
    ari_a = {c: read_csv(f"ari_pares_A_{c}.csv") for c in CONFIGS}
    sil_a = {c: read_csv(f"silhouette_A_{c}.csv") for c in CONFIGS}
    ari_b = {c: read_csv(f"ari_pares_B_{c}.csv") for c in CONFIGS}
    sil_b = {c: read_csv(f"silhouette_B_{c}.csv") for c in CONFIGS}
    assignments_b = {c: read_csv(f"asignaciones_B_{c}.csv") for c in CONFIGS}

    # Structural checks before publishing the report.
    for experiment, expected_periods, expected_rows in [("A", 4, 88), ("B", 13, 286)]:
        for config in CONFIGS:
            assignments = read_csv(f"asignaciones_{experiment}_{config}.csv")
            if len(assignments) != expected_rows or assignments.duplicated(["ventana", "depto_res"]).any():
                raise ValueError(f"Asignaciones inválidas para {experiment}/{config}.")
            if assignments.ventana.nunique() != expected_periods or assignments.groupby("ventana").depto_res.nunique().ne(22).any():
                raise ValueError(f"No hay 22 departamentos por corte en {experiment}/{config}.")
            if not assignments.cluster_sin_alinear.isin([1, 2, 3]).all():
                raise ValueError(f"Etiqueta de cluster inesperada en {experiment}/{config}.")
    if len(baseline) != 3 or not np.allclose(baseline.ARI_vs_asignacion_corregida, 1):
        raise ValueError("No pasó la reproducción del análisis temporal de referencia.")
    feature_audit = read_csv("auditoria_caracteristicas.csv")
    if feature_audit.causa_generalizada_v2.nunique() != 20:
        raise ValueError("La auditoría no contiene exactamente 20 causas V2.")
    if feature_audit[["registros_causa", "denominador_total"]].isna().any().any():
        raise ValueError("Hay faltantes en la conciliación de causas y denominadores.")
    if not audit["validacion_cruce_v2"]["features_not_in_v2"] == []:
        raise ValueError("Hay causas del modelo sin correspondencia en catálogo V2.")

    a_rows = []
    for a, b in [("P1 (2009–2012)", "P2 (2013–2016)"),
                 ("P1 (2009–2012)", "P3 (2017–2020)"),
                 ("P1 (2009–2012)", "P4 (2021–2024)"),
                 ("P2 (2013–2016)", "P3 (2017–2020)"),
                 ("P2 (2013–2016)", "P4 (2021–2024)"),
                 ("P3 (2017–2020)", "P4 (2021–2024)")]:
        vals = []
        for config in CONFIGS:
            row = ari_a[config].loc[ari_a[config].ventana_a.eq(a) & ari_a[config].ventana_b.eq(b)]
            vals.append(fmt(row.ARI.iloc[0]))
        a_rows.append([a, b, *vals])
    sil_a_rows = []
    for period in ["P1 (2009–2012)", "P2 (2013–2016)", "P3 (2017–2020)", "P4 (2021–2024)"]:
        vals = [fmt(sil_a[c].loc[sil_a[c].ventana.eq(period), "silhouette"].iloc[0]) for c in CONFIGS]
        sil_a_rows.append([period, *vals])

    b_cons = {c: ari_b[c].loc[ari_b[c].es_consecutiva].sort_values("inicio_a") for c in CONFIGS}
    cons_rows = []
    for idx, row in b_cons[CONFIGS[0]].reset_index(drop=True).iterrows():
        vals = [fmt(b_cons[c].reset_index(drop=True).iloc[idx].ARI) for c in CONFIGS]
        other = b_cons[CONFIGS[0]].reset_index(drop=True).iloc[idx]
        cons_rows.append([f"{other.ventana_a} → {other.ventana_b}", int(other.anios_compartidos), *vals])
    b_gap = {c: ari_b[c].loc[ari_b[c].sin_superposicion_4_anios].sort_values("inicio_a") for c in CONFIGS}
    gap_rows = []
    for idx, row in b_gap[CONFIGS[0]].reset_index(drop=True).iterrows():
        vals = [fmt(b_gap[c].reset_index(drop=True).iloc[idx].ARI) for c in CONFIGS]
        other = b_gap[CONFIGS[0]].reset_index(drop=True).iloc[idx]
        gap_rows.append([f"{other.ventana_a} vs. {other.ventana_b}", *vals])
    sil_b_rows = []
    ordered_windows = sil_b[CONFIGS[0]].sort_values("inicio").ventana.tolist()
    for window in ordered_windows:
        vals = [fmt(sil_b[c].loc[sil_b[c].ventana.eq(window), "silhouette"].iloc[0]) for c in CONFIGS]
        sil_b_rows.append([window, *vals])

    consecutive_stats = []
    gap_stats = []
    silhouette_stats = []
    for config in CONFIGS:
        pairs = ari_b[config]
        consecutive = pairs.loc[pairs.es_consecutiva]
        pre = consecutive.loc[consecutive.fin_b.le(2019), "ARI"]
        covid = consecutive.loc[consecutive.inicio_b.ge(2017), "ARI"]
        gaps = pairs.loc[pairs.sin_superposicion_4_anios]
        pre_gap = gaps.loc[gaps.fin_b.le(2019), "ARI"]
        covid_gap = gaps.loc[gaps.inicio_b.ge(2020), "ARI"]
        consecutive_stats.append([CONFIG_LABELS[config], fmt(pre.mean()), fmt(covid.mean())])
        gap_stats.append([CONFIG_LABELS[config], fmt(pre_gap.mean()), fmt(covid_gap.mean())])
        sil = sil_b[config]
        silhouette_stats.append([
            CONFIG_LABELS[config], fmt(sil.silhouette.mean()),
            fmt(sil.loc[sil.silhouette.idxmin(), "silhouette"]),
            str(sil.loc[sil.silhouette.idxmin(), "ventana"]),
            fmt(sil.loc[sil.silhouette.idxmax(), "silhouette"]),
            str(sil.loc[sil.silhouette.idxmax(), "ventana"]),
        ])

    stable_details = []
    stable_all_sets = []
    for config in CONFIGS:
        assignments = assignments_b[config]
        matrix = assignments.pivot(index="departamento_merge", columns="inicio", values="cluster_alineado").sort_index(axis=1)
        stable = matrix.nunique(axis=1).eq(1)
        stable_all_sets.append(set(matrix.index[stable]))
        stable_details.append([CONFIG_LABELS[config], ", ".join(matrix.index[stable])])
    if stable_all_sets[0] != stable_all_sets[1]:
        raise ValueError("Los departamentos estables varían por escalador; revisar la interpretación.")

    ari_a_html = table(["Período A", "Período B", *[CONFIG_LABELS[c] for c in CONFIGS]], a_rows)
    sil_a_html = table(["Período", *[CONFIG_LABELS[c] for c in CONFIGS]], sil_a_rows)
    cons_html = table(["Ventanas consecutivas", "Años compartidos", *[CONFIG_LABELS[c] for c in CONFIGS]], cons_rows)
    gap_html = table(["Ventanas separadas por 4 años", *[CONFIG_LABELS[c] for c in CONFIGS]], gap_rows)
    sil_b_html = table(["Ventana", *[CONFIG_LABELS[c] for c in CONFIGS]], sil_b_rows)
    consecutive_summary_html = table(["Configuración", "Media: pares pre-2020", "Media: pares que incorporan 2020/21"], consecutive_stats)
    gap_summary_html = table(["Configuración", "Media: comparaciones previas a 2020", "Media: comparaciones que incorporan 2020+"], gap_stats)
    silhouette_summary_html = table(["Configuración", "Media", "Mínimo", "Ventana mínima", "Máximo", "Ventana máxima"], silhouette_stats)
    stable_html = table(["Configuración", "Mismo cluster alineado en las 13 ventanas"], stable_details)

    a_figures = []
    for config, suffix in [(CONFIGS[0], "ajuste_experimento"), (CONFIGS[1], "escalador_original")]:
        maps = "".join(figure(f"A_mapa_{suffix}_p{i}", f"{period}: mapa de asignaciones, etiquetas alineadas para visualización.")
                        for i, period in enumerate(["P1 (2009–2012)", "P2 (2013–2016)", "P3 (2017–2020)", "P4 (2021–2024)"], 1))
        a_figures.append(f"<h3>{esc(CONFIG_LABELS[config])}</h3><div class=gallery>{maps}</div>"
                         f"<div class=gallery>{figure(f'A_ari_{suffix}', 'Matriz triangular de ARI entre períodos')}{figure(f'A_silhouette_{suffix}', 'Silhouette por período')}</div>"
                         f"{figure(f'A_composicion_{suffix}', 'Composición promedio de las 20 causas por cluster')}"
                         f"{figure(f'A_sankey_{suffix}', 'Transiciones entre los cuatro períodos; grosores proporcionales al número de departamentos')}")
    b_figures = (
        f"<div class=gallery>{figure('B_ari_consecutivas', 'ARI entre ventanas consecutivas; comparten tres años')}{figure('B_ari_no_superpuestas_4_anios', 'ARI entre ventanas sin superposición, separadas por cuatro años')}</div>"
        f"<div class=gallery>{figure('B_matriz_ari_escalador_experimento', 'Matriz completa de ARI; escalador del experimento')}{figure('B_matriz_ari_escalador_original', 'Matriz completa de ARI; escalador original')}</div>"
        f"<div class=gallery>{figure('B_silhouette_ventanas', 'Silhouette en ventanas móviles de cuatro años')}{figure('B_pertenencia_departamental', 'Pertenencia departamental con etiquetas alineadas por coincidencia')}</div>"
    )

    links = " · ".join([
        artifact_link("informe_resultados.md", "Informe metodológico y conclusiones"),
        artifact_link("auditoria_metodologica.json", "Auditoría metodológica JSON"),
        artifact_link("asignaciones_departamentales.csv", "Asignaciones departamento-corte"),
        artifact_link("composicion_clusters.csv", "Composiciones de clusters"),
        artifact_link("ari_comparaciones.csv", "Comparaciones ARI"),
        artifact_link("transiciones_departamentales.csv", "Conteos de transición"),
        artifact_link("alineacion_etiquetas.csv", "Correspondencia de etiquetas"),
        artifact_link("auditoria_caracteristicas.csv", "Auditoría de causas y denominadores"),
        artifact_link("auditoria_escaladores.csv", "Parámetros de escaladores"),
    ])

    html_doc = f'''<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sensibilidad a la segmentación temporal | Mortalidad en Guatemala</title>
<style>
:root{{--ink:#202B33;--blue:#1F4E79;--teal:#1B6B6B;--muted:#555;--line:#D7DFE6;--paper:#F5F7F9;--card:#fff}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}}
header{{background:#E8EFF4;border-bottom:3px solid var(--blue);padding:2.1rem max(calc((100vw - 1180px)/2),5vw)}}
header p{{max-width:1000px;color:var(--muted);margin:.5rem 0 0}} h1{{font-size:clamp(2rem,4vw,3.25rem);line-height:1.08;color:var(--blue);margin:0}} main{{max-width:1180px;margin:2rem auto;padding:0 1.25rem 3rem}}
section{{background:var(--card);border:1px solid var(--line);padding:1.4rem 1.6rem;margin:1.2rem 0}} h2{{font-size:1.55rem;color:var(--blue);font-weight:650;margin:0 0 1rem;padding-bottom:.55rem;border-bottom:1px solid var(--line)}} h3{{font-size:1.14rem;color:var(--blue);margin:1.4rem 0 .6rem}}
.callout{{border-left:5px solid var(--teal);background:#edf5f4;padding:1rem 1.2rem;margin:1rem 0}} .stats{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem}}
.stat{{border-top:3px solid var(--teal);padding:.8rem;background:#f9fbfb}} .stat strong{{display:block;font-size:1.55rem;color:var(--teal)}} .muted{{color:var(--muted)}}
.table-wrap{{overflow-x:auto;margin:.8rem 0 1rem}} table{{border-collapse:collapse;width:100%;font-size:.93rem}} th,td{{padding:.55rem .65rem;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}} th{{color:var(--blue);background:#f4f7f9;font-weight:650}} td:nth-child(n+2){{font-variant-numeric:tabular-nums}}
.gallery{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;align-items:start}} figure{{margin:1rem 0;min-width:0}} figure img{{display:block;width:100%;height:auto;border:1px solid var(--line);background:#fff}} figcaption{{font-size:.86rem;color:var(--muted);margin-top:.35rem}}
details{{border-top:1px solid var(--line);padding:.65rem 0}} summary{{cursor:pointer;color:var(--blue);font-weight:650}} .links{{line-height:2.1}} a{{color:#145B8B}} .caution{{border-left-color:#D55E00;background:#fff6ef}}
@media(max-width:760px){{.gallery,.stats{{grid-template-columns:1fr}} main{{margin:1rem auto}} section{{padding:1rem}}}}
</style></head><body>
<header><h1>Sensibilidad de los perfiles territoriales a la segmentación temporal</h1><p>Perfiles de mortalidad departamental en Guatemala, 2009–2024 · Ward, 20 causas V2 y tres grupos por corte temporal</p></header>
<main>
<section><h2>Resumen ejecutivo</h2><div class="callout"><strong>La baja separación interna de los perfiles se mantiene en las ventanas alternativas, pero la estabilidad temporal no es uniforme.</strong> Los ARI cambian ampliamente según qué períodos se comparan y según el escalador. Hay similitud alta en algunas comparaciones, y baja en otras, incluidas comparaciones anteriores a 2020. La evidencia no permite concluir que los cambios se intensifican específicamente por la pandemia.</div>
<div class="stats"><div class="stat"><strong>88</strong>observaciones departamento-período en A</div><div class="stat"><strong>286</strong>observaciones departamento-ventana en B</div><div class="stat"><strong>0.112–0.218</strong>rango Silhouette en ventanas móviles (según escalador)</div></div>
<p>Ward con distancia euclidiana y <em>k</em>=3; denominador de cada proporción: todas las defunciones registradas de cada departamento dentro de la ventana. ARI se calculó con las etiquetas originales sin alinear; las figuras de pertenencia usan una alineación explícita por coincidencia de departamentos.</p></section>

<section><h2>Integridad metodológica y reproducción</h2><p>Se reutilizaron la lectura de datos, el catálogo generalizado V2 y el constructor de perfiles del pipeline corregido. El cruce V2 cubrió {audit['validacion_cruce_v2']['v2_join_rows']:,} de {audit['validacion_cruce_v2']['parquet_rows']:,} registros, sin filas sin correspondencia. Las 20 características están presentes y las cantidades de cada causa concilian con los conteos fuente y los denominadores por corte.</p>
<p>La reproducción de la segmentación original produjo ARI = 1.000 en las asignaciones de los tres períodos y reprodujo Silhouette sin diferencia numérica:</p>{table(["Período original","ARI frente a asignación corregida","Silhouette reproducido","Silhouette guardado"],[[r.periodo_original,fmt(r.ARI_vs_asignacion_corregida),fmt(r.silhouette_reproducido,6),fmt(r.silhouette_guardado,6)] for r in baseline.itertuples()])}
<p><strong>Ceros observados:</strong> la causa COVID-19 tiene proporción cero en departamentos de ventanas que terminan antes de 2020 porque no existen registros de esa categoría en esos años. El cruce V2 no perdió registros y ninguna característica quedó en cero por una discrepancia de nomenclatura.</p>
<p>Se corrieron dos configuraciones: (1) StandardScaler ajustado una sola vez sobre las 88 observaciones de A o 286 de B; (2) transformación con el scaler ajustado sobre las 66 observaciones de los períodos originales. No se escaló cada período por separado.</p></section>

<section><h2>Experimento A · períodos uniformes de cuatro años</h2><p>P1 2009–2012, P2 2013–2016, P3 2017–2020 y P4 2021–2024; 22 departamentos por período. La matriz reporta los seis pares en cada configuración:</p>{ari_a_html}<h3>Silhouette por período</h3>{sil_a_html}
<p>El par P2–P3 (0.026 con escalador del experimento; 0.082 con escalador original) muestra baja coincidencia; P1–P2 es mucho más alto (0.718 y 0.496). Las comparaciones no forman un patrón monotónico alrededor de 2020. El ajuste de escala también cambia materialmente algunos ARI.</p>
<details open><summary>Mapas, ARI, Silhouette, composición y transiciones de A</summary>{''.join(a_figures)}</details></section>

<section><h2>Experimento B · ventanas móviles de cuatro años</h2><p>Se evaluaron las 13 ventanas desde 2009–2012 hasta 2021–2024. Las ventanas consecutivas comparten tres años de información, lo que puede favorecer ARI más altos; por ello se reportan también pares separados por cuatro años sin superposición.</p>
<h3>Comparaciones consecutivas</h3>{cons_html}<p>Media de ARI entre pares consecutivos previos a 2020 y entre pares cuyas ventanas incorporan 2020 o 2021:</p>{consecutive_summary_html}
<h3>Ventanas sin superposición</h3>{gap_html}<p>Media del ARI para pares separados por cuatro años, distinguiendo las comparaciones que quedan antes de 2020 de las que incorporan 2020 en adelante:</p>{gap_summary_html}
<h3>Silhouette en las 13 ventanas</h3>{sil_b_html}<p>Resumen por configuración:</p>{silhouette_summary_html}
<h3>Departamentos estables a través de todas las ventanas</h3>{stable_html}<p>La columna alineada facilita seguir colores entre ventanas; los nombres de cluster no representan necesariamente un perfil epidemiológico idéntico. La correspondencia usada para cada etiqueta está incluida en los archivos CSV descargables.</p>
<details open><summary>Matrices completas, tendencias de ARI, Silhouette y pertenencia departamental</summary>{b_figures}</details></section>

<section><h2>Interpretación y límites</h2><ul>
<li><strong>¿Había inestabilidad antes de la pandemia?</strong> Sí. En A, P1–P2 tiene ARI 0.496–0.718 según el escalador, pero P1–P3 y P2–P3 abarcan −0.027–0.082. En ventanas móviles, antes de 2020 también hay comparaciones no superpuestas bajas (por ejemplo 0.086–0.182).</li>
<li><strong>¿Baja la estabilidad al incluir 2020/2021?</strong> Las medias son algo menores para pares consecutivos y sin superposición bajo ambas escalas, pero los valores individuales varían mucho y las ventanas solapadas no son independientes. Es una señal descriptiva, no evidencia de causalidad ni una prueba de significancia.</li>
<li><strong>¿Influyen los límites y la duración desigual?</strong> Los períodos originales (11, 2 y 3 años) agregan distinta cantidad de años y crisis a cada perfil. En las ventanas uniformes también cambia el ARI según los límites elegidos; por ello la segmentación puede influir en la comparación. Este ejercicio no identifica por separado un efecto de duración.</li>
<li><strong>¿Silhouette es consistente?</strong> Sí. En A los valores abarcan 0.140–0.171; en B, 0.112–0.218. Son del mismo orden bajo ambas escalas y apuntan a separación limitada, por lo que los clusters deben leerse como patrones exploratorios.</li>
<li><strong>¿Se sostiene la conclusión de baja estabilidad?</strong> Como descripción uniforme, no: existen pares con ARI alto, incluido 1.000 en ventanas consecutivas, y otros bajos. Sí se sostiene una conclusión más acotada: la pertenencia territorial es sensible a los períodos comparados y varios pares no superpuestos presentan baja coincidencia.</li>
<li>El scaler original y el scaler propio de cada experimento alteran algunas comparaciones. El ARI entre dos particiones se calculó sobre etiquetas no alineadas, como corresponde; la asignación húngara solo se aplicó para visualizaciones y seguimiento territorial.</li>
</ul><p><strong>No se atribuye causalidad a COVID-19.</strong> Estos resultados dependen de la definición de ventana, la escala común de las características, el algoritmo exploratorio y los registros de defunción observados.</p></section>

<section><h2>Archivos reproducibles</h2><p class=links>{links}</p><p class=muted>Los SVG son vectores editables; sus PNG correspondientes se guardan en la carpeta de figuras del reporte para descarga y consulta.</p></section>
</main></body></html>'''

    md = f'''# Sensibilidad de los perfiles territoriales a la segmentación temporal

## Resumen

La separación interna de los perfiles se mantiene débil (Silhouette A: 0.140–0.171; B: 0.112–0.218), pero la estabilidad temporal no es uniforme. Hay ARI altos y bajos según el par de períodos y la escala usada. Algunos pares anteriores a 2020 ya muestran baja coincidencia; no se concluye que la pandemia haya causado o intensificado los cambios.

## Método y verificaciones

- Se reutilizó `src/analizar_estabilidad_temporal_cluster.py`, incluyendo lectura de `merge_final.parquet`, catálogo generalizado V2 y construcción de perfiles.
- Filtro: residencia en los 22 departamentos, años 2009–2024, mismas 20 causas V2 y denominador de todas las defunciones del departamento dentro de cada corte.
- Método: Ward, distancia euclidiana, tres clusters. Un scaler común por experimento (88 observaciones para A; 286 para B), sin escalar cada corte independientemente.
- Comparabilidad adicional: scaler ajustado sobre las 66 observaciones de los tres períodos originales.
- El cruce V2 contiene {audit['validacion_cruce_v2']['v2_join_rows']:,} registros y cero filas sin correspondencia. Se concilian los conteos de causa con las matrices departamentales.
- Reproducción original: ARI 1.000 para las asignaciones guardadas y diferencia cero en Silhouette para los tres períodos.
- Los ceros de COVID-19 en ventanas previas a 2020 son ceros observados por ausencia temporal de registros, no pérdida por nomenclatura.
- Para calcular ARI se usaron etiquetas originales. Para mapas, Sankey y pertenencia, las etiquetas se alinearon con asignación húngara frente a la primera partición, maximizando departamentos coincidentes. La tabla de mapeo se guarda en `alineacion_etiquetas.csv`.

## Experimento A

Períodos: P1 2009–2012; P2 2013–2016; P3 2017–2020; P4 2021–2024.

| Par | ARI: scaler del experimento | ARI: scaler original |
|---|---:|---:|
'''
    for row in a_rows:
        md += f"| {row[0]} vs. {row[1]} | {row[2]} | {row[3]} |\n"
    md += "\n| Período | Silhouette: scaler del experimento | Silhouette: scaler original |\n|---|---:|---:|\n"
    for row in sil_a_rows:
        md += f"| {row[0]} | {row[1]} | {row[2]} |\n"

    md += "\n## Experimento B\n\nLas 13 ventanas consecutivas comparten tres años; esa superposición puede elevar su ARI.\n\n"
    md += "### ARI entre ventanas consecutivas\n\n| Par | Años compartidos | ARI scaler experimento | ARI scaler original |\n|---|---:|---:|---:|\n"
    for row in cons_rows:
        md += f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} |\n"
    md += "\n### ARI entre ventanas separadas por cuatro años\n\n| Par | ARI scaler experimento | ARI scaler original |\n|---|---:|---:|\n"
    for row in gap_rows:
        md += f"| {row[0]} | {row[1]} | {row[2]} |\n"
    md += "\n### Silhouette por ventana\n\n| Ventana | Scaler experimento | Scaler original |\n|---|---:|---:|\n"
    for row in sil_b_rows:
        md += f"| {row[0]} | {row[1]} | {row[2]} |\n"
    md += "\n### Lectura\n\n"
    md += "- En pares consecutivos, las medias descriptivas son " + "; ".join(f"{r[0]}: pre-2020 {r[1]} y ventanas que incorporan 2020/21 {r[2]}" for r in consecutive_stats) + ".\n"
    md += "- En pares no superpuestos separados por cuatro años, las medias son " + "; ".join(f"{r[0]}: comparaciones previas a 2020 {r[1]} y comparaciones que incorporan 2020+ {r[2]}" for r in gap_stats) + ".\n"
    md += "- Departamentos con el mismo cluster visual alineado en todas las 13 ventanas: " + ", ".join(sorted(stable_all_sets[0])) + ".\n"
    md += "- Silhouette sigue siendo bajo y consistente en orden de magnitud: " + "; ".join(f"{r[0]} media {r[1]}, rango {r[2]}–{r[4]}" for r in silhouette_stats) + ".\n"
    md += "- Los resultados varían por límites temporales y escalador. No hay una caída uniforme del ARI ni evidencia de causalidad pandémica. La conclusión más prudente es que los perfiles son exploratorios y su pertenencia departamental depende del intervalo comparado.\n"
    md += "\n## Archivos principales\n\n- `asignaciones_departamentales.csv`: etiqueta original y etiqueta alineada por corte.\n- `alineacion_etiquetas.csv`: mapeo reproducible de cluster original a alineado.\n- `transiciones_departamentales.csv`: conteos C1–C3 entre ventanas adyacentes.\n- `composicion_clusters.csv`: promedios departamentales de las 20 proporciones por cluster.\n- `ari_comparaciones.csv` y `matrices_ari/`: matrices y pares ARI.\n- `silhouette.csv`, `auditoria_caracteristicas.csv`, `auditoria_escaladores.csv`.\n- `figuras/`: SVG editables y PNG a 300 DPI.\n- `auditoria_metodologica.json`: fuente, cobertura, especificaciones y reproducción base.\n"

    return html_doc, md


def sync_docs() -> None:
    DOCS_REPORT.mkdir(parents=True, exist_ok=True)
    for src in OUT.rglob("*"):
        if src.is_file():
            dst = DOCS_REPORT / src.relative_to(OUT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    DOCS_PAGE.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PAGE, DOCS_PAGE)


def main() -> None:
    html_doc, md = build_content()
    PAGE.parent.mkdir(parents=True, exist_ok=True)
    PAGE.write_text(html_doc, encoding="utf-8")
    (OUT / "informe_resultados.md").write_text(md, encoding="utf-8")
    sync_docs()
    print(f"HTML: {PAGE}")
    print(f"Informe: {OUT / 'informe_resultados.md'}")
    print(f"Docs: {DOCS_PAGE}")


if __name__ == "__main__":
    main()

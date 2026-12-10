# Comparación del análisis de estabilidad temporal: anterior vs. corregido

## Alcance de la corrección

Se conserva intacta la salida anterior en `reports/clustering/estabilidad_temporal/`. La ejecución corregida está en `reports/clustering/estabilidad_temporal_corregida/`. Se reutiliza `category_group_map()` de `src/clusterizacion_departamental.py`; no se modificaron el catálogo V2, el Parquet ni los resultados del clustering general.

El cruce V2 conservó 1,323,982 filas del Parquet, cubrió 1,217 categorías de origen y dejó 0 registros sin clasificar. En los 22 departamentos se analizaron 1,226,152 registros en 2009–2024.

## Características y ceros

Antes se usaban 20 nombres de la matriz V2 como si fueran valores de `enfermedad_normalizada`. Al reconstruir la entrada anterior, hubo 528 celdas departamento-causa en cero; las etiquetas sin coincidencia exacta eran: Diabetes mellitus, Infarto del miocardio, Neumonía, COVID-19, Desnutrición proteicocalórica, Sepsis, Insuficiencia renal, Hipertensión esencial. La matriz corregida usa 20 etiquetas `causa_generalizada_v2` del Top 20, todas con registros en al menos un período. En cada departamento no hay valores cero para las 20 características en pandemia y postpandemia; en prepandemia, el único cero estructural es COVID-19 (22 departamentos), porque el período precede a la enfermedad.

Registros COVID-19 por período corregido: Prepandemia (2009–2019): 0, Pandemia (2020–2021): 22,010, Pospandemia (2022–2024): 1,994.

El archivo `caracteristicas_modelo_v2.csv` documenta las 20 características, sus categorías originales de origen, códigos CIE-10 y frecuencias según el catálogo V2.

## Silhouette por período

El valor anterior se reconstruyó con las características exactas del flujo anterior, los parámetros de StandardScaler guardados y las asignaciones anteriores; no se reajustó el modelo anterior.

| Periodo | Anterior | Corregido con COVID-19 | Corregido sin COVID-19 |
| --- | --- | --- | --- |
| Prepandemia (2009–2019) | 0.199934 | 0.153341 | 0.153341 |
| Pandemia (2020–2021) | 0.162852 | 0.132302 | 0.137841 |
| Pospandemia (2022–2024) | 0.200761 | 0.154933 | 0.154969 |

## Composición de perfiles

Los códigos C se asignan por separado en cada solución y no identifican necesariamente el mismo perfil entre la versión anterior y la corregida. En la versión anterior se listan las tres causas con mayor promedio dentro del cluster; en la corregida, las tres mayores diferencias en puntos porcentuales respecto al promedio de los 22 departamentos del período.

### Perfil anterior (promedio dentro del cluster)

| periodo | cluster_anterior | causas_top3_media_cluster_% |
| --- | --- | --- |
| Prepandemia (2009–2019) | 1 | Otras gastroenteritis y colitis de origen infeccioso y no especificado (3.48%) / Fibrosis y cirrosis del hígado (2.83%) / Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico (1.86%) |
| Prepandemia (2009–2019) | 2 | Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico (4.39%) / Insuficiencia cardíaca (2.80%) / Tumor maligno del estómago (2.44%) |
| Prepandemia (2009–2019) | 3 | Fibrosis y cirrosis del hígado (3.29%) / Insuficiencia cardíaca (3.05%) / Enfermedad alcohólica del hígado (2.86%) |
| Pandemia (2020–2021) | 1 | Fibrosis y cirrosis del hígado (2.35%) / Enfermedad renal crónica (1.42%) / Insuficiencia cardíaca (0.83%) |
| Pandemia (2020–2021) | 2 | Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico (4.27%) / Tumor maligno del estómago (2.20%) / Fibrosis y cirrosis del hígado (2.12%) |
| Pandemia (2020–2021) | 3 | Fibrosis y cirrosis del hígado (2.92%) / Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico (2.19%) / Enfermedad renal crónica (1.81%) |
| Pospandemia (2022–2024) | 1 | Fibrosis y cirrosis del hígado (2.73%) / Enfermedad renal crónica (1.66%) / Otras gastroenteritis y colitis de origen infeccioso y no especificado (0.90%) |
| Pospandemia (2022–2024) | 2 | Fibrosis y cirrosis del hígado (3.02%) / Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico (2.55%) / Enfermedad renal crónica (2.03%) |
| Pospandemia (2022–2024) | 3 | Fibrosis y cirrosis del hígado (4.98%) / Enfermedad alcohólica del hígado (3.15%) / Insuficiencia cardíaca (2.58%) |

### Perfil corregido (causas más distintivas)

| Periodo | Cluster corregido | n departamentos | Top 3 diferencias vs. promedio departamental (pp) |
| --- | --- | --- | --- |
| Prepandemia (2009–2019) | 1 | 6 | Diabetes mellitus (+0.80 pp) / Insuficiencia renal (+0.63 pp) / Enfermedad renal crónica (+0.52 pp) |
| Prepandemia (2009–2019) | 2 | 12 | Infarto del miocardio (+1.87 pp) / Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico (+0.91 pp) / Insuficiencia cardíaca (+0.52 pp) |
| Prepandemia (2009–2019) | 3 | 4 | Neumonía (+6.25 pp) / Otras gastroenteritis y colitis de origen infeccioso y no especificado (+2.72 pp) / Desnutrición proteicocalórica (+0.95 pp) |
| Pandemia (2020–2021) | 1 | 14 | Diabetes mellitus (+0.56 pp) / COVID-19 (+0.39 pp) / Otras gastroenteritis y colitis de origen infeccioso y no especificado (+0.29 pp) |
| Pandemia (2020–2021) | 2 | 5 | Infarto del miocardio (+4.98 pp) / Accidente vascular encefálico agudo, no especificado como hemorrágico o isquémico (+1.82 pp) / Tumor maligno del estómago (+0.80 pp) |
| Pandemia (2020–2021) | 3 | 3 | Insuficiencia renal (+0.84 pp) / Hipertensión esencial (-0.11 pp) / Otras enfermedades del sistema digestivo (-0.24 pp) |
| Pospandemia (2022–2024) | 1 | 5 | Infarto del miocardio (+2.85 pp) / Sepsis (+0.72 pp) / Enfermedad renal crónica (+0.61 pp) |
| Pospandemia (2022–2024) | 2 | 14 | Diabetes mellitus (+1.16 pp) / Neumonía (+0.80 pp) / Infarto del miocardio (+0.62 pp) |
| Pospandemia (2022–2024) | 3 | 3 | Insuficiencia renal (+0.97 pp) / COVID-19 (-0.19 pp) / Desnutrición proteicocalórica (-0.21 pp) |

### Comparabilidad de perfiles alineados

La alineación de los clusters se hizo por distancia entre centroides estandarizados, no por equivalencia clínica. Las métricas de similitud coseno de la composición y Jaccard del Top 5 se guardan en `comparabilidad_perfiles.csv`. C1: Jaccard Top 5 de 0.25 con pandemia y 0.25 con postpandemia; C2: Jaccard Top 5 de 0.67 con pandemia y 0.25 con postpandemia; C3: Jaccard Top 5 de 0.11 con pandemia y 0.11 con postpandemia. Por ello, la evidencia semántica no justifica conservar nombres interpretativos constantes para C1 y C3; C2 muestra mayor continuidad, aunque su composición tampoco es idéntica.

## Departamentos por cluster

Los conteos muestran los códigos resultantes de cada alineación; C1/C2/C3 anterior y corregido no son correspondencias directas.

| Periodo | Anterior C1/C2/C3 (departamentos) | Corregido C1/C2/C3 (departamentos) |
| --- | --- | --- |
| Prepandemia (2009–2019) | 12 / 7 / 3 | 6 / 12 / 4 |
| Pandemia (2020–2021) | 3 / 5 / 14 | 14 / 5 / 3 |
| Pospandemia (2022–2024) | 3 / 16 / 3 | 5 / 14 / 3 |

## ARI temporal

| Variante | Comparación | ARI anterior | ARI corregido |
| --- | --- | --- | --- |
| Con COVID-19 | Prepandemia (2009–2019) vs. Pandemia (2020–2021) | 0.043918 | 0.032507 |
| Con COVID-19 | Pandemia (2020–2021) vs. Pospandemia (2022–2024) | 0.24493 | 0.212977 |
| Con COVID-19 | Prepandemia (2009–2019) vs. Pospandemia (2022–2024) | 0.236111 | 0.245533 |
| Sin COVID-19 | Prepandemia (2009–2019) vs. Pandemia (2020–2021) | 0.043918 | 0.032507 |
| Sin COVID-19 | Pandemia (2020–2021) vs. Pospandemia (2022–2024) | 0.24493 | 0.212977 |
| Sin COVID-19 | Prepandemia (2009–2019) vs. Pospandemia (2022–2024) | 0.236111 | 0.245533 |

## Acuerdo de las particiones anterior y corregida por período

ARI calculado entre asignaciones de cada período; es invariante a la permutación de etiquetas C.

| Periodo | ARI entre partición anterior y corregida |
| --- | --- |
| Prepandemia (2009–2019) | 0.221667 |
| Pandemia (2020–2021) | 1.0 |
| Pospandemia (2022–2024) | 0.24493 |

## Estabilidad departamental

Anterior: 10/22 estables (45.5%) y 12/22 con cambio (54.5%).  Corregido: 9/22 estables (40.9%) y 13/22 con cambio (59.1%).

## Sensibilidad a COVID-19

ARI con vs. sin COVID-19 por período, anterior: 1.000, 1.000, 1.000; corregido: 1.000, 1.000, 1.000. La versión anterior tuvo COVID-19 en cero en los 22 departamentos durante todos los períodos: True. En la versión corregida hay 22,010 registros en pandemia y 1,994 en postpandemia. La partición k=3 resultó idéntica con y sin COVID-19 (ARI=1.000) en los tres períodos, aunque el Silhouette cambia ligeramente en pandemia y postpandemia. Esto describe estabilidad de la asignación ante esta sensibilidad, no ausencia de información en la característica.

## Principales transiciones

Los flujos siguientes conservan los conteos observados; los códigos C de una versión no son homólogos a los de la otra.

| Anterior (los códigos C no son equivalentes a los nuevos) | Corregido (COVID-19 incluido) |
| --- | --- |
| Pandemia (2020–2021): C3 → Pospandemia (2022–2024): C2 (11 departamentos) | Pandemia (2020–2021): C1 → Pospandemia (2022–2024): C2 (9 departamentos) |
| Prepandemia (2009–2019): C1 → Pandemia (2020–2021): C3 (8 departamentos) | Prepandemia (2009–2019): C2 → Pandemia (2020–2021): C1 (7 departamentos) |
| Pandemia (2020–2021): C2 → Pospandemia (2022–2024): C2 (5 departamentos) | Prepandemia (2009–2019): C2 → Pandemia (2020–2021): C2 (5 departamentos) |
| Prepandemia (2009–2019): C2 → Pandemia (2020–2021): C2 (4 departamentos) | Pandemia (2020–2021): C1 → Pospandemia (2022–2024): C1 (5 departamentos) |

## Cambio en la lectura científica

- La conclusión anterior de estabilidad de perfiles y la interpretación de sus composiciones no debe reutilizarse: ocho características se habían convertido en ceros por comparar dos campos de distinta granularidad.
- La matriz corregida tiene cobertura efectiva del Top 20 y los ARI temporales corregidos siguen siendo bajos (0.033, 0.213 y 0.246 para los tres pares con COVID-19 incluido); describen particiones distintas, no porcentajes de departamentos ni causalidad.
- El tamaño de los clusters prepandémicos pasó de 12/7/3 a 6/12/4 departamentos; los identificadores C no son equivalentes entre soluciones. Las composiciones también cambiaron sustancialmente.
- La inclusión de COVID-19 altera las distancias y el Silhouette, pero no las asignaciones k=3 en esta ejecución. Su efecto debe presentarse como análisis de sensibilidad, no como causa del cambio temporal.
- Las proporciones siguen siendo composición de defunciones registradas, no tasas poblacionales. El modelo permanece exploratorio.

## Validaciones

- Unión V2 por `enfermedad_normalizada`: cardinalidad muchos-a-uno, 1,323,982 filas antes y después, 1,217 categorías mapeadas y cero registros sin correspondencia.
- Tres períodos incluyen los 22 departamentos y suman 1,226,152 registros; denominadores por departamento son el total de defunciones registradas del período.
- Ward, k=3, distancia euclidiana, un StandardScaler común sobre las 66 filas por variante; sin PCA.
- Los flujos de entrada y salida concilian con los tamaños de cluster; no se modificó el Parquet ni el catálogo V2.
- No se ejecutó el rediseño visual, no se renderizó Quarto y no se publicaron cambios.

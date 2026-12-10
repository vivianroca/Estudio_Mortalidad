# Sensibilidad de los perfiles territoriales a la segmentación temporal

## Resumen

La separación interna de los perfiles se mantiene débil (Silhouette A: 0.140–0.171; B: 0.112–0.218), pero la estabilidad temporal no es uniforme. Hay ARI altos y bajos según el par de períodos y la escala usada. Algunos pares anteriores a 2020 ya muestran baja coincidencia; no se concluye que la pandemia haya causado o intensificado los cambios.

## Método y verificaciones

- Se reutilizó `src/analizar_estabilidad_temporal_cluster.py`, incluyendo lectura de `merge_final.parquet`, catálogo generalizado V2 y construcción de perfiles.
- Filtro: residencia en los 22 departamentos, años 2009–2024, mismas 20 causas V2 y denominador de todas las defunciones del departamento dentro de cada corte.
- Método: Ward, distancia euclidiana, tres clusters. Un scaler común por experimento (88 observaciones para A; 286 para B), sin escalar cada corte independientemente.
- Comparabilidad adicional: scaler ajustado sobre las 66 observaciones de los tres períodos originales.
- El cruce V2 contiene 1,323,982 registros y cero filas sin correspondencia. Se concilian los conteos de causa con las matrices departamentales.
- Reproducción original: ARI 1.000 para las asignaciones guardadas y diferencia cero en Silhouette para los tres períodos.
- Los ceros de COVID-19 en ventanas previas a 2020 son ceros observados por ausencia temporal de registros, no pérdida por nomenclatura.
- Para calcular ARI se usaron etiquetas originales. Para mapas, Sankey y pertenencia, las etiquetas se alinearon con asignación húngara frente a la primera partición, maximizando departamentos coincidentes. La tabla de mapeo se guarda en `alineacion_etiquetas.csv`.

## Experimento A

Períodos: P1 2009–2012; P2 2013–2016; P3 2017–2020; P4 2021–2024.

| Par | ARI: scaler del experimento | ARI: scaler original |
|---|---:|---:|
| P1 (2009–2012) vs. P2 (2013–2016) | 0.718 | 0.496 |
| P1 (2009–2012) vs. P3 (2017–2020) | -0.027 | 0.011 |
| P1 (2009–2012) vs. P4 (2021–2024) | 0.209 | 0.209 |
| P2 (2013–2016) vs. P3 (2017–2020) | 0.026 | 0.082 |
| P2 (2013–2016) vs. P4 (2021–2024) | 0.286 | 0.518 |
| P3 (2017–2020) vs. P4 (2021–2024) | 0.235 | 0.252 |

| Período | Silhouette: scaler del experimento | Silhouette: scaler original |
|---|---:|---:|
| P1 (2009–2012) | 0.140 | 0.148 |
| P2 (2013–2016) | 0.160 | 0.158 |
| P3 (2017–2020) | 0.161 | 0.170 |
| P4 (2021–2024) | 0.149 | 0.150 |

## Experimento B

Las 13 ventanas consecutivas comparten tres años; esa superposición puede elevar su ARI.

### ARI entre ventanas consecutivas

| Par | Años compartidos | ARI scaler experimento | ARI scaler original |
|---|---:|---:|---:|
| 2009–2012 → 2010–2013 | 3 | 0.715 | 0.715 |
| 2010–2013 → 2011–2014 | 3 | 0.858 | 0.858 |
| 2011–2014 → 2012–2015 | 3 | 0.726 | 0.742 |
| 2012–2015 → 2013–2016 | 3 | 0.726 | 0.384 |
| 2013–2016 → 2014–2017 | 3 | 0.182 | 0.130 |
| 2014–2017 → 2015–2018 | 3 | 1.000 | 1.000 |
| 2015–2018 → 2016–2019 | 3 | 0.187 | 0.393 |
| 2016–2019 → 2017–2020 | 3 | 0.844 | 0.475 |
| 2017–2020 → 2018–2021 | 3 | 0.219 | 0.712 |
| 2018–2021 → 2019–2022 | 3 | 0.147 | 0.868 |
| 2019–2022 → 2020–2023 | 3 | 0.828 | 0.251 |
| 2020–2023 → 2021–2024 | 3 | 0.743 | 0.564 |

### ARI entre ventanas separadas por cuatro años

| Par | ARI scaler experimento | ARI scaler original |
|---|---:|---:|
| 2009–2012 vs. 2013–2016 | 0.718 | 0.496 |
| 2010–2013 vs. 2014–2017 | 0.147 | 0.147 |
| 2011–2014 vs. 2015–2018 | 0.182 | 0.182 |
| 2012–2015 vs. 2016–2019 | 0.124 | 0.086 |
| 2013–2016 vs. 2017–2020 | 0.026 | 0.082 |
| 2014–2017 vs. 2018–2021 | 0.445 | 0.090 |
| 2015–2018 vs. 2019–2022 | 0.227 | 0.132 |
| 2016–2019 vs. 2020–2023 | 0.167 | 0.119 |
| 2017–2020 vs. 2021–2024 | 0.235 | 0.252 |

### Silhouette por ventana

| Ventana | Scaler experimento | Scaler original |
|---|---:|---:|
| 2009–2012 | 0.136 | 0.148 |
| 2010–2013 | 0.143 | 0.146 |
| 2011–2014 | 0.151 | 0.151 |
| 2012–2015 | 0.175 | 0.176 |
| 2013–2016 | 0.160 | 0.158 |
| 2014–2017 | 0.197 | 0.208 |
| 2015–2018 | 0.209 | 0.218 |
| 2016–2019 | 0.146 | 0.133 |
| 2017–2020 | 0.159 | 0.170 |
| 2018–2021 | 0.112 | 0.146 |
| 2019–2022 | 0.145 | 0.149 |
| 2020–2023 | 0.152 | 0.151 |
| 2021–2024 | 0.154 | 0.150 |

### Lectura

- En pares consecutivos, las medias descriptivas son Escalador ajustado en cada experimento: pre-2020 0.628 y ventanas que incorporan 2020/21 0.556; Escalador original (66 observaciones): pre-2020 0.603 y ventanas que incorporan 2020/21 0.574.
- En pares no superpuestos separados por cuatro años, las medias son Escalador ajustado en cada experimento: comparaciones previas a 2020 0.293 y comparaciones que incorporan 2020+ 0.201; Escalador original (66 observaciones): comparaciones previas a 2020 0.228 y comparaciones que incorporan 2020+ 0.186.
- Departamentos con el mismo cluster visual alineado en todas las 13 ventanas: El Progreso, Jutiapa, Zacapa.
- Silhouette sigue siendo bajo y consistente en orden de magnitud: Escalador ajustado en cada experimento media 0.157, rango 0.112–0.209; Escalador original (66 observaciones) media 0.162, rango 0.133–0.218.
- Los resultados varían por límites temporales y escalador. No hay una caída uniforme del ARI ni evidencia de causalidad pandémica. La conclusión más prudente es que los perfiles son exploratorios y su pertenencia departamental depende del intervalo comparado.

## Archivos principales

- `asignaciones_departamentales.csv`: etiqueta original y etiqueta alineada por corte.
- `alineacion_etiquetas.csv`: mapeo reproducible de cluster original a alineado.
- `transiciones_departamentales.csv`: conteos C1–C3 entre ventanas adyacentes.
- `composicion_clusters.csv`: promedios departamentales de las 20 proporciones por cluster.
- `ari_comparaciones.csv` y `matrices_ari/`: matrices y pares ARI.
- `silhouette.csv`, `auditoria_caracteristicas.csv`, `auditoria_escaladores.csv`.
- `figuras/`: SVG editables y PNG a 300 DPI.
- `auditoria_metodologica.json`: fuente, cobertura, especificaciones y reproducción base.

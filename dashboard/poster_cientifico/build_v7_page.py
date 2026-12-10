#!/usr/bin/env python3
"""Build the editable V7 HTML poster using HTML text and independent SVG figures."""
from __future__ import annotations

import html
import re
from pathlib import Path

POSTER = Path(__file__).resolve().parent
OUT = POSTER / "index.html"
PERIODS = [
    ("prepandemia", "Prepandemia", "2009–2019", [
        ("C1", "Metabólico-renal", 6, "27.3%"),
        ("C2", "Cardiovascular", 12, "54.5%"),
        ("C3", "Infeccioso-nutricional", 4, "18.2%"),
    ], (6, 12, 4)),
    ("pandemia", "Pandemia", "2020–2021", [
        ("C1", "Metabólico-infeccioso", 14, "63.6%"),
        ("C2", "Cardiovascular", 5, "22.7%"),
        ("C3", "Renal-hipertensivo", 3, "13.6%"),
    ], (14, 5, 3)),
    ("pospandemia", "Pospandemia", "2022–2024", [
        ("C1", "Cardiorrenal-infeccioso", 5, "22.7%"),
        ("C2", "Metabólico-cardiorrespiratorio", 14, "63.6%"),
        ("C3", "Renal-infeccioso", 3, "13.6%"),
    ], (5, 14, 3)),
]
COLORS = ["#E8F1F0", "#BCD2D2", "#8CB3B3", "#508989", "#1B6B6B"]


def e(text: str) -> str:
    return html.escape(text, quote=True)


def interp(value: float, vmax: float = 1.0) -> str:
    t = min(1.0, max(0.0, value / vmax)) * (len(COLORS) - 1)
    lo = min(int(t), len(COLORS) - 2)
    u = t - lo
    a = [int(COLORS[lo][i:i+2], 16) for i in (1, 3, 5)]
    b = [int(COLORS[lo + 1][i:i+2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + u * (y - x)):02X}" for x, y in zip(a, b))


def map_cards() -> str:
    pieces = []
    for slug, period, years, profiles, counts in PERIODS:
        segments = "".join(
            f'<span class="distribution-segment" data-cluster="{c}" style="flex:{n}" aria-label="{c}: {n} departamentos"></span>'
            for c, n in zip(("C1", "C2", "C3"), counts)
        )
        legends = "".join(
            f'<li class="map-profile" data-cluster="{cluster}">'
            f'<span class="profile-marker" aria-hidden="true"></span>'
            f'<span class="profile-copy"><span class="profile-name"><span class="profile-id">{cluster}</span> · {e(name)}</span>'
            f'<span class="profile-count">{count} departamentos · {pct}</span></span></li>'
            for cluster, name, count, pct in profiles
        )
        pieces.append(f'''<article class="card map-card" aria-label="Mapa de {period}">
  <h2 class="section-title period-title"><span>{period}</span><span class="period-years">{years}</span></h2>
  <div class="map-layout">
   <div class="distribution-vertical" aria-label="Distribución de los 22 departamentos">{segments}</div>
   <img class="map-image" src="assets/v7/mapa_{slug}.svg?v=poster-v7" alt="Mapa departamental de Guatemala durante {period.lower()}, con asignaciones por cluster"/>
   <ul class="map-legend" aria-label="Perfiles de {period}">{legends}</ul>
  </div>
 </article>''')
    return "\n".join(pieces)


def inline_svg(filename: str, label: str) -> str:
    source = (POSTER / "assets" / "v7" / filename).read_text(encoding="utf-8")
    source = re.sub(r"<defs><style>.*?</style></defs>", "", source, count=1, flags=re.DOTALL)
    source = source.replace("<svg ", f'<svg role="img" aria-label="{e(label)}" style="font-family: Source Sans 3, sans-serif" ', 1)
    return source


def main() -> None:
    rows = map_cards()
    sankey_svg = inline_svg("sankey_transiciones.svg", "Diagrama Sankey de las transiciones entre los tres períodos")
    heatmap_svg = inline_svg("heatmap_composicion.svg", "Heatmap de diez enfermedades en los nueve perfiles de los tres períodos")
    ari_styles = {"0.033": interp(.033), "0.246": interp(.246), "0.213": interp(.213)}
    page = f'''<!doctype html>
<html lang="es" data-version="poster-v7">
<head>
 <meta charset="utf-8">
 <meta name="viewport" content="width=device-width, initial-scale=1">
 <meta name="description" content="Póster científico preliminar sobre perfiles territoriales de mortalidad en Guatemala, 2009–2024.">
 <title>Perfiles territoriales de mortalidad en Guatemala, 2009–2024 | Póster V7</title>
 <link rel="preload" href="assets/SourceSans3-VF.ttf?v=poster-v7" as="font" type="font/ttf" crossorigin>
 <link rel="stylesheet" href="styles.css?v=poster-v7">
</head>
<body>
<nav class="viewer-controls" aria-label="Controles de visualización del póster">
 <button id="fit-view" type="button">Ajustar a pantalla</button>
 <button id="zoom-out" type="button" aria-label="Disminuir zoom">−</button>
 <output id="zoom-label" aria-live="polite">100%</output>
 <button id="zoom-in" type="button" aria-label="Aumentar zoom">+</button>
 <button id="zoom-reset" type="button">100%</button>
</nav>
<main class="poster-frame" id="poster-frame" aria-label="Póster científico; utilice los controles de zoom o desplácese">
 <div class="poster-stage" id="poster-stage">
  <article class="poster" id="poster" data-width-in="48" data-height-in="36" data-version="poster-v7" aria-label="Póster científico preliminar V7, 48 por 36 pulgadas">
   <header class="poster-header">
    <div class="logo-window" aria-hidden="true"><img class="institution-logo" src="assets/logo_universidad_galileo.png?v=poster-v7" alt=""></div>
    <div class="header-copy">
     <p class="program">Postgrado en Análisis y Predicción de Datos</p>
     <h1 id="poster-title">Perfiles territoriales de mortalidad y su estabilidad temporal en Guatemala, 2009–2024</h1>
     <div class="authors" aria-label="Autores">
      <div class="author-names"><span>Vivian Roca</span><i></i><span>Carmen Mena</span><i></i><span>Geovanny Mendoza</span></div>
      <div class="author-emails"><a href="mailto:vivian.roca@galileo.edu">vivian.roca@galileo.edu</a><i></i><a href="mailto:carmen.mena@galileo.edu">carmen.mena@galileo.edu</a><i></i><a href="mailto:geovanny.mendoza@galileo.edu">geovanny.mendoza@galileo.edu</a></div>
     </div>
    </div>
   </header>
   <p class="central-message">Los agrupamientos territoriales de mortalidad en Guatemala presentan baja estabilidad temporal.</p>
   <section class="poster-main" aria-label="Contenido del póster en tres columnas">
    <div class="column column-left">
     <article class="card intro-card">
      <h2 class="section-title">Introducción y problema</h2>
      <p>Analizar los departamentos de Guatemala como unidades homogéneas puede ocultar diferencias territoriales en las causas de mortalidad y en la calidad de su certificación. La evidencia local revisada se ha centrado principalmente en causas aisladas, dejando espacio para investigar perfiles multicausales de mortalidad y su estabilidad ante crisis sanitarias.</p>
      <p class="citation">(Flores Villatoro, 2024; Cerón, 2023)</p>
     </article>
     <article class="card question-card">
      <section><h2 class="section-title">Pregunta de investigación</h2>
       <p class="question">¿Qué perfiles de mortalidad, según la composición de las causas de defunción, caracterizan a los departamentos de Guatemala durante el período 2009–2024, y qué tan estables son estos agrupamientos territoriales a lo largo de las fases prepandémica, pandémica y pospandémica?</p></section>
      <section><h2 class="section-title">Objetivo general</h2>
       <p>Identificar y caracterizar los perfiles territoriales de mortalidad de los departamentos de Guatemala mediante técnicas de agrupamiento no supervisado, y evaluar su estabilidad temporal entre las fases prepandémica, pandémica y pospandémica durante el período 2009–2024.</p></section>
     </article>
     <article class="card data-card">
      <h2 class="section-title">Datos y metodología</h2>
      <div class="data-counts" aria-label="Universos de análisis">
       <div><strong>1,323,982</strong><span>Defunciones registradas en el consolidado general</span></div>
       <div><strong>1,226,152</strong><span>Registros de residentes en los 22 departamentos (universo territorial)</span></div>
      </div>
      <p class="coverage">22 departamentos · 16 años · 2009–2024</p>
      <p class="note">Microdatos de estadísticas vitales del INE. Para el análisis territorial se excluyeron residencia extranjera y desconocida; el año corresponde al registro.</p>
      <ol class="method-flow" aria-label="Flujo metodológico">
       <li>Microdatos de defunciones del INE</li><li>Integración y depuración</li><li>Normalización de causas con catálogo CIE-10 V2</li><li>Proporciones departamentales de 20 causas</li><li>Clustering jerárquico Ward, k = 3</li><li>Comparación temporal mediante ARI</li>
      </ol>
      <p class="note">El cruce V2 conserva el vínculo con códigos y descripciones CIE-10 originales. Se aplicó una escala común a las 66 observaciones departamento–período y se ajustó Ward por separado en cada período. Las medidas son proporciones de defunciones registradas, no tasas poblacionales.</p>
      <div class="period-list" aria-label="Períodos de análisis"><span>Prepandemia <b>2009–2019</b></span><span>Pandemia <b>2020–2021</b></span><span>Pospandemia <b>2022–2024</b></span></div>
     </article>
     <article class="card validation-card">
      <h2 class="section-title">Validación y sensibilidad</h2>
      <p>Al excluir COVID-19 como característica del modelo, los agrupamientos se mantuvieron sin cambios dentro de cada período (<strong>ARI = 1.000</strong>). Esto no implica que COVID-19 no haya tenido impacto sobre la mortalidad.</p>
     </article>
     <article class="card discussion-card">
      <h2 class="section-title">Discusión y limitaciones</h2>
      <ul><li>La configuración territorial de los perfiles varía entre períodos.</li><li>La calidad y cobertura del registro pueden influir en los patrones observados.</li><li>Se analizaron proporciones de defunciones registradas, sin denominadores poblacionales ni ajuste o estandarización por edad.</li><li>El análisis exploratorio no permite atribuir causalidad a la pandemia ni inferir riesgo poblacional.</li></ul>
     </article>
    </div>
    <div class="column column-center" aria-label="Mapas temporales">
     {rows}
     <article class="map-finding card">
      <strong>59.1%</strong><span>13 de 22 departamentos cambiaron de agrupamiento al menos una vez.</span>
      <p>Los identificadores C1–C3 están alineados entre períodos para comparar la pertenencia territorial; la composición epidemiológica de los perfiles puede variar.</p>
     </article>
    </div>
    <div class="column column-right">
     <article class="card sankey-card">
      <h2 class="section-title">Transición territorial entre perfiles de mortalidad</h2>
      <div class="sankey-figure">{sankey_svg}</div>
      <p class="figure-note">Los bloques muestran cuántos departamentos pertenecen a cada perfil. El grosor de los flujos representa cuántos permanecen o cambian de agrupamiento.</p>
     </article>
     <article class="card heatmap-card">
      <h2 class="section-title">Composición de los perfiles de mortalidad</h2>
      <div class="heatmap-figure">{heatmap_svg}</div>
      <p class="figure-note">Cada celda representa el promedio de los porcentajes departamentales de defunciones atribuidas a una causa dentro del perfil. Una mayor intensidad de color indica una mayor participación. Los porcentajes se muestran redondeados.</p>
     </article>
     <div class="metrics-row">
      <article class="card ari-card">
       <h2 class="section-title">Estabilidad temporal de los agrupamientos</h2>
       <p class="metric-intro">El ARI compara la similitud de los agrupamientos departamentales entre períodos. Valores cercanos a 0 indican un acuerdo similar al esperado por azar; los cercanos a 1 indican agrupamientos iguales.</p>
       <table class="ari-matrix" aria-label="Comparaciones del ARI entre períodos">
        <thead><tr><th></th><th>Prepandemia</th><th>Pandemia</th></tr></thead>
        <tbody>
         <tr><th>Pandemia</th><td style="background:{ari_styles['0.033']}">0.033</td><td class="empty"></td></tr>
         <tr><th>Pospandemia</th><td style="background:{ari_styles['0.246']}">0.246</td><td style="background:{ari_styles['0.213']}">0.213</td></tr>
        </tbody>
       </table>
       <p class="ari-conclusion">La mayor diferencia entre los agrupamientos ocurrió entre la prepandemia y la pandemia.</p>
      </article>
      <article class="card silhouette-card">
       <h2 class="section-title">¿Qué tan diferenciados están los perfiles?</h2>
       <p class="metric-subtitle">Coeficiente de Silhouette</p>
       <div class="silhouette-values"><div><span>Prepandemia</span><strong>0.153</strong></div><div><span>Pandemia</span><strong>0.132</strong></div><div><span>Pospandemia</span><strong>0.155</strong></div></div>
       <div class="silhouette-scale" aria-label="Escala interpretativa de menos uno a uno"><div class="scale-line"><i class="zero-tick"></i><i class="observed-range"></i></div><div class="scale-numbers"><span>−1</span><span>0</span><span>1</span></div><div class="scale-meaning"><span>Asignaciones poco adecuadas</span><span>Grupos poco diferenciados</span><span>Grupos bien diferenciados</span></div></div>
       <p>Los departamentos de distintos grupos pueden presentar composiciones de causas de muerte similares. Los valores cercanos a cero indican que los perfiles no están claramente separados y deben interpretarse como patrones exploratorios.</p>
      </article>
     </div>
     <article class="card conclusions-card">
      <h2 class="section-title">Conclusiones</h2>
      <ol><li>Se identificaron perfiles departamentales según la composición de causas, aunque con separación limitada.</li><li><strong>13 de 22 departamentos (59.1%)</strong> cambiaron de agrupamiento al menos una vez.</li><li>La mayor diferencia entre particiones ocurrió entre prepandemia y pandemia (ARI = 0.033).</li><li>El enfoque multicausal complementa el análisis territorial de causas individuales.</li></ol>
     </article>
    </div>
   </section>
   <footer class="poster-footer">
    <section class="card references-card"><h2 class="section-title">Fuentes y referencias</h2>
     <div class="reference-grid">
      <p><strong>Datos:</strong> Instituto Nacional de Estadística de Guatemala. Estadísticas vitales, defunciones (2009–2024). <a href="https://www.ine.gob.gt/" target="_blank" rel="noreferrer">ine.gob.gt</a>.</p>
      <p>Flores Villatoro, A. L. (2024). <em>Análisis de las tendencias en la mortalidad por enfermedades crónicas no transmisibles en Guatemala.</em> USAC. <a href="http://www.repositorio.usac.edu.gt/id/eprint/19082/" target="_blank" rel="noreferrer">Repositorio</a>.</p>
      <p>Cerón, A. (2023). Environmental and social factors associated with high chronic kidney disease mortality rates in municipalities of Guatemala. <em>IJERPH, 20</em>(8), 5532. <a href="https://doi.org/10.3390/ijerph20085532" target="_blank" rel="noreferrer">doi:10.3390/ijerph20085532</a>.</p>
      <p>Menezes de Araújo, P., Gormley, I. C., &amp; Murphy, T. B. (2026). Clustering all-cause mortality data: A review. <em>International Statistical Review.</em> <a href="https://doi.org/10.1111/insr.70065" target="_blank" rel="noreferrer">doi:10.1111/insr.70065</a>.</p>
     </div>
    </section>
    <section class="card access-card"><h2 class="section-title">Proyecto reproducible</h2>
     <div class="qr-grid">
      <a class="qr-link" href="https://github.com/vivianroca/Estudio_Mortalidad" target="_blank" rel="noreferrer"><img src="assets/qr_repo.svg?v=poster-v7" alt="Código QR al repositorio"><span>Repositorio del proyecto</span><small>Código y documentación</small></a>
      <a class="qr-link" href="https://vivianroca.github.io/Estudio_Mortalidad/dashboard/poster_cientifico/index.html" target="_blank" rel="noreferrer"><img src="assets/qr_poster.svg?v=poster-v7" alt="Código QR al póster digital"><span>Póster digital</span><small>Consulta en línea</small></a>
     </div>
    </section>
   </footer>
  </article>
 </div>
</main>
<script defer src="assets/viewer_poster_v7.js?v=poster-v7"></script>
</body>
</html>
'''
    OUT.write_text(page, encoding="utf-8")
    print(f"HTML V7 generado: {OUT}")


if __name__ == "__main__":
    main()

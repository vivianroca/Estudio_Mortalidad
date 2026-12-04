#!/usr/bin/env python3
"""Assemble the local V6 poster into its specified four-zone composition."""
from __future__ import annotations

from pathlib import Path
from bs4 import BeautifulSoup

POSTER = Path(__file__).resolve().parent
source = POSTER / "versiones/v6_antes_nueva_distribucion/index.html"
path = POSTER / "index.html"
soup = BeautifulSoup(source.read_text(encoding="utf-8"), "html.parser")
root = soup.html
root["data-version"] = "poster-v6-r1"
soup.title.string = "Perfiles territoriales de mortalidad en Guatemala, 2009–2024 | Póster preliminar V6"
soup.select_one('link[rel="stylesheet"]')["href"] = "styles.css?v=poster-v6-r1"
soup.select_one('link[rel="preload"][as="font"]')["href"] = "assets/SourceSans3-VF.ttf?v=poster-v6-r1"
soup.select_one("script[src]")["src"] = "assets/viewer_poster_v6.js?v=poster-v6-r1"

poster = soup.select_one("#poster")
poster["data-version"] = "poster-v6-r1"
poster["aria-label"] = "Póster científico preliminar V6, formato horizontal de 48 por 36 pulgadas"
soup.select_one(".poster-header")["class"] = ["poster-header"]
soup.select_one(".poster-header img")["src"] = "assets/logo_universidad_galileo.png?v=poster-v6-r1"
soup.select_one(".central-message")["class"] = ["central-message"]

old = soup.select_one(".poster-main")
cards = {cls: old.select_one("." + cls) for cls in (
    "context-card", "data-card", "validation-card", "maps-card", "heatmap-card",
    "sankey-card", "metrics-card", "discussion-card", "conclusions-card",
)}
if any(v is None for v in cards.values()):
    raise ValueError("Falta una sección aprobada para la cuadrícula V6.")

context = cards["context-card"].extract()
data = cards["data-card"].extract()
validation = cards["validation-card"].extract()
maps = cards["maps-card"].extract()
heatmap = cards["heatmap-card"].extract()
sankey = cards["sankey-card"].extract()
metrics = cards["metrics-card"].extract()
discussion = cards["discussion-card"].extract()
conclusions = cards["conclusions-card"].extract()

# Remove a duplicated list item from the source markup while retaining its wording.
method_items = data.select(".method-flow li")
if len(method_items) == 6 and method_items[0].get_text(" ", strip=True).count("Microdatos de defunciones del INE") > 1:
    method_items[0].string = "Microdatos de defunciones del INE"

# Rebuild the three map panels with individual SVG geometry and HTML legends.
maps.select_one("img").decompose()
maps.select_one(".map-finding").decompose()
maps.select_one("figcaption").decompose()
maps["class"] = ["card", "maps-card"]
map_fig = maps.select_one("figure")
map_fig["class"] = ["visual", "visual-maps"]
periods = [
    ("Prepandemia", "2009–2019", "prepandemia", [
        ("C1", "Metabólico-renal", 6, "27.3%"),
        ("C2", "Cardiovascular", 12, "54.5%"),
        ("C3", "Infeccioso-nutricional", 4, "18.2%"),
    ]),
    ("Pandemia", "2020–2021", "pandemia", [
        ("C1", "Metabólico-infeccioso", 14, "63.6%"),
        ("C2", "Cardiovascular", 5, "22.7%"),
        ("C3", "Renal-hipertensivo", 3, "13.6%"),
    ]),
    ("Pospandemia", "2022–2024", "pospandemia", [
        ("C1", "Cardiorrenal-infeccioso", 5, "22.7%"),
        ("C2", "Metabólico-cardiorrespiratorio", 14, "63.6%"),
        ("C3", "Renal-infeccioso", 3, "13.6%"),
    ]),
]
for period, years, slug, profiles in periods:
    panel = soup.new_tag("section", attrs={"class": "map-period", "aria-label": f"{period} {years}"})
    heading = soup.new_tag("h3", attrs={"class": "period-heading"})
    heading.append(period)
    year = soup.new_tag("span", attrs={"class": "period-years"})
    year.string = years
    heading.append(year)
    panel.append(heading)
    body = soup.new_tag("div", attrs={"class": "map-period-body"})
    image = soup.new_tag("img", attrs={
        "src": f"assets/v6/mapa_{slug}.svg?v=poster-v6-r1",
        "alt": f"Mapa departamental de Guatemala, período {period.lower()}, asignado por perfil de mortalidad",
    })
    body.append(image)
    legend = soup.new_tag("ul", attrs={"class": "map-legend", "aria-label": f"Perfiles de {period}"})
    for cluster, name, n, pct in profiles:
        item = soup.new_tag("li", attrs={"class": "map-profile", "data-cluster": cluster})
        marker = soup.new_tag("span", attrs={"class": "profile-marker", "aria-hidden": "true"})
        item.append(marker)
        text = soup.new_tag("span", attrs={"class": "profile-copy"})
        name_node = soup.new_tag("span", attrs={"class": "profile-name"})
        code_node = soup.new_tag("span", attrs={"class": "profile-id"})
        code_node.string = cluster
        name_node.append(code_node)
        name_node.append(" · ")
        name_node.append(name)
        count_node = soup.new_tag("span", attrs={"class": "profile-count"})
        count_node.string = f"{n} departamentos · {pct}"
        text.extend((name_node, count_node))
        item.append(text)
        legend.append(item)
    body.append(legend)
    panel.append(body)
    # Distribution bar uses the same real cluster counts as the legend.
    bar = soup.new_tag("div", attrs={"class": "distribution-bar", "aria-label": "Distribución de los 22 departamentos"})
    for cluster, name, n, pct in profiles:
        segment = soup.new_tag("span", attrs={"class": "distribution-segment", "data-cluster": cluster,
                                               "style": f"width:{n/22*100:.4f}%"})
        segment["aria-label"] = f"{cluster}: {n} departamentos, {pct}"
        bar.append(segment)
    panel.append(bar)
    map_fig.append(panel)

finding = soup.new_tag("div", attrs={"class": "map-finding"})
number = soup.new_tag("strong"); number.string = "59.1%"
finding.append(number)
copy = soup.new_tag("span")
copy.string = "13 de 22 departamentos cambiaron de agrupamiento al menos una vez."
finding.append(copy)
map_fig.append(finding)
map_note = soup.new_tag("figcaption")
map_note.string = "Los identificadores C1–C3 están alineados entre períodos para comparar la pertenencia territorial; su composición epidemiológica puede variar."
map_fig.append(map_note)

# Use the new color ramp while preserving each original ARI value and its fixed 0–1 domain.
ari_section = metrics.select_one(".ari-section").extract()
silhouette_section = metrics.select_one(".silhouette-section").extract()
metrics.decompose()
ari_card = soup.new_tag("div", attrs={"class": "card ari-card"})
ari_card.append(ari_section)
ari_cells = ari_card.select("td:not(.empty)")
ari_ramp = [(244,244,244),(188,210,210),(140,179,179),(80,137,137),(27,107,107)]
for cell in ari_cells:
    value = float(cell.get_text(strip=True))
    pos = min(1.0, max(0.0, value)) * 4
    lo = min(int(pos), 3); frac = pos - lo
    rgb = [round(a + (b-a)*frac) for a,b in zip(ari_ramp[lo], ari_ramp[lo+1])]
    cell["style"] = "background-color: rgb(" + ",".join(map(str,rgb)) + ");"
    cell["data-domain"] = "0–1"
silhouette_card = soup.new_tag("div", attrs={"class": "card silhouette-card"})
silhouette_card.append(silhouette_section)
metrics_row = soup.new_tag("div", attrs={"class": "metrics-row"})
metrics_row.extend((ari_card, silhouette_card))

# Compose the three required main columns.
main = soup.new_tag("section", attrs={"class": "poster-main", "aria-label": "Contenido del póster en tres columnas"})
left = soup.new_tag("div", attrs={"class": "column column-left"})
left.extend((context, data, validation))
center = soup.new_tag("div", attrs={"class": "column column-center"})
center.append(maps)
right = soup.new_tag("div", attrs={"class": "column column-right"})
for key, card in (("sankey-card", sankey), ("heatmap-card", heatmap)):
    card["class"] = ["card", key]
    img = card.select_one("img")
    img["src"] = "assets/v6/sankey_transiciones.svg?v=poster-v6-r1" if key == "sankey-card" else "assets/v6/heatmap_composicion.svg?v=poster-v6-r1"
    right.append(card)
right.append(metrics_row)
main.extend((left, center, right))

# Discussion, conclusions and both existing QR codes form the independent lower band.
bottom = soup.new_tag("section", attrs={"class": "bottom-band", "aria-label": "Discusión, conclusiones y proyecto reproducible"})
discussion["class"] = ["card", "bottom-card", "discussion-card"]
conclusions["class"] = ["card", "bottom-card", "conclusions-card"]
qr_card = soup.new_tag("div", attrs={"class": "card bottom-card access-card"})
qr_section = soup.new_tag("section", attrs={"class": "section access-links"})
qr_title = soup.new_tag("h2", attrs={"class": "section-title"}); qr_title.string = "Proyecto reproducible"
qr_section.append(qr_title)
qr_grid = soup.new_tag("div", attrs={"class": "qr-grid"})
for href, image_src, alt, title, detail in (
    ("https://github.com/vivianroca/Estudio_Mortalidad", "assets/qr_repo.svg?v=poster-v6-r1", "Código QR del repositorio", "Repositorio del proyecto", "Código y documentación"),
    ("https://vivianroca.github.io/Estudio_Mortalidad/dashboard/poster_cientifico/index.html", "assets/qr_poster.svg?v=poster-v6-r1", "Código QR del póster digital", "Póster digital", "Consulta en línea"),
):
    a = soup.new_tag("a", attrs={"class":"qr-link", "href":href, "target":"_blank", "rel":"noreferrer"})
    img = soup.new_tag("img", attrs={"src":image_src, "alt":alt})
    label = soup.new_tag("span"); label.string = title
    sub = soup.new_tag("small"); sub.string = detail
    a.extend((img,label,sub)); qr_grid.append(a)
qr_section.append(qr_grid); qr_card.append(qr_section)
bottom.extend((discussion, conclusions, qr_card))

# Keep the bibliography as a full-width footer; QR codes are no longer in the footer.
footer = soup.select_one(".poster-footer")
refs = footer.select_one(".references").extract()
footer.replace_with(refs)
refs["class"] = ["poster-footer", "references-card", "card"]
for img in refs.select("img"):
    img["src"] = img["src"].replace("poster-v5", "poster-v6-r1")

# Replace the old three-column body, keeping the header and its approved text.
old_main = poster.select_one(".poster-main")
old_main.replace_with(main)
main.insert_after(bottom)
bottom.insert_after(refs)

# The poster's fixed canvas and accessible controls remain unchanged.
path.write_text("<!doctype html>\n" + soup.html.prettify(formatter="html"), encoding="utf-8")
print("Póster V6 remaquetado en tres columnas y franja inferior independiente.")

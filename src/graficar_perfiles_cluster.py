"""Regenera solo la figura de perfiles a partir de los resultados ya calculados.

No ajusta modelos ni modifica métricas o asignaciones.
"""

from pathlib import Path
import textwrap

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/clustering"
FIG = OUT / "figuras"
REFERENCE = "top20|covid_in|pca_no|Ward|k3"
EXPECTED_CLUSTERS = [1, 2, 3]
COLORS = {1: "#1f77b4", 2: "#ff7f0e", 3: "#2ca02c"}
GENERAL_COLOR = "#8b95a5"


def load_profiles() -> pd.DataFrame:
    path = OUT / "top5_causas_distintivas_por_cluster.csv"
    df = pd.read_csv(path, encoding="utf-8-sig")
    selected = df.loc[df["experimento"].eq(REFERENCE)].copy()
    if selected.empty:
        raise ValueError(f"No hay filas del experimento de referencia: {REFERENCE}")

    numeric = ["cluster", "media_cluster", "media_departamentos", "diferencia_vs_promedio_departamental"]
    for column in numeric:
        selected[column] = pd.to_numeric(selected[column], errors="coerce")
    selected["cluster"] = selected["cluster"].astype("Int64")

    if selected[numeric].isna().any().any():
        raise ValueError("El subconjunto de referencia contiene identificadores o medidas no numéricas/nulas.")
    if not np.isfinite(selected[["media_cluster", "media_departamentos", "diferencia_vs_promedio_departamental"]].to_numpy()).all():
        raise ValueError("El subconjunto contiene medidas infinitas.")
    if selected["feature"].isna().any() or selected["feature"].astype(str).str.strip().eq("").any():
        raise ValueError("Hay etiquetas de enfermedad vacías.")
    if sorted(selected["cluster"].astype(int).unique()) != EXPECTED_CLUSTERS:
        raise ValueError(f"Se esperaban clusters {EXPECTED_CLUSTERS}; se recibieron {sorted(selected.cluster.unique())}.")
    counts = selected.groupby("cluster")["feature"].agg(["size", "nunique"])
    if not counts["size"].eq(5).all() or not counts["nunique"].eq(5).all():
        raise ValueError(f"Se esperaban cinco enfermedades únicas por cluster; recibido:\n{counts}")
    if (selected[["media_cluster", "media_departamentos"]] < 0).any().any():
        raise ValueError("Las proporciones no pueden ser negativas.")
    return selected


def plot_profiles(df: pd.DataFrame) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, axes = plt.subplots(1, 3, figsize=(19, 9), sharex=True, sharey=False)
    max_value = float(df[["media_cluster", "media_departamentos"]].to_numpy().max() * 100)
    x_max = max_value * 1.18
    bar_height = 0.34

    for cluster, ax in zip(EXPECTED_CLUSTERS, axes):
        part = df.loc[df["cluster"].eq(cluster)].sort_values(
            "diferencia_vs_promedio_departamental", ascending=True
        ).copy()
        labels = [
            textwrap.fill(str(value).removeprefix("causa__"), width=31, break_long_words=False)
            for value in part["feature"]
        ]
        y = np.arange(len(part))
        cluster_pct = part["media_cluster"].to_numpy(dtype=float) * 100
        overall_pct = part["media_departamentos"].to_numpy(dtype=float) * 100

        ax.barh(y + bar_height / 2, overall_pct, height=bar_height,
                color=GENERAL_COLOR, label="Promedio departamental general")
        ax.barh(y - bar_height / 2, cluster_pct, height=bar_height,
                color=COLORS[cluster], label=f"Promedio del cluster {cluster}")
        ax.set_yticks(y, labels=labels)
        ax.tick_params(axis="y", labelsize=9, pad=7)
        ax.set_title(f"Cluster {cluster} · {int(part['departamentos_cluster'].iloc[0])} departamentos",
                     fontsize=12, fontweight="bold", pad=14)
        ax.set_xlim(0, x_max)
        ax.grid(axis="x", color="#d8dee8", linewidth=.8, alpha=.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda value, _: f"{value:.0f}%"))

    fig.suptitle("Cinco enfermedades más distintivas por cluster",
                 fontsize=17, fontweight="bold", y=.98)
    fig.supxlabel("Proporción promedio de defunciones registradas (%)", fontsize=11, y=.04)
    legend_items = [
        Patch(facecolor=COLORS[c], label=f"Promedio del cluster {c}") for c in EXPECTED_CLUSTERS
    ] + [Patch(facecolor=GENERAL_COLOR, label="Promedio departamental general")]
    fig.legend(handles=legend_items, loc="lower center", bbox_to_anchor=(.5, .075),
               ncol=4, frameon=False, fontsize=10)
    fig.subplots_adjust(left=.17, right=.99, top=.90, bottom=.22, wspace=.48)

    FIG.mkdir(parents=True, exist_ok=True)
    stem = "perfil_enfermedades_clusters_ward_top20_k3"
    svg_path = FIG / f"{stem}.svg"
    fig.savefig(svg_path, bbox_inches="tight")
    svg_path.write_text("\n".join(line.rstrip() for line in svg_path.read_text(encoding="utf-8").splitlines()) + "\n",
                        encoding="utf-8")
    fig.savefig(FIG / f"{stem}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    data = load_profiles()
    print("Filas del experimento de referencia:", len(data))
    print("Filas por cluster:", data.groupby("cluster").size().to_dict())
    print("Valores nulos:", int(data.isna().sum().sum()))
    print("Tipos numéricos:", data[["cluster", "media_cluster", "media_departamentos", "diferencia_vs_promedio_departamental"]].dtypes.astype(str).to_dict())
    plot_profiles(data)
    print(f"Figura exportada en SVG y PNG (300 DPI): {FIG / 'perfil_enfermedades_clusters_ward_top20_k3'}")

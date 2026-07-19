"""Paper figures. One function per figure, fixed output filenames.

Colors follow the repo's validated palette (dataviz method): categorical
slots blue/green/magenta (all-pairs CVD-validated on white), sequential =
single blue ramp. Text wears ink tokens, never series colors.
"""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from bdi import ROOT, load_config
from bdi.cluster import PILLARS, run

FIGURES = ROOT / "figures"

INK = "#0b0b0b"
INK2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"
# Fixed color-per-entity mapping (never by label index).
CLUSTER_COLORS = {
    "Shallow systems": "#2a78d6",
    "Broad but fragile": "#e87ba4",
    "Deep & stable, narrow access": "#008300",
}
FALLBACK_COLORS = ["#2a78d6", "#008300", "#e87ba4", "#eda100"]
SEQ_BLUES = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.size": 9,
        "axes.edgecolor": BASELINE,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "svg.hashsalt": "bdi",
    }
)


def _save(fig, name: str) -> None:
    FIGURES.mkdir(exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(FIGURES / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"plots: figures/{name}.png")


def fig1_country_clusters(cfg: dict) -> None:
    res = run(cfg)
    df, load, ev = res["countries"], res["pca_loadings"], res["pca_ev"]
    colors = {
        name: CLUSTER_COLORS.get(name, FALLBACK_COLORS[i % len(FALLBACK_COLORS)])
        for i, name in enumerate(sorted(df.cluster_name.unique()))
    }

    fig, ax = plt.subplots(figsize=(8.2, 5.8))
    ax.grid(True, color=GRID, linewidth=0.6, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    order = ["Shallow systems", "Broad but fragile", "Deep & stable, narrow access"]
    order = [n for n in order if n in colors] + [n for n in colors if n not in order]
    for name in order:
        sub = df[df.cluster_name == name]
        ax.scatter(
            sub.pc1, sub.pc2, s=55, color=colors[name], edgecolor="white",
            linewidth=0.9, zorder=3, label=f"{name} (n={len(sub)})",
        )

    # Pillar loading arrows (biplot), scaled into view; muted so data leads.
    # Arrows shortened slightly (0.94) so no arrowhead touches a data mark;
    # labels use per-pillar point offsets — depth and efficiency are nearly
    # collinear, so their labels must separate above/below the shared axis.
    scale = 2.6
    arrow_label_offsets = {
        "depth": (14, 9),
        "efficiency": (20, -7),
        "access": (12, -8),
        "stability": (2, 12),
    }
    for pillar in PILLARS:
        x, y = load.loc[pillar, "pc1"] * scale, load.loc[pillar, "pc2"] * scale
        ax.annotate(
            "", xy=(x * 0.94, y * 0.94), xytext=(0, 0),
            arrowprops={"arrowstyle": "->", "color": MUTED, "lw": 1.1}, zorder=2,
        )
        ax.annotate(
            pillar, xy=(x * 0.94, y * 0.94), xytext=arrow_label_offsets[pillar],
            textcoords="offset points", color=INK2, fontsize=8.5,
            ha="center", va="center", fontstyle="italic", zorder=4,
        )

    # Hand-tuned offsets where the default collides with a neighboring mark
    # or sits ambiguously between two points.
    offsets = {"RUS": (5, 3), "CHL": (5, -10), "BRA": (-24, 7), "IND": (6, -10), "BGD": (6, -10)}
    for iso in cfg["clustering"]["label_countries"]:
        row = df[df.iso3 == iso]
        if row.empty:
            continue
        r = row.iloc[0]
        ax.annotate(
            iso, xy=(r.pc1, r.pc2), xytext=offsets.get(iso, (4, 4)),
            textcoords="offset points", fontsize=7.5, color=INK2, zorder=5,
        )

    ax.set_xlabel(f"PC1 of pillar profile ({ev[0]:.0%} of variance)")
    ax.set_ylabel(f"PC2 ({ev[1]:.0%} of variance)")
    ax.set_title(
        "Developing economies cluster by banking profile, not just income\n",
        color=INK, fontsize=11.5, loc="left",
    )
    ax.text(
        0, 1.02,
        f"k-means on depth/access/efficiency/stability means, "
        f"{cfg['window']['cluster_start']}–{cfg['window']['cluster_end']} · "
        f"{len(df)} countries · ARI vs income groups {res['ari']:.2f}",
        transform=ax.transAxes, color=INK2, fontsize=8.5,
    )
    leg = ax.legend(loc="lower right", frameon=False, fontsize=8.5)
    for t in leg.get_texts():
        t.set_color(INK2)
    _save(fig, "fig1_country_clusters")


def fig3_depth_stability(cfg: dict) -> None:
    """The plain-language companion to the biplot: two pillars, no PCA.

    Shows the anti-correlation result directly (title = takeaway); the
    typology colors are carried over, with the caveat that clusters formed
    on four pillars overlap in any two-pillar slice.
    """
    df = pd.read_csv(ROOT / "data" / "processed" / "clusters.csv")
    fig, ax = plt.subplots(figsize=(8.2, 5.8))
    ax.grid(True, color=GRID, linewidth=0.6, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    order = ["Shallow systems", "Broad but fragile", "Deep & stable, narrow access"]
    for name in order:
        sub = df[df.cluster_name == name]
        ax.scatter(
            sub.depth, sub.stability, s=55, color=CLUSTER_COLORS[name],
            edgecolor="white", linewidth=0.9, zorder=3, label=f"{name} (n={len(sub)})",
        )

    offsets = {
        "CHN": (5, 4), "LBN": (5, 4), "KEN": (5, 4), "NGA": (5, -9),
        "IND": (5, 4), "BRA": (5, 4), "RUS": (5, 4), "VNM": (5, -9),
        "ZAF": (6, 3), "MAR": (6, 6), "BGD": (-26, 3), "CHL": (5, -9),
    }
    for iso, off in offsets.items():
        row = df[df.iso3 == iso]
        if row.empty:
            continue
        r = row.iloc[0]
        ax.annotate(
            iso, xy=(r.depth, r.stability), xytext=off,
            textcoords="offset points", fontsize=7.5, color=INK2, zorder=5,
        )

    ax.set_xlabel("Depth pillar (0–1): how large the banking system is")
    ax.set_ylabel("Stability pillar (0–1): how safe its balance sheets look")
    ax.set_title(
        "Deeper banking systems are not more stable ones\n",
        color=INK, fontsize=11.5, loc="left",
    )
    ax.text(
        0, 1.02,
        "each dot = one country, pillar means 2015–2019 · colors = the three "
        "profiles k-means finds on all four pillars",
        transform=ax.transAxes, color=INK2, fontsize=8.5,
    )
    leg = ax.legend(loc="upper right", frameon=False, fontsize=8.5)
    for t in leg.get_texts():
        t.set_color(INK2)
    _save(fig, "fig3_depth_stability")


def fig2_coverage_heatmap(cfg: dict) -> None:
    panel = pd.read_parquet(ROOT / "data" / "interim" / "panel.parquet")
    rows, labels, dim_edges = [], [], []
    for dim, series in cfg["indicators"].items():
        for short, spec in series.items():
            cov = panel.groupby("year")[short].apply(lambda s: s.notna().mean())
            rows.append(cov)
            labels.append(f"{spec['code']}  ({dim})")
        dim_edges.append(len(rows))
    mat = pd.concat(rows, axis=1).T.to_numpy()
    years = sorted(panel.year.unique())

    cmap = LinearSegmentedColormap.from_list("bdi_blues", SEQ_BLUES)
    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    im = ax.imshow(mat, aspect="auto", cmap=cmap, vmin=0, vmax=1)
    for edge in dim_edges[:-1]:  # 2px spacer between dimension blocks
        ax.axhline(edge - 0.5, color="white", linewidth=2)
    ax.set_yticks(np.arange(len(labels)), labels=labels, fontsize=7.5)
    step = 2
    ax.set_xticks(np.arange(0, len(years), step), labels=years[::step], fontsize=7.5)
    ax.set_title(
        "Data coverage by indicator and year\n", color=INK, fontsize=11.5, loc="left"
    )
    ax.text(
        0, 1.03,
        f"share of the {panel.iso3.nunique()}-country sample with data · "
        "frozen 14-indicator set after interpolation",
        transform=ax.transAxes, color=INK2, fontsize=8.5,
    )
    cbar = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cbar.ax.tick_params(labelsize=7.5, color=MUTED, labelcolor=MUTED)
    cbar.outline.set_visible(False)
    _save(fig, "fig2_coverage_heatmap")


def main() -> None:
    cfg = load_config()
    fig1_country_clusters(cfg)
    fig2_coverage_heatmap(cfg)
    fig3_depth_stability(cfg)


if __name__ == "__main__":
    main()

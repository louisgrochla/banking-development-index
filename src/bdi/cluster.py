"""Country typology: k-means on the four pillar means over the cluster window.

Countries are clustered (not country-years — that would pseudo-replicate),
on z-scored means of the four sub-indices over the pre-COVID window in
config. Only countries with all four pillars present enter (106 in the
frozen v1 data); the ``>= 3 pillars`` countries are reported alongside.

Guards: the silhouette/elbow scan and the adjusted Rand
index against OGHIST-2004 income groups are always computed and saved — a
high ARI would mean the "data-driven typology" merely re-derives the World
Bank income classification (v1 result: ARI 0.21 at k=3, comfortably low).
"""

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from bdi import ROOT, load_config

PILLARS = ["depth", "access", "efficiency", "stability"]
PROCESSED = ROOT / "data" / "processed"


def country_features(cfg: dict) -> pd.DataFrame:
    panel = pd.read_parquet(PROCESSED / "bdi_panel.parquet")
    y0, y1 = cfg["window"]["cluster_start"], cfg["window"]["cluster_end"]
    m = (
        panel[(panel.year >= y0) & (panel.year <= y1)]
        .groupby(["iso3", "country", "income04"])[PILLARS]
        .mean()
        .reset_index()
    )
    m["n_pillars"] = m[PILLARS].notna().sum(axis=1)
    return m


def name_clusters(means: pd.DataFrame) -> dict[int, str]:
    """Deterministic economic names from the cluster-mean profiles (k=3);
    generic letters otherwise."""
    if len(means) != 3:
        return {c: f"Cluster {chr(65 + i)}" for i, c in enumerate(means.index)}
    shallow = means.mean(axis=1).idxmin()
    rest = means.drop(index=shallow)
    fragile = rest["stability"].idxmin()
    narrow = rest.drop(index=fragile).index[0]
    return {
        shallow: "Shallow systems",
        fragile: "Broad but fragile",
        narrow: "Deep & stable, narrow access",
    }


def run(cfg: dict) -> dict:
    seed = cfg["seed"]
    feats = country_features(cfg)
    full = feats[feats.n_pillars == 4].reset_index(drop=True).copy()
    partial = feats[feats.n_pillars.between(3, 3)]

    X = StandardScaler().fit_transform(full[PILLARS])
    k_lo, k_hi = cfg["clustering"]["k_range"]
    n_init = cfg["clustering"]["n_init"]

    scan = []
    for k in range(k_lo, k_hi + 1):
        km = KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit(X)
        scan.append(
            {
                "k": k,
                "silhouette": round(float(silhouette_score(X, km.labels_)), 4),
                "inertia": round(float(km.inertia_), 1),
                "ari_vs_income04": round(
                    float(
                        adjusted_rand_score(
                            full.income04.map({"L": 0, "LM": 1, "UM": 2}), km.labels_
                        )
                    ),
                    4,
                ),
            }
        )
    scan = pd.DataFrame(scan)

    k = cfg["clustering"]["k"]
    km = KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit(X)
    full["cluster"] = km.labels_
    means = full.groupby("cluster")[PILLARS].mean()
    names = name_clusters(means)
    full["cluster_name"] = full.cluster.map(names)

    # 2-D projection for the biplot: PCA on the z-scored pillar features.
    pca = PCA(n_components=2, random_state=seed).fit(X)
    proj = pca.transform(X)
    full["pc1"], full["pc2"] = proj[:, 0], proj[:, 1]

    typology = means.rename(index=names).round(3)
    typology["n_countries"] = full.cluster_name.value_counts()

    return {
        "countries": full,
        "excluded_3pillar": partial,
        "scan": scan,
        "typology": typology,
        "pca_loadings": pd.DataFrame(pca.components_.T, index=PILLARS, columns=["pc1", "pc2"]),
        "pca_ev": pca.explained_variance_ratio_,
        "ari": float(scan.loc[scan.k == k, "ari_vs_income04"].iloc[0]),
    }


def main() -> None:
    cfg = load_config()
    res = run(cfg)
    res["countries"].round(6).to_csv(PROCESSED / "clusters.csv", index=False)
    res["scan"].to_csv(PROCESSED / "cluster_scan.csv", index=False)
    res["typology"].to_csv(PROCESSED / "typology.csv")
    res["excluded_3pillar"][["iso3", "country", "n_pillars"]].to_csv(
        PROCESSED / "clusters_excluded_3pillar.csv", index=False
    )
    print(f"cluster: k={cfg['clustering']['k']}, {len(res['countries'])} countries, "
          f"ARI vs income groups {res['ari']:.2f}")
    print(res["typology"].to_string())


if __name__ == "__main__":
    main()

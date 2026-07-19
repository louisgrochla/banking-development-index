"""Fetch and snapshot raw data.

Default run: GFDD bulk Excel + OGHIST historical income classification —
the two inputs the Phase 1 index needs. ``--side`` pulls the WDI/WGI
series used from Phase 2 onward (growth, controls, splice mirrors) via the
World Bank API; it is deliberately separate so an API outage can never
block the index pipeline.

Snapshot-first policy: this module is the only code in the repo that
touches the network. Everything downstream reads the parquet snapshots
recorded in ``data/raw/manifest.json``. A re-run verifies sha256 hashes
and skips; ``--refresh`` forces new downloads.
"""

import argparse
import hashlib
import json
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

from bdi import ROOT, load_config

RAW = ROOT / "data" / "raw"
ORIGINAL = RAW / "original"

# Annual series pulled in the --side step (Phase-2 dependent variable,
# controls, and the post-2021 splice mirrors). WGI ships as its own
# database (db=3) in the World Bank API.
WDI_SERIES = [
    "NY.GDP.PCAP.KD.ZG",  # GDP per capita growth (annual %) — Phase-2 DV
    "NY.GDP.PCAP.KD",  # GDP per capita, constant US$ — initial income / 5yr log-diffs
    "SE.SEC.ENRR",  # secondary enrollment — human capital
    "NE.CON.GOVT.ZS",  # government consumption / GDP
    "NE.TRD.GNFS.ZS",  # trade / GDP
    "FP.CPI.TOTL.ZG",  # CPI inflation
    "NY.GDP.DEFL.KD.ZG",  # deflator inflation — CPI fallback
    "NE.GDI.TOTL.ZS",  # gross capital formation / GDP
    "SP.POP.GROW",  # population growth
    "FS.AST.PRVT.GD.ZS",  # domestic credit to private sector — GFDD DI.14 mirror
    "FB.CBK.BRCH.P5",  # branches per 100k adults — access mirror
    "FB.ATM.TOTL.P5",  # ATMs per 100k adults — access mirror
    "FB.AST.NPER.ZS",  # NPLs — stability mirror
]
# The 2024 WGI revamp renamed source-3 codes with a GOV_WGI_ prefix (the
# classic CC.EST-style ids now 404); .EST is the -2.5..+2.5 estimate.
WGI_SERIES = [
    "GOV_WGI_CC.EST",
    "GOV_WGI_GE.EST",
    "GOV_WGI_PV.EST",
    "GOV_WGI_RQ.EST",
    "GOV_WGI_RL.EST",
    "GOV_WGI_VA.EST",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, retries: int = 4) -> None:
    # api.worldbank.org and file hosts throw intermittent 502s; plain backoff.
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=120)
            r.raise_for_status()
            dest.write_bytes(r.content)
            return
        except requests.RequestException as e:
            if attempt == retries - 1:
                raise
            wait = 2 ** (attempt + 1)
            print(f"  retry {attempt + 1} after error: {e} (sleeping {wait}s)", file=sys.stderr)
            time.sleep(wait)


def load_manifest() -> dict:
    path = RAW / "manifest.json"
    return json.loads(path.read_text()) if path.exists() else {}


def save_manifest(manifest: dict) -> None:
    (RAW / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def up_to_date(entry: dict | None, original: Path, snapshots: list[Path]) -> bool:
    if entry is None or not original.exists() or not all(s.exists() for s in snapshots):
        return False
    if sha256(original) != entry["sha256_original"]:
        print(
            f"  WARNING: {original.name} hash differs from manifest — re-parsing", file=sys.stderr
        )
        return False
    return True


def fetch_gfdd(cfg: dict, manifest: dict, force: bool) -> None:
    url = cfg["sources"]["gfdd_bulk_url"]
    original = ORIGINAL / url.rsplit("/", 1)[-1]
    snap = ROOT / cfg["snapshots"]["gfdd"]
    snap_meta = ROOT / cfg["snapshots"]["gfdd_meta"]

    if not force and up_to_date(manifest.get("gfdd"), original, [snap, snap_meta]):
        print("gfdd: snapshot verified, skipping")
        return
    if force or not original.exists():
        print(f"gfdd: downloading {url}")
        download(url, original)

    print("gfdd: parsing bulk Excel (this takes a minute)")
    data = pd.read_excel(original, sheet_name=cfg["sources"]["gfdd_sheet"])
    # Metadata is a mixed-type reference sheet (e.g. Coverage holds both ints
    # and ranges like "1960-2021"); store everything as string.
    meta = pd.read_excel(original, sheet_name=cfg["sources"]["gfdd_metadata_sheet"]).astype(
        "string"
    )
    data.to_parquet(snap, index=False)
    meta.to_parquet(snap_meta, index=False)

    manifest["gfdd"] = {
        "source_url": url,
        "downloaded": date.today().isoformat(),
        "sha256_original": sha256(original),
        "original_file": str(original.relative_to(ROOT)),
        "snapshots": [str(snap.relative_to(ROOT)), str(snap_meta.relative_to(ROOT))],
        "rows": int(len(data)),
        "columns": int(data.shape[1]),
        "vintage": "September 2022 release, data through 2021",
    }
    print(f"gfdd: {len(data)} rows x {data.shape[1]} cols -> {snap.name}")


def parse_oghist(original: Path) -> pd.DataFrame:
    """Country Analytical History sheet -> long (iso3, country, fy, calendar_year, income).

    Layout (verified on the FY21-vintage workbook): row 4 = fiscal-year headers
    (FY89...), row 5 = the calendar year of the GNI data each column is based
    on, country rows from row 11; '..' = unclassified. The FY(t+2) column is
    based on calendar-year-t GNI, so "classification for calendar 2004" means
    the column whose row-5 value is 2004.
    """
    raw = pd.read_excel(original, sheet_name="Country Analytical History", header=None)
    fy_row, cal_row = raw.iloc[4], raw.iloc[5]
    cols = [
        (j, str(fy_row[j]).strip(), int(cal_row[j]))
        for j in range(2, raw.shape[1])
        if isinstance(fy_row[j], str) and fy_row[j].strip().startswith("FY")
    ]
    if not cols:
        raise ValueError("OGHIST layout changed: no FY columns found in row 4")

    records = []
    for _, row in raw.iloc[11:].iterrows():
        iso3, country = row[0], row[1]
        if not isinstance(iso3, str) or len(iso3.strip()) != 3:
            continue
        for j, fy, cal in cols:
            val = row[j]
            # Non-strings are empty cells / NaN; ".." marks unclassified.
            val = val.strip().rstrip("*") if isinstance(val, str) else None
            if val in ("..", ""):
                val = None
            records.append(
                {
                    "iso3": iso3.strip(),
                    "country": str(country).strip(),
                    "fy": fy,
                    "calendar_year": cal,
                    "income": val,
                }
            )
    out = pd.DataFrame(records)
    bad = set(out["income"].dropna().unique()) - {"L", "LM", "UM", "H"}
    if bad:
        raise ValueError(f"OGHIST parse produced unexpected income codes: {bad}")
    return out


def fetch_oghist(cfg: dict, manifest: dict, force: bool) -> None:
    url = cfg["sources"]["oghist_url"]
    original = ORIGINAL / "OGHIST.xlsx"
    snap = ROOT / cfg["snapshots"]["oghist"]

    if not force and up_to_date(manifest.get("oghist"), original, [snap]):
        print("oghist: snapshot verified, skipping")
        return
    if force or not original.exists():
        print(f"oghist: downloading {url}")
        download(url, original)

    out = parse_oghist(original)
    cls_year = cfg["sample"]["classification_year"]
    n = (out["calendar_year"] == cls_year).sum()
    if n == 0:
        raise ValueError(f"OGHIST has no column for calendar year {cls_year}")
    out.to_parquet(snap, index=False)

    manifest["oghist"] = {
        "source_url": url,
        "downloaded": date.today().isoformat(),
        "sha256_original": sha256(original),
        "original_file": str(original.relative_to(ROOT)),
        "snapshots": [str(snap.relative_to(ROOT))],
        "rows": int(len(out)),
        "note": f"long format; classification for calendar {cls_year}: {n} economies",
    }
    print(f"oghist: {len(out)} rows -> {snap.name} ({n} economies classified for {cls_year})")


def fetch_side(cfg: dict, manifest: dict, force: bool) -> None:
    """WDI (db=2) + WGI (db=3) via wbgapi. Not on the Phase-1 critical path."""
    import wbgapi as wb

    y0, y1 = cfg["window"]["pull_start"], 2025  # mirrors extend past GFDD's 2021 wall
    snap = RAW / "wdi_wgi.parquet"
    if not force and manifest.get("side") and snap.exists():
        print("side: snapshot exists, skipping (use --refresh to re-pull)")
        return

    # One series per request with retries: the API 524s on big multi-series
    # paginated pulls (observed on the first attempt of this very function).
    frames = []
    for db, series in ((2, WDI_SERIES), (3, WGI_SERIES)):
        for code in series:
            # WGI (db=3) lacks some years entirely (biennial pre-2002), and a
            # time= range containing missing years makes the API return
            # non-JSON. Pull WGI unfiltered and trim years after.
            kwargs = {"time": range(y0, y1 + 1)} if db != 3 else {}
            for attempt in range(4):
                try:
                    df = wb.data.DataFrame(
                        [code],
                        db=db,
                        skipBlanks=True,
                        skipAggs=True,
                        columns="series",
                        numericTimeKeys=True,
                        **kwargs,
                    )
                    break
                except Exception as e:  # noqa: BLE001 — wbgapi raises its own APIError
                    if attempt == 3:
                        raise
                    wait = 2 ** (attempt + 2)
                    print(f"side: {code} retry {attempt + 1} after {e} ({wait}s)", file=sys.stderr)
                    time.sleep(wait)
            df = df.reset_index().rename(columns={"economy": "iso3", "time": "year"})
            long = df.melt(id_vars=["iso3", "year"], var_name="series", value_name="value")
            long = long[(long.year >= y0) & (long.year <= y1)]
            frames.append(long)
            print(f"side: {code}: {long.value.notna().sum()} observations")
    out = pd.concat(frames, ignore_index=True).dropna(subset=["value"])
    out.to_parquet(snap, index=False)

    manifest["side"] = {
        "source": "World Bank API v2 via wbgapi (WDI db=2, WGI db=3)",
        "downloaded": date.today().isoformat(),
        "series": WDI_SERIES + WGI_SERIES,
        "years": [y0, y1],
        "snapshots": [str(snap.relative_to(ROOT))],
        "rows": int(len(out)),
    }
    print(f"side: {len(out)} observations -> {snap.name}")


LV_URL = (
    "https://static-content.springer.com/esm/art%3A10.1057%2Fs41308-020-00107-3"
    "/MediaObjects/41308_2020_107_MOESM1_ESM.xlsx"
)
# Crisis-sheet country names that don't match GFDD naming.
LV_NAME_FIXES = {
    "Congo, Dem. Rep. of": "COD",
    "Congo, Democratic Republic of": "COD",
    "Congo, Rep. of": "COG",
    "Congo, Republic of": "COG",
    "Cape Verde": "CPV",
    "Central African Rep.": "CAF",
    "China, P.R.": "CHN",
    "China, P.R.: Mainland": "CHN",
    "Cote d'Ivoire": "CIV",
    "Côte d'Ivoire": "CIV",
    "Côte d’Ivoire": "CIV",
    "Korea": "KOR",
    "Macedonia": "MKD",
    "Egypt": "EGY",
    "Iran": "IRN",
    "Kyrgyz Republic": "KGZ",
    "Lao P.D.R.": "LAO",
    "Lao PDR": "LAO",
    "Macedonia, FYR": "MKD",
    "North Macedonia": "MKD",
    "Russia": "RUS",
    "Slovak Republic": "SVK",
    "St. Vincent and the Grenadines": "VCT",
    "Swaziland": "SWZ",
    "Syria": "SYR",
    "Turkey": "TUR",
    "Türkiye": "TUR",
    "Venezuela": "VEN",
    "Vietnam": "VNM",
    "Yemen": "YEM",
}


def fetch_lv(cfg: dict, manifest: dict, force: bool) -> None:
    """Laeven & Valencia (2020) systemic banking crisis start years, from the
    Springer supplement to 'Systemic Banking Crises Database II' (IMF
    Economic Review 68) — the only programmatically reachable host (the IMF
    media server and the Yale YPFS mirror both bot-block downloads)."""
    import re

    original = ORIGINAL / "laeven_valencia.xlsx"
    snap = RAW / "lv_banking_crises.parquet"
    # Unlike the WB inputs, the original workbook is NOT committed (publisher
    # supplementary material — we redistribute only the derived factual
    # extraction). Skip on snapshot+manifest alone; re-download on demand.
    if not force and manifest.get("laeven_valencia") and snap.exists():
        print("laeven_valencia: snapshot exists, skipping")
        return
    if force or not original.exists():
        print(f"laeven_valencia: downloading {LV_URL}")
        download(LV_URL, original)

    raw = pd.read_excel(original, sheet_name="Crisis Years", header=0)
    raw = raw.rename(columns={raw.columns[0]: "country", raw.columns[1]: "banking"})
    gfdd = pd.read_parquet(ROOT / cfg["snapshots"]["gfdd"])
    name_to_iso3 = dict(gfdd[["country", "iso3"]].drop_duplicates().values)

    records, unmapped = [], []
    for _, row in raw.iterrows():
        name = str(row.country).strip()
        years = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", str(row.banking))]
        if not years or name in ("", "nan", "Country"):
            continue
        iso3 = name_to_iso3.get(name) or LV_NAME_FIXES.get(name)
        if iso3 is None:
            unmapped.append(name)
            continue
        for y in years:
            records.append({"iso3": iso3, "country": name, "crisis_start": y})
    if unmapped:
        print(f"laeven_valencia: unmapped country names (no crisis lost silently): {unmapped}")
    out = pd.DataFrame(records)
    if len(out) < 100:  # LV II documents 151 systemic crises 1970-2017
        raise ValueError(
            f"laeven_valencia: parse produced only {len(out)} crises — layout changed?"
        )
    out.to_parquet(snap, index=False)

    manifest["laeven_valencia"] = {
        "source_url": LV_URL,
        "source": "Laeven & Valencia (2020), Systemic Banking Crises Database II, "
        "IMF Economic Review 68 — Springer supplementary file MOESM1",
        "downloaded": date.today().isoformat(),
        "sha256_original": sha256(original),
        "original_file": str(original.relative_to(ROOT)),
        "snapshots": [str(snap.relative_to(ROOT))],
        "rows": int(len(out)),
        "note": "systemic banking crisis start years, 1970-2017",
    }
    n_episodes, n_countries = len(out), out.iso3.nunique()
    print(f"laeven_valencia: {n_episodes} crisis episodes, {n_countries} countries -> {snap.name}")


def fetch_external(cfg: dict, manifest: dict, force: bool) -> None:
    """IMF Financial Development Index (FI sub-index + FD) via the DBnomics
    mirror — the IMF's own site 403-blocks scripted (and some browser)
    access, while db.nomics.world serves the identical IMF.MCM:FDI dataset.
    Also fetches the Laeven-Valencia crisis database (see fetch_lv).
    """
    snap = RAW / "imf_fdi.parquet"
    if not force and manifest.get("imf_fdi") and snap.exists():
        print("imf_fdi: snapshot exists, skipping (use --refresh to re-pull)")
        return

    url = (
        "https://api.db.nomics.world/v22/series/IMF/FDI"
        '?dimensions={"INDICATOR":["FD_FI_IX","FD_FD_IX"],"FREQ":["A"]}'
        "&observations=1&limit=1000&format=json"
    )
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    docs = r.json()["series"]["docs"]

    # DBnomics REF_AREA uses ISO alpha-2; map to alpha-3 via the GFDD snapshot.
    gfdd = pd.read_parquet(ROOT / cfg["snapshots"]["gfdd"])
    a2_to_a3 = dict(gfdd[["iso2", "iso3"]].dropna().drop_duplicates().values)

    records = []
    for doc in docs:
        area = doc["dimensions"]["REF_AREA"]
        indicator = doc["dimensions"]["INDICATOR"]
        iso3 = a2_to_a3.get(area)
        if iso3 is None:
            continue  # aggregates / non-GFDD areas
        for period, value in zip(doc["period"], doc["value"], strict=True):
            if value is not None:
                records.append(
                    {"iso3": iso3, "year": int(period), "series": indicator, "value": value}
                )
    out = pd.DataFrame(records)
    if out.empty or out.series.nunique() < 2:
        raise ValueError("imf_fdi: DBnomics returned no usable FD_FI_IX/FD_FD_IX series")
    out.to_parquet(snap, index=False)

    manifest["imf_fdi"] = {
        "source": "DBnomics mirror of IMF.MCM:FDI (Svirydzenka 2016 index, annual updates)",
        "source_url": url,
        "downloaded": date.today().isoformat(),
        "snapshots": [str(snap.relative_to(ROOT))],
        "rows": int(len(out)),
        "economies": int(out.iso3.nunique()),
        "years": [int(out.year.min()), int(out.year.max())],
    }
    print(f"imf_fdi: {len(out)} observations, {out.iso3.nunique()} economies -> {snap.name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--side", action="store_true", help="pull WDI/WGI Phase-2 series instead")
    ap.add_argument("--external", action="store_true", help="pull IMF FDI comparison data instead")
    ap.add_argument("--refresh", action="store_true", help="force re-download")
    args = ap.parse_args()

    cfg = load_config()
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    if args.side:
        fetch_side(cfg, manifest, args.refresh)
    elif args.external:
        fetch_external(cfg, manifest, args.refresh)
        fetch_lv(cfg, manifest, args.refresh)
    else:
        fetch_gfdd(cfg, manifest, args.refresh)
        fetch_oghist(cfg, manifest, args.refresh)
    save_manifest(manifest)


if __name__ == "__main__":
    main()

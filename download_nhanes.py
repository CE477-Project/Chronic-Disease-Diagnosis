"""
CE477 - NHANES 2011-2023 downloader.

Downloads the raw .xpt files used in the project from the CDC/NCHS server,
writes a manifest (rows/columns/url per file), and builds one merged table
per cycle plus a pooled table of all cycles (one row per participant, SEQN).

Usage (Colab or local):
    python download_nhanes.py                 # downloads into ./data
    python download_nhanes.py --out /content/data

Requires: pandas, requests  (pyarrow optional, for an extra fast .parquet copy)
"""
import argparse
import io
import time
from functools import reduce
from pathlib import Path

import numpy as np
import pandas as pd
import requests

BASE = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{year}/DataFiles/{name}.{ext}"

# label: (year used in the URL, file suffix). 2017-2020 files use a "P_" prefix.
CYCLES = {
    "2011-2012": ("2011", "_G"),
    "2013-2014": ("2013", "_H"),
    "2015-2016": ("2015", "_I"),
    "2017-2020": ("2017", "P_"),
    "2021-2023": ("2021", "_L"),
}

# file code -> what it contains
FILES = {
    # Demographics
    "DEMO":   "Demographics: age, sex, race, education, income-to-poverty ratio, survey weights",
    # Examination
    "BMX":    "Body measures: weight, height, BMI, waist circumference",
    "BPX":    "Blood pressure, auscultatory (2011-2016 only)",
    "BPXO":   "Blood pressure, oscillometric (2017 onwards)",
    # Laboratory
    "GHB":    "Glycohemoglobin (HbA1c)",
    "GLU":    "Fasting plasma glucose (morning fasting subsample only)",
    "TCHOL":  "Total cholesterol",
    "BIOPRO": "Standard biochemistry profile: serum creatinine, BUN, liver enzymes, electrolytes",
    "ALB_CR": "Urine albumin and creatinine (albumin-to-creatinine ratio)",
    # Questionnaire
    "DIQ":    "Diabetes questionnaire: doctor-diagnosed diabetes",
    "KIQ_U":  "Kidney conditions: told weak/failing kidneys",
    "BPQ":    "Blood pressure & cholesterol questionnaire: told high BP / high cholesterol",
    "MCQ":    "Medical conditions: heart disease, cancer, family history of diabetes",
    "SMQ":    "Smoking: cigarette use",
    "PAQ":    "Physical activity (items changed in 2021-2023)",
    "ALQ":    "Alcohol use (items changed in 2017)",
    "SLQ":    "Sleep disorders: sleep hours",
    "DPQ":    "Mental health - depression screener (PHQ-9)",
    "DBQ":    "Diet behavior & nutrition",
    "WHQ":    "Weight history",
    # Dietary
    "DR1TOT": "24-hour dietary recall, day 1 totals: energy, sugar, fiber, sodium, fat",
}


def file_name(code: str, suffix: str) -> str:
    return f"P_{code}" if suffix == "P_" else f"{code}{suffix}"


def fetch(url: str, retries: int = 3) -> bytes | None:
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=180)
            if r.status_code == 200 and r.content.startswith(b"HEADER"):
                return r.content
            if r.status_code == 404 or (r.status_code == 200 and not r.content.startswith(b"HEADER")):
                return None  # file does not exist for this cycle (CDC returns an HTML page)
        except requests.RequestException:
            pass
        time.sleep(2 * (attempt + 1))
    return None


def download_all(out: Path) -> pd.DataFrame:
    raw = out / "raw"
    rows = []
    for label, (year, sfx) in CYCLES.items():
        (raw / label).mkdir(parents=True, exist_ok=True)
        for code, desc in FILES.items():
            name = file_name(code, sfx)
            path = raw / label / f"{name}.xpt"
            url = BASE.format(year=year, name=name, ext="xpt")
            doc = BASE.format(year=year, name=name, ext="htm")
            if not path.exists():
                content = fetch(url)
                if content is None:
                    rows.append(dict(cycle=label, code=code, file=name, status="not available",
                                     rows=None, cols=None, mb=None, url=url, doc=doc, description=desc))
                    continue
                path.write_bytes(content)
            df = read_xpt(path)
            rows.append(dict(cycle=label, code=code, file=name, status="ok",
                             rows=len(df), cols=df.shape[1], mb=round(path.stat().st_size / 1e6, 2),
                             url=url, doc=doc, description=desc))
            print(f"{label}  {name:10s} {len(df):>6} rows  {df.shape[1]:>4} cols")
    manifest = pd.DataFrame(rows)
    manifest.to_csv(out / "manifest.csv", index=False)
    return manifest


def read_xpt(path: Path) -> pd.DataFrame:
    df = pd.read_sas(path, format="xport", encoding="latin-1")
    # SAS transport files store some zeros as 5.397605e-79; the CDC codebooks count them as 0.
    num = df.select_dtypes("number").columns
    df[num] = df[num].mask(df[num].abs() < 1e-70, 0.0)
    return df


def join(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """Left-join b onto a by SEQN. A column present in both (e.g. the phlebotomy weight
    WTPH2YR in GHB_L, TCHOL_L and BIOPRO_L) is filled from b where a is missing;
    if the two files disagree on a participant, stop instead of silently picking one."""
    shared = [c for c in b.columns if c in a.columns and c != "SEQN"]
    m = a.merge(b, on="SEQN", how="left", suffixes=("", "__new"))
    for c in shared:
        new = m.pop(f"{c}__new")
        both = m[c].notna() & new.notna()
        if not np.allclose(m.loc[both, c], new[both]):
            raise ValueError(f"column {c} has conflicting values between files")
        m[c] = m[c].fillna(new)
    return m


def merge_cycle(out: Path, label: str, manifest: pd.DataFrame) -> pd.DataFrame:
    ok = manifest[(manifest.cycle == label) & (manifest.status == "ok")]
    dfs = [read_xpt(out / "raw" / label / f"{f}.xpt") for f in ok.file]
    # DEMO first, so every participant is kept (left joins)
    dfs.sort(key=lambda d: 0 if "RIDAGEYR" in d.columns else 1)
    merged = reduce(join, dfs).copy()  # copy() de-fragments the wide frame
    merged.insert(1, "cycle", label)
    return merged


def save(df: pd.DataFrame, path_no_ext: Path) -> str:
    """CSV for everyone (Excel, R, Colab) + a fast binary copy for Python."""
    df.to_csv(path_no_ext.with_suffix(".csv"), index=False)
    try:
        df.to_parquet(path_no_ext.with_suffix(".parquet"), index=False)
        fast = ".parquet"
    except ImportError:
        df.to_pickle(path_no_ext.with_suffix(".pkl"))
        fast = ".pkl"
    return f"{path_no_ext.with_suffix('.csv')} (+ {fast})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    out = Path(ap.parse_args().out)
    out.mkdir(parents=True, exist_ok=True)

    manifest = download_all(out)
    merged_dir = out / "merged"
    merged_dir.mkdir(exist_ok=True)

    cycles = []
    for label in CYCLES:
        m = merge_cycle(out, label, manifest)
        print(f"merged {label}: {m.shape[0]:,} participants x {m.shape[1]:,} columns -> {save(m, merged_dir / label)}")
        cycles.append(m)

    pooled = pd.concat(cycles, ignore_index=True, sort=False)
    print(f"POOLED 2011-2023: {pooled.shape[0]:,} participants x {pooled.shape[1]:,} columns "
          f"-> {save(pooled, merged_dir / 'nhanes_2011_2023_pooled')}")
    # compressed copy for the git repo (the plain CSV exceeds GitHub's 100 MB file limit)
    pooled.to_csv(merged_dir / "nhanes_2011_2023_pooled.csv.gz", index=False)
    print(f"manifest -> {out / 'manifest.csv'}")


if __name__ == "__main__":
    main()

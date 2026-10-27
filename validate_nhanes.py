"""
CE477 - Independent validation of the downloaded NHANES data.

Test 1  Every variable in every raw .xpt file is compared with the official
        frequency tables that CDC publishes in the file's codebook (.htm):
        row totals, missing counts, counts per code and per value range.
Test 2  Merge integrity: SEQN unique, no participant lost or duplicated,
        no SEQN overlap between cycles, merged cells equal raw cells.
Test 3  CSV round trip: the CSV (and .csv.gz) files hold exactly the same
        values as the binary copies.
Test 4  Known XPT quirk: zeros stored as 5.397605e-79.
Test 5  Variables whose codebook has no frequency table (BMX_G, ALB_CR_G)
        are checked against the variables they are computed from.

Usage:  python validate_nhanes.py --data data

Note: the .pkl files read here are produced locally by download_nhanes.py.
Never load .pkl files received from someone else (pickle can execute code);
share CSV/parquet instead (data/ is git-ignored for this reason too).
"""
import argparse
import html
import re
from pathlib import Path

import numpy as np
import pandas as pd
import requests

NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"


def parse_codebook(htm: str) -> dict:
    """{VAR: [(code_or_value, count), ...]} from a CDC codebook page."""
    out = {}
    for m in re.finditer(r'<h3[^>]*id="([A-Za-z0-9_]+)"', htm):
        var = m.group(1).upper()
        nxt = htm.find("<h3", m.end())
        block = htm[m.end(): nxt if nxt > 0 else len(htm)]
        rows = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", block, flags=re.S):
            cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
                     for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, flags=re.S)]
            if len(cells) >= 3 and cells[2].replace(",", "").isdigit():
                rows.append((cells[0], int(cells[2].replace(",", ""))))
        if rows:
            out[var] = rows
    return out


def check_variable(s: pd.Series, rows: list) -> list:
    """Return a list of mismatch messages (empty list = variable matches CDC)."""
    problems = []
    total = sum(c for _, c in rows)
    if total != len(s):
        problems.append(f"total {total} (CDC) vs {len(s)} (ours)")
    numeric = pd.api.types.is_numeric_dtype(s)
    for code, cnt in rows:
        if code == ".":
            ours = int(s.isna().sum()) if numeric else int((s.isna() | (s.astype(str).str.strip() == "")).sum())
        elif numeric and re.fullmatch(rf"{NUM} to {NUM}", code):
            lo, hi = map(float, code.split(" to "))
            tol = 1e-6 * max(1, abs(hi))
            ours = int(s.between(lo - tol, hi + tol).sum())
        elif numeric and re.fullmatch(NUM, code):
            ours = int(np.isclose(s, float(code), rtol=0, atol=1e-9).sum())
        else:
            continue  # free-text / character codes: not compared
        if ours != cnt:
            problems.append(f"'{code}': CDC {cnt} vs ours {ours}")
    return problems


def test1_codebooks(data: Path, manifest: pd.DataFrame):
    print("\n=== TEST 1: every variable vs CDC official codebook counts ===")
    n_var = n_ok = n_skip = 0
    fails = []
    for r in manifest[manifest.status == "ok"].itertuples():
        df = pd.read_sas(data / "raw" / r.cycle / f"{r.file}.xpt", format="xport", encoding="latin-1")
        try:
            htm = requests.get(r.doc, timeout=120).text
        except requests.RequestException as e:
            fails.append((r.file, "-", f"codebook download failed: {e}"))
            continue
        cb = parse_codebook(htm)
        for col in df.columns:
            if col == "SEQN":
                continue
            if col.upper() not in cb:
                n_skip += 1
                continue
            n_var += 1
            p = check_variable(df[col], cb[col.upper()])
            if p:
                fails.append((r.file, col, "; ".join(p[:3])))
            else:
                n_ok += 1
        print(f"  {r.cycle} {r.file:10s} vars checked so far: {n_var:5d}  mismatching: {len(fails)}")
    print(f"\n  variables compared: {n_var}  | identical to CDC: {n_ok}  | mismatching: {len(fails)}"
          f"  | not in codebook (skipped): {n_skip}")
    for f in fails[:40]:
        print("   MISMATCH", f)
    return fails


def test2_merge(data: Path, manifest: pd.DataFrame):
    print("\n=== TEST 2: merge integrity ===")
    ok = True
    pooled = pd.read_pickle(data / "merged" / "nhanes_2011_2023_pooled.pkl") \
        if (data / "merged" / "nhanes_2011_2023_pooled.pkl").exists() \
        else pd.read_parquet(data / "merged" / "nhanes_2011_2023_pooled.parquet")
    if pooled.SEQN.duplicated().any():
        ok = False; print("  FAIL: duplicated SEQN in pooled table")
    rng = np.random.default_rng(0)
    for cycle in manifest.cycle.unique():
        files = manifest[(manifest.cycle == cycle) & (manifest.status == "ok")].file
        merged = pooled[pooled.cycle == cycle].set_index("SEQN")
        demo = None
        for f in files:
            raw = pd.read_sas(data / "raw" / cycle / f"{f}.xpt", format="xport", encoding="latin-1")
            if raw.SEQN.duplicated().any():
                ok = False; print(f"  FAIL: {f} has duplicated SEQN")
            if "RIDAGEYR" in raw.columns:
                demo = set(raw.SEQN)
                if len(demo) != len(merged):
                    ok = False; print(f"  FAIL: {cycle} DEMO {len(demo)} rows vs merged {len(merged)}")
            lost = set(raw.SEQN) - set(merged.index)
            if lost:
                ok = False; print(f"  FAIL: {f}: {len(lost)} participants not in merged table")
            # cell-by-cell check on every column of this file for 300 random participants
            raw = raw.set_index("SEQN")
            sample = rng.choice(raw.index, size=min(300, len(raw)), replace=False)
            for col in raw.columns:
                if col not in merged.columns:
                    continue  # duplicate weight column already taken from another file
                a, b = raw.loc[sample, col], merged.loc[sample, col]
                if pd.api.types.is_numeric_dtype(a):
                    # raw 5.397605e-79 must equal the cleaned 0.0 in the merged table
                    same = pd.Series(np.isclose(a, b, rtol=1e-12, atol=1e-70, equal_nan=True), index=a.index)
                else:
                    same = (a.isna() & b.isna()) | (a == b)
                if not same.all():
                    ok = False; print(f"  FAIL: {f}.{col} differs between raw and merged")
    print("  PASS: SEQN unique, every participant kept, sampled cells identical" if ok else "  see failures above")
    return ok


def test3_csv(data: Path):
    print("\n=== TEST 3: CSV round trip ===")
    ok = True
    for csv in sorted((data / "merged").glob("*.csv*")):
        stem = csv.parent / csv.name.split(".")[0]  # x.csv and x.csv.gz -> x
        binp = stem.with_suffix(".pkl") if stem.with_suffix(".pkl").exists() else stem.with_suffix(".parquet")
        b = pd.read_pickle(binp) if binp.suffix == ".pkl" else pd.read_parquet(binp)
        a = pd.read_csv(csv, low_memory=False)
        if a.shape != b.shape or list(a.columns) != list(b.columns):
            ok = False; print(f"  FAIL {csv.name}: shape/columns differ"); continue
        bad = []
        for c in b.columns:
            x, y = a[c], b[c]
            if pd.api.types.is_numeric_dtype(y):
                eq = np.isclose(pd.to_numeric(x, errors="coerce"), y, rtol=1e-12, atol=0, equal_nan=True)
            else:
                eq = (x.fillna("") .astype(str) == y.fillna("").astype(str))
            if not eq.all():
                bad.append(c)
        if bad:
            ok = False; print(f"  FAIL {csv.name}: {len(bad)} columns differ, e.g. {bad[:5]}")
        else:
            print(f"  PASS {csv.name}: {a.shape[0]:,} x {a.shape[1]} identical")
    return ok


def test4_tiny(data: Path):
    print("\n=== TEST 4: XPT 'tiny zero' quirk (5.397605e-79) ===")
    p = data / "merged" / "nhanes_2011_2023_pooled.pkl"
    df = pd.read_pickle(p) if p.exists() else pd.read_parquet(p.with_suffix(".parquet"))
    num = df.select_dtypes("number")
    tiny = ((num.abs() > 0) & (num.abs() < 1e-70)).sum()
    tiny = tiny[tiny > 0]
    if tiny.empty:
        print("  none found")
    else:
        print(f"  {int(tiny.sum()):,} cells in {len(tiny)} columns hold 5.4e-79 instead of 0, e.g.:")
        print("  ", tiny.sort_values(ascending=False).head(10).to_dict())
    return tiny


def test5_consistency(data: Path):
    print("\n=== TEST 5: derived variables vs their inputs (no CDC frequency table) ===")
    p = data / "merged" / "nhanes_2011_2023_pooled.pkl"
    df = pd.read_pickle(p) if p.exists() else pd.read_parquet(p.with_suffix(".parquet"))
    ok = True
    # (description, stored value, recomputed value, atol, rtol). atol covers the rounding of the
    # stored value; values below the detection limit are stored as LOD/sqrt(2) (e.g. albumin 0.21)
    # while CDC computes ACR from the unrounded fill value, hence the extra tolerance for ACR.
    checks = [
        ("BMXBMI = BMXWT / (BMXHT/100)^2", "BMXBMI", lambda d: d.BMXWT / (d.BMXHT / 100) ** 2, 0.051, 0),
        ("URDACT = URXUMA / URXUCR * 100", "URDACT", lambda d: d.URXUMA / d.URXUCR * 100, 0.006, 0.01),
        ("URXUMS = URXUMA (mg/L = ug/mL)", "URXUMS", lambda d: d.URXUMA, 0, 1e-6),
        ("URXCRS = URXUCR * 88.4 (umol/L)", "URXCRS", lambda d: d.URXUCR * 88.4, 0.051, 1e-6),
    ]
    for name, col, f, atol, rtol in checks:
        if col not in df.columns:
            print(f"  SKIP {name}: column missing"); continue
        a, b = df[col], f(df)
        both = a.notna() & b.notna()
        bad = int((~np.isclose(a[both], b[both], rtol=rtol, atol=atol)).sum())
        if bad:
            ok = False
        print(f"  {'PASS' if not bad else 'FAIL'} {name}: {int(both.sum()):,} rows, {bad} outside tolerance, "
              f"max abs diff {(a[both] - b[both]).abs().max():.4g}")
    return ok


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    data = Path(ap.parse_args().data)
    manifest = pd.read_csv(data / "manifest.csv")
    test5_consistency(data)
    test4_tiny(data)
    test3_csv(data)
    test2_merge(data, manifest)
    test1_codebooks(data, manifest)

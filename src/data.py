"""Shared data loading for the CE477 NHANES project.

Usage from a notebook in notebooks/:

    import sys; sys.path.append("..")
    from src.data import load_dataset, FEATURES, FEATURE_TYPES

    df = load_dataset()              # adults >= 20, 21 features + labels
    X = df[FEATURES]
    y = df["diabetes"]               # NaN where HbA1c is missing

All statistics are unweighted. Special answer codes (7/9, 77/99, 7777/9999)
are set to NaN before any feature is built.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
POOLED_PATH = ROOT / "data" / "merged" / "nhanes_2011_2023_pooled.csv.gz"
PROCESSED_DIR = ROOT / "data" / "processed"

# Raw columns used anywhere below
RAW_COLUMNS = [
    "SEQN", "cycle",
    # demographics
    "RIDAGEYR", "RIAGENDR", "RIDRETH3", "DMDEDUC2", "DMDMARTL", "DMDMARTZ",
    "INDFMPIR", "DMDBORN4",
    # examination
    "BMXBMI", "BMXWAIST", "BMXHT", "BMXWT",
    "BPXSY1", "BPXDI1", "BPXOSY1", "BPXODI1",
    # questionnaire
    "SMQ020", "SMQ040", "PAD680", "SLD010H", "SLD012",
    "BPQ020", "BPQ080", "MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F",
    "MCQ300C", "DIQ010", "KIQ022",
    *[f"DPQ0{i}0" for i in range(1, 10)],
    # laboratory (labels only, never features)
    "LBXGH", "LBXSCR", "URXUMA", "URXUCR",
]

# Codes that mean refused / don't know, per raw column
SPECIAL_CODES = {
    "DMDEDUC2": [7, 9],
    "DMDMARTL": [77, 99],
    "DMDMARTZ": [77, 99],
    "DMDBORN4": [77, 99],
    "SMQ020": [7, 9],
    "SMQ040": [7, 9],
    "PAD680": [7777, 9999],
    "SLD010H": [77, 99],
    "SLD012": [77, 99],
    "BPQ020": [7, 9],
    "BPQ080": [7, 9],
    "MCQ160B": [7, 9],
    "MCQ160C": [7, 9],
    "MCQ160D": [7, 9],
    "MCQ160E": [7, 9],
    "MCQ160F": [7, 9],
    "MCQ300C": [7, 9],
    "DIQ010": [7, 9],
    "KIQ022": [7, 9],
    **{f"DPQ0{i}0": [7, 9] for i in range(1, 10)},
}

# The 21 non-laboratory features
FEATURES = [
    "age", "female", "race_eth", "education", "marital", "pir", "us_born",
    "bmi", "waist", "height", "weight", "sbp", "dbp",
    "smoking", "sedentary_min", "sleep_hours", "phq9",
    "hypertension_dx", "high_chol_dx", "cvd_history", "family_diabetes",
]

FEATURE_TYPES = {
    "age": "numeric", "pir": "numeric", "bmi": "numeric", "waist": "numeric",
    "height": "numeric", "weight": "numeric", "sbp": "numeric", "dbp": "numeric",
    "sedentary_min": "numeric", "sleep_hours": "numeric",
    "education": "ordinal", "smoking": "ordinal", "phq9": "ordinal",
    "race_eth": "categorical", "marital": "categorical",
    "female": "binary", "us_born": "binary", "hypertension_dx": "binary",
    "high_chol_dx": "binary", "cvd_history": "binary", "family_diabetes": "binary",
}

# Readable labels for the coded features
CATEGORY_LABELS = {
    "race_eth": {1: "Mexican American", 2: "Other Hispanic", 3: "NH White",
                 4: "NH Black", 6: "NH Asian", 7: "Other/Multiracial"},
    "education": {1: "< 9th grade", 2: "9-11th grade", 3: "High school/GED",
                  4: "Some college/AA", 5: "College graduate+"},
    "marital": {1: "Married/partner", 2: "Widowed/divorced/separated",
                3: "Never married"},
    "smoking": {0: "Never", 1: "Former", 2: "Current"},
}

LABELS = ["diabetes", "ckd"]


def load_pooled(columns=RAW_COLUMNS):
    """Read the pooled 2011-2023 file (all ages), only the given columns."""
    df = pd.read_csv(POOLED_PATH, usecols=lambda c: c in columns, low_memory=False)
    num = df.select_dtypes("number").columns
    # XPT files store some zeros as 5.4e-79
    df[num] = df[num].mask(df[num].abs() < 1e-70, 0)
    for col, codes in SPECIAL_CODES.items():
        if col in df:
            df[col] = df[col].mask(df[col].isin(codes))
    return df


def _yes_no(s):
    """NHANES 1 = yes, 2 = no  ->  1 / 0 / NaN."""
    return s.map({1: 1, 2: 0})


def load_adults():
    """Adults aged 20+ with variables harmonized across the five cycles."""
    raw = load_pooled()
    raw = raw[raw["RIDAGEYR"] >= 20].reset_index(drop=True)

    df = raw[["SEQN", "cycle"]].copy()
    df["age"] = raw["RIDAGEYR"]  # top-coded at 80
    df["female"] = (raw["RIAGENDR"] == 2).astype(int)
    df["race_eth"] = raw["RIDRETH3"]
    df["education"] = raw["DMDEDUC2"]

    # DMDMARTL (2011-2016, 6 codes) -> DMDMARTZ (2017+, 3 codes)
    old_marital = raw["DMDMARTL"].map({1: 1, 6: 1, 2: 2, 3: 2, 4: 2, 5: 3})
    df["marital"] = raw["DMDMARTZ"].fillna(old_marital)

    df["pir"] = raw["INDFMPIR"]
    df["us_born"] = _yes_no(raw["DMDBORN4"])
    df["bmi"] = raw["BMXBMI"]
    df["waist"] = raw["BMXWAIST"]
    df["height"] = raw["BMXHT"]
    df["weight"] = raw["BMXWT"]
    # manual BP until 2016, oscillometric from 2017 (first reading)
    df["sbp"] = raw["BPXSY1"].fillna(raw["BPXOSY1"])
    df["dbp"] = raw["BPXDI1"].fillna(raw["BPXODI1"])
    df.loc[df["dbp"] == 0, "dbp"] = np.nan  # 0 = not audible on manual cuff

    # 0 = never (<100 cigarettes), 1 = former, 2 = current (every/some days)
    smoking = pd.Series(np.nan, index=raw.index)
    smoking[raw["SMQ020"] == 2] = 0
    smoking[(raw["SMQ020"] == 1) & (raw["SMQ040"] == 3)] = 1
    smoking[(raw["SMQ020"] == 1) & raw["SMQ040"].isin([1, 2])] = 2
    df["smoking"] = smoking

    df["sedentary_min"] = raw["PAD680"]
    df["sleep_hours"] = raw["SLD012"].fillna(raw["SLD010H"])  # SLD010H until 2014

    dpq = raw[[f"DPQ0{i}0" for i in range(1, 10)]]
    df["phq9"] = dpq.sum(axis=1, min_count=9)  # only if all 9 items answered

    df["hypertension_dx"] = _yes_no(raw["BPQ020"])
    df["high_chol_dx"] = _yes_no(raw["BPQ080"])

    # heart failure, CHD, angina, heart attack or stroke
    cvd = raw[["MCQ160B", "MCQ160C", "MCQ160D", "MCQ160E", "MCQ160F"]]
    df["cvd_history"] = np.where((cvd == 1).any(axis=1), 1,
                                 np.where((cvd == 2).all(axis=1), 0, np.nan))

    df["family_diabetes"] = _yes_no(raw["MCQ300C"])  # not asked in 2021-23

    # kept for make_labels(); not features
    for col in ["LBXGH", "LBXSCR", "URXUMA", "URXUCR", "DIQ010", "KIQ022"]:
        df[col] = raw[col]
    return df


def egfr_ckd_epi_2021(scr, age, female):
    """CKD-EPI 2021 creatinine equation (race-free), mL/min/1.73 m^2."""
    kappa = np.where(female == 1, 0.7, 0.9)
    alpha = np.where(female == 1, -0.241, -0.302)
    ratio = scr / kappa
    return (142 * np.minimum(ratio, 1) ** alpha * np.maximum(ratio, 1) ** -1.200
            * 0.9938 ** age * np.where(female == 1, 1.012, 1.0))


def make_labels(df):
    """Add lab-confirmed outcomes. NaN where the lab values are missing.

    diabetes: HbA1c >= 6.5 %
    ckd:      eGFR < 60 or urine ACR >= 30 mg/g (needs both eGFR and ACR)
    diabetes_undiagnosed / ckd_unaware: positive, but never told by a doctor
    """
    df = df.copy()
    df["hba1c"] = df["LBXGH"]
    df["egfr"] = egfr_ckd_epi_2021(df["LBXSCR"], df["age"], df["female"])
    df["acr"] = df["URXUMA"] / df["URXUCR"] * 100

    df["diabetes"] = np.where(df["hba1c"].notna(), (df["hba1c"] >= 6.5).astype(float), np.nan)
    has_kidney = df["egfr"].notna() & df["acr"].notna()
    ckd = (df["egfr"] < 60) | (df["acr"] >= 30)
    df["ckd"] = np.where(has_kidney, ckd.astype(float), np.nan)

    df["diabetes_undiagnosed"] = np.where(df["diabetes"] == 1, (df["DIQ010"] != 1).astype(float), np.nan)
    df["ckd_unaware"] = np.where(df["ckd"] == 1, (df["KIQ022"] != 1).astype(float), np.nan)
    return df.drop(columns=["LBXGH", "LBXSCR", "URXUMA", "URXUCR", "DIQ010", "KIQ022"])


def load_dataset():
    """Adults 20+ with the 21 features, labels and lab values."""
    return make_labels(load_adults())


def load_imputed():
    """Imputed dataset written by notebooks/02a (Kaan)."""
    return pd.read_csv(PROCESSED_DIR / "adults_imputed.csv.gz")

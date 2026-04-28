"""
tax360_synthetic_generator.py  v2.0

Scientifically realistic synthetic population for Kenya SME tax compliance analytics.
Driving mechanism: 7 behavioural segments derived from a latent compliance-propensity score.
Calibration targets: VAT gap ≈ 38% (IMF WP/23/177), SME dominance 98% (KNBS 2022),
                     eTIMS/iTax cross-platform inconsistency patterns.

Sources:
  - KNBS 2022 Economic Survey — sector & region SME distribution
  - KRA 2022/23 Annual Report — VAT gap & compliance rate benchmarks
  - IMF Working Paper 23/177 — Kenya VAT compliance gap (38.3%)
  - World Bank Enterprise Survey 2018 (Kenya) — informal economy fractions
  - KRA eTIMS Integration Guide v2.1 — invoice platform discrepancy patterns

Run:
    python tax360_synthetic_generator.py [options]

Produces:
  data/sample/taxpayers_sample.csv
  data/sample/invoices_sample.csv
  data/sample/returns_sample.csv
  data/sample/compliance_sample.csv
  data/sample/labels_sample.csv
  data/sample/metadata.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

# ──────────────────────────────────────────────────────────────────────────────
# CALIBRATION CONSTANTS (all KES unless noted)
# ──────────────────────────────────────────────────────────────────────────────

VAT_STANDARD_RATE = 0.16
VAT_THRESHOLD_KES = 5_000_000.0          # mandatory VAT registration threshold
FISCAL_YEAR_END_MONTH = 6                # Kenya fiscal year: July–June

# KNBS 2022 sector distribution for formal SMEs
SECTOR_DIST: list[Tuple[str, float]] = [
    ("retail",          0.28),
    ("services",        0.22),
    ("wholesale",       0.12),
    ("manufacturing",   0.08),
    ("construction",    0.07),
    ("hospitality",     0.07),
    ("agriculture",     0.06),
    ("ict",             0.04),
    ("finance",         0.03),
    ("professional",    0.03),
]

# KNBS 2022 registered-business region distribution
REGION_DIST: list[Tuple[str, float]] = [
    ("Nairobi",   0.42),
    ("Mombasa",   0.10),
    ("Nakuru",    0.08),
    ("Kisumu",    0.07),
    ("Eldoret",   0.07),
    ("Machakos",  0.05),
    ("Thika",     0.05),
    ("Nyeri",     0.04),
    ("Meru",      0.04),
    ("Kisii",     0.03),
    ("Garissa",   0.03),
    ("Naivasha",  0.02),
]

# Turnover band parameters
TURNOVER_BANDS: Dict[str, dict] = {
    "MICRO":  {"prob": 0.45, "annual_ksh_mean": 200_000,    "log_std": 0.80, "vat_reg_prob": 0.04},
    "SMALL":  {"prob": 0.35, "annual_ksh_mean": 2_000_000,  "log_std": 0.70, "vat_reg_prob": 0.42},
    "MEDIUM": {"prob": 0.15, "annual_ksh_mean": 15_000_000, "log_std": 0.55, "vat_reg_prob": 0.95},
    "LARGE":  {"prob": 0.05, "annual_ksh_mean": 150_000_000,"log_std": 0.45, "vat_reg_prob": 1.00},
}

# Base compliance propensity by sector (0–1 scale, higher = more compliant)
SECTOR_COMPLIANCE: Dict[str, float] = {
    "retail":        0.52,
    "wholesale":     0.47,
    "services":      0.65,
    "manufacturing": 0.58,
    "construction":  0.43,
    "hospitality":   0.48,
    "agriculture":   0.38,
    "ict":           0.75,
    "finance":       0.82,
    "professional":  0.72,
}

# Propensity shift by turnover band
BAND_COMPLIANCE_ADJ: Dict[str, float] = {
    "MICRO":  -0.08,
    "SMALL":  -0.03,
    "MEDIUM": +0.05,
    "LARGE":  +0.10,
}

# Segment base prevalence (used for stochastic bucket mapping)
SEGMENT_BASE_PROBS: Dict[str, float] = {
    "compliant":         0.35,
    "late_filer":        0.20,
    "under_declarer":    0.15,
    "ghost_invoicer":    0.08,
    "missing_trader":    0.05,
    "cash_economy":      0.10,
    "split_transaction": 0.07,
}

# Propensity → segment transition matrices (per propensity bucket)
# Buckets: very_high ≥0.75, high [0.60,0.75), medium [0.45,0.60), low [0.30,0.45), very_low <0.30
_PROPENSITY_SEGMENT_MAP: Dict[str, Dict[str, float]] = {
    "very_high": {"compliant": 0.80, "late_filer": 0.20},
    "high":      {"compliant": 0.40, "late_filer": 0.38, "cash_economy": 0.22},
    "medium":    {"late_filer": 0.22, "under_declarer": 0.30, "cash_economy": 0.28, "split_transaction": 0.20},
    "low":       {"under_declarer": 0.28, "split_transaction": 0.25, "cash_economy": 0.22, "ghost_invoicer": 0.25},
    "very_low":  {"ghost_invoicer": 0.38, "missing_trader": 0.37, "under_declarer": 0.25},
}

# Declaration accuracy parameters (mean, std) per (segment, band).
# Accuracy = fraction of actual sales declared to KRA.
# Default if (segment, band) pair not listed: _default_decl_accuracy[segment]
_DEFAULT_DECL_ACCURACY: Dict[str, Tuple[float, float]] = {
    "compliant":         (0.94, 0.04),   # minor transfer-pricing / timing gap
    "late_filer":        (0.91, 0.05),   # similar to compliant; gap is timing
    "under_declarer":    (0.55, 0.12),
    "ghost_invoicer":    (0.87, 0.06),   # sales declared reasonably; gap is on input side
    "missing_trader":    (0.25, 0.12),
    "cash_economy":      (0.60, 0.10),
    "split_transaction": (0.78, 0.07),
}
DECL_ACCURACY: Dict[Tuple[str, str], Tuple[float, float]] = {
    ("compliant",      "LARGE"):  (0.82, 0.07),   # transfer pricing
    ("compliant",      "MEDIUM"): (0.90, 0.05),
    ("under_declarer", "MICRO"):  (0.65, 0.12),
    ("under_declarer", "SMALL"):  (0.50, 0.12),
    ("under_declarer", "MEDIUM"): (0.42, 0.10),
    ("under_declarer", "LARGE"):  (0.35, 0.10),   # sophisticated evasion
    ("ghost_invoicer", "SMALL"):  (0.83, 0.08),
    ("ghost_invoicer", "MEDIUM"): (0.83, 0.07),
    ("missing_trader", "MICRO"):  (0.30, 0.12),
    ("missing_trader", "SMALL"):  (0.22, 0.10),
    ("missing_trader", "MEDIUM"): (0.15, 0.08),
    ("cash_economy",   "MICRO"):  (0.50, 0.12),
    ("cash_economy",   "SMALL"):  (0.55, 0.10),
    ("split_transaction","SMALL"):(0.78, 0.07),
    ("split_transaction","MEDIUM"):(0.70, 0.08),
}

# Input VAT inflation factor (mean, std) — how much more input VAT they claim vs actual.
# 1.0 = truthful, 2.0 = double-claiming.
_DEFAULT_INPUT_INFLATION: Dict[str, Tuple[float, float]] = {
    "compliant":         (1.00, 0.05),
    "late_filer":        (1.02, 0.06),
    "under_declarer":    (1.05, 0.08),
    "ghost_invoicer":    (2.60, 0.50),
    "missing_trader":    (1.80, 0.40),
    "cash_economy":      (1.10, 0.10),
    "split_transaction": (1.08, 0.07),
}
INPUT_INFLATION: Dict[Tuple[str, str], Tuple[float, float]] = {
    ("ghost_invoicer", "MICRO"):   (2.20, 0.45),
    ("ghost_invoicer", "SMALL"):   (2.80, 0.55),
    ("ghost_invoicer", "MEDIUM"):  (3.20, 0.60),
    ("ghost_invoicer", "LARGE"):   (3.80, 0.75),
    ("missing_trader", "SMALL"):   (2.00, 0.40),
    ("missing_trader", "MEDIUM"):  (2.00, 0.40),
    ("under_declarer", "LARGE"):   (1.25, 0.12),   # also over-claims input
}

# Sector-level ratio of allowable input VAT to output VAT (industry benchmarks)
SECTOR_INPUT_RATIO: Dict[str, float] = {
    "retail":        0.62,
    "wholesale":     0.72,
    "services":      0.22,
    "manufacturing": 0.55,
    "construction":  0.48,
    "hospitality":   0.35,
    "agriculture":   0.40,
    "ict":           0.18,
    "finance":       0.12,
    "professional":  0.15,
}

# Filing behaviour parameters per segment
# on_time_prob: P(file by due date), late_mean/std: days late if filed late, missing_prob: P(no return filed)
FILING_PARAMS: Dict[str, dict] = {
    "compliant":         {"on_time_prob": 0.85, "late_prob": 0.12, "missing_prob": 0.03, "late_mean": 7,  "late_std": 5},
    "late_filer":        {"on_time_prob": 0.40, "late_prob": 0.52, "missing_prob": 0.08, "late_mean": 22, "late_std": 15},
    "under_declarer":    {"on_time_prob": 0.55, "late_prob": 0.35, "missing_prob": 0.10, "late_mean": 18, "late_std": 12},
    "ghost_invoicer":    {"on_time_prob": 0.65, "late_prob": 0.25, "missing_prob": 0.10, "late_mean": 12, "late_std": 8},
    "missing_trader":    {"on_time_prob": 0.25, "late_prob": 0.20, "missing_prob": 0.55, "late_mean": 35, "late_std": 20},
    "cash_economy":      {"on_time_prob": 0.50, "late_prob": 0.38, "missing_prob": 0.12, "late_mean": 20, "late_std": 14},
    "split_transaction": {"on_time_prob": 0.70, "late_prob": 0.22, "missing_prob": 0.08, "late_mean": 14, "late_std": 9},
}

# Payment behaviour: (paid_prob, partial_prob, unpaid_prob)
PAYMENT_PARAMS: Dict[str, Tuple[float, float, float]] = {
    "compliant":         (0.90, 0.07, 0.03),
    "late_filer":        (0.62, 0.22, 0.16),
    "under_declarer":    (0.55, 0.25, 0.20),
    "ghost_invoicer":    (0.60, 0.20, 0.20),
    "missing_trader":    (0.18, 0.12, 0.70),
    "cash_economy":      (0.52, 0.28, 0.20),
    "split_transaction": (0.72, 0.18, 0.10),
}

# Monthly invoice volume multipliers (Kenya fiscal-year seasonality)
# Peak: March (Q4 procurement), June (fiscal year-end), December (holiday)
MONTHLY_MULTIPLIER: Dict[int, float] = {
    1: 0.78, 2: 0.82, 3: 1.18, 4: 0.95, 5: 0.92, 6: 1.22,
    7: 0.88, 8: 0.90, 9: 0.98, 10: 1.05, 11: 1.08, 12: 1.24,
}

# Kenyan name pools for business name generation
_KENYAN_SURNAMES = [
    "Mwangi", "Kamau", "Njoroge", "Omondi", "Mutua", "Wanjiku", "Kimani",
    "Waweru", "Ndungu", "Karanja", "Muthoni", "Otieno", "Achieng", "Njenga",
    "Nyambura", "Owuor", "Adhiambo", "Githinji", "Kiptoo", "Kosgei", "Chebet",
    "Chepkoech", "Mutiso", "Musyoka", "Ndeti", "Kiprotich", "Maina", "Ngugi",
    "Mburu", "Gachau", "Mureithi", "Nduati", "Wairimu", "Mwenda", "Nyaga",
    "Kariuki", "Wachira", "Kuria", "Muriuki", "Gikonyo", "Auma", "Okoth",
    "Ogola", "Nyambura", "Simiyu", "Wafula", "Barasa", "Otiende", "Amolo",
]
_SECTOR_PREFIXES: Dict[str, list[str]] = {
    "retail":        ["Nairobi", "Kenya", "City", "Mama", "Bora", "Star"],
    "wholesale":     ["National", "Bulk", "Metro", "Prime", "Alliance"],
    "services":      ["Swift", "Integrated", "Apex", "Excel", "Smart"],
    "manufacturing": ["Kenya", "Rift", "Precision", "African", "Industrial"],
    "construction":  ["Build", "Construct", "Structure", "Foundation", "Sigma"],
    "hospitality":   ["Safari", "Savannah", "Nairobi", "Palm", "Serene"],
    "agriculture":   ["Green", "Farm", "Agri", "Fertile", "Harvest"],
    "ict":           ["Tech", "Digital", "Cyber", "Cloud", "Nexus"],
    "finance":       ["Capital", "Finance", "Equity", "Trust", "Yield"],
    "professional":  ["Elite", "Premier", "Counsel", "Advisory", "Pro"],
}
_ENTITY_TYPES = [
    "Limited", "Ltd", "Enterprises", "Holdings", "Company",
    "Associates", "Brothers", "Group", "International", "Africa",
    "Solutions", "Services", "Traders",
]


# ──────────────────────────────────────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────────────────────────────────────

def _pick(dist: list[Tuple[str, float]], rng: np.random.Generator, n: int) -> np.ndarray:
    labels, probs = zip(*dist)
    return rng.choice(labels, size=n, p=probs)


def _prop_bucket(p: float) -> str:
    if p >= 0.75:
        return "very_high"
    if p >= 0.60:
        return "high"
    if p >= 0.45:
        return "medium"
    if p >= 0.30:
        return "low"
    return "very_low"


def _decl_accuracy(segment: str, band: str, rng: np.random.Generator) -> float:
    mean, std = DECL_ACCURACY.get((segment, band), _DEFAULT_DECL_ACCURACY[segment])
    return float(np.clip(rng.normal(mean, std), 0.05, 1.0))


def _input_inflation(segment: str, band: str, rng: np.random.Generator) -> float:
    mean, std = INPUT_INFLATION.get((segment, band), _DEFAULT_INPUT_INFLATION[segment])
    return float(np.clip(rng.normal(mean, std), 1.0, 8.0))


def _gen_business_name(sector: str, turnover_band: str, rng: np.random.Generator) -> str:
    surname = rng.choice(_KENYAN_SURNAMES)
    prefix = rng.choice(_SECTOR_PREFIXES.get(sector, ["Kenya"]))
    entity = rng.choice(_ENTITY_TYPES)
    if turnover_band in ("MICRO", "SMALL") and rng.random() < 0.55:
        return f"{surname} {entity}"
    if rng.random() < 0.45:
        surname2 = rng.choice(_KENYAN_SURNAMES)
        return f"{prefix} {surname2} {entity}"
    return f"{prefix} {entity}"


def _annual_turnover(band: str, rng: np.random.Generator) -> float:
    p = TURNOVER_BANDS[band]
    return float(rng.lognormal(np.log(p["annual_ksh_mean"]), p["log_std"]))


# ──────────────────────────────────────────────────────────────────────────────
# 1. BEHAVIOURAL SEGMENT ASSIGNMENT
# ──────────────────────────────────────────────────────────────────────────────

def _assign_behavioral_segments(taxpayers: pd.DataFrame, rng: np.random.Generator) -> pd.Series:
    """
    Assign each taxpayer to one of 7 behavioral segments.

    Method: rank-based proportional assignment.
    1. Compute a latent compliance-propensity score per taxpayer from sector + band + noise.
    2. Sort the population by propensity (descending = most compliant first).
    3. Assign segments in contiguous propensity-rank blocks whose sizes match
       SEGMENT_BASE_PROBS exactly — guaranteeing the target aggregate distribution
       while preserving behavioral coherence (high-propensity → compliant, etc.).
    """
    N       = len(taxpayers)
    sectors = taxpayers["sector"].values
    bands   = taxpayers["turnover_band"].values

    base = np.array([SECTOR_COMPLIANCE.get(s, 0.55) for s in sectors])
    adj  = np.array([BAND_COMPLIANCE_ADJ.get(b, 0.0)  for b in bands])
    prop = np.clip(base + adj + rng.normal(0, 0.10, N), 0.01, 0.99)

    # Descending rank: index 0 = highest propensity
    order = np.argsort(-prop)

    # Segments in compliance order (most → least compliant)
    seg_order = [
        "compliant", "late_filer", "split_transaction", "cash_economy",
        "under_declarer", "ghost_invoicer", "missing_trader",
    ]

    segments = np.empty(N, dtype=object)
    start = 0
    for seg in seg_order:
        count = int(round(SEGMENT_BASE_PROBS[seg] * N))
        end   = min(start + count, N)
        block = order[start:end].copy()
        rng.shuffle(block)          # randomise within the propensity band
        segments[block] = seg
        start = end

    if start < N:                   # absorb any rounding remainder into compliant
        segments[order[start:]] = "compliant"

    return pd.Series(segments, index=taxpayers.index, name="behavioral_segment")


# ──────────────────────────────────────────────────────────────────────────────
# 2. TAXPAYERS
# ──────────────────────────────────────────────────────────────────────────────

def generate_taxpayers(N: int = 10_000, seed: int = 42) -> pd.DataFrame:
    """
    Generate N taxpayer records with Kenya-calibrated distributions.
    Includes behavioral_segment and annual_turnover_ksh columns.
    """
    rng = np.random.default_rng(seed)
    today = date.today()

    taxpayer_ids   = [f"TP{100_000 + i}" for i in range(N)]
    bands          = _pick([(k, v["prob"]) for k, v in TURNOVER_BANDS.items()], rng, N)
    sectors        = _pick(SECTOR_DIST, rng, N)
    regions        = _pick(REGION_DIST, rng, N)

    registered_names = [_gen_business_name(sectors[i], bands[i], rng) for i in range(N)]

    # Registration dates: log-uniform, biased toward recent (more recent = more entities)
    max_age_days = 365 * 12
    age_days = np.ceil(rng.exponential(scale=365 * 4, size=N)).astype(int)
    age_days = np.clip(age_days, 90, max_age_days)
    reg_dates = [(today - timedelta(days=int(d))).isoformat() for d in age_days]

    # Annual turnover
    annual_turnover = np.array([_annual_turnover(b, rng) for b in bands])

    # VAT registration: based on band probability + voluntary for those near threshold
    vat_reg_probs = np.array([TURNOVER_BANDS[b]["vat_reg_prob"] for b in bands])
    near_threshold = (annual_turnover >= VAT_THRESHOLD_KES * 0.8) & (annual_turnover < VAT_THRESHOLD_KES)
    vat_reg_probs = np.where(near_threshold, np.maximum(vat_reg_probs, 0.30), vat_reg_probs)
    vat_registered = rng.random(N) < vat_reg_probs

    # Active: missing_traders tend to become inactive
    active = rng.random(N) < 0.90

    # Tax residency / days present
    has_perm_home = rng.random(N) < 0.88
    days_present = np.where(
        has_perm_home,
        np.clip(rng.normal(305, 35, N).astype(int), 182, 366),
        np.clip(rng.normal(80, 70, N).astype(int), 0, 181),
    )
    avg_days_last2 = np.where(
        has_perm_home,
        np.clip(rng.normal(300, 40, N), 182.0, 366.0),
        np.where(rng.random(N) < 0.55, np.clip(rng.normal(100, 55, N), 0.0, 200.0), np.nan),
    )

    taxpayers = pd.DataFrame({
        "taxpayer_id":                        taxpayer_ids,
        "registered_name":                    registered_names,
        "sector":                             sectors,
        "turnover_band":                      bands,
        "region":                             regions,
        "registration_date":                  reg_dates,
        "annual_turnover_ksh":                np.round(annual_turnover, 2),
        "vat_registered":                     vat_registered,
        "active":                             active,
        "has_permanent_home_in_kenya":        has_perm_home,
        "days_present_in_kenya_current_year": days_present,
        "average_days_present_last_two_years": avg_days_last2,
    })

    taxpayers["behavioral_segment"] = _assign_behavioral_segments(taxpayers, rng)

    # Missing traders: skew toward recent, short-lived
    mt_mask = taxpayers["behavioral_segment"] == "missing_trader"
    taxpayers.loc[mt_mask, "registration_date"] = [
        (today - timedelta(days=int(d))).isoformat()
        for d in np.clip(rng.exponential(180, mt_mask.sum()).astype(int), 60, 540)
    ]
    taxpayers.loc[mt_mask, "active"] = rng.random(mt_mask.sum()) < 0.50

    return taxpayers


# ──────────────────────────────────────────────────────────────────────────────
# 3. INVOICES
# ──────────────────────────────────────────────────────────────────────────────

def generate_invoices(taxpayers: pd.DataFrame, M: int = 200_000, seed: int = 42) -> pd.DataFrame:
    """
    Generate M invoice records with seasonal patterns and segment-specific behaviours:
    - split_transaction: clustering of invoices just below the per-period threshold
    - missing_trader: burst of high-value circular invoices in first 6 months then silence
    - ghost_invoicer: abnormally high invoice count with inflated total
    """
    rng = np.random.default_rng(seed + 1)
    today = date.today()
    start = today - timedelta(days=365)

    # Invoice weight by segment + band (ghost/missing_trader generate disproportionately more)
    seg_weights = {
        "compliant": 1.0, "late_filer": 0.9, "under_declarer": 0.8,
        "ghost_invoicer": 2.8, "missing_trader": 1.6,
        "cash_economy": 0.7, "split_transaction": 1.2,
    }
    band_weights = {"MICRO": 0.4, "SMALL": 1.0, "MEDIUM": 2.5, "LARGE": 6.0}

    w = (
        taxpayers["behavioral_segment"].map(seg_weights).fillna(1.0)
        * taxpayers["turnover_band"].map(band_weights).fillna(1.0)
    ).values
    w = w / w.sum()

    issuer_idx = rng.choice(len(taxpayers), size=M, p=w)
    issuers    = taxpayers["taxpayer_id"].values[issuer_idx]

    # Counterparties (prefer same-sector matching for realism)
    cp_idx = rng.choice(len(taxpayers), size=M)
    counterparties = taxpayers["taxpayer_id"].values[cp_idx]

    # Invoice dates: weighted by monthly multiplier
    month_probs = np.array([MONTHLY_MULTIPLIER[m] for m in range(1, 13)])
    month_probs = month_probs / month_probs.sum()
    months = rng.choice(np.arange(1, 13), size=M, p=month_probs)
    day_in_month = rng.integers(1, 29, size=M)
    # construct dates within the last 12 months
    invoice_dates = []
    for i in range(M):
        m = int(months[i])
        y = today.year if m <= today.month else today.year - 1
        d = min(int(day_in_month[i]), 28)
        invoice_dates.append(date(y, m, d).isoformat())

    # Amount distributions per band (log-normal)
    band_amount_params = {
        "MICRO":  (10_000,    1.0),   # (median_ksh, sigma_log)
        "SMALL":  (80_000,    0.9),
        "MEDIUM": (600_000,   0.8),
        "LARGE":  (4_000_000, 0.75),
    }
    issuer_bands = taxpayers["turnover_band"].values[issuer_idx]
    issuer_segs  = taxpayers["behavioral_segment"].values[issuer_idx]

    amounts = np.empty(M, dtype=float)
    for band, (median, sigma) in band_amount_params.items():
        mask = issuer_bands == band
        if mask.any():
            amounts[mask] = np.exp(
                rng.normal(np.log(median), sigma, mask.sum())
            )

    # split_transaction: invoice amounts clustered just below 400K (≈ VAT threshold / 12)
    st_mask = issuer_segs == "split_transaction"
    if st_mask.any():
        threshold_monthly = VAT_THRESHOLD_KES / 12.0
        amounts[st_mask] = np.clip(
            rng.normal(threshold_monthly * 0.88, threshold_monthly * 0.06, st_mask.sum()),
            threshold_monthly * 0.50, threshold_monthly * 0.98,
        )

    amounts = np.round(np.clip(amounts, 500.0, 50_000_000.0), 2)

    # VAT rates: VAT-registered issuers charge standard rate; others zero
    issuer_vat_reg = taxpayers["vat_registered"].values[issuer_idx]
    vat_rates = np.where(
        issuer_vat_reg,
        np.where(rng.random(M) < 0.07, 0.0, VAT_STANDARD_RATE),  # ~7% exempt/zero-rated
        0.0,
    )
    vat_amounts = np.round(amounts * vat_rates, 2)

    # missing_trader circular invoices: these issuers have a burst pattern in early months
    mt_ids = set(taxpayers.loc[taxpayers["behavioral_segment"] == "missing_trader", "taxpayer_id"])
    if len(mt_ids) > 1:
        mt_id_list = list(mt_ids)
        n_circular = min(len(mt_id_list) * 8, M // 20)
        circ_issuers = rng.choice(mt_id_list, n_circular)
        circ_cps = rng.choice(mt_id_list, n_circular)
        same_mask = circ_issuers == circ_cps
        circ_cps[same_mask] = rng.choice(mt_id_list, same_mask.sum())
        # burst in months 1–4 only
        circ_months = rng.choice([1, 2, 3, 4], n_circular)
        circ_dates  = []
        for m in circ_months:
            y = today.year if m <= today.month else today.year - 1
            circ_dates.append(date(y, m, rng.integers(1, 28)).isoformat())
        circ_amounts = np.round(rng.lognormal(np.log(2_000_000), 0.6, n_circular), 2)
        circ_vat_rates = np.full(n_circular, VAT_STANDARD_RATE)
        circ_vat_amounts = np.round(circ_amounts * circ_vat_rates, 2)

        extra = pd.DataFrame({
            "invoice_id":              [f"INV_MT_{uuid.uuid4().hex[:8]}" for _ in range(n_circular)],
            "issuer_taxpayer_id":      circ_issuers,
            "counterparty_taxpayer_id": circ_cps,
            "invoice_date":            circ_dates,
            "amount_ex_vat":           circ_amounts,
            "vat_rate":                circ_vat_rates,
            "vat_amount":              circ_vat_amounts,
        })

    invoices = pd.DataFrame({
        "invoice_id":              [f"INV{1_000_000 + i}" for i in range(M)],
        "issuer_taxpayer_id":      issuers,
        "counterparty_taxpayer_id": counterparties,
        "invoice_date":            invoice_dates,
        "amount_ex_vat":           amounts,
        "vat_rate":                vat_rates,
        "vat_amount":              vat_amounts,
    })

    if len(mt_ids) > 1:
        invoices = pd.concat([invoices, extra], ignore_index=True)

    return invoices


# ──────────────────────────────────────────────────────────────────────────────
# 4. RETURNS
# ──────────────────────────────────────────────────────────────────────────────

def generate_returns(
    taxpayers: pd.DataFrame,
    seed: int = 42,
    invoices: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """
    Generate per-taxpayer annual return aggregates with eTIMS/iTax cross-platform
    inconsistency columns and submission dates.

    New columns vs v1:
      actual_sales_etims   — what eTIMS records show (close to real)
      actual_vat_etims     — eTIMS output VAT
      etims_itax_gap_ksh   — actual_sales_etims - declared_sales (iTax figure)
      etims_itax_gap_pct   — gap as fraction of eTIMS figure
      submission_date      — date the most recent annual return was submitted
      filing_consistency_score — fraction of rolling 12 periods filed on time
    """
    rng = np.random.default_rng(seed + 2)
    today = date.today()
    N = len(taxpayers)
    tp = taxpayers.reset_index(drop=True)

    # Base actual sales from invoice aggregates (if available) or estimated from turnover
    if invoices is not None and len(invoices) > 0:
        inv_sales = (
            invoices.groupby("issuer_taxpayer_id")["amount_ex_vat"]
            .sum()
            .reindex(tp["taxpayer_id"])
            .fillna(0.0)
            .values
        )
        inv_vat = (
            invoices.groupby("issuer_taxpayer_id")["vat_amount"]
            .sum()
            .reindex(tp["taxpayer_id"])
            .fillna(0.0)
            .values
        )
    else:
        inv_sales = tp["annual_turnover_ksh"].values.copy()
        inv_vat   = inv_sales * 0.12  # rough estimate

    # eTIMS figure = invoice aggregate * small eTIMS capture rate noise
    # (eTIMS doesn't capture 100% of transactions either — ~92% compliance for registered)
    etims_capture = np.where(
        tp["vat_registered"].values,
        np.clip(rng.normal(0.93, 0.04, N), 0.80, 1.00),
        np.clip(rng.normal(0.60, 0.12, N), 0.30, 0.85),
    )
    actual_sales_etims = np.round(inv_sales * etims_capture, 2)
    actual_vat_etims   = np.round(inv_vat   * etims_capture, 2)

    # Declared sales (iTax) = actual_sales_etims * declaration_accuracy
    decl_acc  = np.array([
        _decl_accuracy(tp.at[i, "behavioral_segment"], tp.at[i, "turnover_band"], rng)
        for i in range(N)
    ])
    declared_sales = np.round(actual_sales_etims * decl_acc, 2)

    # Declared output VAT
    eff_vat_rate = np.where(tp["vat_registered"].values, VAT_STANDARD_RATE * 0.94, 0.0)
    declared_vat = np.round(declared_sales * eff_vat_rate, 2)

    # Actual input VAT (sector benchmark)
    actual_input_vat = actual_vat_etims * np.array(
        [SECTOR_INPUT_RATIO.get(s, 0.35) for s in tp["sector"].values]
    )

    # Declared input VAT = actual_input_vat * inflation_factor
    inflation = np.array([
        _input_inflation(tp.at[i, "behavioral_segment"], tp.at[i, "turnover_band"], rng)
        for i in range(N)
    ])
    declared_input_vat = np.round(actual_input_vat * inflation, 2)

    # eTIMS/iTax gap
    etims_itax_gap_ksh = np.round(actual_sales_etims - declared_sales, 2)
    etims_itax_gap_pct = np.where(
        actual_sales_etims > 0,
        np.round(etims_itax_gap_ksh / (actual_sales_etims + 1e-9), 4),
        0.0,
    )

    # Submission dates (most recent annual return, due ~3 months after fiscal year end)
    due_date = date(today.year if today.month > 9 else today.year - 1, 9, 30)
    submission_dates = []
    days_late_arr    = np.zeros(N, dtype=int)

    for i in range(N):
        seg   = tp.at[i, "behavioral_segment"]
        fp    = FILING_PARAMS[seg]
        roll  = rng.random()
        if roll < fp["on_time_prob"]:
            # filed on time: 1-14 days before due or on due date
            offset = rng.integers(0, 15)
            sub_d  = due_date - timedelta(days=int(offset))
            days_late_arr[i] = 0
        elif roll < fp["on_time_prob"] + fp["late_prob"]:
            # late
            late_days = max(1, int(rng.normal(fp["late_mean"], fp["late_std"])))
            sub_d = due_date + timedelta(days=late_days)
            days_late_arr[i] = late_days
        else:
            # missing / not yet filed
            sub_d = None
            days_late_arr[i] = -1  # sentinel: not filed

        submission_dates.append(sub_d.isoformat() if sub_d else None)

    # Filing consistency score: fraction of 12 monthly periods filed on time
    # Modelled as Beta distribution parameterised by segment on-time probability
    on_time_p = np.array([FILING_PARAMS[s]["on_time_prob"] for s in tp["behavioral_segment"].values])
    missing_p = np.array([FILING_PARAMS[s]["missing_prob"] for s in tp["behavioral_segment"].values])
    # Binomial trials: 12 periods per year
    filed_on_time_count = rng.binomial(12, on_time_p * (1 - missing_p))
    filing_consistency_score = np.round(filed_on_time_count / 12.0, 3)

    return pd.DataFrame({
        "taxpayer_id":             tp["taxpayer_id"],
        "declared_sales":          declared_sales,
        "declared_vat":            declared_vat,
        "declared_input_vat":      declared_input_vat,
        "actual_sales_etims":      actual_sales_etims,
        "actual_vat_etims":        actual_vat_etims,
        "etims_itax_gap_ksh":      etims_itax_gap_ksh,
        "etims_itax_gap_pct":      etims_itax_gap_pct,
        "submission_date":         submission_dates,
        "days_late":               days_late_arr,
        "filing_consistency_score": filing_consistency_score,
    })


# ──────────────────────────────────────────────────────────────────────────────
# 5. COMPLIANCE
# ──────────────────────────────────────────────────────────────────────────────

def generate_compliance(
    taxpayers: pd.DataFrame,
    returns: pd.DataFrame,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Derive compliance_sample.csv from taxpayer profiles and return data.
    Provides the fields expected by analytics/features/feature_engineering.py.
    """
    rng = np.random.default_rng(seed + 3)
    tp = taxpayers.reset_index(drop=True)
    N  = len(tp)

    ret = returns.set_index("taxpayer_id")

    filing_status   = []
    payment_status  = []
    days_late_out   = []
    missing_ret_cnt = []
    is_tax_resident = []

    for i in range(N):
        tid = tp.at[i, "taxpayer_id"]
        seg = tp.at[i, "behavioral_segment"]

        # Tax residency
        is_tax_resident.append(bool(tp.at[i, "has_permanent_home_in_kenya"]))

        # Filing status from returns
        dl = ret.loc[tid, "days_late"] if tid in ret.index else -1
        if dl == -1:
            filing_status.append("MISSING")
            days_late_out.append(0)
        elif dl == 0:
            filing_status.append("ON_TIME")
            days_late_out.append(0)
        else:
            filing_status.append("LATE")
            days_late_out.append(int(dl))

        # Missing return count: derive from filing_consistency_score
        fcs = ret.loc[tid, "filing_consistency_score"] if tid in ret.index else 0.5
        mp  = FILING_PARAMS[seg]["missing_prob"]
        expected_missing = int(rng.binomial(12, mp))
        missing_ret_cnt.append(max(0, expected_missing))

        # Payment status
        pp = PAYMENT_PARAMS[seg]
        pay = rng.choice(["PAID", "PARTIAL", "UNPAID"], p=list(pp))
        payment_status.append(pay)

    return pd.DataFrame({
        "taxpayer_id":        tp["taxpayer_id"],
        "is_tax_resident":    is_tax_resident,
        "filing_status":      filing_status,
        "payment_status":     payment_status,
        "days_late":          days_late_out,
        "missing_return_count": missing_ret_cnt,
    })


# ──────────────────────────────────────────────────────────────────────────────
# 6. LABELS (ground truth for ML evaluation)
# ──────────────────────────────────────────────────────────────────────────────

def generate_labels(taxpayers: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """
    Multi-label anomaly ground truth derived directly from behavioral segments.
    Includes audit_confidence and simulated audit_outcome for supervised learning.
    """
    rng = np.random.default_rng(seed + 4)
    tp  = taxpayers.reset_index(drop=True)
    N   = len(tp)

    segs = tp["behavioral_segment"].values

    is_under_declaration = segs == "under_declarer"
    is_ghost_invoicing   = segs == "ghost_invoicer"
    is_missing_trader    = segs == "missing_trader"
    is_cash_economy      = segs == "cash_economy"
    is_split_transaction = segs == "split_transaction"

    # Audit confidence: how clearly separable the anomaly is
    base_conf = np.where(
        is_ghost_invoicing,   rng.uniform(0.80, 0.98, N),
        np.where(
            is_missing_trader, rng.uniform(0.75, 0.95, N),
            np.where(
                is_under_declaration, rng.uniform(0.55, 0.85, N),
                np.where(
                    is_cash_economy | is_split_transaction, rng.uniform(0.40, 0.70, N),
                    rng.uniform(0.05, 0.25, N),
                )
            )
        )
    )
    audit_confidence = np.round(np.clip(base_conf, 0.0, 1.0), 3)

    # Audit outcome: probability of finding evasion given anomaly type
    audit_outcome = np.empty(N, dtype=object)
    is_anomaly    = is_under_declaration | is_ghost_invoicing | is_missing_trader | is_cash_economy | is_split_transaction
    for i in range(N):
        if not is_anomaly[i]:
            audit_outcome[i] = "CLEAN"
        elif audit_confidence[i] >= 0.70:
            audit_outcome[i] = "FOUND_EVASION" if rng.random() < 0.88 else "PENDING"
        elif audit_confidence[i] >= 0.40:
            audit_outcome[i] = "FOUND_EVASION" if rng.random() < 0.55 else "PENDING"
        else:
            audit_outcome[i] = "PENDING" if rng.random() < 0.40 else "CLEAN"

    return pd.DataFrame({
        "taxpayer_id":          tp["taxpayer_id"],
        "behavioral_segment":   segs,
        "is_under_declaration": is_under_declaration,
        "is_ghost_invoicing":   is_ghost_invoicing,
        "is_missing_trader":    is_missing_trader,
        "is_cash_economy":      is_cash_economy,
        "is_split_transaction": is_split_transaction,
        "is_any_anomaly":       is_anomaly,
        "audit_confidence":     audit_confidence,
        "audit_outcome":        audit_outcome,
    })


# ──────────────────────────────────────────────────────────────────────────────
# 7. VALIDATION
# ──────────────────────────────────────────────────────────────────────────────

def validate_dataset(
    taxpayers: pd.DataFrame,
    invoices: pd.DataFrame,
    returns: pd.DataFrame,
    compliance: pd.DataFrame,
    labels: pd.DataFrame,
) -> dict:
    """
    Compute quality metrics: VAT gap, segment distribution, feature separability.
    Prints a summary and returns the metrics dict.
    """
    results: dict = {}

    # ── Schema checks ──────────────────────────────────────────────────────
    assert taxpayers["taxpayer_id"].is_unique, "Duplicate taxpayer_ids"
    tset = set(taxpayers["taxpayer_id"])
    assert set(invoices["issuer_taxpayer_id"]).issubset(tset), "Unknown issuer IDs"
    assert set(invoices["counterparty_taxpayer_id"]).issubset(tset), "Unknown counterparty IDs"

    # ── Segment distribution ───────────────────────────────────────────────
    seg_dist = taxpayers["behavioral_segment"].value_counts(normalize=True).round(3).to_dict()
    results["segment_distribution"] = seg_dist

    # ── VAT gap calculation ────────────────────────────────────────────────
    # Only VAT-registered taxpayers are relevant for VAT gap
    vat_mask = taxpayers["vat_registered"]
    vat_tp_ids = set(taxpayers.loc[vat_mask, "taxpayer_id"])

    ret = returns.set_index("taxpayer_id")
    in_scope = [t for t in vat_tp_ids if t in ret.index]

    potential_vat   = ret.loc[in_scope, "actual_vat_etims"].sum()
    declared_vat    = ret.loc[in_scope, "declared_vat"].sum()
    claimed_input   = ret.loc[in_scope, "declared_input_vat"].sum()
    actual_input    = ret.loc[in_scope, "actual_vat_etims"].multiply(
        taxpayers.set_index("taxpayer_id").loc[in_scope, "sector"].map(SECTOR_INPUT_RATIO)
    ).sum()

    net_payable_actual   = max(potential_vat   - actual_input, 0)
    net_payable_declared = max(declared_vat    - claimed_input, 0)
    vat_gap = 1.0 - (net_payable_declared / net_payable_actual) if net_payable_actual > 0 else 0.0
    results["vat_gap_pct"]        = round(vat_gap * 100, 2)
    results["net_payable_actual"] = round(net_payable_actual / 1e6, 2)
    results["net_payable_declared"] = round(net_payable_declared / 1e6, 2)

    # ── Filing compliance rate ─────────────────────────────────────────────
    comp = compliance.set_index("taxpayer_id")
    on_time_rate = (comp["filing_status"] == "ON_TIME").mean()
    results["filing_on_time_rate"] = round(float(on_time_rate), 3)
    results["filing_missing_rate"] = round(float((comp["filing_status"] == "MISSING").mean()), 3)

    # ── Anomaly prevalence ─────────────────────────────────────────────────
    results["anomaly_prevalence"] = round(float(labels["is_any_anomaly"].mean()), 3)
    results["n_taxpayers"]        = len(taxpayers)
    results["n_invoices"]         = len(invoices)

    # ── Print summary ──────────────────────────────────────────────────────
    print("\n── Tax360 Dataset Validation ──────────────────────────────────")
    print(f"  Taxpayers:          {results['n_taxpayers']:,}")
    print(f"  Invoices:           {results['n_invoices']:,}")
    print(f"  VAT gap (net):      {results['vat_gap_pct']:.1f}%  [target ≈ 38%]")
    print(f"  Filing on-time:     {results['filing_on_time_rate']*100:.1f}%")
    print(f"  Missing returns:    {results['filing_missing_rate']*100:.1f}%")
    print(f"  Anomaly prevalence: {results['anomaly_prevalence']*100:.1f}%")
    print("  Segment distribution:")
    for seg, frac in sorted(seg_dist.items(), key=lambda x: -x[1]):
        print(f"    {seg:<22} {frac*100:.1f}%")
    print("───────────────────────────────────────────────────────────────\n")

    return results


# ──────────────────────────────────────────────────────────────────────────────
# 8. OUTPUT
# ──────────────────────────────────────────────────────────────────────────────

def write_outputs(
    taxpayers:  pd.DataFrame,
    invoices:   pd.DataFrame,
    returns:    pd.DataFrame,
    compliance: pd.DataFrame,
    labels:     pd.DataFrame,
    out_dir:    str = "data/sample",
    metadata:   Optional[dict] = None,
) -> None:
    os.makedirs(out_dir, exist_ok=True)
    taxpayers.to_csv(  os.path.join(out_dir, "taxpayers_sample.csv"),  index=False)
    invoices.to_csv(   os.path.join(out_dir, "invoices_sample.csv"),   index=False)
    returns.to_csv(    os.path.join(out_dir, "returns_sample.csv"),    index=False)
    compliance.to_csv( os.path.join(out_dir, "compliance_sample.csv"), index=False)
    labels.to_csv(     os.path.join(out_dir, "labels_sample.csv"),     index=False)
    if metadata:
        with open(os.path.join(out_dir, "metadata.json"), "w") as f:
            json.dump(metadata, f, indent=2)
    print(f"[generator] Wrote dataset to {out_dir}/")


# ──────────────────────────────────────────────────────────────────────────────
# 9. MAIN
# ──────────────────────────────────────────────────────────────────────────────

def main(args: argparse.Namespace) -> None:
    t0 = datetime.utcnow()
    print(f"[generator] v2.0 — N={args.n_taxpayers:,}  M={args.n_invoices:,}  seed={args.seed}")

    print("[generator] Generating taxpayers …")
    taxpayers = generate_taxpayers(N=args.n_taxpayers, seed=args.seed)

    print("[generator] Generating invoices …")
    invoices  = generate_invoices(taxpayers, M=args.n_invoices, seed=args.seed)

    print("[generator] Generating returns …")
    returns   = generate_returns(taxpayers, seed=args.seed, invoices=invoices)

    print("[generator] Generating compliance …")
    compliance = generate_compliance(taxpayers, returns, seed=args.seed)

    print("[generator] Generating labels …")
    labels    = generate_labels(taxpayers, seed=args.seed)

    metrics   = validate_dataset(taxpayers, invoices, returns, compliance, labels)

    metadata  = {
        "version":      "2.0",
        "generated_at": t0.isoformat() + "Z",
        "elapsed_s":    round((datetime.utcnow() - t0).total_seconds(), 1),
        "seed":         args.seed,
        "n_taxpayers":  len(taxpayers),
        "n_invoices":   len(invoices),
        "calibration":  {
            "target_vat_gap_pct": 38.0,
            "source": "IMF WP/23/177 Kenya VAT compliance gap",
        },
        "validation_metrics": metrics,
    }

    write_outputs(taxpayers, invoices, returns, compliance, labels,
                  out_dir=args.out_dir, metadata=metadata)

    elapsed = (datetime.utcnow() - t0).total_seconds()
    print(f"[generator] Done in {elapsed:.1f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Tax360 v2.0 — scientifically calibrated Kenya SME synthetic dataset"
    )
    parser.add_argument("--n_taxpayers", type=int, default=10_000,
                        help="Number of taxpayer entities")
    parser.add_argument("--n_invoices",  type=int, default=200_000,
                        help="Approximate number of invoices (actual may differ slightly)")
    parser.add_argument("--seed",        type=int, default=42,
                        help="Master random seed (reproducible runs)")
    parser.add_argument("--out_dir",     type=str, default="data/sample",
                        help="Output directory for CSV and JSON files")
    main(parser.parse_args())

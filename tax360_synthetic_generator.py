"""
tax360_synthetic_generator.py

Run:
python tax360_synthetic_generator.py

Produces:
- data/sample/taxpayers_sample.csv
- data/sample/invoices_sample.csv
- data/sample/returns_sample.csv
- data/sample/labels_sample.csv
- data/sample/metadata.json
"""

import os
import json
import numpy as np
import pandas as pd
from datetime import date, datetime, timedelta
import argparse
import uuid

def generate_taxpayers(N=10000, seed=42):
    np.random.seed(seed)
    taxpayer_ids = [f"TP{100000+i}" for i in range(N)]
    registered_names = [f"Business {i+1}" for i in range(N)]
    # registration dates uniformly over last 10 years (365*10 days)
    registration_offsets = np.random.randint(365, 365*10, size=N)
    registration_dates = [(date.today() - timedelta(days=int(x))).isoformat() for x in registration_offsets]
    active = np.random.choice([True, False], size=N, p=[0.9, 0.1])
    has_perm_home = np.random.choice([True, False], size=N, p=[0.72, 0.28])
    # days present
    days_present = np.empty(N, dtype=int)
    avg_last2 = np.empty(N, dtype=float)
    avg_last2[:] = np.nan
    for i, hp in enumerate(has_perm_home):
        if hp:
            days_present[i] = int(np.clip(np.random.normal(300, 40), 200, 366))
            avg_last2[i] = float(np.clip(np.random.normal(300, 50), 180, 366))
        else:
            days_present[i] = int(np.clip(np.random.normal(90, 80), 0, 350))
            if np.random.rand() < 0.6:
                avg_last2[i] = float(np.clip(np.random.normal(120, 60), 0, 350))
            else:
                avg_last2[i] = np.nan

    sectors = ["retail", "wholesale", "services", "manufacturing", "construction", "hospitality", "agriculture"]
    sector_probs = [0.25, 0.15, 0.2, 0.15, 0.1, 0.1, 0.05]
    sectors_choice = np.random.choice(sectors, size=N, p=sector_probs)
    regions = ["Nairobi", "Mombasa", "Kisumu", "Nakuru", "Eldoret", "Kisii", "Machakos"]
    regions_choice = np.random.choice(regions, size=N, p=[0.3,0.15,0.12,0.12,0.12,0.09,0.1])
    turnover_bands = np.random.choice(["MICRO","SMALL","MEDIUM","LARGE"], size=N, p=[0.5,0.3,0.15,0.05])

    taxpayers = pd.DataFrame({
        "taxpayer_id": taxpayer_ids,
        "registered_name": registered_names,
        "sector": sectors_choice,
        "registration_date": registration_dates,
        "active": active,
        "has_permanent_home_in_kenya": has_perm_home,
        "days_present_in_kenya_current_year": days_present,
        "average_days_present_last_two_years": np.where(np.isnan(avg_last2), None, avg_last2),
        "turnover_band": turnover_bands,
        "region": regions_choice
    })
    return taxpayers

def generate_invoices(taxpayers, M=200000, seed=42):
    np.random.seed(seed+1)
    taxpayer_ids = taxpayers['taxpayer_id'].to_numpy()
    # sample issuers weighted by turnover band (LARGE more likely)
    band_weights = taxpayers['turnover_band'].map({"MICRO":1.0,"SMALL":1.5,"MEDIUM":2.0,"LARGE":4.0}).to_numpy()
    probabilities = band_weights / band_weights.sum()
    issuers = np.random.choice(taxpayer_ids, size=M, p=probabilities)
    counterparties = np.random.choice(taxpayer_ids, size=M)  # uniform counterparties

    start_date = date.today() - timedelta(days=365)
    invoice_dates = [ (start_date + timedelta(days=int(x))).isoformat() for x in np.random.randint(0, 365, size=M) ]

    # determine amount ranges by issuer band
    band_series = taxpayers.set_index('taxpayer_id')['turnover_band']
    issuer_bands = band_series.reindex(issuers).to_numpy()

    amounts = np.empty(M, dtype=float)
    vat_rates = np.random.choice([0.0, 0.12, 0.16], size=M, p=[0.05,0.8,0.15])

    # vectorized amounts by band
    for band, (low, high) in {"MICRO":(50,500),"SMALL":(500,5000),"MEDIUM":(5000,50000),"LARGE":(50000,500000)}.items():
        mask = issuer_bands == band
        if mask.any():
            scale = (low+high)/4.0
            # use lognormal-ish distribution: exponent of normal gives heavy tail
            vals = np.random.exponential(scale=scale, size=mask.sum()) + low
            vals = np.clip(vals, low, high*3)
            amounts[mask] = np.round(vals,2)

    vat_amounts = np.round(amounts * vat_rates, 2)

    invoices = pd.DataFrame({
        "invoice_id": [f"INV{1000000+i}" for i in range(M)],
        "issuer_taxpayer_id": issuers,
        "counterparty_taxpayer_id": counterparties,
        "invoice_date": invoice_dates,
        "amount_ex_vat": amounts,
        "vat_rate": vat_rates,
        "vat_amount": vat_amounts
    })
    return invoices

def generate_returns(taxpayers, invoices, seed=42):
    # Aggregate invoice sums by issuer
    sales_by_issuer = invoices.groupby("issuer_taxpayer_id")["amount_ex_vat"].sum().reindex(taxpayers['taxpayer_id']).fillna(0.0)
    vat_by_issuer = invoices.groupby("issuer_taxpayer_id")["vat_amount"].sum().reindex(taxpayers['taxpayer_id']).fillna(0.0)
    N = len(taxpayers)
    np.random.seed(seed+2)
    declared_sales = sales_by_issuer.values * np.random.normal(0.95, 0.10, size=N)
    declared_vat = vat_by_issuer.values * np.random.normal(0.96, 0.12, size=N)
    declared_input_vat = vat_by_issuer.values * np.random.normal(0.05, 0.02, size=N)
    returns = pd.DataFrame({
        "taxpayer_id": taxpayers['taxpayer_id'],
        "declared_sales": np.round(declared_sales,2),
        "declared_vat": np.round(declared_vat,2),
        "declared_input_vat": np.round(declared_input_vat,2)
    })
    return returns

def inject_anomalies(taxpayers, invoices, returns, seed=42,
                     under_frac=0.01, ghost_frac=0.005, missing_cluster_frac=0.002):
    np.random.seed(seed+3)
    taxpayer_ids = taxpayers['taxpayer_id'].to_list()
    N = len(taxpayer_ids)
    labels = pd.DataFrame({"taxpayer_id": taxpayer_ids})
    labels["is_under_declaration"] = False
    labels["is_ghost_invoicing"] = False
    labels["is_missing_trader"] = False

    # Under-declaration
    n_under = max(1, int(N * under_frac))
    under_ids = list(np.random.choice(taxpayer_ids, size=n_under, replace=False))
    labels.loc[labels['taxpayer_id'].isin(under_ids), 'is_under_declaration'] = True
    # Apply reduction in returns
    mask = returns['taxpayer_id'].isin(under_ids)
    reduction_factors = np.random.uniform(0.3, 0.6, size=mask.sum())
    returns.loc[mask, 'declared_sales'] = returns.loc[mask, 'declared_sales'].values * reduction_factors
    returns.loc[mask, 'declared_vat'] = returns.loc[mask, 'declared_vat'].values * reduction_factors

    # Ghost invoicing (inflated input VAT claims)
    remaining = list(set(taxpayer_ids) - set(under_ids))
    n_ghost = max(1, int(N * ghost_frac))
    ghost_ids = list(np.random.choice(remaining, size=n_ghost, replace=False))
    labels.loc[labels['taxpayer_id'].isin(ghost_ids), 'is_ghost_invoicing'] = True
    # inflate declared_input_vat
    maskg = returns['taxpayer_id'].isin(ghost_ids)
    returns.loc[maskg, 'declared_input_vat'] = returns.loc[maskg, 'declared_input_vat'] * np.random.uniform(10, 30, size=maskg.sum())

    # Missing-trader clusters
    n_clusters = max(1, int(N * missing_cluster_frac))
    used = set()
    cluster_list = []
    invoices_extra = []
    for i in range(n_clusters):
        size = np.random.randint(3, 7)
        candidates = list(set(taxpayer_ids) - used)
        if len(candidates) < size:
            break
        cluster = list(np.random.choice(candidates, size=size, replace=False))
        cluster_list.append(cluster)
        used.update(cluster)
        labels.loc[labels['taxpayer_id'].isin(cluster), 'is_missing_trader'] = True
        # create circular invoices inside cluster
        for a in cluster:
            for b in cluster:
                if a == b: continue
                # small random number of invoices
                for _ in range(np.random.randint(1,3)):
                    inv = {
                        "invoice_id": f"INV_MT_{uuid.uuid4().hex[:8]}",
                        "issuer_taxpayer_id": a,
                        "counterparty_taxpayer_id": b,
                        "invoice_date": (date.today() - timedelta(days=np.random.randint(0,365))).isoformat(),
                        "amount_ex_vat": round(np.random.uniform(1000, 20000),2),
                        "vat_rate": np.random.choice([0.12, 0.16]),
                    }
                    inv["vat_amount"] = round(inv["amount_ex_vat"] * inv["vat_rate"],2)
                    invoices_extra.append(inv)
        # set declared returns for cluster to zero (simulate missing returns)
        returns.loc[returns['taxpayer_id'].isin(cluster), ['declared_sales','declared_vat','declared_input_vat']] = 0.0

    if invoices_extra:
        invoices_extra_df = pd.DataFrame(invoices_extra)
        invoices = pd.concat([invoices, invoices_extra_df], ignore_index=True, sort=False)

    labels["is_any_anomaly"] = labels[["is_under_declaration","is_ghost_invoicing","is_missing_trader"]].any(axis=1)
    return invoices, returns, labels

def validate_basic(taxpayers, invoices, returns, labels):
    # 1. schema-like checks
    assert taxpayers['taxpayer_id'].is_unique
    # 2. referential integrity
    tset = set(taxpayers['taxpayer_id'])
    missing_issuers = set(invoices['issuer_taxpayer_id']) - tset
    missing_counter = set(invoices['counterparty_taxpayer_id']) - tset
    assert len(missing_issuers) == 0, f"Missing issuers: {missing_issuers}"
    assert len(missing_counter) == 0, f"Missing counterparties: {missing_counter}"
    # 3. range checks
    assert invoices['amount_ex_vat'].min() >= 0
    assert invoices['vat_amount'].min() >= 0
    # 4. label alignment (sanity)
    for col in ['is_under_declaration','is_ghost_invoicing','is_missing_trader','is_any_anomaly']:
        assert col in labels.columns

def write_outputs(taxpayers, invoices, returns, labels, out_dir="./data/sample", metadata=None):
    os.makedirs(out_dir, exist_ok=True)
    taxpayers.to_csv(os.path.join(out_dir, "taxpayers_sample.csv"), index=False)
    invoices.to_csv(os.path.join(out_dir, "invoices_sample.csv"), index=False)
    returns.to_csv(os.path.join(out_dir, "returns_sample.csv"), index=False)
    labels.to_csv(os.path.join(out_dir, "labels_sample.csv"), index=False)
    if metadata:
        with open(os.path.join(out_dir, "metadata.json"), "w") as f:
            json.dump(metadata, f, indent=2)

def main(args):
    out_dir = args.out_dir
    seed = args.seed
    N = args.n_taxpayers
    M = args.n_invoices

    taxpayers = generate_taxpayers(N=N, seed=seed)
    invoices = generate_invoices(taxpayers, M=M, seed=seed)
    returns = generate_returns(taxpayers, invoices, seed=seed)
    invoices, returns, labels = inject_anomalies(taxpayers, invoices, returns, seed=seed,
                                                 under_frac=args.under_frac,
                                                 ghost_frac=args.ghost_frac,
                                                 missing_cluster_frac=args.missing_frac)
    validate_basic(taxpayers, invoices, returns, labels)

    metadata = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "seed": seed,
        "n_taxpayers": N,
        "n_invoices": len(invoices),
        "injection": {
            "under_declaration_frac": args.under_frac,
            "ghost_frac": args.ghost_frac,
            "missing_cluster_frac": args.missing_frac
        }
    }
    write_outputs(taxpayers, invoices, returns, labels, out_dir=out_dir, metadata=metadata)
    print("Generated synthetic dataset under", out_dir)
    print("Taxpayers:", len(taxpayers), "Invoices:", len(invoices))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--n_taxpayers", type=int, default=10000)
    parser.add_argument("--n_invoices", type=int, default=200000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out_dir", type=str, default="./data/sample")
    parser.add_argument("--under_frac", type=float, default=0.01)
    parser.add_argument("--ghost_frac", type=float, default=0.005)
    parser.add_argument("--missing_frac", type=float, default=0.002)
    args = parser.parse_args()
    main(args)

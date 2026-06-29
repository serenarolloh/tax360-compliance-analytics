"""
Regenerates the sample CSVs with a demo-optimised segment distribution, then
re-seeds the database via the admin API.

Target distribution (more anomalous taxpayers for a compelling demo):
  compliant        25 %   – down from 35 %
  late_filer       18 %   – unchanged roughly
  under_declarer   20 %   – up from 15 %
  ghost_invoicer   13 %   – up from 8 %
  missing_trader   10 %   – up from 5 %
  cash_economy      8 %   – down slightly
  split_transaction 6 %   – down slightly

Expected risk-band outcome after ML scoring:
  CRITICAL  ~10 %   (~100 taxpayers – ghost invoicers / missing traders)
  HIGH      ~18 %   (~180 – under-declarers, chronic late filers)
  MEDIUM    ~27 %   (~270 – cash economy, split transactions)
  LOW       ~35 %   (~350 – minor late filers)
  NONE      ~10 %   (~100 – fully compliant)

Run from the project root:
  python scripts/balance_demo_data.py

Requires: pip install requests
The app must be running on http://localhost:8000 with ADMIN_TOKEN=dev-admin-token.
"""
from __future__ import annotations

import importlib
import sys
import urllib.request
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

ADMIN_TOKEN = "dev-admin-token"
BASE_URL = "http://localhost:8000"
OUT_DIR = str(PROJECT_ROOT / "data" / "sample")

# ── 1. Patch segment probabilities before importing the generator ─────────────

import tax360_synthetic_generator as gen

gen.SEGMENT_BASE_PROBS = {
    "compliant":          0.25,
    "late_filer":         0.18,
    "under_declarer":     0.20,
    "ghost_invoicer":     0.13,
    "missing_trader":     0.10,
    "cash_economy":       0.08,
    "split_transaction":  0.06,
}

# ── 2. Generate fresh data ────────────────────────────────────────────────────

print("[balance] Generating taxpayers …")
taxpayers = gen.generate_taxpayers(N=1000, seed=77)

print("[balance] Generating invoices …")
invoices = gen.generate_invoices(taxpayers, M=20_000, seed=77)

print("[balance] Generating returns …")
returns = gen.generate_returns(taxpayers, seed=77, invoices=invoices)

print("[balance] Generating compliance …")
compliance = gen.generate_compliance(taxpayers, returns, seed=77)

print("[balance] Generating labels …")
labels = gen.generate_labels(taxpayers, seed=77)

# Validate and preview distribution
seg_counts = taxpayers["behavioral_segment"].value_counts()
print("\n[balance] Segment distribution:")
for seg, cnt in seg_counts.items():
    print(f"  {seg:<22} {cnt:>4}  ({cnt/10:.0f}%)")

# ── 3. Write CSVs ─────────────────────────────────────────────────────────────

gen.write_outputs(taxpayers, invoices, returns, compliance, labels, out_dir=OUT_DIR)
print(f"\n[balance] CSVs written to {OUT_DIR}")

# ── 4. Reseed database via admin API ──────────────────────────────────────────

def _post(path: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())


print("\n[balance] Clearing and re-seeding database …")

# Clear existing data then seed from the fresh CSVs
seed_result = _post("/admin/seed", {
    "token":    ADMIN_TOKEN,
    "from_csv": True,
    "clear":    True,
})
print("[balance] Seed result:", json.dumps(seed_result, indent=2))

# Backfill 12-month history
print("\n[balance] Backfilling risk-score history …")
hist_result = _post("/admin/backfill-history", {
    "token":          ADMIN_TOKEN,
    "n_months":       12,
    "clear_existing": True,
})
print("[balance] History result:", json.dumps(hist_result, indent=2))

# ── 5. Report final distribution ──────────────────────────────────────────────

dist_req = urllib.request.Request(f"{BASE_URL}/score/distribution")
with urllib.request.urlopen(dist_req) as resp:
    dist = json.loads(resp.read())

print("\n[balance] Final risk-band distribution:")
for band, count in dist["counts"].items():
    pct = count / dist["total"] * 100 if dist["total"] else 0
    print(f"  {band.upper():<10} {count:>4}  ({pct:.0f}%)")

print("\n[balance] Done. Refresh the frontend to see the updated data.")

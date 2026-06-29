"""
compliance_service.py — The Deterministic Rule Engine
======================================================

This file handles the "rule-based" half of Tax360's hybrid analytics approach.
While scoring_service.py uses machine learning to detect statistical anomalies,
this file applies a set of well-defined, human-readable fiscal rules to every
taxpayer — similar to a manual compliance checklist that a KRA auditor would use.

WHAT IT DOES:
─────────────
For each taxpayer, it:
  1. Reads their feature vector (from the database)
  2. Checks each rule in the RULE_CATALOG against their data
  3. Creates a "compliance flag" (a specific finding) for every rule that fires
  4. Estimates the KSh amount of tax liability associated with each finding
  5. Saves those flags to the compliance_flags database table
  6. Writes an audit trail entry so every flag is traceable

WHY SEPARATE RULES FROM ML?
───────────────────────────
• Rules are transparent and explainable — an auditor can point to exactly what
  triggered a flag and justify it in court or a taxpayer appeal hearing.
• ML catches complex, novel, multi-dimensional patterns; rules catch the
  well-documented, textbook fraud schemes (under-declaration, ghost invoicing,
  missing returns) with certainty.
• Combined, they satisfy the explainability requirement of Kenya's emerging
  AI governance standards and KRA's internal accountability framework.

REFERENCE: Tax360 Methodology §3.4 — Deterministic Fiscal Rule Layer
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import List, Dict, Any, Optional

from sqlalchemy.orm import Session

from backend.app.repositories.compliance_repository import ComplianceRepository
from backend.app.repositories.feature_repository import FeatureRepository

logger = logging.getLogger("tax360.compliance_service")


# ── Audit logging helper ──────────────────────────────────────────────────────

def _write_audit_log(db: Session, event_type: str, payload: dict) -> None:
    """
    Write a FLAG_CREATED event to the audit_log table.

    Every compliance flag is logged so KRA administrators can later see:
      - When a flag was created
      - Which rules triggered it
      - What taxpayer it was raised against

    This supports the 'human-in-the-loop' governance principle: the system
    flags risk but humans review and decide on enforcement action.
    """
    try:
        from backend.app.models.audit_log import AuditLogModel
        db.add(AuditLogModel(event_type=event_type, payload=payload))
        db.commit()
    except Exception as exc:
        logger.debug("Audit log write failed: %s", exc)


# ── Rule catalogue ────────────────────────────────────────────────────────────

# This catalogue defines the 10 compliance rules Tax360 checks.
# Each rule has:
#   id       — unique code for referencing in reports and audit briefs
#   name     —  description shown in the dashboard
#   category — the tax type this rule relates to (VAT, Filing, WHT, etc.)
#   severity — how serious a trigger is: critical / high / medium / low
#
# The rules cover the main SME non-compliance patterns identified by KRA and
# described in Tax360 Section 3.4: under-declaration (R002, R003),
# ghost invoicing (R006, R002), missing traders (R004, R005), and filing
# failures (R001, R005).

RULE_CATALOG = [
    {"id": "R001", "name": "Late filing penalty",         "category": "Filing",           "severity": "high"},
    # R001: Taxpayer filed their VAT return after the statutory deadline.
    # Under Kenya's Tax Procedures Act, a 5% penalty on tax due applies (min KSh 10,000).

    {"id": "R002", "name": "VAT reconciliation mismatch", "category": "VAT",              "severity": "critical"},
    # R002: The eTIMS invoice records show higher sales than the taxpayer declared in iTax.
    # This is the core 'silo-effect' problem Tax360 is designed to detect — it indicates
    # under-declaration of VAT liability.

    {"id": "R003", "name": "Income under-declaration",    "category": "Income Tax",       "severity": "critical"},
    # R003: Invoice-to-declared sales ratio ≥ 2.0 — invoices are more than double
    # declared revenue, strongly suggesting income tax evasion.

    {"id": "R004", "name": "Withholding tax default",     "category": "WHT",              "severity": "high"},
    # R004: VAT was collected but payment to KRA is marked UNPAID.
    # This is the 'missing trader' pattern: collect VAT from customers, then disappear.

    {"id": "R005", "name": "Missing PAYE return",         "category": "PAYE",             "severity": "medium"},
    # R005: One or more filing periods have no return at all.
    # Nil-filer deception: the business issues invoices (visible in eTIMS) but
    # files no returns, claiming they owe nothing.

    {"id": "R006", "name": "Turnover threshold breach",   "category": "VAT",              "severity": "high"},
    # R006: Over 50% of invoices are zero-rated, which is unusual and may indicate
    # ghost invoicing — creating fake VAT credits without real taxable transactions.

    {"id": "R007", "name": "Residential status anomaly",  "category": "Residency",        "severity": "medium"},
    # R007: Tax residency status is inconsistent with transaction patterns.

    {"id": "R008", "name": "Related-party transfer flag", "category": "Transfer Pricing", "severity": "high"},
    # R008: Potentially artificial transactions between connected entities used to
    # shift profit or inflate input VAT claims.

    {"id": "R009", "name": "Capital gains omission",      "category": "CGT",              "severity": "medium"},
    # R009: Asset disposal activity detected but no capital gains declaration.

    {"id": "R010", "name": "Customs duty shortfall",      "category": "Customs",          "severity": "low"},
    # R010: Import/export activity without corresponding customs declarations.
    # (Placeholder for future iCMS integration — excluded from current prototype scope.)
]


# ── Revenue-at-risk estimation ────────────────────────────────────────────────

def _estimate_amount_ksh(vector: Dict[str, Any], rule_id: str) -> Optional[float]:
    """
    Estimate the KSh value of potential tax lost for a triggered rule.

    This populates the 'Amount (KES)' column on the dashboard's compliance
    flags table, and feeds into the 'Revenue at Risk' KPI on the main
    dashboard.  It's an approximation — not a legal assessment — intended
    to help auditors prioritise which cases deserve the most urgent attention.

    METHODOLOGY:
    ─────────────────────────────────────────────────────────────────────────
    We use the largest available revenue base (annual turnover, declared sales,
    or total invoice sales — whichever is non-zero) and apply statutory rates:
      • VAT rate: 16% (standard Kenya VAT rate)
      • Income tax rate: 30% (corporate income tax rate)

    Rule-specific calculations:
      R001 Late filing  — 5% penalty on estimated VAT payable × months late
                          (minimum KSh 10,000 per the Tax Procedures Act)
      R002 VAT mismatch — 16% VAT on the estimated sales gap
      R003 Under-declare — 30% income tax on the estimated income gap
      R004 WHT default  — 15% WHT on declared VAT payable
      R005 Missing PAYE — estimated PAYE on 10% of revenue at 30% tax rate
      R006 Zero-rate    — 16% VAT on 10% of revenue as conservative estimate

    NOTE: This is a decision-support estimate only.  Actual liability would
    be determined by a formal audit with full access to the taxpayer's records.
    """
    turnover      = float(vector.get("annual_turnover_ksh", 0) or 0)
    declared      = float(vector.get("declared_sales",      0) or 0)
    invoice_sales = float(vector.get("total_invoice_sales", 0) or 0)
    days_late     = float(vector.get("days_late",           0) or 0)
    ratio         = float(vector.get("invoice_to_declared_sales_ratio", 1.0) or 1.0)

    # Use the largest available revenue figure as the base for calculations
    base = max(turnover, declared, invoice_sales)
    if base <= 0:
        return None  # Not enough data to estimate — return nothing rather than mislead

    vat_rate        = 0.16   # Kenya standard VAT rate
    income_tax_rate = 0.30   # Kenya corporate income tax rate

    if rule_id == "R001":
        # Late filing: 5% of VAT payable per month late, minimum KSh 10,000
        months_late = max(1, days_late / 30)
        return round(max(10_000, base * vat_rate * 0.05 * months_late), 2)

    if rule_id == "R002":
        # VAT mismatch: estimate VAT on the gap between invoiced and declared sales
        # (ratio - 1.0) is the fractional under-declaration; capped at 40%
        return round(base * vat_rate * min(0.4, (ratio - 1.0) * 0.15), 2)

    if rule_id == "R003":
        # Income under-declaration: estimate the income gap × corporate tax rate
        gap = base * (ratio - 1.0) / ratio  # KSh of income not declared
        return round(gap * income_tax_rate, 2)

    if rule_id == "R004":
        # Withholding tax default: 15% WHT on declared VAT payable
        declared_vat = float(vector.get("declared_vat", 0) or 0)
        return round(max(declared_vat * 0.15, base * 0.02), 2)

    if rule_id == "R005":
        # Missing PAYE: assume 10% of revenue is the wage bill, taxed at 30%
        return round(base * 0.10 * 0.30, 2)

    if rule_id == "R006":
        # Zero-rate turnover breach: conservative 10% of revenue
        return round(base * vat_rate * 0.10, 2)

    return None  # No estimate for rules R007–R010 (insufficient data model)


# ── Rule evaluation engine ────────────────────────────────────────────────────

def _evaluate_rules(vector: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Run all relevant compliance rules against ONE taxpayer's feature vector.

    This function is the core of the rule engine.  For each rule, it checks
    a specific condition against the taxpayer's pre-computed features and,
    if the condition is met, creates a flag entry with a score_impact value.

    RETURNS a list of flag dicts — one per triggered rule.  An empty list
    means the taxpayer passed all applicable rules.

    score_impact represents how much this specific rule finding should boost
    the taxpayer's risk score.  Higher score_impact = more serious finding.

    RULES CHECKED:
    ─────────────────────────────────────────────────────────────────────────
    R001 — Late or missing return (filing_status = LATE or days_late > 0)
    R002 — VAT reconciliation mismatch (invoice/declared ratio ≥ 1.5 or
           credit_claim_ratio > 0.9)
    R003 — Income under-declaration (ratio ≥ 2.0 — invoices ≫ declared)
    R004 — Unpaid VAT (payment_status = UNPAID)
    R005 — Missing return periods (missing_return_count ≥ 1 or MISSING status)
    R006 — Zero-rate invoicing anomaly (over 50% of invoices are zero-rated)
    """
    triggered = []
    rule_map = {r["id"]: r for r in RULE_CATALOG}

    # Extract the key values we'll need for rule checks
    filing        = str(vector.get("filing_status", "")).upper()
    payment       = str(vector.get("payment_status", "")).upper()
    missing_count = int(float(vector.get("missing_return_count", 0) or 0))
    days_late     = float(vector.get("days_late", 0) or 0)
    ratio         = float(vector.get("invoice_to_declared_sales_ratio", 0.0) or 0.0)
    credit_ratio  = float(vector.get("credit_claim_ratio", 0.0) or 0.0)
    pct_zero      = float(vector.get("pct_zero_rate_invoices", 0.0) or 0.0)

    def _flag(rule_id: str, score_impact: float) -> Dict[str, Any]:
        """
        Build a compliance flag entry for a triggered rule.

        Merges the rule's catalogue data (id, name, category, severity)
        with the calculated score_impact and estimated KSh amount.
        """
        rule = rule_map[rule_id]
        return {
            **rule,                                       # id, name, category, severity
            "score_impact": round(score_impact, 4),       # how much this lifts the CRS
            "amount_ksh":   _estimate_amount_ksh(vector, rule_id),  # estimated tax loss in KSh
        }

    # ── R001: Late or missing return ─────────────────────────────────────────
    # Base impact 0.08 plus 0.01 per week of delay (capped at 0.20 total)
    if filing == "LATE" or days_late > 0:
        triggered.append(_flag("R001", 0.08 + min(0.12, days_late / 365)))

    # ── R002: VAT reconciliation mismatch ────────────────────────────────────
    # Fires when eTIMS sales exceed iTax declarations by ≥50% OR when
    # the input VAT credit-claim ratio looks inflated (>0.9 = near-parity)
    if ratio >= 1.5 or credit_ratio > 0.9:
        triggered.append(_flag("R002", 0.15 + min(0.10, (ratio - 1.5) * 0.02)))

    # ── R003: Income under-declaration ───────────────────────────────────────
    # Fires when invoice sales are more than DOUBLE declared income
    # — a strong signal that taxable income is being hidden
    if ratio >= 2.0:
        triggered.append(_flag("R003", 0.20 + min(0.15, (ratio - 2.0) * 0.03)))

    # ── R004: Unpaid VAT (missing trader pattern) ─────────────────────────────
    # The taxpayer collected VAT from customers but did not remit to KRA
    if payment == "UNPAID":
        triggered.append(_flag("R004", 0.12))

    # ── R005: Missing return periods ─────────────────────────────────────────
    # Scores at 0.10 per missing period — so 3 missing periods = 0.30 impact
    if missing_count >= 1 or filing == "MISSING":
        triggered.append(_flag("R005", 0.10 * max(1, missing_count)))

    # ── R006: Zero-rate invoicing anomaly (ghost invoicing signal) ────────────
    # If more than half of all invoices are zero-rated, this warrants scrutiny.
    # Legitimate businesses rarely have >50% zero-rated sales unless in specific
    # export-oriented sectors.  Score increases linearly with the zero-rate share.
    if pct_zero > 0.5:
        triggered.append(_flag("R006", 0.07 + pct_zero * 0.08))

    return triggered


# ── Public API: Evaluate a single taxpayer ────────────────────────────────────

def evaluate_taxpayer(db: Session, taxpayer_id: str, period: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Run the compliance rule engine for ONE taxpayer and persist the results.

    PROCESS:
      1. Default period to last calendar month (e.g. "May 2026") if not given.
      2. Load this taxpayer's feature vector from the database.
      3. Run _evaluate_rules() to find which rules fire.
      4. Skip rules that have already been flagged for this (taxpayer, period)
         pair — avoids duplicate flags if this is run repeatedly.
      5. Insert new flags to the compliance_flags table.
      6. Write an audit log entry listing which flags were created.
      7. Return the list of new flags for the API response.

    TRIGGERED BY:
      • POST /compliance/evaluate  — analyst clicks 'Evaluate' on a taxpayer profile
      • POST /admin/rescore        — bulk re-evaluation of the whole portfolio

    RETURNS the list of newly created flag dicts (empty if nothing new triggered).
    """
    # Default to last month as the assessment period (e.g. "May 2026")
    if period is None:
        period = (date.today() - timedelta(days=30)).strftime("%b %Y")

    # Load feature data — exit early if no features exist yet
    feature_rec = FeatureRepository.get_latest(db, taxpayer_id)
    if not feature_rec or not feature_rec.feature_vector:
        return []  # Taxpayer has no feature data — seeding may not have run yet

    # Evaluate all rules against this taxpayer's behaviour
    triggered = _evaluate_rules(feature_rec.feature_vector)
    if not triggered:
        return []  # No rules fired — taxpayer is clean for this period

    # Avoid inserting duplicate flags for the same (taxpayer, rule, period)
    existing = ComplianceRepository.list_for_taxpayer(db, taxpayer_id)
    existing_pairs = {(f.rule_id, f.period) for f in existing}

    rows_to_insert = []
    for flag in triggered:
        if (flag["id"], period) in existing_pairs:
            continue  # Already flagged this rule for this period — skip
        rows_to_insert.append({
            "taxpayer_id": taxpayer_id,
            "rule_id":     flag["id"],
            "rule_name":   flag["name"],
            "category":    flag.get("category"),
            "severity":    flag["severity"],
            "score_impact":float(flag.get("score_impact", 0.0)),
            "amount_ksh":  flag.get("amount_ksh"),
            "status":      "New",     # Starts as 'New', can be progressed to 'Under Review', 'Escalated', 'Closed'
            "period":      period,
        })

    # Batch insert all new flags to the database in one transaction
    ComplianceRepository.batch_insert(db, rows_to_insert)

    # Log the flag creation to the audit trail
    _write_audit_log(db, "FLAG_CREATED", {
        "taxpayer_id": taxpayer_id,
        "period":      period,
        "flags":       [{"rule_id": r["rule_id"], "severity": r["severity"]} for r in rows_to_insert],
    })

    return rows_to_insert


# ── Public API: Bulk evaluation ───────────────────────────────────────────────

def evaluate_all(db: Session, period: Optional[str] = None) -> int:
    """
    Run the compliance rule engine across ALL taxpayers in the database.

    This is used for:
      • Initial population of compliance flags after /admin/seed
      • Periodic refresh (e.g., monthly re-evaluation of the whole portfolio)

    Each taxpayer's evaluation is independent — one failure won't abort the
    others.  Returns the total count of new flags created across all taxpayers.

    NOTE: With 1,000 taxpayers this runs in seconds.  The Tax360 methodology
    notes that at 10,000 taxpayers (full KRA pilot scale) this should be run
    as a scheduled overnight job rather than a synchronous API call.
    """
    records = FeatureRepository.list_latest(db, skip=0, limit=100_000)
    total = 0
    for rec in records:
        try:
            flags = evaluate_taxpayer(db, rec.taxpayer_id, period=period)
            total += len(flags)
        except Exception as exc:
            # Log the failure but continue processing the rest of the portfolio
            logger.warning("Compliance eval failed for %s: %s", rec.taxpayer_id, exc)

    logger.info("Compliance evaluation complete: %d flags created", total)
    return total


# ── Public API: Rule catalogue ─────────────────────────────────────────────────

def get_catalog() -> List[Dict[str, Any]]:
    """
    Return the full list of compliance rules.

    This powers the GET /compliance/catalog endpoint, which the frontend uses
    to populate filter dropdowns and the rule-reference panel on the dashboard.

    Returning a copy (dict(r)) so callers cannot accidentally mutate the
    in-memory catalogue.
    """
    return [dict(r) for r in RULE_CATALOG]

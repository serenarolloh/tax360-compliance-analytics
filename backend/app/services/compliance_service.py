"""
Compliance service – runs the rule engine for taxpayers and persists flags to DB.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import List, Dict, Any, Optional

from sqlalchemy.orm import Session

from backend.app.repositories.compliance_repository import ComplianceRepository
from backend.app.repositories.feature_repository import FeatureRepository

logger = logging.getLogger("tax360.compliance_service")


def _write_audit_log(db: Session, event_type: str, payload: dict) -> None:
    try:
        from backend.app.models.audit_log import AuditLogModel
        db.add(AuditLogModel(event_type=event_type, payload=payload))
        db.commit()
    except Exception as exc:
        logger.debug("Audit log write failed: %s", exc)

RULE_CATALOG = [
    {"id": "R001", "name": "Late filing penalty",         "category": "Filing",           "severity": "high"},
    {"id": "R002", "name": "VAT reconciliation mismatch", "category": "VAT",              "severity": "critical"},
    {"id": "R003", "name": "Income under-declaration",    "category": "Income Tax",       "severity": "critical"},
    {"id": "R004", "name": "Withholding tax default",     "category": "WHT",              "severity": "high"},
    {"id": "R005", "name": "Missing PAYE return",         "category": "PAYE",             "severity": "medium"},
    {"id": "R006", "name": "Turnover threshold breach",   "category": "VAT",              "severity": "high"},
    {"id": "R007", "name": "Residential status anomaly",  "category": "Residency",        "severity": "medium"},
    {"id": "R008", "name": "Related-party transfer flag", "category": "Transfer Pricing", "severity": "high"},
    {"id": "R009", "name": "Capital gains omission",      "category": "CGT",              "severity": "medium"},
    {"id": "R010", "name": "Customs duty shortfall",      "category": "Customs",          "severity": "low"},
]


def _evaluate_rules(vector: Dict[str, Any]) -> List[Dict[str, Any]]:
    triggered = []
    rule_map = {r["id"]: r for r in RULE_CATALOG}

    filing = str(vector.get("filing_status", "")).upper()
    payment = str(vector.get("payment_status", "")).upper()
    missing_count = int(float(vector.get("missing_return_count", 0) or 0))
    days_late = float(vector.get("days_late", 0) or 0)
    ratio = float(vector.get("invoice_to_declared_sales_ratio", 0.0) or 0.0)
    credit_ratio = float(vector.get("credit_claim_ratio", 0.0) or 0.0)
    pct_zero = float(vector.get("pct_zero_rate_invoices", 0.0) or 0.0)

    if filing == "LATE" or days_late > 0:
        rule = rule_map["R001"]
        triggered.append({**rule, "score_impact": round(0.08 + min(0.12, days_late / 365), 4)})

    if ratio >= 1.5 or credit_ratio > 0.9:
        rule = rule_map["R002"]
        triggered.append({**rule, "score_impact": round(0.15 + min(0.10, (ratio - 1.5) * 0.02), 4)})

    if ratio >= 2.0:
        rule = rule_map["R003"]
        triggered.append({**rule, "score_impact": round(0.20 + min(0.15, (ratio - 2.0) * 0.03), 4)})

    if payment == "UNPAID":
        rule = rule_map["R004"]
        triggered.append({**rule, "score_impact": 0.12})

    if missing_count >= 1 or filing == "MISSING":
        rule = rule_map["R005"]
        triggered.append({**rule, "score_impact": round(0.10 * max(1, missing_count), 4)})

    if pct_zero > 0.5:
        rule = rule_map["R006"]
        triggered.append({**rule, "score_impact": round(0.07 + pct_zero * 0.08, 4)})

    return triggered


def evaluate_taxpayer(db: Session, taxpayer_id: str, period: Optional[str] = None) -> List[Dict[str, Any]]:
    if period is None:
        period = (date.today() - timedelta(days=30)).strftime("%b %Y")

    feature_rec = FeatureRepository.get_latest(db, taxpayer_id)
    if not feature_rec or not feature_rec.feature_vector:
        return []

    triggered = _evaluate_rules(feature_rec.feature_vector)
    if not triggered:
        return []

    existing = ComplianceRepository.list_for_taxpayer(db, taxpayer_id)
    existing_pairs = {(f.rule_id, f.period) for f in existing}

    rows_to_insert = []
    for flag in triggered:
        if (flag["id"], period) in existing_pairs:
            continue
        rows_to_insert.append({
            "taxpayer_id": taxpayer_id,
            "rule_id": flag["id"],
            "rule_name": flag["name"],
            "category": flag.get("category"),
            "severity": flag["severity"],
            "score_impact": float(flag.get("score_impact", 0.0)),
            "status": "New",
            "period": period,
        })

    ComplianceRepository.batch_insert(db, rows_to_insert)
    _write_audit_log(db, "FLAG_CREATED", {
        "taxpayer_id": taxpayer_id,
        "period": period,
        "flags": [{"rule_id": r["rule_id"], "severity": r["severity"]} for r in rows_to_insert],
    })
    return rows_to_insert


def evaluate_all(db: Session, period: Optional[str] = None) -> int:
    records = FeatureRepository.list_latest(db, skip=0, limit=100_000)
    total = 0
    for rec in records:
        try:
            flags = evaluate_taxpayer(db, rec.taxpayer_id, period=period)
            total += len(flags)
        except Exception as exc:
            logger.warning("Compliance eval failed for %s: %s", rec.taxpayer_id, exc)
    logger.info("Compliance evaluation complete: %d flags created", total)
    return total


def get_catalog() -> List[Dict[str, Any]]:
    return [dict(r) for r in RULE_CATALOG]

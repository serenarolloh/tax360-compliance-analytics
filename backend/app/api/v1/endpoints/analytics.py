"""
=============================================================================
ANALYTICS ENDPOINTS  —  Tax360 REST API
=============================================================================
WHAT THIS MODULE DOES:
  Provides all the data-aggregation endpoints that power the Tax360 dashboard
  charts, maps, and tables. None of these endpoints write data — they are all
  read-only SQL queries that summarise the database for display.

ENDPOINTS PROVIDED:
  GET /analytics/summary           → KPI cards: flagged count, revenue at risk, etc.
  GET /analytics/trends            → Average ML risk score over time (line chart)
  GET /analytics/sector-breakdown  → Risk by industry sector (horizontal bars)
  GET /analytics/turnover-breakdown → Risk by SME size band (micro/small/medium/large)
  GET /analytics/band-trends       → Monthly risk band distribution (stacked bars)
  GET /analytics/compliance-summary → Compliance flags grouped by rule category
  GET /analytics/risk-map          → Sector × Region risk density matrix
  GET /analytics/network-centrality → Taxpayers with highest relational risk centrality
  GET /audit-trail                  → Chronological log of scoring + flagging events

DATABASE PATTERN USED:
  Most endpoints need the LATEST risk score per taxpayer (not historical ones).
  We achieve this with a subquery (_latest_subq) that finds the most recent
  created_at timestamp per taxpayer_id before joining to the main tables.
=============================================================================
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func as sqlfunc
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.repositories.taxpayer_repository import TaxpayerRepository
from backend.app.repositories.risk_repository import RiskRepository

router = APIRouter(tags=["analytics"])


def _latest_subq(db, RiskScoreModel):
    """
    Build a SQL subquery that returns the latest (most recent) score timestamp
    for each taxpayer.

    WHY WE NEED THIS:
      The risk_scores table stores one row every time a taxpayer is scored.
      Over time, each taxpayer accumulates a history of scores.
      When we show "current risk by sector", we only want each taxpayer's
      MOST RECENT score — not their average over all time.

    HOW IT WORKS:
      SELECT taxpayer_id, MAX(created_at) AS max_dt
      FROM risk_scores
      GROUP BY taxpayer_id

    This is then used as an inner join filter: only keep rows where
    created_at = max_dt for that taxpayer.
    """
    return (
        db.query(
            RiskScoreModel.taxpayer_id,
            sqlfunc.max(RiskScoreModel.created_at).label("max_dt"),
        )
        .group_by(RiskScoreModel.taxpayer_id)
        .subquery()
    )


@router.get("/analytics/summary")
def analytics_summary(db: Session = Depends(get_db)):
    """
    Returns the four headline KPI cards shown at the top of the Dashboard page.

    METRICS COMPUTED:
      1. total_taxpayers  — total number of SMEs in the database
      2. flagged_count    — count of CRITICAL + HIGH risk entities
                            (the taxpayers who need immediate KRA attention)
      3. compliance_rate  — fraction of scored taxpayers NOT in CRITICAL/HIGH
                            Formula: 1 - (flagged / total_scored)
      4. avg_risk_score   — population-average ML anomaly score (0–1 scale)
      5. revenue_at_risk  — sum of estimated under-declared VAT/income tax
                            from all CRITICAL and HIGH compliance flags
                            (KSh value computed per rule in compliance_service.py)

    REVENUE AT RISK NOTE:
      We sum the amount_ksh column from compliance_flags where severity = critical
      or high. Each flag has an estimated tax exposure amount computed at
      flag-creation time using statutory rates (VAT 16%, income tax 30%).
    """
    from backend.app.models.compliance_flag import ComplianceFlagModel

    total_taxpayers = TaxpayerRepository.count(db)
    distribution    = RiskRepository.distribution(db)  # dict like {"CRITICAL":100,"HIGH":180,...}
    avg_score       = RiskRepository.avg_score(db)

    # flagged = the two most severe bands that require KRA action
    flagged_count  = distribution.get("CRITICAL", 0) + distribution.get("HIGH", 0)
    total_scored   = sum(distribution.values()) or 1

    # compliance_rate: 1.0 means everyone is low-risk; 0.0 means everyone flagged
    compliance_rate = 1.0 - (flagged_count / max(1, total_scored))

    # Sum up estimated tax at risk across all CRITICAL and HIGH compliance flags
    rev_row = (
        db.query(sqlfunc.sum(ComplianceFlagModel.amount_ksh))
        .filter(
            ComplianceFlagModel.severity.in_(["critical", "high"]),
            ComplianceFlagModel.amount_ksh.isnot(None),
        )
        .scalar()
    )
    revenue_at_risk = float(rev_row or 0)

    return {
        "total_taxpayers":  total_taxpayers,
        "flagged_count":    flagged_count,
        "compliance_rate":  round(compliance_rate, 4),
        "avg_risk_score":   round(avg_score, 4),
        "delta_flagged":    0.0,   # month-over-month change (placeholder for live system)
        "delta_compliance": 0.0,   # month-over-month change (placeholder for live system)
        "revenue_at_risk":  round(revenue_at_risk, 2),
        # Breakdown by band — used for the donut chart on the Dashboard
        "risk_distribution": {
            "critical": distribution.get("CRITICAL", 0),
            "high":     distribution.get("HIGH",     0),
            "medium":   distribution.get("MEDIUM",   0),
            "low":      distribution.get("LOW",      0),
            "none":     distribution.get("NONE",     0),
        },
    }


@router.get("/analytics/trends")
def analytics_trends(
    period: str = Query("30d", description="30d | 90d | 1y"),
    db: Session = Depends(get_db),
):
    """
    Returns daily average ML risk score over the selected time period.
    Powers the "Average ML Risk Score Over Time" line chart on AnalyticsPage.

    PERIOD OPTIONS:
      "30d" → last 30 days    (default, good for operational monitoring)
      "90d" → last 90 days    (quarterly view)
      "1y"  → last 365 days   (annual trend for management reporting)

    OUTPUT: list of {date, avg_score, count} sorted chronologically.
      date      → formatted as "12 Jun" for x-axis labels
      avg_score → average ML anomaly score for all scoring events that day
      count     → number of taxpayers scored on that day

    HOW KRA WOULD USE THIS:
      Rising average risk scores over time signal an increasing population of
      suspicious filers. A sudden spike might indicate a new fraud scheme
      emerging in a sector.
    """
    from backend.app.models.risk_score import RiskScoreModel

    days_map = {"30d": 30, "90d": 90, "1y": 365}
    days  = days_map.get(period, 30)
    since = (datetime.now(timezone.utc) - timedelta(days=days)).replace(tzinfo=None)

    rows = (
        db.query(
            sqlfunc.date_trunc("day", RiskScoreModel.created_at).label("day"),
            sqlfunc.avg(RiskScoreModel.ml_score).label("avg_score"),
            sqlfunc.count(RiskScoreModel.id).label("count"),
        )
        .filter(RiskScoreModel.created_at >= since)
        .group_by("day")
        .order_by("day")
        .all()
    )

    return [
        {
            "date":      r.day.strftime("%d %b") if r.day else "",
            "avg_score": round(float(r.avg_score), 4) if r.avg_score else 0.0,
            "count":     r.count,
        }
        for r in rows
    ]


@router.get("/analytics/sector-breakdown")
def sector_breakdown(db: Session = Depends(get_db)):
    """
    Returns average ML risk score per industry sector, sorted highest-risk first.
    Powers the "Risk by Sector" horizontal bar chart on AnalyticsPage.

    SECTORS IN THE DEMO:
      Manufacturing, Retail, Services, Construction, Agriculture, etc.
      (drawn from KRA's SME sector classification scheme)

    HOW WE JOIN:
      taxpayers.sector → joined to the latest risk score per taxpayer (via _latest_subq)
      Then GROUP BY sector, AVG(ml_score)

    KRA USE CASE:
      Certain sectors are historically higher-risk (e.g., wholesale retail
      with high cash volumes). This chart helps KRA prioritise sector-wide
      compliance campaigns rather than individual audits.
    """
    from backend.app.models.taxpayer import TaxpayerModel
    from backend.app.models.risk_score import RiskScoreModel

    subq = _latest_subq(db, RiskScoreModel)
    rows = (
        db.query(
            TaxpayerModel.sector,
            sqlfunc.avg(RiskScoreModel.ml_score).label("avg_score"),
            sqlfunc.count(TaxpayerModel.id).label("count"),
        )
        .join(subq, TaxpayerModel.taxpayer_id == subq.c.taxpayer_id)
        .join(
            RiskScoreModel,
            (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
            & (RiskScoreModel.created_at == subq.c.max_dt),
        )
        .group_by(TaxpayerModel.sector)
        .order_by(sqlfunc.avg(RiskScoreModel.ml_score).desc())
        .all()
    )
    return [
        {
            "sector":    r.sector or "Unknown",
            "avg_score": round(float(r.avg_score), 4) if r.avg_score else 0.0,
            "count":     r.count,
        }
        for r in rows
    ]


@router.get("/analytics/turnover-breakdown")
def turnover_breakdown(db: Session = Depends(get_db)):
    """
    Returns average ML risk score per SME turnover size band.
    Powers the "Risk by Turnover Band" chart on AnalyticsPage.

    TURNOVER BANDS (annual revenue):
      micro  → under KSh 5M      (smallest traders)
      small  → KSh 5M – 50M
      medium → KSh 50M – 500M
      large  → over KSh 500M     (largest SMEs — near corporate threshold)

    WHY SIZE MATTERS:
      Under-reporting risk varies by size. Micro entities may under-declare
      because they don't understand VAT rules (unintentional). Large SMEs
      that under-declare are more likely committing intentional fraud.
      This breakdown helps KRA allocate audit resources by firm size.

    ORDER OVERRIDE:
      We sort micro → small → medium → large (ascending size) rather than
      alphabetically, using the _ORDER dict.
    """
    from backend.app.models.taxpayer import TaxpayerModel
    from backend.app.models.risk_score import RiskScoreModel

    # Custom sort order so chart reads micro → small → medium → large (not alphabetical)
    _ORDER = {"micro": 0, "small": 1, "medium": 2, "large": 3}

    subq = _latest_subq(db, RiskScoreModel)
    rows = (
        db.query(
            TaxpayerModel.turnover_band,
            sqlfunc.avg(RiskScoreModel.ml_score).label("avg_score"),
            sqlfunc.count(TaxpayerModel.id).label("count"),
        )
        .join(subq, TaxpayerModel.taxpayer_id == subq.c.taxpayer_id)
        .join(
            RiskScoreModel,
            (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
            & (RiskScoreModel.created_at == subq.c.max_dt),
        )
        .group_by(TaxpayerModel.turnover_band)
        .all()
    )
    result = [
        {
            "turnover_band": (r.turnover_band or "Unknown").title(),
            "avg_score":     round(float(r.avg_score), 4) if r.avg_score else 0.0,
            "count":         r.count,
        }
        for r in rows
    ]
    result.sort(key=lambda x: _ORDER.get(x["turnover_band"].lower(), 99))
    return result


@router.get("/analytics/band-trends")
def band_trends(
    n_months: int = Query(12, ge=2, le=24),
    db: Session = Depends(get_db),
):
    """
    Returns monthly risk band distribution over the past n_months.
    Powers the "Risk Band Distribution Over Time" stacked bar chart on AnalyticsPage.

    WHAT IT SHOWS:
      For each calendar month, how many taxpayers were scored as
      CRITICAL / HIGH / MEDIUM / LOW / NONE?

    HOW KRA INTERPRETS THIS:
      - Growing CRITICAL + HIGH bars over time → compliance is deteriorating
      - Shrinking HIGH bar after an audit campaign → campaign was effective
      - Stable distribution → normal baseline with no major shifts

    WHY n_months RANGE IS 2–24:
      Less than 2 months gives only 1 data point (useless as a trend).
      More than 24 months is excessive for an SME compliance cycle.

    OUTPUT FORMAT:
      List of month objects, each with keys: month, critical, high, medium, low, none
      Example: {"month":"Jan 25","critical":95,"high":175,"medium":262,"low":318,"none":150}
    """
    from backend.app.models.risk_score import RiskScoreModel

    since = (datetime.now(timezone.utc) - timedelta(days=30 * n_months)).replace(tzinfo=None)

    rows = (
        db.query(
            sqlfunc.date_trunc("month", RiskScoreModel.created_at).label("month"),
            RiskScoreModel.risk_band,
            sqlfunc.count(RiskScoreModel.id).label("count"),
        )
        .filter(RiskScoreModel.created_at >= since)
        .group_by("month", RiskScoreModel.risk_band)
        .order_by("month")
        .all()
    )

    # Pivot from (month, band, count) rows into one object per month
    months: dict = {}
    for r in rows:
        if r.month:
            key = r.month.strftime("%b %y")
            if key not in months:
                months[key] = {
                    "month":    key,
                    "critical": 0,
                    "high":     0,
                    "medium":   0,
                    "low":      0,
                    "none":     0,
                }
            band = (r.risk_band or "none").lower()
            if band in months[key]:
                months[key][band] = r.count

    return list(months.values())


@router.get("/analytics/compliance-summary")
def compliance_summary(db: Session = Depends(get_db)):
    """
    Returns compliance flags grouped by category and severity.
    Powers the "Compliance Flags by Category" breakdown on AnalyticsPage.

    CATEGORIES (from compliance_service.py rule catalog):
      - filing_delay        → VAT returns filed late
      - under_declaration   → declared sales < eTIMS invoiced sales
      - missing_return      → no return filed for a period
      - credit_claim        → excessive input VAT credit claimed
      - invoice_gap         → invoice value inconsistency
      - payment_gap         → VAT collected but not remitted

    SEVERITY LEVELS:
      critical → score impact ≥ 0.25 (immediate audit referral)
      high     → score impact ≥ 0.15
      medium   → score impact ≥ 0.08
      low      → score impact < 0.08

    avg_impact: the average contribution this category adds to a taxpayer's
    Composite Risk Score (CRS). Higher = more severe violation type.
    """
    from backend.app.models.compliance_flag import ComplianceFlagModel

    rows = (
        db.query(
            ComplianceFlagModel.category,
            ComplianceFlagModel.severity,
            sqlfunc.count(ComplianceFlagModel.id).label("count"),
            sqlfunc.avg(ComplianceFlagModel.score_impact).label("avg_impact"),
        )
        .group_by(ComplianceFlagModel.category, ComplianceFlagModel.severity)
        .order_by(sqlfunc.count(ComplianceFlagModel.id).desc())
        .all()
    )
    return [
        {
            "category":   r.category or "unknown",
            "severity":   r.severity or "low",
            "count":      r.count,
            "avg_impact": round(float(r.avg_impact or 0), 3),
        }
        for r in rows
    ]


@router.get("/analytics/risk-map")
def risk_map(db: Session = Depends(get_db)):
    """
    Returns the risk density matrix: average ML score per sector × region cell.
    Powers the "Global Risk Map" heatmap matrix on the Dashboard.

    WHY A MATRIX:
      KRA has both sector-based units (e.g., Manufacturing Department) and
      regional offices (e.g., Nairobi West, Mombasa, Kisumu).
      This matrix shows where BOTH dimensions intersect with high risk —
      e.g., "Retail × Nairobi CBD" being a hot spot suggests widespread
      under-declaration by Nairobi CBD retail shops.

    OUTPUT:
      List of {sector, region, avg_score, count} objects.
      The frontend converts this into a colour-coded grid where darker cells
      indicate higher average risk.

    REGIONS IN DEMO:
      Nairobi CBD, Nairobi West, Nairobi North, Mombasa, Kisumu, Nakuru,
      Eldoret, Thika (based on actual KRA regional office locations)
    """
    from backend.app.models.taxpayer import TaxpayerModel
    from backend.app.models.risk_score import RiskScoreModel

    subq = _latest_subq(db, RiskScoreModel)
    rows = (
        db.query(
            TaxpayerModel.sector,
            TaxpayerModel.region,
            sqlfunc.avg(RiskScoreModel.ml_score).label("avg_score"),
            sqlfunc.count(TaxpayerModel.id).label("count"),
        )
        .join(subq, TaxpayerModel.taxpayer_id == subq.c.taxpayer_id)
        .join(
            RiskScoreModel,
            (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
            & (RiskScoreModel.created_at == subq.c.max_dt),
        )
        .group_by(TaxpayerModel.sector, TaxpayerModel.region)
        .all()
    )
    return [
        {
            "sector":    r.sector or "Unknown",
            "region":    r.region or "Unknown",
            "avg_score": round(float(r.avg_score), 4) if r.avg_score else 0.0,
            "count":     r.count,
        }
        for r in rows
    ]


@router.get("/analytics/network-centrality")
def network_centrality(db: Session = Depends(get_db)):
    """
    Returns taxpayers ranked by their centrality within suspicious compliance clusters.
    Powers the Network Analysis page force-directed graph and hub ranking table.

    WHAT "CENTRALITY" MEANS HERE:
      This is a simplified proxy for graph centrality. We measure how many
      OTHER taxpayers share 2 or more compliance flag categories with a given
      taxpayer. High shared-category overlap suggests:
        - Same accountant/tax advisor filing fraudulent returns for multiple SMEs
        - Coordinated ghost-invoicing rings where entities invoice each other
        - Missing Trader chains (company A buys from B buys from C, all registered
          for VAT but none remit)

    ALGORITHM:
      For each high-risk taxpayer, count how many other high-risk taxpayers
      share at least 2 violation categories. The count = centrality_score.
      Higher centrality = more connections within suspicious clusters.

    WHY NOT A FULL GRAPH ALGORITHM?
      A production system would use NetworkX or a graph database.
      For the prototype, this pairwise overlap approach is computationally
      sufficient for 100 entities and illustrates the same concept.

    FILTER:
      Only considers CRITICAL, HIGH, and MEDIUM risk taxpayers (top 100 by ML score).
      LOW and NONE risk taxpayers are excluded — they are unlikely to be part
      of coordinated fraud networks.

    OUTPUT:
      List of up to 50 taxpayers with their centrality_score, violation_categories,
      risk_band, and latest scores. Sorted by (centrality_score DESC, risk_score DESC).
    """
    from backend.app.models.taxpayer import TaxpayerModel
    from backend.app.models.risk_score import RiskScoreModel
    from backend.app.models.compliance_flag import ComplianceFlagModel

    # Step 1: Get the top 100 medium-to-critical risk taxpayers with their latest scores
    subq = _latest_subq(db, RiskScoreModel)
    risk_rows = (
        db.query(
            TaxpayerModel.taxpayer_id,
            TaxpayerModel.registered_name,
            TaxpayerModel.sector,
            TaxpayerModel.region,
            RiskScoreModel.ml_score,
            RiskScoreModel.final_score,
            RiskScoreModel.risk_band,
        )
        .join(subq, TaxpayerModel.taxpayer_id == subq.c.taxpayer_id)
        .join(
            RiskScoreModel,
            (RiskScoreModel.taxpayer_id == subq.c.taxpayer_id)
            & (RiskScoreModel.created_at == subq.c.max_dt),
        )
        .filter(RiskScoreModel.risk_band.in_(["CRITICAL", "HIGH", "MEDIUM"]))
        .order_by(RiskScoreModel.ml_score.desc())
        .limit(100)
        .all()
    )

    # Step 2: Fetch all compliance flag categories for these taxpayers
    tp_ids = [r.taxpayer_id for r in risk_rows]
    flag_rows = (
        db.query(ComplianceFlagModel.taxpayer_id, ComplianceFlagModel.category)
        .filter(ComplianceFlagModel.taxpayer_id.in_(tp_ids))
        .all()
    )

    # Build a dict: taxpayer_id → set of violation categories
    tp_categories: dict = {}
    for flag in flag_rows:
        tp_categories.setdefault(flag.taxpayer_id, set()).add(flag.category)

    # Step 3: Compute pairwise centrality:
    # For each taxpayer, count shared-category overlaps of ≥2 with every other taxpayer
    result = []
    for r in risk_rows:
        cats_a = tp_categories.get(r.taxpayer_id, set())
        centrality = 0
        for other_id, cats_b in tp_categories.items():
            if other_id != r.taxpayer_id:
                shared = len(cats_a & cats_b)  # intersection of category sets
                if shared >= 2:
                    # Only count if they share at least 2 violation types
                    # (one shared category could be coincidence; 2+ suggests pattern)
                    centrality += shared
        result.append({
            "taxpayer_id":          r.taxpayer_id,
            "name":                 r.registered_name,
            "sector":               r.sector or "Unknown",
            "region":               r.region or "Unknown",
            "risk_score":           round(float(r.ml_score), 4),
            "final_score":          round(float(r.final_score), 4),
            "risk_band":            r.risk_band,
            "violation_categories": sorted(cats_a),  # list of flag category strings
            "centrality_score":     centrality,        # higher = more connected to other suspicious entities
        })

    # Sort: highest centrality first, break ties by highest risk score
    result.sort(key=lambda x: (-x["centrality_score"], -x["risk_score"]))
    return result[:50]  # return top 50 network hubs


@router.get("/audit-trail")
def audit_trail(
    limit: int = Query(100, ge=1, le=500),
    skip: int = Query(0, ge=0),
    event_type: Optional[str] = Query(None, description="SCORED | FLAG_CREATED | all"),
    taxpayer_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Returns a unified, paginated audit trail of all scoring and compliance events.
    Powers the Audit Trail page.

    WHY AN AUDIT TRAIL MATTERS:
      Tax360 makes AI-driven risk assessments that could influence KRA audit
      decisions. Regulators, supervisors, and courts require evidence that:
        1. Every score was computed at a known time
        2. Every compliance flag was triggered by a specific rule
        3. The system is transparent — it is NOT a black box

      This endpoint makes Tax360 auditable and defensible under governance
      requirements. It directly supports the Explainability & Trust pillar
      of the thesis evaluation framework.

    TWO EVENT TYPES MERGED:
      SCORED:       A taxpayer's Composite Risk Score was computed.
                    Metadata: risk_band, final_score, ml_score, rule_score
      FLAG_CREATED: A compliance rule was triggered for a taxpayer.
                    Metadata: rule_id, category, severity, score_impact

    The two streams are merged and sorted chronologically (newest first).

    FILTER OPTIONS:
      event_type  → filter to SCORED-only or FLAG_CREATED-only (default: both)
      taxpayer_id → show audit trail for a specific taxpayer only
      limit/skip  → pagination (e.g., skip=0&limit=100 for first page)

    TAXPAYER NAME ENRICHMENT:
      The raw tables store taxpayer_id (e.g., "KRA-000123"). We do a batch
      lookup to resolve names for the page being returned (not the full 600).
    """
    from backend.app.models.risk_score import RiskScoreModel
    from backend.app.models.compliance_flag import ComplianceFlagModel

    events: list = []

    # ── Collect SCORED events ─────────────────────────────────────────────────
    # Each row in risk_scores = one scoring event (taxpayer was scored at that time)
    if event_type in (None, "SCORED"):
        score_q = db.query(RiskScoreModel).order_by(RiskScoreModel.created_at.desc())
        if taxpayer_id:
            score_q = score_q.filter(RiskScoreModel.taxpayer_id == taxpayer_id)
        for rs in score_q.limit(300).all():
            events.append({
                "event_type":    "SCORED",
                "taxpayer_id":   rs.taxpayer_id,
                "taxpayer_name": None,  # enriched below via batch name lookup
                "detail":        f"Risk band: {rs.risk_band} · Score: {rs.final_score:.3f}",
                "metadata": {
                    "risk_band":   rs.risk_band,
                    "final_score": round(float(rs.final_score), 4),
                    "ml_score":    round(float(rs.ml_score), 4),
                    "rule_score":  round(float(rs.rule_score), 4),
                },
                "created_at": rs.created_at.isoformat() if rs.created_at else None,
            })

    # ── Collect FLAG_CREATED events ───────────────────────────────────────────
    # Each row in compliance_flags = one rule violation detected for one taxpayer
    if event_type in (None, "FLAG_CREATED"):
        flag_q = db.query(ComplianceFlagModel).order_by(ComplianceFlagModel.created_at.desc())
        if taxpayer_id:
            flag_q = flag_q.filter(ComplianceFlagModel.taxpayer_id == taxpayer_id)
        for fl in flag_q.limit(300).all():
            events.append({
                "event_type":    "FLAG_CREATED",
                "taxpayer_id":   fl.taxpayer_id,
                "taxpayer_name": None,
                "detail":        f"{fl.rule_name} · {fl.severity.upper()} · impact +{fl.score_impact:.2f}",
                "metadata": {
                    "rule_id":      fl.rule_id,
                    "category":     fl.category,
                    "severity":     fl.severity,
                    "status":       fl.status,        # open | reviewed | dismissed
                    "score_impact": fl.score_impact,   # how much this flag raised the CRS
                },
                "created_at": fl.created_at.isoformat() if fl.created_at else None,
            })

    # ── Merge and sort chronologically (newest first) ─────────────────────────
    events.sort(key=lambda e: e["created_at"] or "", reverse=True)
    total = len(events)

    # ── Paginate ──────────────────────────────────────────────────────────────
    page_events = events[skip: skip + limit]

    # ── Enrich with taxpayer names (batch lookup for just this page) ──────────
    # We resolve names only for the page being returned, not all 600 events,
    # to avoid an unnecessarily large number of DB queries.
    tp_ids = list({e["taxpayer_id"] for e in page_events})
    tp_map: dict = {}
    for tp_id in tp_ids[:200]:
        tp = TaxpayerRepository.get_by_id(db, tp_id)
        if tp:
            tp_map[tp_id] = tp.registered_name
    for e in page_events:
        e["taxpayer_name"] = tp_map.get(e["taxpayer_id"], e["taxpayer_id"])

    return {"items": page_events, "total": total, "skip": skip, "limit": limit}

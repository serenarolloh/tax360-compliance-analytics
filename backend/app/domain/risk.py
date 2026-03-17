# backend/app/domain/risk.py
"""
Domain model: RiskProfile

This class captures analytic outputs about a taxpayer's risk for a given period.
It aggregates signals from rule checks, anomaly detection, and network indicators.
It is explicitly a decision-support artifact and must be accompanied by explanations
and triggered-rule lists to enable human review.
"""

from dataclasses import dataclass, asdict
from typing import Optional, Dict, List, Any


@dataclass
class RiskProfile:
    """
    Fields:
    - anomaly_score: optional numeric score from unsupervised model (0.0 - 1.0),
                     where higher values indicate greater anomaly.
    - rule_score: deterministic score derived from rule engine (normalized 0.0 - 1.0)
    - composite_risk_score: final fused score (0.0 - 1.0)
    - risk_band: categorical interpretation ("LOW", "MEDIUM", "HIGH")
    - triggered_rules: list of rule names that fired for this taxpayer
    - explanation: optional mapping of feature -> contribution (for explainability)
    """
    anomaly_score: Optional[float] = None
    rule_score: float = 0.0
    composite_risk_score: float = 0.0

    risk_band: str = "LOW"
    triggered_rules: List[str] = None

    explanation: Optional[Dict[str, float]] = None

    def __post_init__(self):
        # avoid mutable default list
        if self.triggered_rules is None:
            self.triggered_rules = []

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable mapping of the risk profile."""
        return asdict(self)

    def band_from_score(self, thresholds: Dict[str, float] = None) -> str:
        """
        Optional helper to compute risk band from composite score when required.
        thresholds: mapping of band -> lower-bound inclusive, e.g.
            {"LOW": 0.0, "MEDIUM": 0.31, "HIGH": 0.61}
        If thresholds is not provided, defaults to standard bands.
        """
        if thresholds is None:
            thresholds = {"LOW": 0.0, "MEDIUM": 0.31, "HIGH": 0.61}

        score = self.composite_risk_score
        if score >= thresholds["HIGH"]:
            return "HIGH"
        if score >= thresholds["MEDIUM"]:
            return "MEDIUM"
        return "LOW"

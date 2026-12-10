import math
import re

from pydantic import Field

from ...core.contracts import Record
from ...integrations.muse_contracts import Text
from typing import Literal

Classification = Literal["official", "estimate", "unverified", "fixture"]


class Metric(Record):
    value: float = Field(allow_inf_nan=False)
    classification: Classification
    source: Text


class Opportunity(Record):
    product: Text
    metrics: dict[str, Metric]


class Hunt(Record):
    opportunities: list[Opportunity] = Field(max_length=200)


class ProductHunter:
    """Rank evidence available for screening and report missing decision inputs."""

    weights = {
        "revenue_growth": 20, "unit_growth": 20, "creator_competition": 8,
        "net_commission": 14, "ticket": 5, "impulse_fit": 5,
        "authorized_assets": 8, "ai_fidelity": 6, "return_risk": 6,
        "saturation": 5, "advertising_allowed": 3,
    }

    @staticmethod
    def normalize(key, value):
        if key in {"revenue_growth", "unit_growth"}:
            return max(-1, min(1, value / 50))
        if key == "creator_competition":
            return 1 - min(2, math.log10(max(1, value)) / 2)
        if key == "net_commission":
            return max(-1, min(1, value / 40))
        if key == "ticket":
            return 1 - min(2, max(0, value) / 150)
        if not 0 <= value <= 1:
            raise ValueError(f"{key} requires a value between 0 and 1")
        return 1 - 2 * value if key in {"return_risk", "saturation"} else 2 * value - 1

    def assess(self, opportunity):
        verified, hypotheses, fixtures = {}, {}, {}
        verified_score = estimate_score = 0.0
        for key, metric in opportunity.metrics.items():
            groups = {"official": verified, "fixture": fixtures, "estimate": hypotheses, "unverified": hypotheses}
            groups[metric.classification][key] = metric.model_dump()
            if key not in self.weights or metric.classification not in {"official", "estimate"}:
                continue
            points = self.weights[key] * self.normalize(key, metric.value)
            if metric.classification == "official":
                verified_score += points
            else:
                estimate_score += points * 0.45
        missing = [key for key in self.weights if key not in verified]
        blocked = [key for key in ("advertising_allowed", "authorized_assets", "ai_fidelity")
                   if key not in verified or verified[key]["value"] != 1]
        for key in ("revenue_growth", "unit_growth"):
            if key not in verified or verified[key]["value"] <= 0:
                blocked.append(key)
        return {"product": opportunity.product, "verified": verified, "hypotheses": hypotheses,
                "fixtures": fixtures, "needs_verification": missing, "emerging_confirmed": not blocked,
                "promotion_blockers": blocked, "verified_score": round(verified_score, 2),
                "screening_score": round(verified_score + estimate_score, 2)}

    def rank(self, opportunities):
        return sorted(map(self.assess, opportunities),
                      key=lambda row: (not row["emerging_confirmed"], -row["screening_score"], row["product"]))


def from_caju(row):
    fields = {
        "crescimento_receita_30d": "revenue_growth", "crescimento_unidades_30d": "unit_growth",
        "criadores_ativos": "creator_competition", "preco_medio_estimado_brl": "ticket",
        "comissao_estimada_por_venda_brl": "gross_commission", "comissao_aberta_pct": "commission_pct",
        "receita_30d_estimada_brl": "historical_revenue", "unidades_30d_estimadas": "historical_units",
    }
    metrics = {}
    classification = "fixture" if row.get("fixture") is True else "estimate"
    for source_key, key in fields.items():
        value = row.get(source_key)
        if isinstance(value, str) and re.fullmatch(r"-?\d+([.,]\d+)?%?", value):
            value = float(value.rstrip("%").replace(",", "."))
        if type(value) in (int, float) and math.isfinite(value):
            metrics[key] = Metric(value=value, classification=classification, source=str(row.get("fonte") or "Caju"))
    return Opportunity(product=row["produto"], metrics=metrics)

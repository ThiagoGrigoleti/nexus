"""Controlled factual narration with local model-assisted creative direction."""
import re
from typing import Annotated

from pydantic import Field, HttpUrl, model_validator

from ...core.contracts import Record

Text = Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]


class EvidenceFact(Record):
    evidence_id: Text
    statement: Text
    source_url: HttpUrl


class FactPack(Record):
    product: Text
    verified_facts: list[EvidenceFact] = Field(min_length=1)
    source_urls: list[HttpUrl] = Field(min_length=1)
    measured_results: list[EvidenceFact]
    limitations: list[Text]
    allowed_ctas: list[Text] = Field(min_length=1)
    unverified_claims: list[Text]

    @model_validator(mode="after")
    def references(self):
        facts = self.verified_facts + self.measured_results
        if len({fact.evidence_id for fact in facts}) != len(facts):
            raise ValueError("Duplicate evidence IDs")
        if any(fact.source_url not in self.source_urls for fact in facts):
            raise ValueError("Evidence references an undeclared source")
        return self


class CreativeBrief(Record):
    trend_id: Text
    persona: Text
    problem: Text
    angle: Text
    visual_hook: Text
    format: Text
    duration: int = Field(gt=0, le=180)
    commercial_goal: Text


class Direction(Record):
    shot_list: list[Text] = Field(min_length=3, max_length=5)
    visual_direction: Text
    sound_direction: Text
    cta: Text
    evidence_ids: list[Text] = Field(min_length=2, max_length=4)


class Script(Direction):
    hook: Text
    narration: Text
    factual_claims: list[EvidenceFact]


RISK = re.compile(
    r"\d|[%$€£]|\b(?:percent|price|prices|paid|free|subscription|android|ios|"
    r"app store|play store|download squoosh|testimonial|customers? said|reviewers? said|"
    r"guarantee[ds]?|always|never|upload(?:s|ed|ing)?|cloud processing|server processing)\b",
    re.IGNORECASE,
)


def assemble(pack, brief, direction):
    facts = {fact.evidence_id: fact for fact in pack.verified_facts + pack.measured_results}
    ids = direction.evidence_ids
    if len(set(ids)) != len(ids) or set(ids) - facts.keys():
        raise ValueError("Evidence IDs are unknown or duplicated")
    if direction.cta not in pack.allowed_ctas:
        raise ValueError("CTA is outside the Fact Pack allowlist")
    creative_lines = [*direction.shot_list, direction.visual_direction, direction.sound_direction]
    if any(RISK.search(line) or any(claim.casefold() in line.casefold() for claim in pack.unverified_claims)
           for line in creative_lines):
        raise ValueError("Creative directions contain a risky or explicitly unverified assertion")
    selected = [facts[key] for key in ids]
    narration = " ".join([brief.problem, *(item.statement for item in selected), direction.cta])
    if len(narration.split()) > brief.duration * 2.5:
        raise ValueError("Narration exceeds the 150 words per minute planning limit")
    return Script(**direction.model_dump(), hook=brief.problem, narration=narration, factual_claims=selected)


def validate_script(pack, brief, script):
    expected = assemble(pack, brief, Direction.model_validate(script.model_dump(include=set(Direction.model_fields))))
    if script != expected:
        raise ValueError("Spoken copy or factual claims differ from the brief or exact Fact Pack evidence")

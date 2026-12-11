"""Phase 4: Strict Persona Registry with synthetic disclosure, provenance, and commercial guardrails."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_PERSONA_DB = Path(__file__).resolve().parents[2] / "data/persona_registry.sqlite3"


class StrictPersonaModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VoiceProfile(StrictPersonaModel):
    engine: Annotated[str, Field(min_length=2, max_length=60)]
    model_id: Annotated[str, Field(min_length=2, max_length=120)]
    license_note: Annotated[str, Field(min_length=5, max_length=260)]
    attribution_required: bool = True


class AssetProvenance(StrictPersonaModel):
    asset: Annotated[str, Field(min_length=2, max_length=120)]
    origin: Annotated[str, Field(min_length=5, max_length=240)]
    license: Annotated[str, Field(min_length=3, max_length=120)]


class PersonaProfile(StrictPersonaModel):
    schema_version: Literal["1.0"] = "1.0"
    persona_id: Annotated[str, Field(pattern=r"^persona-[a-z0-9-]{2,40}$")]
    fictional_name: Annotated[str, Field(min_length=2, max_length=60)]
    is_adult: Literal[True] = True
    is_explicitly_fictional: Literal[True] = True
    real_person_likeness: Literal[False] = False
    synthetic_disclosure_required: Literal[True] = True
    synthetic_disclosure_text: Annotated[str, Field(min_length=10, max_length=200)]
    visual_description: Annotated[str, Field(min_length=15, max_length=400)]
    appearance: dict[str, str] = Field(min_length=3, max_length=12)
    authorized_references: list[str] = Field(min_length=1, max_length=12)
    licensed_voice: VoiceProfile
    personality: list[str] = Field(min_length=2, max_length=8)
    narrative_tone: Annotated[str, Field(min_length=5, max_length=160)]
    language: Literal["en-US", "pt-BR"] = "en-US"
    niche: Annotated[str, Field(min_length=3, max_length=100)]
    commercial_restrictions: list[str] = Field(min_length=2, max_length=10)
    asset_provenance: list[AssetProvenance] = Field(min_length=1, max_length=10)
    publication_authorized: Literal[False] = False


def load_persona(path: Path) -> PersonaProfile:
    return PersonaProfile.model_validate_json(path.read_bytes())


def init_persona_db(db_path: Path = DEFAULT_PERSONA_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS personas (
            persona_id TEXT PRIMARY KEY,
            fictional_name TEXT NOT NULL,
            language TEXT NOT NULL,
            niche TEXT NOT NULL,
            synthetic_disclosure_text TEXT NOT NULL,
            profile_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    return conn


def register_persona(profile: PersonaProfile, db_path: Path = DEFAULT_PERSONA_DB) -> dict:
    conn = init_persona_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    try:
        conn.execute(
            """INSERT INTO personas(persona_id, fictional_name, language, niche, synthetic_disclosure_text, profile_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(persona_id) DO UPDATE SET
                 fictional_name=excluded.fictional_name, language=excluded.language, niche=excluded.niche,
                 synthetic_disclosure_text=excluded.synthetic_disclosure_text, profile_json=excluded.profile_json,
                 updated_at=excluded.updated_at""",
            (
                profile.persona_id,
                profile.fictional_name,
                profile.language,
                profile.niche,
                profile.synthetic_disclosure_text,
                json.dumps(profile.model_dump(), indent=2),
                now,
            ),
        )
        conn.commit()
        return {"status": "REGISTERED", "persona_id": profile.persona_id, "fictional_name": profile.fictional_name}
    finally:
        conn.close()

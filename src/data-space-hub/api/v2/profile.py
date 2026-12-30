"""The data space's profile (core 14) and accession agreement (8.1), read from configuration."""
from functools import lru_cache
from pathlib import Path

from api.core.settings import PtfSettings
from api.v2.schemas import AccessionAgreement, AssuranceLevel, DataSpaceProfile

BUNDLED_PROFILE = Path(__file__).parent / "profiles" / "ceads"


def _directory() -> Path:
    return Path(PtfSettings.profile_dir) if PtfSettings.profile_dir else BUNDLED_PROFILE


@lru_cache
def profile() -> DataSpaceProfile:
    return DataSpaceProfile.model_validate_json((_directory() / "profile.json").read_text(encoding="utf-8"))


@lru_cache
def accession_agreement() -> AccessionAgreement:
    return AccessionAgreement.model_validate_json((_directory() / "accession-agreement.json").read_text(encoding="utf-8"))


def required_assurance(p: DataSpaceProfile, entity_type: str, public_administration: bool, requested_roles: list[str]) -> AssuranceLevel:
    """The highest level that any of the applicant's roles or categories requires (P6)."""
    subjects = set(requested_roles)
    subjects.add("naturalPerson" if entity_type == "naturalPerson" else "participant")
    if public_administration:
        subjects.add("publicAdministration")
    substantial = any(rule.applies_to in subjects and rule.level == "substantial" for rule in p.assurance_levels)
    return "substantial" if substantial else "basic"


def reference_prefix(p: DataSpaceProfile) -> str:
    return p.data_space.id.upper()

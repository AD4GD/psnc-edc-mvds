"""The credential schemas of ptf/spec/schemas, which every credential must pass (core 10.3).

The repository's copy is read in place; the hub image carries it at /app/ptf/spec/schemas.
"""
import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

CORE_CONTEXTS = ["https://www.w3.org/ns/credentials/v2", "https://w3id.org/psnc/credentials/v1"]


class InvalidCredential(ValueError):
    pass


def schema_dir() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "ptf" / "spec" / "schemas"
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("ptf/spec/schemas is not in any directory above the hub")


def _schema_file(credential_type: str) -> Path:
    found = sorted(schema_dir().glob(f"*/{credential_type}.schema.json"))
    if not found:
        raise InvalidCredential(f"No schema defines the credential type {credential_type}.")
    return found[0]


def contexts(credential_type: str) -> list[str]:
    """The core contexts, followed by the profile's for a credential the profile defines."""
    owner = _schema_file(credential_type).parent.name
    return CORE_CONTEXTS if owner == "core" else [*CORE_CONTEXTS, f"https://w3id.org/psnc/profiles/{owner}/v1"]


@lru_cache
def _validator(credential_type: str) -> Draft202012Validator:
    schema = json.loads(_schema_file(credential_type).read_text(encoding="utf-8"))
    # The schemas allow one status entry, but a credential carries one per purpose
    # (portal API.md, "Points the specification leaves open").
    entry = schema["properties"].get("credentialStatus", {})
    schema["properties"]["credentialStatus"] = {"anyOf": [entry, {"type": "array", "minItems": 1, "items": entry}]}
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate(credential: dict, credential_type: str) -> None:
    errors = sorted(_validator(credential_type).iter_errors(credential), key=lambda e: list(e.absolute_path))
    if errors:
        details = "; ".join(f"{'/'.join(map(str, e.absolute_path)) or 'credential'}: {e.message}" for e in errors)
        raise InvalidCredential(f"The {credential_type} does not match its schema: {details}")

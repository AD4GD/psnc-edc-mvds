#!/usr/bin/env python3
"""Checks every schema is valid, every example validates against it and README.md lists its claims."""
import copy
import json
import pathlib
import re
import sys

from jsonschema import Draft202012Validator, FormatChecker

ROOT = pathlib.Path(__file__).parent

PAIRS = [
    ("core/MembershipCredential.schema.json", "core/examples/membership-credential.json"),
    ("core/FederatedCatalogCredential.schema.json", "core/examples/federated-catalog-credential.json"),
    ("core/DelegationCredential.schema.json", "core/examples/delegation-credential.json"),
    ("core/AccessAuthorizationCredential.schema.json", "core/examples/access-authorization-credential.json"),
    (
        "core/AccessAuthorizationCredential.schema.json",
        "core/examples/access-authorization-credential-passed-on.json",
    ),
    (
        "ceads/DataSharingInitiativeCredential.schema.json",
        "ceads/examples/data-sharing-initiative-credential.json",
    ),
]

PASSER = "did:web:connector.passer.example"
ORIGIN = "urn:uuid:00000000-0000-4000-8000-000000000000"


def passed_on_without_origin(credential):
    credential["credentialSubject"].update(passedOnBy=PASSER)
    credential["credentialSubject"].pop("passedOnFrom", None)


def origin_without_passer(credential):
    credential["credentialSubject"].update(passedOnFrom=ORIGIN)
    credential["credentialSubject"].pop("passedOnBy", None)


def passed_on_again(credential):
    credential["credentialSubject"].update(passedOnBy=PASSER, passedOnFrom=ORIGIN, mayPassOn=True)


# Each mutation must make the matching example invalid; a schema that accepts one is too loose.
MUTATIONS = {
    "core/MembershipCredential.schema.json": [
        ("no credentialStatus", lambda c: c.pop("credentialStatus")),
        ("unknown assurance level", lambda c: c["credentialSubject"].update(assuranceLevel="high")),
        ("lower-case country", lambda c: c["credentialSubject"].update(country="pl")),
        ("extra claim", lambda c: c["credentialSubject"].update(purpose="research")),
        ("not a DID", lambda c: c["credentialSubject"].update(id="https://connector.acme.example")),
        ("malformed DID", lambda c: c["credentialSubject"].update(id="did:Web:connector.acme.example")),
        ("wrong type", lambda c: c.update(type=["VerifiableCredential"])),
        ("VC 1.1 context", lambda c: c["@context"].__setitem__(0, "https://www.w3.org/2018/credentials/v1")),
        ("StatusList2021 entry", lambda c: c["credentialStatus"].update(type="StatusList2021Entry")),
        ("no validity end", lambda c: c.pop("validUntil")),
    ],
    "core/FederatedCatalogCredential.schema.json": [
        ("not a membership credential", lambda c: c.update(type=["VerifiableCredential", "FederatedCatalogCredential"])),
        ("not a catalogue credential", lambda c: c.update(type=["VerifiableCredential", "MembershipCredential"])),
        ("no operator claims", lambda c: c["credentialSubject"].pop("legalIdentifier")),
        ("onboarding community", lambda c: c["credentialSubject"].update(memberOf="did:web:community.example.net")),
    ],
    "core/DelegationCredential.schema.json": [
        ("no delegator", lambda c: c["credentialSubject"].pop("delegator")),
        ("transfer without read", lambda c: c["credentialSubject"].update(actions=["transfer"])),
        ("empty data", lambda c: c["credentialSubject"].update(data={})),
        ("data category", lambda c: c["credentialSubject"].update(data={"category": "machinery"})),
        ("listed and all offerings", lambda c: c["credentialSubject"]["data"].update(offerings=["telemetry"])),
        ("empty provider list", lambda c: c["credentialSubject"].update(providers=[])),
        ("no validity end", lambda c: c.pop("validUntil")),
    ],
    "core/AccessAuthorizationCredential.schema.json": [
        ("no provider", lambda c: c["credentialSubject"].pop("provider")),
        ("provider not a DID", lambda c: c["credentialSubject"].update(provider="https://member-0412.example")),
        ("empty data", lambda c: c["credentialSubject"].update(data={})),
        ("data category", lambda c: c["credentialSubject"].update(data={"category": "machinery"})),
        ("listed and all offerings", lambda c: c["credentialSubject"]["data"].update(allOfferings=True)),
        ("all offerings false", lambda c: c["credentialSubject"].update(data={"allOfferings": False})),
        ("acting on behalf", lambda c: c["credentialSubject"].update(onBehalfOf="member-7f3a91")),
        ("passing on depth", lambda c: c["credentialSubject"].update(maxDelegationDepth=1)),
        ("may pass on false", lambda c: c["credentialSubject"].update(mayPassOn=False)),
        ("passed on without origin", passed_on_without_origin),
        ("origin without passer", origin_without_passer),
        ("passed on again", passed_on_again),
        ("no validity end", lambda c: c.pop("validUntil")),
    ],
    "ceads/DataSharingInitiativeCredential.schema.json": [
        ("unknown scope", lambda c: c["credentialSubject"].update(scope="global")),
        ("missing profile context", lambda c: c["@context"].pop()),
    ],
}


CREDENTIAL_SECTION = re.compile(r"^### (\w+)\n(.*?)(?=^##)", re.MULTILINE | re.DOTALL)
CLAIM_ROW = re.compile(r"^\| `([^`]+)` \| (.*) \|$", re.MULTILINE)


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def check_claim_tables():
    """Each claims table on README.md lists the subject claims of its schema, optional ones marked."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    tables = {name: dict(CLAIM_ROW.findall(body)) for name, body in CREDENTIAL_SECTION.findall(readme)}
    failures = 0
    for schema_path, _ in PAIRS:
        schema = load(schema_path)
        subject = schema["properties"]["credentialSubject"]
        table = tables.get(schema["title"])
        if table is None:
            print(f"FAIL README.md: no claims table for {schema['title']}")
            failures += 1
            continue
        for claim in sorted(set(subject["properties"]) ^ set(table)):
            print(f"FAIL README.md: {schema['title']} claim '{claim}' is only in the schema or only in the table")
            failures += 1
        for claim, description in table.items():
            if claim in subject["properties"] and (claim in subject["required"]) == description.startswith("optional"):
                print(f"FAIL README.md: {schema['title']} claim '{claim}' is marked optional differently from the schema")
                failures += 1
    if not failures:
        print("ok   README.md claims tables")
    return failures


def main():
    failures = 0
    for schema_path, example_path in PAIRS:
        schema = load(schema_path)
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        example = load(example_path)

        errors = list(validator.iter_errors(example))
        for error in errors:
            print(f"FAIL {example_path}: {error.message}")
        failures += len(errors)

        for name, mutate in MUTATIONS[schema_path]:
            broken = copy.deepcopy(example)
            mutate(broken)
            if validator.is_valid(broken):
                print(f"FAIL {schema_path}: accepts '{name}'")
                failures += 1

        print(f"ok   {schema_path}")

    for context in sorted(ROOT.glob("*/context.jsonld")):
        json.loads(context.read_text(encoding="utf-8"))
        print(f"ok   {context.relative_to(ROOT)}")

    failures += check_claim_tables()
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()

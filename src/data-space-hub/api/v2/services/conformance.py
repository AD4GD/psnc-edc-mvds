"""The onboarding conformance test (core 4.1), run against the participant's real endpoints.

The hub acts as a test participant, a tenant of the hosted connector with a valid credential and one
test offering (README, "Conformance test"). It asks the participant for its catalogue, and it takes
an agreement between the two as proof that the participant's wallet presents its credential.
"""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Optional, Protocol

import httpx
from api.core.identifiers import derive_participant_context_id
from api.core.logging_config import setup_logging
from api.core.settings import PtfSettings, VirtualConnectorSettings
from api.services.clients import virtual_connector_service
from api.v2 import db, outbound
from api.v2.clock import now
from api.v2.did import DidError, DidResolver, service_endpoints, verification_methods
from api.v2.did import web_resolver
from api.v2.errors import ApiError
from api.v2.schemas import ConformanceCheck, ConformanceResult
from sqlalchemy.ext.asyncio import AsyncSession

logger = setup_logging()

DSP_VERSION = "2025-1"
DSP_PROTOCOL = f"dataspace-protocol-http:{DSP_VERSION}"
DSP_CONTEXT = "https://w3id.org/dspace/2025/1/context.jsonld"
MANAGEMENT_CONTEXT = "https://w3id.org/edc/connector/management/v2"
ODRL_CONTEXT = "http://www.w3.org/ns/odrl.jsonld"
# An agreement counts for this long, so that a renewal can rely on it without the participant (4.2).
AGREEMENT_AGE = timedelta(days=30)
CATALOGUE_SECONDS = 30
NEGOTIATION_SECONDS = 45
NOT_REACHED = "Not tested: the connector is unreachable."


class ConformanceUnavailable(Exception):
    """The hub cannot run the test, which says nothing about the participant."""


@dataclass(frozen=True)
class Subject:
    """The participant under test, detached from the database."""

    did: Optional[str]
    dsp_endpoint: Optional[str]
    credential_service: Optional[str]
    hosted: bool


def subject_of(participant: db.Participant) -> Subject:
    return Subject(participant.did, participant.dsp_endpoint, participant.credential_service, participant.hosting_provider_id is not None)


class ConformanceTester(Protocol):
    async def run(self, subject: Subject) -> ConformanceResult:
        """Raises ConformanceUnavailable."""


def versioned(dsp_endpoint: str) -> str:
    base = dsp_endpoint.rstrip("/")
    return base if base.endswith(f"/{DSP_VERSION}") else f"{base}/{DSP_VERSION}"


def as_list(value: Any) -> list:
    return value if isinstance(value, list) else [] if value is None else [value]


def term(node: Any, name: str) -> Any:
    """A JSON-LD property by its local name, however the connector prefixes it."""
    if not isinstance(node, dict):
        return None
    return next((v for k, v in node.items() if k == name or k.endswith(f":{name}") or k.endswith(f"/{name}") or k.endswith(f"#{name}")), None)


def bare_odrl(value: Any) -> Any:
    """The catalogue's compacted ODRL as the management API accepts it: bare terms, rules in lists."""
    if isinstance(value, list):
        return [bare_odrl(v) for v in value]
    if isinstance(value, dict):
        if set(value) == {"@id"}:
            return bare_odrl(value["@id"])
        bare = {bare_odrl(k): bare_odrl(v) for k, v in value.items()}
        return {k: as_list(v) if k in ("permission", "prohibition", "obligation", "constraint", "duty", "and", "or") else v for k, v in bare.items()}
    if isinstance(value, str):
        return value.removeprefix("odrl:").removeprefix("http://www.w3.org/ns/odrl/2/")
    return value


class ManagementApi:
    """The hosted connector's management API, used on behalf of one of its tenants."""

    def __init__(self, token: str):
        self.token = token

    async def call(self, tenant: str, method: str, path: str, body: Optional[dict] = None, timeout: float = 15) -> tuple[int, Any]:
        url = f"{VirtualConnectorSettings.management_url.rstrip('/')}/v5beta/participants/{tenant}{path}"
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.request(method, url, headers={"Authorization": f"Bearer {self.token}"}, json=body)
        except httpx.TimeoutException:
            return 504, None
        except httpx.HTTPError as e:
            raise ConformanceUnavailable(f"The hosted connector does not answer: {e}") from e
        if response.status_code in (401, 403):
            raise ConformanceUnavailable(f"The hosted connector refused the hub for the tenant {tenant}: {response.status_code}.")
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, None

    async def catalogue(self, tenant: str, did: str, address: str) -> Optional[dict]:
        body = {
            "@context": [MANAGEMENT_CONTEXT],
            "@type": "CatalogRequest",
            "counterPartyAddress": address,
            "counterPartyId": did,
            "protocol": DSP_PROTOCOL,
        }
        status, catalogue = await self.call(tenant, "POST", "/catalog/request", body, timeout=CATALOGUE_SECONDS)
        return catalogue if status == 200 and isinstance(catalogue, dict) else None

    async def negotiate(self, tenant: str, provider_did: str, address: str, dataset: dict) -> bool:
        offer = next(iter(as_list(term(dataset, "hasPolicy"))), None)
        if not isinstance(offer, dict):
            return False
        rules = {k: v for k, v in bare_odrl(offer).items() if k in ("permission", "prohibition", "obligation") and v}
        body = {
            "@context": [MANAGEMENT_CONTEXT],
            "@type": "ContractRequest",
            "counterPartyAddress": address,
            "protocol": DSP_PROTOCOL,
            "policy": {
                "@context": ODRL_CONTEXT,
                "@id": offer.get("@id"),
                "@type": "Offer",
                "assigner": provider_did,
                "target": dataset.get("@id"),
                **rules,
            },
        }
        status, _ = await self.call(tenant, "POST", "/contractnegotiations", body)
        return status == 200

    async def agreed_with(self, tenant: str, did: str, since: datetime) -> bool:
        """Whether a finalised negotiation of the tenant with `did` began after `since`."""
        body = {
            "@context": [MANAGEMENT_CONTEXT],
            "@type": "QuerySpec",
            "sortField": "createdAt",
            "sortOrder": "DESC",
            "filterExpression": [{"@type": "Criterion", "operandLeft": "counterPartyId", "operator": "=", "operandRight": did}],
        }
        status, negotiations = await self.call(tenant, "POST", "/contractnegotiations/request", body)
        if status != 200:
            raise ConformanceUnavailable(f"The hosted connector did not list the negotiations of {tenant}: {status}.")
        earliest = since.timestamp() * 1000
        return any(term(n, "state") == "FINALIZED" and int(term(n, "createdAt") or 0) >= earliest for n in as_list(negotiations))


class HostedConnectorTester:
    def __init__(self, resolver: DidResolver = web_resolver):
        self.resolver = resolver

    async def run(self, subject: Subject) -> ConformanceResult:
        tester = PtfSettings.conformance_participant_context
        if not tester:
            raise ConformanceUnavailable("PTF_CONFORMANCE_PARTICIPANT_CONTEXT is not set.")
        username, password = PtfSettings.conformance_username, PtfSettings.conformance_password
        if not username or not password:
            raise ConformanceUnavailable("PTF_CONFORMANCE_USERNAME and PTF_CONFORMANCE_PASSWORD are not set.")
        try:
            management = ManagementApi(await virtual_connector_service.get_management_token(username, password))
        except Exception as e:
            raise ConformanceUnavailable(f"No token for the hosted connector: {getattr(e, 'detail', None) or e}") from e
        did_resolves, (rejected, catalogue) = await asyncio.gather(self._did_resolves(subject), self._connector(subject, tester, management))
        wallet = await self._wallet(subject, tester, management)
        checks = [did_resolves, wallet, catalogue, rejected]
        return ConformanceResult(ran_at=now(), passed=all(c.passed for c in checks), checks=checks)

    async def _did_resolves(self, subject: Subject) -> ConformanceCheck:
        def result(passed: bool, detail: str) -> ConformanceCheck:
            return ConformanceCheck(id="didResolves", passed=passed, detail=detail)

        if not subject.did:
            return result(False, "No DID registered.")
        try:
            document = await self.resolver.resolve(subject.did)
        except DidError as e:
            return result(False, str(e))
        keys = [m["publicKeyJwk"] for m in verification_methods(document) if isinstance(m.get("publicKeyJwk"), dict)]
        if not keys or any(k.get("crv") not in ("Ed25519", "P-256") for k in keys):
            return result(False, "The DID document must list its keys as JWKs of the types Ed25519 or P-256 (9.4).")
        listed = [e.rstrip("/") for e in service_endpoints(document, "CredentialService")]
        if (subject.credential_service or "").rstrip("/") not in listed:
            return result(False, f"The DID document does not list {subject.credential_service} as its CredentialService (9.1).")
        return result(True, f"{subject.did} resolved over HTTPS.")

    async def _connector(self, subject: Subject, tester: str, management: ManagementApi) -> tuple[ConformanceCheck, ConformanceCheck]:
        def results(rejected: tuple[bool, str], answers: tuple[bool, str]) -> tuple[ConformanceCheck, ConformanceCheck]:
            return (
                ConformanceCheck(id="unauthenticatedRejected", passed=rejected[0], detail=rejected[1]),
                ConformanceCheck(id="catalogueAnswers", passed=answers[0], detail=answers[1]),
            )

        if not subject.did or not subject.dsp_endpoint:
            return results((False, NOT_REACHED), (False, "No answer from the connector."))
        address = versioned(subject.dsp_endpoint)
        message = {"@context": [DSP_CONTEXT], "@type": "CatalogRequestMessage"}
        try:
            response = await outbound.request("POST", f"{address}/catalog/request", body=message)
        except outbound.OutboundError as e:
            return results((False, NOT_REACHED), (False, str(e)))
        if response.status_code == 401:
            rejected = (True, "The connector rejected an unauthenticated catalogue request.")
        else:
            rejected = (False, f"The connector answered {response.status_code} instead of 401 to an unauthenticated catalogue request.")
        # The test participant contacts only an address that the guard of `outbound` has just let through.
        answered = await management.catalogue(tester, subject.did, address) is not None
        detail = "The connector answered an authenticated catalogue request." if answered else f"No catalogue from {address} for an authenticated request."
        return results(rejected, (answered, detail))

    async def _wallet(self, subject: Subject, tester: str, management: ManagementApi) -> ConformanceCheck:
        def result(passed: bool, detail: str) -> ConformanceCheck:
            return ConformanceCheck(id="walletPresents", passed=passed, detail=detail)

        if not subject.did:
            return result(False, "No DID registered.")
        since = now() - AGREEMENT_AGE
        agreed = await management.agreed_with(tester, subject.did, since)
        test_did = f"{VirtualConnectorSettings.did_prefix}{tester}"
        test_address = versioned(f"{VirtualConnectorSettings.dsp_url.rstrip('/')}/{tester}")
        if not agreed and subject.hosted:
            agreed = await self._negotiate_for(subject.did, tester, test_did, test_address, management)
        if agreed:
            return result(True, "The wallet presented a valid MembershipCredential.")
        if subject.hosted:
            return result(False, "The wallet presented no valid MembershipCredential.")
        instruction = f"negotiate the offering of the test participant {test_did} at {test_address}"
        return result(False, f"The wallet has presented no valid MembershipCredential yet. From your connector, {instruction}, then run the test again.")

    async def _negotiate_for(self, did: str, tester: str, test_did: str, test_address: str, management: ManagementApi) -> bool:
        """The hub operates the connector of a hosted participant, so it needs no action from it."""
        tenant = derive_participant_context_id(did)
        started = now() - timedelta(minutes=1)
        catalogue = await management.catalogue(tenant, test_did, test_address)
        dataset = next(iter(as_list(term(catalogue, "dataset"))), None)
        if not isinstance(dataset, dict) or not await management.negotiate(tenant, test_did, test_address, dataset):
            return False
        deadline = asyncio.get_running_loop().time() + NEGOTIATION_SECONDS
        while asyncio.get_running_loop().time() < deadline:
            if await management.agreed_with(tester, did, started):
                return True
            await asyncio.sleep(3)
        return False


tester: ConformanceTester = HostedConnectorTester()


def get_conformance_tester() -> ConformanceTester:
    return tester


async def tested(session: AsyncSession, tester: ConformanceTester, subject: Subject) -> ConformanceResult:
    """The test takes up to a minute, so the transaction ends first and the caller loads its rows again."""
    await session.rollback()
    try:
        return await tester.run(subject)
    except ConformanceUnavailable as e:
        logger.error(f"No conformance test for {subject.did}: {e}")
        raise ApiError(503, "conformanceUnavailable", "The conformance test cannot be run at the moment. Try again later.")

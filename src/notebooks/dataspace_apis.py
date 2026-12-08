"""EDC management API helpers used by the demo notebooks. Targets EDC v0.17.0.

Every connector, single-tenant or virtual (multi-tenant), serves the management
resources per participant context under `/v5beta/participants/{participant_context_id}`.
Build the prefix once with `management_base()` and every helper here takes it.

See README.md for the v0.14.0 -> v0.17.0 differences these helpers encode.
"""

import base64
import json
import re
import time
from collections.abc import Mapping
from getpass import getpass
from urllib.parse import quote

import requests

MANAGEMENT_CONTEXT = ["https://w3id.org/edc/connector/management/v2"]
ODRL_CONTEXT = "http://www.w3.org/ns/odrl.jsonld"

EDC_NS = "https://w3id.org/edc/v0.0.1/ns/"
DCAT_NS = "http://www.w3.org/ns/dcat#"
DCT_NS = "http://purl.org/dc/terms/"
ODRL_NS = "http://www.w3.org/ns/odrl/2/"
DSPACE_NS = "https://w3id.org/dspace/2025/1/"

DSP_PROTOCOL = "dataspace-protocol-http:2025-1"
DSP_VERSION_PATH = "2025-1"

# Federated Catalog REST API version. v3 is also served; v0.14.0's
# /v1alpha/catalog/query is gone.
FEDERATED_CATALOG_API = "v4"

DEMO_DATA_URL = "https://jsonplaceholder.typicode.com/users"

NEGOTIATION_END_STATES = ("FINALIZED", "VERIFIED", "TERMINATED", "ERROR")
# A consumer-pull transfer stops at STARTED - that is when the EDR is available.
TRANSFER_END_STATES = ("STARTED", "COMPLETED", "SUSPENDED", "TERMINATED", "ERROR")

# The data dashboard's default rules. The v5beta contract request needs at least one
# permission and one prohibition and has to echo the offer, so an offer published
# with an empty policy cannot be negotiated.
DEFAULT_PERMISSIONS = [{"action": "use"}]
DEFAULT_PROHIBITIONS = [{"action": "use"}]

_NS_PREFIX = {DCAT_NS: "dcat:", ODRL_NS: "odrl:", DSPACE_NS: "dspace:", EDC_NS: "edc:"}


# -- URLs -------------------------------------------------------------


def management_base(management_url: str, participant_context_id: str) -> str:
    """Prefix for every management resource of one participant context."""
    return f"{management_url.rstrip('/')}/v5beta/participants/{quote(participant_context_id, safe='')}"


def dsp_address(connector_url: str, participant_context_id: str, dsp_path: str = "/api/dsp") -> str:
    """DSP endpoint of one participant context. 0.17.0 routes DSP per context and
    per protocol version: /api/dsp/{context}/2025-1."""
    ctx = quote(participant_context_id, safe="")
    return f"{connector_url.rstrip('/')}{dsp_path}/{ctx}/{DSP_VERSION_PATH}"


def with_dsp_version(counter_party_address: str) -> str:
    """The catalog reports `originator` without the protocol-version segment;
    negotiations and transfers need the versioned path."""
    address = counter_party_address.rstrip("/")
    if address.endswith(f"/{DSP_VERSION_PATH}"):
        return address
    return f"{address}/{DSP_VERSION_PATH}"


def api_key_headers(api_key: str) -> dict:
    return {"Content-Type": "application/json", "Accept": "application/json", "x-api-key": api_key}


def bearer_headers(token: str) -> dict:
    return {"Content-Type": "application/json", "Accept": "application/json", "Authorization": f"Bearer {token}"}


def keycloak_token_url(realm_url: str) -> str:
    return f"{realm_url.rstrip('/')}/protocol/openid-connect/token"


def get_keycloak_token(token_url: str, client_id: str, username: str, password: str):
    """Resource-owner password grant against a connector's Keycloak."""
    return requests.post(
        token_url,
        data={"grant_type": "password", "client_id": client_id, "username": username, "password": password},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )


def refresh_keycloak_token(token_url: str, client_id: str, refresh_token: str):
    return requests.post(
        token_url,
        data={"grant_type": "refresh_token", "client_id": client_id, "refresh_token": refresh_token},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )


class KeycloakBearerHeaders(Mapping):
    """Bearer headers for the management API that renew their own token.

    Pass it wherever a header dict is expected: requests reads the headers on every
    call, so each request gets a token valid for at least `min_validity` seconds.
    Renewal uses the refresh token and falls back to logging in again.
    """

    def __init__(
        self,
        token_url: str,
        username: str,
        password: str,
        client_id: str = "data-space-users",
        min_validity: int = 30,
    ):
        self.token_url = token_url
        self.username = username
        self.client_id = client_id
        self.min_validity = min_validity
        self._password = password
        self._access_token = None
        self._refresh_token = None
        # time.monotonic() deadlines, so a skewed local clock does not matter.
        self._expires_at = 0.0
        self._refresh_expires_at = 0.0

    def login(self) -> "KeycloakBearerHeaders":
        self._renew()
        return self

    @property
    def access_token(self) -> str:
        if time.monotonic() > self._expires_at - self.min_validity:
            self._renew()
        return self._access_token

    @property
    def claims(self) -> dict:
        payload = self.access_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))

    def _renew(self):
        requested_at = time.monotonic()
        response = None
        if self._refresh_token and requested_at < self._refresh_expires_at - self.min_validity:
            response = refresh_keycloak_token(self.token_url, self.client_id, self._refresh_token)
        if response is None or response.status_code != 200:
            response = get_keycloak_token(self.token_url, self.client_id, self.username, self._password)
        if response.status_code != 200:
            raise RuntimeError(
                f"Keycloak login as {self.username} at {self.token_url} failed: "
                f"{response.status_code} {response.text[:300]}"
            )
        body = response.json()
        self._access_token = body["access_token"]
        self._expires_at = requested_at + body["expires_in"]
        self._refresh_token = body.get("refresh_token")
        # Keycloak reports 0 for an offline token, which never expires.
        refresh_lifetime = body.get("refresh_expires_in", 0) or float("inf")
        self._refresh_expires_at = requested_at + refresh_lifetime if self._refresh_token else 0.0

    def _headers(self) -> dict:
        return bearer_headers(self.access_token)

    def __getitem__(self, key):
        return self._headers()[key]

    def __iter__(self):
        return iter(self._headers())

    def __len__(self):
        return len(self._headers())

    def __repr__(self):
        return f"KeycloakBearerHeaders({self.username}@{self.token_url})"


def keycloak_login(realm_url: str, username: str = "", password: str = "", **kwargs) -> KeycloakBearerHeaders:
    """Self-renewing bearer headers for one connector. Asks for whatever is left
    empty and logs in straight away, so wrong credentials fail here."""
    username = username or input(f"Username for {realm_url}: ")
    password = password or getpass(f"Password for {username}: ")
    return KeycloakBearerHeaders(keycloak_token_url(realm_url), username, password, **kwargs).login()


# -- JSON-LD access ---------------------------------------------------


def as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def jsonld_value(raw):
    """Unwrap the list / {"@value": ...} wrappers a JSON-LD response may use."""
    if isinstance(raw, list):
        raw = raw[0] if raw else None
    if isinstance(raw, dict):
        if "@value" in raw:
            return raw["@value"]
        if "@id" in raw and len(raw) == 1:
            return raw["@id"]
    return raw


def jsonld_get(item, term: str, *namespaces: str):
    """Read a term in bare (`@vocab`), compacted (`dcat:dataset`) or expanded
    (full IRI) form - responses mix all three depending on the endpoint."""
    if not isinstance(item, dict):
        return None
    if term in item:
        return item[term]
    for namespace in namespaces or (EDC_NS,):
        for key in (f"{_NS_PREFIX.get(namespace, '')}{term}", f"{namespace}{term}"):
            if key in item:
                return item[key]
    return None


def compact_odrl(value):
    """Rules from the federated catalog are expanded JSON-LD. v5beta validates the
    bare ODRL terms (`{"action": "use"}`) against a JSON schema."""
    if isinstance(value, list):
        return [compact_odrl(item) for item in value]
    if not isinstance(value, dict):
        return value
    if set(value) == {"@id"} and value["@id"].startswith((ODRL_NS, "odrl:")):
        return _odrl_term(value["@id"])
    return {_odrl_term(key): compact_odrl(item) for key, item in value.items()}


def _odrl_term(iri: str) -> str:
    return iri.removeprefix(ODRL_NS).removeprefix("odrl:")


# -- Assets -----------------------------------------------------------


def created_id(response) -> str:
    """The id the connector generated for a created asset, policy or contract definition."""
    response.raise_for_status()
    return response.json()["@id"]


def create_asset(
    asset_name: str,
    management: str,
    default_headers: dict,
    content_type: str = "application/json",
    base_url: str = DEMO_DATA_URL,
    base_url_downloadable: bool = True,
    additional_metadata: dict = None,
    version: str = "1.0",
    proxy: bool = True,
    data_address: dict = None,
    distributions: list = None,
    proxy_path: bool = False,
):
    """The connector generates the asset id (see created_id); asset_name is the label (name and dct:title).

    additional_metadata: DCAT/DCT fields written flat into the properties, e.g. {"dct:description": "..."}.
    distributions: [{"@id": "items", "url": "https://...", "dct:title": "...", "dcat:mediaType": "..."}];
    the url goes only to the DataAddress, the rest is published in the catalog.
    base_url_downloadable=False: a transfer must name a distribution (the base URL is a landing page).
    proxy: query parameters allowed (proxyQueryParams).
    proxy_path: a custom sub-path of the base URL allowed (proxyPath); off, consumers choose among the distributions.
    """
    return requests.post(
        headers=default_headers,
        data=json.dumps(
            _asset_body(None, asset_name, content_type, base_url, additional_metadata, version, proxy, data_address,
                        base_url_downloadable, distributions, proxy_path)
        ),
        url=f"{management}/assets",
    )


def update_asset(
    asset_id: str,
    management: str,
    default_headers: dict,
    asset_name: str = "",
    content_type: str = "application/json",
    base_url: str = DEMO_DATA_URL,
    base_url_downloadable: bool = True,
    additional_metadata: dict = None,
    version: str = "1.0",
    proxy: bool = True,
    data_address: dict = None,
    distributions: list = None,
    proxy_path: bool = False,
):
    """Replaces the asset; the arguments are those of create_asset."""
    return requests.put(
        headers=default_headers,
        data=json.dumps(
            _asset_body(asset_id, asset_name or asset_id, content_type, base_url, additional_metadata, version, proxy,
                        data_address, base_url_downloadable, distributions, proxy_path)
        ),
        url=f"{management}/assets",
    )


def _asset_body(asset_id, asset_name, content_type, base_url, additional_metadata, version, proxy, data_address,
                base_url_downloadable=True, distributions=None, proxy_path=False):
    """asset_id None leaves @id out (create)."""
    properties = {"name": asset_name, "contenttype": content_type, "version": version, **(additional_metadata or {})}
    # name and dct:title are the same label; the title wins when both are given
    properties["name"] = properties.get("dct:title", asset_name)
    address = dict(data_address or {
        "type": "HttpData",
        "name": asset_name,
        "baseUrl": base_url,
        "contentType": content_type,
        "proxyPath": "true" if proxy_path else "false",
        "proxyQueryParams": "true" if proxy else "false",
    })
    if distributions:
        properties["dcat:distribution"] = [{key: value for key, value in d.items() if key != "url"} for d in distributions]
        # a JSON string: EDC would rewrite a nested object into JSON-LD
        address["distributionUrls"] = json.dumps({d["@id"]: d["url"] for d in distributions})
    if not base_url_downloadable:
        address["baseUrlDownloadable"] = "false"
    return {
        "@context": MANAGEMENT_CONTEXT,
        "@type": "Asset",
        **({"@id": asset_id} if asset_id else {}),
        "properties": properties,
        "dataAddress": address,
    }


def get_asset(asset_id: str, management: str, default_headers: dict):
    return requests.get(headers=default_headers, url=f"{management}/assets/{quote(asset_id, safe='')}")


def delete_asset(asset_id: str, management: str, default_headers: dict):
    return requests.delete(headers=default_headers, url=f"{management}/assets/{quote(asset_id, safe='')}")


def asset_criterion(property_iri: str, value: str, operator: str = "=") -> dict:
    """A filter for list_assets. The operand is a compact key with a known prefix ("dct:title", "edc:name") or the
    full IRI; a bare "name" matches nothing ("id" works). operator: "=", "like" (with %; case-insensitive in asset queries), "in", ..."""
    return {"@type": "Criterion", "operandLeft": property_iri, "operator": operator, "operandRight": value}


def list_assets(management: str, default_headers: dict, limit: int = 100, offset: int = 0, filter_expression: list = None,
                sort_field: str = None, sort_order: str = "ASC"):
    """e.g. filter_expression=[asset_criterion("dct:title", "%river%", "like")], sort_field="dct:title".
    sort_field follows the rule of the filter operand. Assets without the field come last in ASC and first in DESC,
    in no defined order among themselves, so pages of such a sort can overlap: sort by a field every asset has."""
    return requests.post(
        headers=default_headers,
        data=json.dumps(query_spec(limit=limit, offset=offset, filter_expression=filter_expression,
                                   sort_field=sort_field, sort_order=sort_order)),
        url=f"{management}/assets/request",
    )


def query_spec(limit: int = 100, offset: int = 0, filter_expression: list = None, sort_field: str = None,
               sort_order: str = "ASC") -> dict:
    body = {"@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec", "offset": offset, "limit": limit}
    if filter_expression:
        body["filterExpression"] = filter_expression
    if sort_field:
        body.update(sortField=sort_field, sortOrder=sort_order)
    return body


# -- Policies and contract definitions --------------------------------


def create_policy(
    policy_name: str,
    management: str,
    default_headers: dict,
    permissions: list = None,
    prohibitions: list = None,
    obligations: list = None,
):
    # The connector generates the id; the name is a private property, searchable with
    # privateProperties.'https://w3id.org/edc/v0.0.1/ns/name' and never published in the catalog.
    # v5beta rejects empty rule lists, so only the non-empty ones are sent.
    rules = {"permission": permissions, "prohibition": prohibitions, "obligation": obligations}
    return requests.post(
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "PolicyDefinition",
                "privateProperties": {"name": policy_name},
                "policy": {
                    "@context": ODRL_CONTEXT,
                    "@type": "Set",
                    **{key: value for key, value in rules.items() if value},
                },
            }
        ),
        url=f"{management}/policydefinitions",
    )


def delete_policy(policy_id: str, management: str, default_headers: dict):
    return requests.delete(headers=default_headers, url=f"{management}/policydefinitions/{quote(policy_id, safe='')}")


def create_contract_definition(
    management: str,
    asset_id: str,
    policy_id: str,
    default_headers: dict,
):
    return requests.post(
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "ContractDefinition",
                "accessPolicyId": policy_id,
                "contractPolicyId": policy_id,
                "assetsSelector": [
                    {
                        "@type": "Criterion",
                        "operandLeft": f"{EDC_NS}id",
                        # "=" with a string, unlike "in" with a list, can be matched by find_ids
                        "operator": "=",
                        "operandRight": asset_id,
                    }
                ],
            }
        ),
        url=f"{management}/contractdefinitions",
    )


def delete_contract_definition(contract_definition_id: str, management: str, default_headers: dict):
    return requests.delete(
        headers=default_headers,
        url=f"{management}/contractdefinitions/{quote(contract_definition_id, safe='')}",
    )


def find_ids(entity: str, operand_left: str, value: str, management: str, default_headers: dict) -> list:
    """Ids of the assets, policydefinitions or contractdefinitions whose operand_left equals value."""
    response = requests.post(
        headers=default_headers,
        data=json.dumps(query_spec(filter_expression=[
            {"@type": "Criterion", "operandLeft": operand_left, "operator": "=", "operandRight": value}])),
        url=f"{management}/{entity}/request",
    )
    response.raise_for_status()
    return [item["@id"] for item in as_list(response.json())]


# -- DCAT records -----------------------------------------------------
# A DCAT dataset record as an asset of the distribution model (extensions/dcat-distributions/README.md):
# descriptive fields flat in the properties, each distribution's URL in dataAddress.distributionUrls.

DISTRIBUTION_ID = re.compile(r"^[A-Za-z0-9._~:-]{1,128}$")
# the connector adds these to the catalog entries and rejects them in an asset
_DISTRIBUTION_CONNECTOR_FIELDS = ("@type", "dcat:accessURL", "dcat:downloadURL", "dcat:accessService", "dct:format")
IDENTIFIER_KEY = "'http://purl.org/dc/terms/identifier'"


def _link(value):
    value = value[0] if isinstance(value, list) and value else value
    return value.get("@id") if isinstance(value, Mapping) else value


def _is_url(value) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def distribution_id(raw: str, taken) -> str:
    """raw when it is a valid distribution id, otherwise a slug of it that is not in taken."""
    if DISTRIBUTION_ID.match(raw) and raw not in taken:
        return raw
    slug = re.sub(r"[^A-Za-z0-9._~:-]+", "-", re.sub(r"^https?://", "", raw)).strip("-")[:120] or "distribution"
    candidate, n = slug, 1
    while candidate in taken:
        n += 1
        candidate = f"{slug}-{n}"
    return candidate


def dcat_record_asset(record: dict, asset_id: str = None, fallback_url: str = DEMO_DATA_URL) -> dict:
    """The asset body for a create (asset_id None) or an update of a DCAT dataset record."""
    identifier = jsonld_value(record.get("dct:identifier")) or record.get("@id")
    properties = {key: value for key, value in record.items()
                  if key not in ("@id", "@type", "dcat:distribution")}
    properties["dct:identifier"] = identifier
    properties["name"] = jsonld_value(record.get("dct:title")) or identifier

    distributions, urls = [], {}
    for source in as_list(record.get("dcat:distribution")):
        url = _link(source.get("dcat:accessURL")) or _link(source.get("dcat:downloadURL"))
        if not _is_url(url):
            continue
        raw_id = source.get("@id") or url
        entry = {key: value for key, value in source.items() if key not in ("@id", *_DISTRIBUTION_CONNECTOR_FIELDS)}
        entry["@id"] = distribution_id(raw_id, urls)
        if entry["@id"] != raw_id:
            entry["dct:identifier"] = raw_id
        # dct:format in DSP names the transfer type; the file format is dcat:mediaType
        if "dct:format" in source and "dcat:mediaType" not in source:
            entry["dcat:mediaType"] = source["dct:format"]
        distributions.append(entry)
        urls[entry["@id"]] = url
    data_address = {"type": "HttpData", "baseUrl": _link(record.get("dcat:landingPage")) or fallback_url,
                    "proxyPath": "false", "proxyQueryParams": "false"}
    if distributions:
        properties["dcat:distribution"] = distributions
        # a landing page is not data
        data_address["baseUrlDownloadable"] = "false"
        data_address["distributionUrls"] = json.dumps(urls)
    return {"@context": MANAGEMENT_CONTEXT, "@type": "Asset", **({"@id": asset_id} if asset_id else {}),
            "properties": properties, "dataAddress": data_address}


def put_dcat_record(record: dict, management: str, default_headers: dict, asset_id: str = None):
    """Creates (asset_id None) or updates the asset of a DCAT dataset record."""
    return requests.request(
        "PUT" if asset_id else "POST", url=f"{management}/assets", headers=default_headers,
        data=json.dumps(dcat_record_asset(record, asset_id)),
    )


# -- Catalog ----------------------------------------------------------


def fetch_catalog(federated_catalog_url: str, default_headers: dict, limit: int = 1000, offset: int = 0):
    """Query the Federated Catalog cache with its API key: public offers only. `federated_catalog_url`
    ends in /api/catalog - since 0.17.0 the FC REST API lives in the management context."""
    return requests.post(
        f"{federated_catalog_url.rstrip('/')}/{FEDERATED_CATALOG_API}/catalogs/request",
        headers=default_headers,
        data=json.dumps(query_spec(limit=limit, offset=offset)),
    )


def fetch_federated_catalog(management: str, federated_catalog_dsp: str, federated_catalog_did: str,
                            default_headers: dict, limit: int = 1000, offset: int = 0):
    """The Federated Catalog over DSP, through this participant's connector: the catalog checks the
    connector's credentials and lists only the offers whose access policy the participant satisfies.
    Each provider's catalog comes nested in the response; get_offer() and list_catalog_assets() take it."""
    return requests.post(
        f"{management}/catalog/request",
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "CatalogRequest",
                "counterPartyAddress": federated_catalog_dsp,
                "counterPartyId": federated_catalog_did,
                "protocol": DSP_PROTOCOL,
                "querySpec": {"@type": "QuerySpec", "limit": limit, "offset": offset},
            }
        ),
    )


def provider_catalogs(fetched_catalog) -> list:
    """The providers' catalogs: nested in a Federated Catalog DSP response, the catalogs themselves otherwise."""
    catalogs = []
    for catalog in as_list(fetched_catalog):
        nested = as_list(jsonld_get(catalog, "catalog", DCAT_NS))
        catalogs.extend(nested if nested else [catalog])
    return catalogs


def request_connector_catalog(management: str, counter_party_address: str, counter_party_id: str, default_headers: dict):
    """Ask one counterparty for its catalog over DSP, bypassing the FC cache."""
    return requests.post(
        f"{management}/catalog/request",
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "CatalogRequest",
                "counterPartyAddress": with_dsp_version(counter_party_address),
                "counterPartyId": counter_party_id,
                "protocol": DSP_PROTOCOL,
            }
        ),
    )


def request_dataset(
    management: str, counter_party_address: str, counter_party_id: str, dataset_id: str, default_headers: dict
):
    return requests.post(
        f"{management}/catalog/dataset/request",
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "DatasetRequest",
                "@id": dataset_id,
                "counterPartyAddress": with_dsp_version(counter_party_address),
                "counterPartyId": counter_party_id,
                "protocol": DSP_PROTOCOL,
            }
        ),
    )


def get_offer(fetched_catalog, asset_id: str, counter_party_address: str = None):
    """Find a dataset in a catalog and return what negotiating it needs: the
    offer id, the provider DID, its versioned DSP address and the policy rules.
    A catalog requested straight from the provider has no `originator`, so pass
    the address it was requested from."""
    for catalog in provider_catalogs(fetched_catalog):
        for dataset in as_list(jsonld_get(catalog, "dataset", DCAT_NS)):
            if not isinstance(dataset, dict) or dataset.get("@id") != asset_id:
                continue
            policies = as_list(jsonld_get(dataset, "hasPolicy", ODRL_NS))
            if not policies:
                continue
            policy = policies[0]
            originator = jsonld_value(jsonld_get(catalog, "originator", EDC_NS)) or counter_party_address
            return {
                "asset_id": asset_id,
                "offer_id": policy["@id"],
                "provider_id": jsonld_value(jsonld_get(catalog, "participantId", DSPACE_NS, EDC_NS)),
                "counter_party_address": with_dsp_version(originator) if originator else None,
                "permission": compact_odrl(as_list(jsonld_get(policy, "permission", ODRL_NS))),
                "prohibition": compact_odrl(as_list(jsonld_get(policy, "prohibition", ODRL_NS))),
                "obligation": compact_odrl(as_list(jsonld_get(policy, "obligation", ODRL_NS))),
                "dataset": dataset,
            }
    return None


def get_offer_id(fetched_catalog, asset_id: str):
    offer = get_offer(fetched_catalog, asset_id)
    return offer["offer_id"] if offer else None


def list_catalog_assets(fetched_catalog) -> list:
    """(asset_id, name) of every dataset in the catalog - handy for a quick look."""
    assets = []
    for catalog in provider_catalogs(fetched_catalog):
        for dataset in as_list(jsonld_get(catalog, "dataset", DCAT_NS)):
            if isinstance(dataset, dict) and dataset.get("@id"):
                assets.append((dataset["@id"], jsonld_value(jsonld_get(dataset, "name", EDC_NS))))
    return assets


# -- Contract negotiation ---------------------------------------------


def negotiate_contract(
    offer_id: str,
    management: str,
    counter_party_address: str,
    permissions: list,
    default_headers: dict,
    asset_id: str,
    provider_id: str,
    prohibitions: list = None,
    obligations: list = None,
):
    """Start a negotiation. The policy has to echo the offer from the catalog,
    otherwise the provider terminates the negotiation."""
    # v5beta rejects empty rule lists, so only the non-empty ones are sent.
    rules = {"permission": permissions, "prohibition": prohibitions, "obligation": obligations}
    return requests.post(
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "ContractRequest",
                "counterPartyAddress": with_dsp_version(counter_party_address),
                "protocol": DSP_PROTOCOL,
                "policy": {
                    "@context": ODRL_CONTEXT,
                    "@id": offer_id,
                    "@type": "Offer",
                    "assigner": provider_id,
                    "target": asset_id,
                    **{key: value for key, value in rules.items() if value},
                },
            }
        ),
        url=f"{management}/contractnegotiations",
    )


def negotiate_offer(offer: dict, management: str, default_headers: dict):
    """Negotiate an offer returned by `get_offer()` - nothing hardcoded."""
    return negotiate_contract(
        offer["offer_id"],
        management,
        offer["counter_party_address"],
        offer["permission"],
        default_headers,
        offer["asset_id"],
        offer["provider_id"],
        prohibitions=offer["prohibition"],
        obligations=offer["obligation"],
    )


def get_contract_agreement_id(contract_negotiation_id: str, management: str, default_headers: dict):
    return requests.get(headers=default_headers, url=f"{management}/contractnegotiations/{contract_negotiation_id}")


def get_negotiation_state(contract_negotiation_id: str, management: str, default_headers: dict):
    return requests.get(
        headers=default_headers,
        url=f"{management}/contractnegotiations/{contract_negotiation_id}/state",
    )


def wait_for_negotiation(
    contract_negotiation_id: str, management: str, default_headers: dict, timeout: int = 120, interval: int = 3
):
    """Poll the negotiation state instead of sleeping for a fixed minute."""
    deadline = time.time() + timeout
    while True:
        response = get_negotiation_state(contract_negotiation_id, management, default_headers)
        state = jsonld_value(jsonld_get(response.json(), "state", EDC_NS)) if response.status_code == 200 else None
        if state in NEGOTIATION_END_STATES or time.time() > deadline:
            return state
        time.sleep(interval)


def negotiation_error(negotiation: dict):
    """`errorDetail` of a TERMINATED negotiation, unwrapped to the DSP reason."""
    detail = jsonld_value(jsonld_get(negotiation, "errorDetail", EDC_NS))
    if not detail:
        return None
    try:
        return json.loads(detail).get("dspace:reason", detail)
    except (TypeError, ValueError):
        return detail


def get_contracts(management: str, default_headers: dict = None, limit: int = 1000):
    return requests.post(
        f"{management}/contractagreements/request",
        headers=default_headers,
        data=json.dumps(query_spec(limit=limit)),
    )


def check_existing_negotiation(asset_id: str, management: str, default_headers: dict):
    """Contract agreement id of an earlier negotiation for this asset, if any."""
    response = get_contracts(management, default_headers)
    if response.status_code != 200:
        print("Error fetching agreements:", response.status_code, response.text)
        return None
    for contract in as_list(response.json()):
        if jsonld_value(jsonld_get(contract, "assetId", EDC_NS)) == asset_id:
            return contract["@id"]
    return None


# -- Transfers --------------------------------------------------------


def request_consumer_pull_transfer(
    management: str,
    counter_party_address: str,
    contract_agreement_id: str,
    default_headers: dict,
    callback_url: str = None,
    transfer_type: str = "HttpData-PULL",
):
    """Consumer-pull transfer. 0.17.0 derives the destination from
    `transferType`; `connectorId` and `assetId` are no longer sent."""
    body = {
        "@context": MANAGEMENT_CONTEXT,
        "@type": "TransferRequest",
        "counterPartyAddress": with_dsp_version(counter_party_address),
        "contractId": contract_agreement_id,
        "protocol": DSP_PROTOCOL,
        "transferType": transfer_type,
        "callbackAddresses": [],
    }
    if callback_url:
        body["callbackAddresses"] = [{"events": ["transfer.process.started"], "uri": callback_url}]
    return requests.post(headers=default_headers, data=json.dumps(body), url=f"{management}/transferprocesses")


def request_consumer_push_transfer(
    management: str,
    counter_party_address: str,
    contract_agreement_id: str,
    data_destination_endpoint: str,
    default_headers: dict,
    transfer_type: str = "HttpData-PUSH",
):
    return requests.post(
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "TransferRequest",
                "counterPartyAddress": with_dsp_version(counter_party_address),
                "contractId": contract_agreement_id,
                "protocol": DSP_PROTOCOL,
                "transferType": transfer_type,
                "dataDestination": {"type": "HttpData", "baseUrl": data_destination_endpoint},
            }
        ),
        url=f"{management}/transferprocesses",
    )


def get_transfer(transfer_id: str, management: str, default_headers: dict = None):
    return requests.get(f"{management}/transferprocesses/{transfer_id}", headers=default_headers)


def get_transfers(management: str, default_headers: dict = None, limit: int = 1000):
    return requests.post(
        f"{management}/transferprocesses/request",
        headers=default_headers,
        data=json.dumps(query_spec(limit=limit)),
    )


def get_transfer_state(management: str, transfer_id: str, default_headers: dict):
    return requests.get(f"{management}/transferprocesses/{transfer_id}/state", headers=default_headers).json()


def wait_for_transfer(transfer_id: str, management: str, default_headers: dict, timeout: int = 90, interval: int = 3):
    deadline = time.time() + timeout
    while True:
        state = jsonld_value(jsonld_get(get_transfer_state(management, transfer_id, default_headers), "state", EDC_NS))
        if state in TRANSFER_END_STATES or time.time() > deadline:
            return state
        time.sleep(interval)


def check_existing_transfer(
    asset_id: str, contract_id: str, callback_address: str, management: str, default_headers: dict
):
    """Id of a live transfer for this asset/agreement/callback triple, if any."""
    response = get_transfers(management, default_headers)
    if response.status_code != 200:
        print("Error fetching transfers:", response.status_code, response.text)
        return None
    for transfer in as_list(response.json()):
        if jsonld_value(jsonld_get(transfer, "assetId", EDC_NS)) != asset_id:
            continue
        if jsonld_value(jsonld_get(transfer, "contractId", EDC_NS)) != contract_id:
            continue
        uris = [
            jsonld_value(jsonld_get(cb, "uri", EDC_NS))
            for cb in as_list(jsonld_get(transfer, "callbackAddresses", EDC_NS))
        ]
        if callback_address in uris or (not callback_address and not uris):
            return transfer["@id"]
    return None


def get_transfer_data_credentials(
    management_url: str, transfer_id: str, default_headers: dict, participant_context_id: str
):
    """EDR (endpoint + bearer) of a started transfer."""
    response = requests.get(
        url=f"{management_base(management_url, participant_context_id)}/edrs/{transfer_id}/dataaddress",
        headers=default_headers,
    )
    return _flatten_data_address(response.json())


def _flatten_data_address(data_address: dict) -> dict:
    """DataAddress fields come back bare or as expanded EDC IRIs depending on the
    endpoint - normalise to bare keys."""
    if not isinstance(data_address, dict):
        return {}
    flat = dict(data_address)
    for term in ("endpoint", "authorization", "authType", "endpointType", "type"):
        value = jsonld_value(jsonld_get(data_address, term, EDC_NS))
        if value is not None:
            flat[term] = value
    return flat


def get_data_locally(public_url: str, authorization: str, method: str = "GET", body=None, params: dict = None):
    headers = {"Authorization": authorization}
    if body is not None:
        headers["Content-Type"] = "application/json"
    return requests.request(method, public_url, headers=headers, data=body, params=params)


# -- Virtual connector: participant contexts (v5beta) -----------------


def list_participant_contexts(management_url: str, default_headers: dict, offset: int = 0, limit: int = 50):
    return requests.get(
        f"{management_url.rstrip('/')}/v5beta/participants?offset={offset}&limit={limit}",
        headers=default_headers,
    )


def create_participant_context(management_url: str, participant_context_id: str, did: str, default_headers: dict):
    """`@id` is what sets the participant context id. Sending
    `participantContextId` instead makes the connector mint its own GUID, and
    sending both returns 500."""
    return requests.post(
        f"{management_url.rstrip('/')}/v5beta/participants",
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "ParticipantContext",
                "@id": participant_context_id,
                "identity": did,
                "properties": {"name": did},
            }
        ),
    )


def update_participant_context(
    management_url: str, participant_context_id: str, did: str, default_headers: dict, state: str = "ACTIVATED"
):
    return requests.put(
        f"{management_url.rstrip('/')}/v5beta/participants/{quote(participant_context_id, safe='')}",
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "ParticipantContext",
                "@id": participant_context_id,
                "identity": did,
                "state": state,
                "properties": {"name": did},
            }
        ),
    )


def delete_participant_context(management_url: str, participant_context_id: str, default_headers: dict):
    return requests.delete(
        f"{management_url.rstrip('/')}/v5beta/participants/{quote(participant_context_id, safe='')}",
        headers=default_headers,
    )


def participant_config_entries(
    did: str,
    sts_token_url: str,
    sts_client_secret_alias: str,
    public_key_alias: str,
    private_key_alias: str,
    dataspace_profile: str = "http-dsp-profile-2025-1",
) -> dict:
    """Runtime config of one participant context. The dataspace profile is
    associated here - this connector has no /profiles endpoint."""
    return {
        "edc.dataspace.profiles": dataspace_profile,
        "edc.participant.id": did,
        "edc.iam.sts.oauth.token.url": sts_token_url,
        "edc.iam.sts.oauth.client.id": did,
        "edc.iam.sts.oauth.client.secret.alias": sts_client_secret_alias,
        "edc.transfer.proxy.token.verifier.publickey.alias": public_key_alias,
        "edc.transfer.proxy.token.signer.privatekey.alias": private_key_alias,
    }


def get_participant_config(management_url: str, participant_context_id: str, default_headers: dict):
    return requests.get(
        f"{management_url.rstrip('/')}/v5beta/participants/{quote(participant_context_id, safe='')}/config",
        headers=default_headers,
    )


def set_participant_config(management_url: str, participant_context_id: str, entries: dict, default_headers: dict):
    return requests.put(
        f"{management_url.rstrip('/')}/v5beta/participants/{quote(participant_context_id, safe='')}/config",
        headers=default_headers,
        data=json.dumps(
            {
                "@context": MANAGEMENT_CONTEXT,
                "@type": "ParticipantContextConfig",
                "entries": entries,
                "privateEntries": {},
            }
        ),
    )


def register_participant_dataplane(
    management_url: str,
    participant_context_id: str,
    dataplane_id: str,
    control_endpoint: str,
    default_headers: dict,
    transfer_types: list = None,
):
    return requests.put(
        f"{management_url.rstrip('/')}/v5beta/participants/{quote(participant_context_id, safe='')}/dataplanes",
        headers=default_headers,
        data=json.dumps(
            {
                "dataplaneId": dataplane_id,
                "endpoint": control_endpoint,
                "transferTypes": transfer_types
                or ["HttpData-PULL", "HttpData-PULL-HttpData", "HttpData-PUSH", "HttpData-PUSH-HttpData"],
                "labels": [],
                "authorization": None,
            }
        ),
    )


def delete_participant_dataplane(
    management_url: str, participant_context_id: str, dataplane_id: str, default_headers: dict
):
    ctx = quote(participant_context_id, safe="")
    return requests.delete(
        f"{management_url.rstrip('/')}/v5beta/participants/{ctx}/dataplanes/{quote(dataplane_id, safe='')}",
        headers=default_headers,
    )


# -- Identity Hub (read-only checks) ----------------------------------


def ih_list_participants(identity_api_url: str, default_headers: dict, offset: int = 0, limit: int = 50):
    return requests.get(
        f"{identity_api_url.rstrip('/')}/v1alpha/participants?offset={offset}&limit={limit}",
        headers=default_headers,
    )


def ih_get_participant(identity_api_url: str, participant_context_id: str, default_headers: dict):
    return requests.get(
        f"{identity_api_url.rstrip('/')}/v1alpha/participants/{quote(participant_context_id, safe='')}",
        headers=default_headers,
    )


def ih_list_credentials(identity_api_url: str, participant_context_id: str, default_headers: dict):
    return requests.get(
        f"{identity_api_url.rstrip('/')}/v1alpha/participants/{quote(participant_context_id, safe='')}/credentials",
        headers=default_headers,
    )


def ih_query_did_documents(identity_api_url: str, default_headers: dict):
    return requests.post(
        f"{identity_api_url.rstrip('/')}/v1alpha/participants/anonymous/dids/query",
        headers=default_headers,
        data=json.dumps({}),
    )


def get_sts_token(sts_token_url: str, client_id: str, client_secret: str, audience: str):
    return requests.post(
        sts_token_url,
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
            "audience": audience,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )


# -- Federated Catalog target nodes -----------------------------------


def list_fc_targets(targets_url: str, default_headers: dict):
    return requests.get(f"{targets_url.rstrip('/')}/v1/targets", headers=default_headers)


def add_fc_target(targets_url: str, participant_did: str, counter_party_address: str, default_headers: dict):
    """Register a connector for crawling. Target nodes are keyed by DID, so there
    is exactly one entry per participant."""
    return requests.post(
        f"{targets_url.rstrip('/')}/v1/targets",
        headers=default_headers,
        data=json.dumps(
            {
                "participantId": participant_did,
                "url": with_dsp_version(counter_party_address),
                "supportedProtocols": [DSP_PROTOCOL],
            }
        ),
    )


def delete_fc_target(targets_url: str, participant_did: str, default_headers: dict):
    """The DID goes in the body: a did:web with a port carries a literal %3A that the
    catalog's servlet container would percent-decode out of a path param."""
    return requests.post(
        f"{targets_url.rstrip('/')}/v1/targets/delete",
        headers=default_headers,
        data=json.dumps({"participantId": participant_did}),
    )


# -- Data Space Hub (participant self-service) ------------------------


def dsh_get_virtual_connector_registration(data_space_hub_url: str, default_headers: dict):
    return requests.get(
        f"{data_space_hub_url.rstrip('/')}/api/v1/participants/me/virtual-connector-registration",
        headers=default_headers,
    )


def dsh_register_virtual_connector(
    data_space_hub_url: str, login: str, default_headers: dict, visible_in_catalog: bool = True
):
    """Self-register into the dataspace's virtual connector. `login` becomes the
    participant context id and the last DID segment."""
    return requests.post(
        f"{data_space_hub_url.rstrip('/')}/api/v1/participants/me/virtual-connector-registration",
        headers=default_headers,
        data=json.dumps({"login": login, "visible_in_catalog": visible_in_catalog}),
    )


def dsh_offboard_virtual_connector(data_space_hub_url: str, default_headers: dict):
    return requests.delete(
        f"{data_space_hub_url.rstrip('/')}/api/v1/participants/me/virtual-connector-registration",
        headers=default_headers,
    )


def dsh_list_participants(data_space_hub_url: str, default_headers: dict, offset: int = 0):
    return requests.get(
        f"{data_space_hub_url.rstrip('/')}/api/v1/participants/list?offset={offset}",
        headers=default_headers,
    )

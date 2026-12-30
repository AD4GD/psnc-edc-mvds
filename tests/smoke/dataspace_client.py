"""Minimal EDC 0.17 management / Federated Catalog client for the smoke tests.

The request shapes follow src/notebooks/dataspace_apis.py, which documents why each field is
there. Every connector, single-tenant or virtual, serves /v5beta/participants/{context}.
"""

import json
import time
from urllib.parse import quote, urlencode

import requests

MANAGEMENT_CONTEXT = ["https://w3id.org/edc/connector/management/v2"]
ODRL_CONTEXT = "http://www.w3.org/ns/odrl.jsonld"
EDC_NS = "https://w3id.org/edc/v0.0.1/ns/"
DCAT_NS = "http://www.w3.org/ns/dcat#"
ODRL_NS = "http://www.w3.org/ns/odrl/2/"
DSPACE_NS = "https://w3id.org/dspace/2025/1/"
DCT_NS = "http://purl.org/dc/terms/"
DSP_PROTOCOL = "dataspace-protocol-http:2025-1"
# the total the Federated Catalog adds to its DSP catalog
FC_COUNT = "https://w3id.org/psnc/catalog/v1/count"
DSP_VERSION_PATH = "2025-1"
# A policy needs at least one permission and one prohibition; the dashboard fills an empty one with this.
UNCONSTRAINED_USE = [{"action": "use"}]

_NS_PREFIX = {DCAT_NS: "dcat:", ODRL_NS: "odrl:", DSPACE_NS: "dspace:", EDC_NS: "edc:", DCT_NS: "dct:"}
# a catalog compacts a one-element list to the element; contract requests need the list
_ODRL_LIST_TERMS = {"constraint", "duty", "refinement", "and", "or", "xone", "andSequence"}


class DataspaceError(AssertionError):
    pass


def as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def jsonld_value(raw):
    if isinstance(raw, list):
        raw = raw[0] if raw else None
    if isinstance(raw, dict):
        if "@value" in raw:
            return raw["@value"]
        if "@id" in raw and len(raw) == 1:
            return raw["@id"]
    return raw


def jsonld_get(item, term: str, *namespaces: str):
    """A term in bare, compacted or expanded form - responses mix all three."""
    if not isinstance(item, dict):
        return None
    if term in item:
        return item[term]
    for namespace in namespaces or (EDC_NS,):
        for key in (f"{_NS_PREFIX.get(namespace, '')}{term}", f"{namespace}{term}"):
            if key in item:
                return item[key]
    return None


def party(policy: dict, role: str):
    """An ODRL party (assigner/assignee) of a policy: a plain DID or {"@id": did}, depending on the serializer."""
    return jsonld_value(jsonld_get(policy, role, ODRL_NS))


def with_dsp_version(address: str) -> str:
    """Catalog originators come without the protocol-version segment DSP calls need."""
    address = address.rstrip("/")
    return address if address.endswith(f"/{DSP_VERSION_PATH}") else f"{address}/{DSP_VERSION_PATH}"


def rules(permission=None, prohibition=None, obligation=None) -> dict:
    """ODRL rule lists as the v5beta API accepts them: it validates the raw JSON against a
    schema that rejects empty lists, prefixed terms and a single constraint given as an object."""
    lists = {"permission": permission, "prohibition": prohibition, "obligation": obligation}
    return {key: bare_odrl(value) for key, value in lists.items() if value}


def bare_odrl(value):
    """The catalog's compacted ODRL ("odrl:action": {"@id": "odrl:use"}) in bare form ("action": "use")."""
    if isinstance(value, list):
        return [bare_odrl(item) for item in value]
    if isinstance(value, dict):
        if set(value) == {"@id"}:
            return bare_odrl(value["@id"])
        bare = {bare_odrl(key): bare_odrl(item) for key, item in value.items()}
        return {key: as_list(item) if key in _ODRL_LIST_TERMS else item for key, item in bare.items()}
    if isinstance(value, str):
        for prefix in ("odrl:", ODRL_NS):
            if value.startswith(prefix):
                return value[len(prefix):]
    return value


def poll(description: str, attempt, timeout: float, interval: float = 3):
    """Call attempt() until it returns something truthy, or fail after timeout seconds."""
    deadline = time.time() + timeout
    while True:
        result = attempt()
        if result:
            return result
        if time.time() > deadline:
            raise DataspaceError(f"timed out after {timeout:.0f}s waiting for {description}")
        time.sleep(interval)


class Participant:
    """One participant's management API, authenticated with its Keycloak password grant."""

    def __init__(self, name: str, config: dict):
        self.name = name
        self.did = config["did"]
        self.context_id = config["participant_context_id"]
        self._token_config = config["token"]
        self._token = None
        self._token_expires = 0.0
        base = config["management_url"].rstrip("/")
        self.management = f"{base}/v5beta/participants/{quote(self.context_id, safe='')}"
        # asset id -> ids of the entries publish() created for it (the connector generates every id)
        self.contract_definitions = {}
        self.contract_policies = {}

    def _headers(self) -> dict:
        if time.time() > self._token_expires:
            t = self._token_config
            r = requests.post(t["url"], timeout=15, data={
                "grant_type": "password", "client_id": t["client_id"],
                "username": t["username"], "password": t["password"],
            })
            if not r.ok:
                raise DataspaceError(f"{self.name}: token request failed: HTTP {r.status_code} {r.text}")
            body = r.json()
            self._token = body["access_token"]
            self._token_expires = time.time() + body.get("expires_in", 60) - 20
        return {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}

    def call(self, method: str, path: str, body: dict = None, expect=(200, 201, 204), base: str = None):
        r = requests.request(method, f"{base or self.management}{path}", headers=self._headers(),
                             data=json.dumps(body) if body is not None else None, timeout=30)
        if r.status_code not in expect:
            raise DataspaceError(f"{self.name}: {method} {path} -> HTTP {r.status_code}: {r.text[:500]}")
        return r.json() if r.content else None

    # --- provider side ---

    def publish(self, name: str, base_url: str, contract_parties: dict = None,
                contract_permission: list = None, properties: dict = None, access_permission: list = None,
                content_type: str = "application/json", data_address: dict = None) -> str:
        """Asset + unconstrained "use" policy + contract definition, so the asset shows up in catalogs.
        Returns the asset id the connector generated; name is the asset's label.
        ODRL parties ({"assignee": did, ...}) and permissions other than an unconstrained "use" go into a separate
        contract policy, and an access permission into a separate access policy (see contract_policies).
        properties (e.g. DCAT metadata with dcat:/dct: keys) are added to the asset's properties.
        content_type is the asset's declared "contenttype"; None leaves it out. data_address entries override the
        DataAddress defaults (both proxy flags on)."""
        properties = {"name": name, **(properties or {})}
        if content_type:
            properties["contenttype"] = content_type
        asset_id = self.call("POST", "/assets", {
            "@context": MANAGEMENT_CONTEXT, "@type": "Asset",
            "properties": properties,
            "dataAddress": {"type": "HttpData", "baseUrl": base_url,
                            "proxyPath": "true", "proxyQueryParams": "true", **(data_address or {})},
        })["@id"]
        access_policy_id = contract_policy_id = self.create_policy(f"{name}-policy")
        if contract_parties or contract_permission:
            contract_policy_id = self.create_policy(f"{name}-contract-policy", contract_parties, contract_permission)
        if access_permission:
            access_policy_id = self.create_policy(f"{name}-access-policy", permission=access_permission)
        self.contract_policies[asset_id] = contract_policy_id
        self.contract_definitions[asset_id] = self.call("POST", "/contractdefinitions", {
            "@context": MANAGEMENT_CONTEXT, "@type": "ContractDefinition",
            "accessPolicyId": access_policy_id, "contractPolicyId": contract_policy_id,
            "assetsSelector": [{"@type": "Criterion", "operandLeft": f"{EDC_NS}id",
                                "operator": "in", "operandRight": [asset_id]}],
        })["@id"]
        return asset_id

    def create_policy(self, name: str, parties: dict = None, permission: list = None) -> str:
        """Creates a policy definition and returns the id the connector generated; name is its label."""
        return self.call("POST", "/policydefinitions", {
            "@context": MANAGEMENT_CONTEXT, "@type": "PolicyDefinition", "privateProperties": {"name": name},
            "policy": {"@context": ODRL_CONTEXT, "@type": "Set", **(parties or {}),
                       **rules(permission=permission or UNCONSTRAINED_USE, prohibition=UNCONSTRAINED_USE)},
        })["@id"]

    def policy(self, policy_id: str) -> dict:
        """The ODRL policy of a stored policy definition."""
        return jsonld_get(self.call("GET", f"/policydefinitions/{quote(policy_id, safe='')}"), "policy")

    def unpublish(self, asset_id: str):
        """Take the offer out of the catalog; the asset stays because agreements reference it."""
        self.call("DELETE", f"/contractdefinitions/{quote(self.contract_definitions[asset_id], safe='')}", expect=(200, 204, 404))

    # --- consumer side ---

    def sees_in_catalog(self, offer: dict) -> bool:
        """Whether the offer's provider lists its asset to this participant, in a direct DSP catalog request."""
        catalog = self.call("POST", "/catalog/request", {
            "@context": MANAGEMENT_CONTEXT, "@type": "CatalogRequest",
            "counterPartyAddress": offer["counter_party_address"], "counterPartyId": offer["provider_id"],
            "protocol": DSP_PROTOCOL,
            "querySpec": {"@type": "QuerySpec", "filterExpression": [{
                "@type": "Criterion", "operandLeft": f"{EDC_NS}id", "operator": "=", "operandRight": offer["asset_id"]}]},
        })
        datasets = as_list(jsonld_get(catalog, "dataset", DCAT_NS))
        return any(isinstance(dataset, dict) and dataset.get("@id") == offer["asset_id"] for dataset in datasets)

    def dataset(self, offer: dict) -> dict:
        """The offer's dataset straight from its provider, with whole distribution entries."""
        return self.call("POST", "/catalog/dataset/request", {
            "@context": MANAGEMENT_CONTEXT, "@type": "DatasetRequest", "@id": offer["asset_id"],
            "counterPartyAddress": offer["counter_party_address"], "counterPartyId": offer["provider_id"],
            "protocol": DSP_PROTOCOL,
        })

    def catalog(self, offer: dict) -> dict:
        """The provider's DSP catalog, as this participant sees it."""
        return self.call("POST", "/catalog/request", {
            "@context": MANAGEMENT_CONTEXT, "@type": "CatalogRequest",
            "counterPartyAddress": offer["counter_party_address"], "counterPartyId": offer["provider_id"],
            "protocol": DSP_PROTOCOL,
        })

    def push(self, provider_address: str, agreement_id: str, destination_url: str, distribution: str = None) -> str:
        """Start a PUSH transfer to destination_url, of one distribution when given, and return its id."""
        # without @type the management context does not map "type" and the request is rejected
        destination = {"@type": "DataAddress", "type": "HttpData", "baseUrl": destination_url}
        if distribution:
            destination["selectedDistribution"] = distribution
        return self.call("POST", "/transferprocesses", {
            "@context": MANAGEMENT_CONTEXT, "@type": "TransferRequest",
            "counterPartyAddress": provider_address, "contractId": agreement_id,
            "protocol": DSP_PROTOCOL, "transferType": "HttpData-PUSH", "dataDestination": destination,
        })["@id"]

    def transfer_state(self, transfer_id: str) -> str:
        return jsonld_value(jsonld_get(self.call("GET", f"/transferprocesses/{transfer_id}"), "state"))

    def provider_transfer(self, consumer_transfer_id: str) -> dict:
        """This provider's side of a transfer, found by the consumer's id (its correlation id)."""
        transfers = self.call("POST", "/transferprocesses/request", {
            "@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec", "filterExpression": [{
                "@type": "Criterion", "operandLeft": "correlationId", "operator": "=",
                "operandRight": consumer_transfer_id}],
        })
        return as_list(transfers)[0] if as_list(transfers) else None

    def negotiate(self, offer: dict, timeout: float) -> str:
        """Negotiate a catalog offer and return the contract agreement id."""
        negotiation = self.call("POST", "/contractnegotiations", {
            "@context": MANAGEMENT_CONTEXT, "@type": "ContractRequest",
            "counterPartyAddress": offer["counter_party_address"], "protocol": DSP_PROTOCOL,
            "policy": {
                "@context": ODRL_CONTEXT, "@id": offer["offer_id"], "@type": "Offer",
                "assigner": offer["provider_id"], "target": offer["asset_id"],
                **rules(offer["permission"], offer["prohibition"], offer["obligation"]),
            },
        })
        negotiation_id = negotiation["@id"]

        def finished():
            current = self.call("GET", f"/contractnegotiations/{negotiation_id}")
            state = jsonld_value(jsonld_get(current, "state"))
            if state in ("TERMINATED", "ERROR"):
                raise DataspaceError(f"{self.name}: negotiation {state}: "
                                     f"{jsonld_value(jsonld_get(current, 'errorDetail'))}")
            return current if state in ("FINALIZED", "VERIFIED") else None

        agreed = poll(f"{self.name}'s negotiation {negotiation_id}", finished, timeout)
        return jsonld_value(jsonld_get(agreed, "contractAgreementId"))

    def pull(self, provider_address: str, agreement_id: str, timeout: float) -> dict:
        """Start a consumer-pull transfer and return its EDR (endpoint + authorization)."""
        transfer_id = self.start_transfer(provider_address, agreement_id, timeout)
        edr = self.call("GET", f"/edrs/{transfer_id}/dataaddress")
        return {key: jsonld_value(jsonld_get(edr, key)) for key in ("endpoint", "authorization")}

    def start_transfer(self, provider_address: str, agreement_id: str, timeout: float,
                       callback_addresses: list = ()) -> str:
        """Start a consumer-pull transfer, wait until it is STARTED and return its id."""
        transfer = self.call("POST", "/transferprocesses", {
            "@context": MANAGEMENT_CONTEXT, "@type": "TransferRequest",
            "counterPartyAddress": provider_address, "contractId": agreement_id,
            "protocol": DSP_PROTOCOL, "transferType": "HttpData-PULL",
            "callbackAddresses": list(callback_addresses),
        })
        transfer_id = transfer["@id"]

        def started():
            current = self.call("GET", f"/transferprocesses/{transfer_id}")
            state = jsonld_value(jsonld_get(current, "state"))
            if state in ("TERMINATED", "ERROR"):
                raise DataspaceError(f"{self.name}: transfer {state}: "
                                     f"{jsonld_value(jsonld_get(current, 'errorDetail'))}")
            return state == "STARTED"

        poll(f"{self.name}'s transfer {transfer_id}", started, timeout)
        return transfer_id

    # --- the participant's Federated Catalogs (settings) and the catalog through them, as the data dashboard asks ---

    def settings(self) -> dict:
        return self.call("GET", "/settings")

    def update_settings(self, changes: dict, expect=(200,)) -> dict:
        return self.call("PATCH", "/settings", changes, expect=expect)

    def federated_catalog(self, filter_expression: list = None, limit: int = 1000, offset: int = 0,
                          catalog: str = "default") -> dict:
        """One of this participant's Federated Catalogs as it may see it, each provider's catalog nested in it."""
        return self.call("POST", f"/federated-catalogs/{catalog}/request", catalog_query(filter_expression, limit, offset))

    def federated_dataset_ids(self, filter_expression: list, limit: int = 1000, offset: int = 0, catalog: str = "default") -> list:
        """Dataset ids of a Federated Catalog query, in response order."""
        return dataset_ids_in(provider_catalogs(self.federated_catalog(filter_expression, limit, offset, catalog)))

    def federated_count(self, filter_expression: list, catalog: str = "default") -> int:
        """Total the Federated Catalog adds to its catalog: datasets with page:datasets, catalogs otherwise."""
        return int(jsonld_value(self.federated_catalog(filter_expression, limit=1, catalog=catalog).get(FC_COUNT)))

    def find_federated_offer(self, asset_id: str, timeout: float) -> dict:
        """Wait until a crawl has picked the asset up and this participant may see it; return what negotiating it needs."""
        return poll(f"'{asset_id}' in {self.name}'s Federated Catalog",
                    lambda: offer_in(provider_catalogs(self.federated_catalog()), asset_id), timeout, interval=5)


class ConsumerBackend:
    """consumer-backend: stores a transfer's payload in S3 when the connector calls it back."""

    def __init__(self, config: dict):
        self.url = config["url"].rstrip("/")
        self.participant = config["participant"]
        self._auth_code_id = config["auth_code_id"]
        self._headers = {"X-Api-Key": config["api_key"]}

    def callback(self, requester: str, asset_content_type: str = None, distributions: list = None) -> dict:
        """The callback address the data dashboard adds to a "Storage" transfer request; distributions
        ([{"id", "title", "mediaType"}]) make it a bundle."""
        query = {"requester": requester}
        if asset_content_type:
            query["assetContentType"] = asset_content_type
        if distributions:
            query["distributions"] = json.dumps(distributions)
        return {
            "@type": "CallbackAddress", "transactional": False, "events": ["transfer.process.started"],
            "uri": f"{self.url}/edr-endpoint?{urlencode(query)}",
            # the connector sends the vault secret named by authCodeId in the authKey header
            f"{EDC_NS}authKey": "X-Api-Key", f"{EDC_NS}authCodeId": self._auth_code_id,
        }

    def wait_stored(self, transfer_id: str, timeout: float) -> dict:
        """Wait until the payload is in storage and return the job status."""
        def stored():
            r = requests.get(f"{self.url}/transfers/{transfer_id}", headers=self._headers, timeout=30)
            if r.status_code == 404:  # the callback has not arrived yet
                return None
            if not r.ok:
                raise DataspaceError(f"consumer-backend: transfer {transfer_id} -> HTTP {r.status_code}: {r.text[:500]}")
            status = r.json()
            if status["state"] == "FAILED":
                raise DataspaceError(f"consumer-backend: transfer {transfer_id} failed: {status['error']}")
            return status if status["state"] == "COMPLETED" else None

        return poll(f"consumer-backend storing transfer {transfer_id}", stored, timeout)

    def bundle(self, transfer_id: str) -> dict:
        """Presigned URLs of a stored bundle: its manifest and every file."""
        r = requests.get(f"{self.url}/transfers/{transfer_id}/download", headers=self._headers, timeout=30)
        if r.status_code != 200:
            raise DataspaceError(f"consumer-backend: bundle {transfer_id} -> HTTP {r.status_code}: {r.text[:500]}")
        return r.json()

    def download_url(self, transfer_id: str) -> str:
        """The presigned storage URL the download route redirects to."""
        r = requests.get(f"{self.url}/transfers/{transfer_id}/download", headers=self._headers,
                         allow_redirects=False, timeout=30)
        if r.status_code != 302:
            raise DataspaceError(f"consumer-backend: download of {transfer_id} -> HTTP {r.status_code}: {r.text[:500]}")
        return r.headers["Location"]


class FederatedCatalog:
    def __init__(self, catalog_url: str, api_key: str = None):
        self.url = f"{catalog_url.rstrip('/')}/v4/catalogs/request"
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["x-api-key"] = api_key

    def find_offer(self, asset_id: str, timeout: float) -> dict:
        """Wait until a crawl has picked the asset up and return what negotiating it needs."""
        def lookup():
            r = requests.post(self.url, timeout=30, headers=self.headers,
                              data=json.dumps(catalog_query()))
            return offer_in(r.json(), asset_id) if r.ok else None

        return poll(f"'{asset_id}' in the Federated Catalog", lookup, timeout, interval=5)

    def dataset_ids(self, filter_expression: list, limit: int = 1000, offset: int = 0) -> list:
        """Dataset ids in response order (catalog by catalog)."""
        return dataset_ids_in(self._post(self.url, catalog_query(filter_expression, limit, offset)))

    def count(self, filter_expression: list) -> int:
        """Total of a query: datasets with page:datasets, catalogs otherwise."""
        return self._post(f"{self.url}/count", catalog_query(filter_expression))["count"]

    def _post(self, url: str, body: dict):
        r = requests.post(url, timeout=30, headers=self.headers, data=json.dumps(body))
        if not r.ok:
            raise DataspaceError(f"Federated Catalog {url} -> HTTP {r.status_code}: {r.text[:500]}")
        return r.json()


def catalog_query(filter_expression: list = None, limit: int = 1000, offset: int = 0) -> dict:
    # the management context defines operandLeft/operator/operandRight only for typed criteria
    criteria = [{"@type": "Criterion", **criterion} for criterion in filter_expression or []]
    return {"@context": MANAGEMENT_CONTEXT, "@type": "QuerySpec", "offset": offset, "limit": limit,
            "filterExpression": criteria}


def provider_catalogs(federated_catalog: dict) -> list:
    return as_list(jsonld_get(federated_catalog, "catalog", DCAT_NS))


def dataset_ids_in(catalogs) -> list:
    return [dataset["@id"]
            for catalog in as_list(catalogs)
            for dataset in as_list(jsonld_get(catalog, "dataset", DCAT_NS))
            if isinstance(dataset, dict) and "@id" in dataset]


def offer_in(catalogs, asset_id: str):
    for catalog in as_list(catalogs):
        for dataset in as_list(jsonld_get(catalog, "dataset", DCAT_NS)):
            if not isinstance(dataset, dict) or dataset.get("@id") != asset_id:
                continue
            policies = as_list(jsonld_get(dataset, "hasPolicy", ODRL_NS))
            originator = jsonld_value(jsonld_get(catalog, "originator"))
            if not policies or not originator:
                continue
            policy = policies[0]
            return {
                "asset_id": asset_id,
                "offer_id": policy["@id"],
                "provider_id": jsonld_value(jsonld_get(catalog, "participantId", DSPACE_NS, EDC_NS)),
                "content_type": jsonld_value(jsonld_get(dataset, "contenttype")),
                "counter_party_address": with_dsp_version(originator),
                "assigner": party(policy, "assigner"),
                "assignee": party(policy, "assignee"),
                "permission": as_list(jsonld_get(policy, "permission", ODRL_NS)),
                "prohibition": as_list(jsonld_get(policy, "prohibition", ODRL_NS)),
                "obligation": as_list(jsonld_get(policy, "obligation", ODRL_NS)),
            }
    return None

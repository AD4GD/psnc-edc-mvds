"""Whom the Federated Catalog trusts, compared with the data space's description; the admin applies it from the portal."""
from api.core.dataspace_credentials import DataspaceDescription
from api.core.settings import ProjectSettings
from api.services.app.dataspace_service import dataspace_service
from api.services.clients import federated_catalog_service

ANY_TYPE = "*"


def _published(description: DataspaceDescription) -> dict:
    return {
        "dataspaceId": description.dataspace_id,
        "catalogRole": description.catalog_role,
        "trustedIssuers": description.trusted_issuers(),
        "sourceUrl": f"{ProjectSettings.app_url.rstrip('/')}/api/v1/dataspace/credentials",
    }


def _trusted(*descriptions: dict) -> set[tuple[str, str]]:
    pairs = {(i["id"], t) for d in descriptions for i in d["trustedIssuers"] for t in i["supportedTypes"]}
    return {(issuer, t) for issuer, t in pairs if t == ANY_TYPE or (issuer, ANY_TYPE) not in pairs}


def _schemas(description: dict) -> dict[str, str]:
    return {t: url for i in description["trustedIssuers"] for t, url in (i.get("schemaUrls") or {}).items()}


def differences(view: dict, published: dict) -> list[str]:
    """What applying `published` changes. The catalog's configuration counts on both sides: it applies in any case."""
    configuration, runtime = view["configuration"], view["runtime"]
    current = runtime or {"trustedIssuers": []}
    lines = []
    for label, key in (("Data space id", "dataspaceId"), ("Catalog role", "catalogRole")):
        before, after = (d.get(key) or configuration.get(key) for d in (current, published))
        if before != after:
            lines.append(f"{label}: {before or 'not set'} → {after or 'not set'}")
    before, after = _trusted(configuration, current), _trusted(configuration, published)
    lines += [f"Trust {issuer} for {t}" for issuer, t in sorted(after - before)]
    lines += [f"Stop trusting {issuer} for {t}" for issuer, t in sorted(before - after)]
    if runtime:  # the catalog's daily comparison with the hub counts them, trust does not depend on them
        before, after = _schemas(runtime), _schemas(published)
        lines += [f"Schema of {t}: {before.get(t, 'not set')} → {after.get(t, 'not set')}"
                  for t in sorted(before.keys() | after.keys()) if before.get(t) != after.get(t)]
    return lines


class CatalogTrustService:

    async def state(self) -> dict:
        published = _published(await dataspace_service.description())
        return {"differences": differences(await federated_catalog_service.get_dataspace(), published)}

    async def apply(self) -> dict:
        published = _published(await dataspace_service.description())
        return {"differences": differences(await federated_catalog_service.set_dataspace(published), published)}


catalog_trust_service = CatalogTrustService()

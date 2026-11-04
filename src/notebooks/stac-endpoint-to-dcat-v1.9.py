#!/usr/bin/env python3
"""
Dump STAC Collections endpoint to DCAT JSON-LD datasets.

Features:
- Calls the STAC "Collections" endpoint (/collections).
- Prints each page URL being processed.
- Follows pagination if present (rel="next").
- Optionally tries page/limit-style pagination (--try-page-limit) if rel="next" is absent.
- For each collection, converts STAC Collection JSON -> DCAT Dataset JSON-LD
  (same mapping as your example).
- Writes a single dump:
  - Default: a dcat:Catalog with dcat:dataset = [ ...datasets... ]
  - Optionally: JSON Lines (one dataset per line) with --jsonl
- Optional logging of collection ids with --print-id
- --strip-port removes explicit ports (e.g. :9443) from ALL URLs, including:
  - page URLs being fetched/printed
  - rel="next" page links
  - all hrefs used in DCAT fields (landingPage, qualifiedRelation, distribution, accessService)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlencode, urljoin, urlparse, urlunparse, parse_qsl

import requests


# -----------------------------------------------------------------------------
# Constants / Context
# -----------------------------------------------------------------------------

DEFAULT_CONTEXT: Dict[str, Any] = {
    "@vocab": "http://www.w3.org/ns/dcat#",
    "dcat": "http://www.w3.org/ns/dcat#",
    "dct": "http://purl.org/dc/terms/",
    "foaf": "http://xmlns.com/foaf/0.1/",
    "adms": "http://www.w3.org/ns/adms#",
    "prov": "http://www.w3.org/ns/prov#",
    "locn": "http://www.w3.org/ns/locn#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "gsp": "http://www.opengis.net/ont/geosparql#",
    "stac": "https://stacspec.org/terms/",
    "federation": "https://api.openeo.org/extensions/federation/",
}

REL_TO_ROLE_URI: Dict[str, str] = {
    "items": "http://www.opengis.net/def/rel/ogc/1.0/items",
    "self": "http://www.opengis.net/def/rel/iana/1.0/self",
    "http://www.opengis.net/def/rel/ogc/1.0/queryables": "http://www.opengis.net/def/rel/ogc/1.0/queryables",
}

IANA_GEOJSON_URI = "http://www.iana.org/assignments/media-types/application/geo+json"
STAC_OGCAPI_FEATURES_CONFORMANCE = "https://api.stacspec.org/v1.0.0/ogcapi-features/"


# -----------------------------------------------------------------------------
# HTTP
# -----------------------------------------------------------------------------

@dataclass
class HttpConfig:
    timeout_s: int = 60
    retries: int = 5
    backoff_s: float = 0.8
    user_agent: str = "stac-to-dcat-dumper/1.9"


def http_get_json(url: str, cfg: HttpConfig, session: requests.Session) -> Dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": cfg.user_agent}
    last_err: Optional[Exception] = None
    for attempt in range(cfg.retries):
        try:
            r = session.get(url, headers=headers, timeout=cfg.timeout_s)
            if r.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last_err = e
            time.sleep(cfg.backoff_s * (2 ** attempt))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


# -----------------------------------------------------------------------------
# URL normalization
# -----------------------------------------------------------------------------

def strip_port(url: str) -> str:
    """Remove explicit port from URL (e.g. :9443)."""
    p = urlparse(url)
    if not p.hostname:
        return url
    userinfo = ""
    if p.username and p.password:
        userinfo = f"{p.username}:{p.password}@"
    elif p.username:
        userinfo = f"{p.username}@"
    netloc = f"{userinfo}{p.hostname}"
    return urlunparse(p._replace(netloc=netloc))


def normalize_url(base_url: str, href_or_url: str, *, strip_ports: bool) -> str:
    """
    Normalize a possibly-relative URL against base_url and optionally strip ports.
    """
    url = (
        href_or_url
        if href_or_url.startswith("http://") or href_or_url.startswith("https://")
        else urljoin(base_url.rstrip("/") + "/", href_or_url.lstrip("/"))
    )
    return strip_port(url) if strip_ports else url


def add_or_replace_query_params(url: str, updates: Dict[str, Any], *, strip_ports: bool) -> str:
    """
    Update query parameters and optionally strip ports from the resulting URL.
    """
    p = urlparse(url)
    q = dict(parse_qsl(p.query, keep_blank_values=True))
    for k, v in updates.items():
        q[k] = str(v)
    new_url = urlunparse(p._replace(query=urlencode(q, doseq=True)))
    return strip_port(new_url) if strip_ports else new_url


# -----------------------------------------------------------------------------
# STAC pagination
# -----------------------------------------------------------------------------

def iter_stac_collections(
    collections_url: str,
    cfg: HttpConfig,
    session: requests.Session,
    *,
    try_page_limit: bool,
    page_param: str,
    limit_param: str,
    limit_value: int,
    max_pages: int,
    strip_ports: bool,
) -> Iterable[Dict[str, Any]]:
    """
    Iterate over STAC collections.

    Prints the page URL being processed. If strip_ports=True, page URLs printed and
    fetched will be port-stripped, and rel="next" URLs will be normalized+stripped too.
    """
    # Always normalize the starting URL consistently with the strip_ports setting
    url = normalize_url(collections_url, collections_url, strip_ports=strip_ports)
    seen = set()
    used_next = False

    # A) rel="next" pagination
    while url:
        if url in seen:
            break
        seen.add(url)

        print(f"Processing page URL: {url}")
        payload = http_get_json(url, cfg, session)

        cols = payload.get("collections", [])
        if not isinstance(cols, list):
            raise ValueError(f"Unexpected /collections response at {url}: missing 'collections' list")

        for c in cols:
            yield c

        next_href = None
        for link in payload.get("links", []) or []:
            if link.get("rel") == "next" and link.get("href"):
                next_href = link["href"]
                break

        if next_href:
            used_next = True
            url = normalize_url(collections_url, next_href, strip_ports=strip_ports)
        else:
            url = None

    # B) page/limit fallback (only if "next" wasn't used)
    if try_page_limit and not used_next:
        base = normalize_url(collections_url, collections_url, strip_ports=strip_ports)
        for page in range(1, max_pages + 1):
            paged = add_or_replace_query_params(
                base,
                {page_param: page, limit_param: limit_value},
                strip_ports=strip_ports,
            )
            print(f"Processing page URL: {paged}")
            payload = http_get_json(paged, cfg, session)
            cols = payload.get("collections", [])
            if not cols:
                break
            if not isinstance(cols, list):
                raise ValueError(f"Unexpected /collections response at {paged}: missing 'collections' list")
            for c in cols:
                yield c


# -----------------------------------------------------------------------------
# Transformation STAC -> DCAT
# -----------------------------------------------------------------------------

def bbox_to_wkt_polygon(bbox: List[float]) -> str:
    if len(bbox) != 4:
        raise ValueError(f"Expected bbox length 4, got {len(bbox)}: {bbox}")
    min_lon, min_lat, max_lon, max_lat = bbox
    return (
        "POLYGON(( "
        f"{min_lon} {min_lat}, "
        f"{min_lon} {max_lat}, "
        f"{max_lon} {max_lat}, "
        f"{max_lon} {min_lat}, "
        f"{min_lon} {min_lat} "
        "))"
    )


def build_qualified_relations(
    links: List[Dict[str, Any]],
    base_url: str,
    *,
    strip_ports: bool,
) -> List[Dict[str, Any]]:
    rels: List[Dict[str, Any]] = []
    for link in links or []:
        rel = link.get("rel")
        href = link.get("href")
        if not rel or not href:
            continue

        role_uri = REL_TO_ROLE_URI.get(rel)
        if role_uri is None:
            role_uri = rel if isinstance(rel, str) and rel.startswith("http") else None
        if role_uri is None:
            continue

        rels.append(
            {
                "@type": "dcat:Relationship",
                "dct:relation": normalize_url(base_url, href, strip_ports=strip_ports),
                "dcat:hadRole": role_uri,
            }
        )
    return rels


def find_link_href(links: List[Dict[str, Any]], rel: str) -> Optional[str]:
    for link in links or []:
        if link.get("rel") == rel and link.get("href"):
            return link["href"]
    return None


def stac_collection_to_dcat_dataset(
    stac: Dict[str, Any],
    base_url: str,
    *,
    strip_ports: bool,
    print_id: bool,
) -> Dict[str, Any]:
    stac_id = stac.get("id")
    if not stac_id:
        raise ValueError("STAC collection missing 'id'")

    if print_id:
        print(f"  Processing collection: {stac_id}")

    links = stac.get("links", []) or []
    self_href = find_link_href(links, "self")
    items_href = find_link_href(links, "items")
    preview_href = find_link_href(links, "preview") or find_link_href(links, "thumbnail")

    # Use a human-facing STAC browser as the DCAT landing page.
    landing_page = f"https://browser.moregeo.it/external/eodag.dev.services.eodc.eu/collections/{stac_id}"

    dcat: Dict[str, Any] = {
        "@id": f"urn:stac:collection:{stac_id}",
        "@type": "dcat:Dataset",
        "dct:identifier": stac_id,
        "dct:title": stac.get("title", stac_id),
        "dct:description": stac.get("description", ""),
        "dcat:keyword": stac.get("keywords", []),
        "dcat:landingPage": {"@id": landing_page},
        "dcat:qualifiedRelation": build_qualified_relations(links, base_url, strip_ports=strip_ports),
    }

    # Machine-readable STAC Collection metadata page.
    # Keep this distinct from dcat:landingPage, which is the human-facing browser UI.
    if self_href:
        dcat["foaf:page"] = {
            "@id": normalize_url(base_url, self_href, strip_ports=strip_ports)
        }

    # Temporal
    try:
        start, end = stac["extent"]["temporal"]["interval"][0]
        temporal: Dict[str, Any] = {"@type": "dct:PeriodOfTime"}
        if start is not None:
            temporal["dcat:startDate"] = {"@value": start, "@type": "xsd:dateTime"}
        if end is not None:
            temporal["dcat:endDate"] = {"@value": end, "@type": "xsd:dateTime"}
        if len(temporal) > 1:
            dcat["dct:temporal"] = temporal
    except Exception:
        pass

    # Spatial bbox
    try:
        bbox0 = stac["extent"]["spatial"]["bbox"][0]
        dcat["dct:spatial"] = {
            "@type": "dct:Location",
            "dcat:bbox": {"@type": "gsp:wktLiteral", "@value": bbox_to_wkt_polygon(bbox0)},
        }
    except Exception:
        pass

    summaries = stac.get("summaries") or {}

    # Existing STAC summary mappings
    if "constellation" in summaries:
        dcat["stac:constellation"] = summaries["constellation"]
    if "instruments" in summaries:
        dcat["stac:instruments"] = summaries["instruments"]

    # EODAG sensor/model type: preserve it as a qualified relation rather than dct:type,
    # because dct:type classifies the Dataset itself.
    sensor_types = summaries.get("eodag:sensor_type") or []
    if isinstance(sensor_types, str):
        sensor_types = [sensor_types]
    for sensor_type in sensor_types:
        dcat["dcat:qualifiedRelation"].append({
            "@type": "dcat:Relationship",
            "dct:relation": {
                "@id": f"urn:eodag:sensor-type:{sensor_type}",
                "@type": "skos:Concept",
                "skos:prefLabel": sensor_type,
            },
            "dcat:hadRole": "urn:eodag:relation-role:sensor-type",
        })

    # EODAG status: represented as an ADMS status concept.
    status = summaries.get("eodag:status")
    if status:
        dcat["adms:status"] = {
            "@id": f"urn:eodag:status:{status}",
            "@type": "skos:Concept",
            "skos:prefLabel": status,
        }

    # GLOBAL coverage complements the numeric bbox with a named geographic resource.
    coverage = summaries.get("eodag:coverage") or []
    if isinstance(coverage, str):
        coverage = [coverage]
    if "GLOBAL" in coverage:
        current_spatial = dcat.get("dct:spatial")
        earth = {"@id": "https://www.geonames.org/6295630/", "@type": "dct:Location", "skos:prefLabel": "Earth"}
        if current_spatial:
            dcat["dct:spatial"] = [current_spatial, earth]
        else:
            dcat["dct:spatial"] = earth

    # EODAG format describes the underlying STAC Item assets, not either concrete
    # collection-level distribution (Items API / preview). Preserve this distinction
    # explicitly as a qualified relation.
    formats = summaries.get("eodag:format") or []
    if isinstance(formats, str):
        formats = [formats]
    for item_format in formats:
        dcat["dcat:qualifiedRelation"].append({
            "@type": "dcat:Relationship",
            "dct:relation": {
                "@id": f"urn:eodag:item-format:{item_format}",
                "@type": "skos:Concept",
                "skos:prefLabel": item_format,
            },
            "dcat:hadRole": "urn:eodag:relation-role:item-format",
        })

    # Preserve federation backend semantics as qualified relations to identifiable backend resources.
    backends = summaries.get("federation:backends") or []
    if isinstance(backends, str):
        backends = [backends]
    for backend in backends:
        dcat["dcat:qualifiedRelation"].append({
            "@type": "dcat:Relationship",
            "dct:relation": {
                "@id": f"urn:eodag:backend:{backend}",
                "skos:prefLabel": backend,
            },
            "dcat:hadRole": "urn:eodag:relation-role:federation-backend",
        })

    distributions: List[Dict[str, Any]] = []

    # STAC Items API distribution
    if items_href:
        items_url = normalize_url(base_url, items_href, strip_ports=strip_ports)
        distributions.append({
            "@id": f"urn:stac:collection:{stac_id}:items",
            "@type": "dcat:Distribution",
            "dcat:accessURL": {"@id": items_url},
            "dcat:mediaType": IANA_GEOJSON_URI,
            "dct:license": stac.get("license", "proprietary"),
            "dct:description": "STAC Items endpoint for the collection",
            # DCAT accessService belongs to the Distribution. The DataService is
            # described here as the service through which this distribution is accessed.
            "dcat:accessService": {
                "@id": f"urn:stac:service:{stac_id}",
                "@type": "dcat:DataService",
                "dcat:endpointURL": {"@id": items_url},
                "dct:conformsTo": {"@id": STAC_OGCAPI_FEATURES_CONFORMANCE},
            },
        })

    # Collection thumbnail/preview distribution
    if preview_href:
        preview_url = normalize_url(base_url, preview_href, strip_ports=strip_ports)
        preview_link = next((l for l in links if l.get("href") == preview_href), {})
        preview_type = preview_link.get("type", "image/png")
        distributions.append({
            "@id": f"urn:stac:collection:{stac_id}:preview",
            "@type": "dcat:Distribution",
            "dcat:downloadURL": {"@id": preview_url},
            "dcat:mediaType": preview_type,
            "dct:description": preview_link.get("title", "Collection thumbnail / preview"),
        })

    if distributions:
        dcat["dcat:distribution"] = distributions

    return dcat


# -----------------------------------------------------------------------------
# Output
# -----------------------------------------------------------------------------

def build_dcat_catalog(datasets: List[Dict[str, Any]], catalog_id: str, title: str) -> Dict[str, Any]:
    return {
        "@context": DEFAULT_CONTEXT,
        "@id": catalog_id,
        "@type": "dcat:Catalog",
        "dct:title": title,
        "dcat:dataset": datasets,
    }


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------

def main() -> None:
    p = argparse.ArgumentParser(description="Dump STAC /collections to DCAT datasets.")
    p.add_argument("--stac-collections-url", required=True, help="STAC Collections endpoint, e.g. https://.../collections")
    p.add_argument("--out", required=True, help="Output file path (.jsonld or .jsonl)")
    p.add_argument("--jsonl", action="store_true", help="Write JSON Lines (one dataset per line) instead of a DCAT Catalog")

    p.add_argument("--catalog-id", default="urn:stac:dcat:catalog", help="Catalog @id (when not using --jsonl)")
    p.add_argument("--catalog-title", default="STAC Collections as DCAT Datasets", help="Catalog title (when not using --jsonl)")

    p.add_argument("--timeout", type=int, default=60, help="HTTP timeout seconds")
    p.add_argument("--retries", type=int, default=5, help="HTTP retries")
    p.add_argument("--backoff", type=float, default=0.8, help="Backoff base seconds")

    p.add_argument("--print-id", action="store_true", help="Print each collection id while processing")
    p.add_argument("--strip-port", action="store_true",
                   help="Strip explicit ports from ALL URLs (including pagination next links and printed page URLs)")

    p.add_argument("--try-page-limit", action="store_true",
                   help="If server does not provide rel='next', try ?page=N&limit=M pagination")
    p.add_argument("--page-param", default="page", help="Page parameter name for page/limit pagination (default: page)")
    p.add_argument("--limit-param", default="limit", help="Limit parameter name for page/limit pagination (default: limit)")
    p.add_argument("--limit", type=int, default=100, help="Limit value for page/limit pagination (default: 100)")
    p.add_argument("--max-pages", type=int, default=10000, help="Safety cap for page/limit pagination")

    args = p.parse_args()

    cfg = HttpConfig(timeout_s=args.timeout, retries=args.retries, backoff_s=args.backoff)

    out_path = Path(args.out)
    datasets: List[Dict[str, Any]] = []
    errors: List[str] = []

    with requests.Session() as session:
        for idx, stac_col in enumerate(
            iter_stac_collections(
                args.stac_collections_url,
                cfg,
                session,
                try_page_limit=args.try_page_limit,
                page_param=args.page_param,
                limit_param=args.limit_param,
                limit_value=args.limit,
                max_pages=args.max_pages,
                strip_ports=args.strip_port,
            ),
            start=1,
        ):
            try:
                datasets.append(
                    stac_collection_to_dcat_dataset(
                        stac_col,
                        args.stac_collections_url,
                        strip_ports=args.strip_port,
                        print_id=args.print_id,
                    )
                )
            except Exception as e:
                cid = stac_col.get("id", f"index:{idx}")
                errors.append(f"{cid}: {e}")

    if args.jsonl:
        with out_path.open("w", encoding="utf-8") as f:
            # JSONL has no enclosing top-level object, so emit the shared context once as the first record.
            f.write(json.dumps({"@context": DEFAULT_CONTEXT}, ensure_ascii=False) + "\n")
            for ds in datasets:
                f.write(json.dumps(ds, ensure_ascii=False) + "\n")
    else:
        catalog = build_dcat_catalog(datasets, args.catalog_id, args.catalog_title)
        out_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"✔ Wrote {len(datasets)} DCAT dataset(s) to {out_path}")

    if errors:
        print(f"⚠ {len(errors)} collection(s) failed to transform:", file=sys.stderr)
        for msg in errors[:50]:
            print(f"  - {msg}", file=sys.stderr)
        if len(errors) > 50:
            print(f"  ... and {len(errors) - 50} more", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
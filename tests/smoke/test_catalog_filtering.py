"""Dataset filters of the Federated Catalog (catalog-geo-spatial-filtering): free text, location and metadata
values, queried directly and through the consumer's catalog-proxy as the data dashboard does.

Every query also searches for this run's asset prefix, so datasets that other runs or people left on the stack
stay out of the comparisons.
"""

import pytest

WORLD = "POLYGON((-180 -90, 180 -90, 180 90, -180 90, -180 -90))"
POLAND = "POLYGON((14.1 49.0, 24.2 49.0, 24.2 54.9, 14.1 54.9, 14.1 49.0))"
PATAGONIA = "POLYGON((-75.0 -55.0, -63.0 -55.0, -63.0 -40.0, -75.0 -40.0, -75.0 -55.0))"
# equatorial Pacific written in 0-360 longitudes: 150E across the antimeridian to 70W
PACIFIC_0_360 = "POLYGON((150 -10, 290 -10, 290 10, 150 10, 150 -10))"
POZNAN_CRS84 = "<http://www.opengis.net/def/crs/OGC/1.3/CRS84> POINT(16.93 52.41)"
CENTRAL_EUROPE = "POLYGON((5 45, 30 45, 30 60, 5 60, 5 45))"
WARSAW_AREA = "POLYGON((20.5 52.0, 21.5 52.0, 21.5 52.5, 20.5 52.5, 20.5 52.0))"

def dataset_metadata(keyword: str, location: dict = None) -> dict:
    metadata = {"dcat:keyword": [keyword]}
    if location:
        metadata["dct:spatial"] = {"@type": "dct:Location", **location}
    return metadata


def wkt(value: str) -> dict:
    return {"@type": "gsp:wktLiteral", "@value": value}


ASSETS = {
    "poland": dataset_metadata("vistula", {"dcat:bbox": wkt(POLAND)}),
    "patagonia": dataset_metadata("andes", {"dcat:bbox": wkt(PATAGONIA)}),
    "pacific": dataset_metadata("el-nino", {"dcat:bbox": wkt(PACIFIC_0_360)}),
    # a CRS-prefixed literal under dcat:centroid instead of dcat:bbox
    "poznan": dataset_metadata("warta", {"dcat:centroid": wkt(POZNAN_CRS84)}),
    "broken": dataset_metadata("broken", {"dcat:bbox": wkt("POLYGON((1 2, 3")}),
    "unlocated": dataset_metadata("nowhere"),
}


@pytest.fixture(scope="module")
def prefix(run_id) -> str:
    return f"smoke-{run_id}-geo"


@pytest.fixture(scope="module")
def located_assets(settings, participants, federated_catalog, prefix):
    provider = participants["provider"]
    ids = {}
    for name, metadata in ASSETS.items():
        # the generated id carries no prefix, so the title does: the catalog's text search reads metadata values
        titled = {**metadata, "dct:title": f"{prefix}-{name}"}
        ids[name] = provider.publish(f"{prefix}-{name}", settings["asset_base_url"], properties=titled)
    try:
        for asset_id in ids.values():
            federated_catalog.find_offer(asset_id, settings["timeouts"]["catalog_seconds"])
        yield ids
    finally:
        for asset_id in ids.values():
            provider.unpublish(asset_id)


def text(value: str) -> dict:
    return {"operandLeft": "*", "operator": "text:contains", "operandRight": value}


def location(operator: str, area: str) -> dict:
    return {"operandLeft": "dct:spatial", "operator": operator, "operandRight": area}


def keyword(operator: str, value: str) -> dict:
    return {"operandLeft": "dcat:keyword", "operator": operator, "operandRight": value}


# limit/offset then count datasets (one per returned catalog, in id order) instead of provider catalogs
PAGE_DATASETS = {"operandLeft": "*", "operator": "page:datasets", "operandRight": "true"}


def test_text_search(federated_catalog, participants, located_assets, prefix):
    def search(value):
        return set(federated_catalog.dataset_ids([text(prefix), text(value)]))

    assert search(prefix) == set(located_assets.values())
    assert search(f"{prefix}-POLAND".upper()) == {located_assets["poland"]}
    # literal values inside the metadata
    assert search("vistula") == {located_assets["poland"]}
    # the provider's DID matches all of its datasets
    assert search(participants["provider"].did) == set(located_assets.values())
    # IRIs and types (dcat:Dataset, dct:Location, ...) are not searched
    assert search("dcat") == set()


@pytest.mark.parametrize("operator,area,expected", [
    ("geo:intersects", CENTRAL_EUROPE, {"poland", "poznan"}),
    ("geo:intersects", "POINT(-68 -47)", {"patagonia"}),
    ("geo:within", CENTRAL_EUROPE, {"poland", "poznan"}),
    ("geo:within", WARSAW_AREA, set()),
    ("geo:coversPoint", "POINT(21.0 52.2)", {"poland"}),
    ("geo:intersects", "POINT(-80 0)", {"pacific"}),
    ("geo:intersects", "POINT(170 5)", {"pacific"}),
    ("geo:intersects", WORLD, {"poland", "patagonia", "pacific", "poznan"}),
], ids=["intersects-europe", "intersects-patagonia-point", "within-europe", "within-warsaw", "covers-warsaw-point",
        "antimeridian-west-point", "antimeridian-east-point", "intersects-world"])
def test_location_filters(federated_catalog, located_assets, prefix, operator, area, expected):
    # also proves that the dataset with an unparseable WKT literal neither matches nor fails the query
    ids = set(federated_catalog.dataset_ids([text(prefix), location(operator, area)]))

    assert ids == {located_assets[name] for name in expected}


def test_metadata_value_filters(federated_catalog, located_assets, prefix):
    assert federated_catalog.dataset_ids([text(prefix), keyword("json:eq", "andes")]) == [located_assets["patagonia"]]
    assert federated_catalog.dataset_ids([text(prefix), keyword("json:like", "%STUL%")]) == [located_assets["poland"]]


def test_datasets_are_paged_in_id_order(federated_catalog, located_assets, prefix):
    pages = [federated_catalog.dataset_ids([PAGE_DATASETS, text(prefix)], limit=4, offset=offset) for offset in (0, 4, 8)]

    assert [len(page) for page in pages] == [4, 2, 0]
    assert pages[0] + pages[1] == sorted(located_assets.values())


def test_count_is_the_total_the_pages_run_through(federated_catalog, located_assets, prefix):
    assert federated_catalog.count([PAGE_DATASETS, text(prefix)]) == len(located_assets)
    assert federated_catalog.count([PAGE_DATASETS, text(prefix), location("geo:intersects", CENTRAL_EUROPE)]) == 2


def test_datasets_by_asset_id(federated_catalog, located_assets):
    # how the dashboard's contracts page fetches the offers of the agreements it shows
    wanted = [located_assets["poland"], located_assets["pacific"]]
    by_id = [PAGE_DATASETS, {"operandLeft": "datasets.id", "operator": "in", "operandRight": wanted}]

    assert federated_catalog.dataset_ids(by_id) == sorted(wanted)


def test_paging_applies_after_the_filters(federated_catalog, located_assets, prefix):
    query = [PAGE_DATASETS, text(prefix), location("geo:intersects", WORLD)]

    located = sorted(located_assets[name] for name in ("pacific", "patagonia", "poland", "poznan"))
    assert federated_catalog.dataset_ids(query, limit=3) == located[:3]
    assert federated_catalog.dataset_ids(query, limit=3, offset=3) == located[3:]


def test_filters_and_paging_pass_through_the_catalog_proxy(settings, participants, located_assets, prefix):
    proxy_url = settings["participants"]["consumer"].get("catalog_proxy_url")
    if not proxy_url:
        pytest.skip("no catalog_proxy_url for the consumer in the smoke config")
    consumer = participants["consumer"]
    in_europe = [text(prefix), location("geo:intersects", CENTRAL_EUROPE)]

    assert set(consumer.proxied_dataset_ids(proxy_url, in_europe)) == {located_assets["poland"], located_assets["poznan"]}
    second = sorted([located_assets["poland"], located_assets["poznan"]])[1]
    assert consumer.proxied_dataset_ids(proxy_url, [PAGE_DATASETS, *in_europe], limit=1, offset=1) == [second]
    assert consumer.proxied_count(proxy_url, [PAGE_DATASETS, *in_europe]) == 2

import type { Bbox, CatalogueArea, CatalogueOffering, ContractOffer, CountryCode } from "../api/types";
import { preview, type PreviewKind, type Ramp } from "./previews";
import type { StoredParticipant } from "./store";
import { daysFromNow } from "./time";

/** Whom the catalogue lists an offering for, as the provider's visibility policy states it (12.2). */
export type VisibilityRule =
  | { kind: "members" }
  | { kind: "country"; countries: CountryCode[] }
  | { kind: "memberOf"; communityId: string }
  | { kind: "participants"; participantIds: string[] };

/** An offering as the catalogue service indexed it; the provider's details are joined in on read. */
export interface IndexedOffering extends Omit<CatalogueOffering, "provider" | "dspEndpoint" | "visibility" | "indexedAt"> {
  providerId: string;
  rule: VisibilityRule;
}

const MEMBERS = "Participants of the data space";
const AUTHORIZED = "An access authorization granted by the provider";
const NO_REDISTRIBUTION = "No redistribution";

function offer(id: string, conditions: string[], extra: Partial<Pick<ContractOffer, "usageTerms" | "onRequest">> = {}): ContractOffer {
  return { id, conditions, usageTerms: extra.usageTerms ?? [], onRequest: extra.onRequest ?? false };
}
const CC_BY = "CC-BY-4.0";
const regions = new Intl.DisplayNames(["en"], { type: "region" });

// Rounded extents of the mainland territories.
const COUNTRIES = {
  AT: [9.53, 46.37, 17.16, 49.02],
  BE: [2.54, 49.5, 6.41, 51.51],
  DE: [5.87, 47.27, 15.04, 55.06],
  ES: [-9.3, 36.0, 3.33, 43.79],
  IT: [6.63, 36.65, 18.52, 47.09],
  NL: [3.36, 50.75, 7.23, 53.56],
  PL: [14.12, 49.0, 24.15, 54.84],
  PT: [-9.53, 36.96, -6.19, 42.15],
} satisfies Record<string, Bbox>;

const EBRO_BASIN: Bbox = [-4.6, 40.3, 2.4, 43.2];

const PL_REGIONS: Record<string, Bbox> = {
  Wielkopolska: [15.78, 51.1, 19.15, 53.66],
  Wielkopolskie: [15.78, 51.1, 19.15, 53.66],
  Mazowsze: [19.26, 51.01, 23.13, 53.48],
  Mazowieckie: [19.26, 51.01, 23.13, 53.48],
  Pomorze: [16.7, 53.49, 19.65, 54.84],
  Pomorskie: [16.7, 53.49, 19.65, 54.84],
  Małopolska: [19.08, 49.17, 21.42, 50.52],
  Małopolskie: [19.08, 49.17, 21.42, 50.52],
  "Dolny Śląsk": [14.82, 50.1, 17.8, 51.8],
  Lubelskie: [21.62, 50.25, 24.15, 52.29],
  Podlasie: [21.58, 52.28, 23.94, 54.41],
  Podlaskie: [21.58, 52.28, 23.94, 54.41],
  Kujawy: [17.25, 52.33, 19.76, 53.78],
  "Kujawsko-pomorskie": [17.25, 52.33, 19.76, 53.78],
  Warmia: [19.13, 53.13, 22.89, 54.45],
  Łódzkie: [18.07, 50.84, 20.66, 52.39],
};

const NL_PROVINCES: Record<string, Bbox> = {
  Groningen: [6.17, 52.84, 7.23, 53.56],
  Friesland: [5.33, 52.8, 6.43, 53.5],
  Drenthe: [6.12, 52.61, 7.09, 53.2],
  Overijssel: [5.79, 52.1, 7.07, 52.83],
  Gelderland: [5.13, 51.73, 6.83, 52.52],
  Utrecht: [4.79, 51.95, 5.63, 52.3],
  Zeeland: [3.36, 51.2, 4.29, 51.75],
  Limburg: [5.56, 50.75, 6.23, 51.78],
};

const ES_PROVINCES: Record<string, Bbox> = {
  Zaragoza: [-2.17, 40.94, 0.77, 42.38],
  Huesca: [-0.95, 41.35, 0.77, 42.93],
  Lleida: [0.32, 40.97, 1.86, 42.86],
  Navarra: [-2.5, 41.91, -0.72, 43.31],
  "La Rioja": [-3.13, 41.92, -1.68, 42.65],
};

// AgriLink's Limburg is the Belgian province.
const BENELUX_REGIONS: Record<string, Bbox> = {
  Flanders: [2.54, 50.69, 5.91, 51.5],
  Wallonia: [2.84, 49.5, 6.41, 50.81],
  Limburg: [4.98, 50.68, 5.92, 51.32],
  "North Brabant": [4.2, 51.22, 6.04, 51.83],
};

function union(...boxes: Bbox[]): Bbox {
  return [
    Math.min(...boxes.map((b) => b[0])),
    Math.min(...boxes.map((b) => b[1])),
    Math.max(...boxes.map((b) => b[2])),
    Math.max(...boxes.map((b) => b[3])),
  ];
}

export function validArea(area: CatalogueArea): boolean {
  const lon = (v: number) => Number.isFinite(v) && v >= -180 && v <= 180;
  const lat = (v: number) => Number.isFinite(v) && v >= -90 && v <= 90;
  if (area.kind === "point") return lon(area.lon) && lat(area.lat);
  const [west, south, east, north] = area.bbox;
  return lon(west) && lon(east) && lat(south) && lat(north) && west < east && south < north;
}

/** The catalogue service's geo filter, on extents: an offering without a location matches no area. */
export function inArea(bbox: Bbox | undefined, area: CatalogueArea): boolean {
  if (!bbox) return false;
  const [west, south, east, north] = bbox;
  if (area.kind === "point") return area.lon >= west && area.lon <= east && area.lat >= south && area.lat <= north;
  const [aWest, aSouth, aEast, aNorth] = area.bbox;
  if (area.relation === "within") return west >= aWest && east <= aEast && south >= aSouth && north <= aNorth;
  return west <= aEast && east >= aWest && south <= aNorth && north >= aSouth;
}

/** Offerings open to all members are shown to everyone who may search; the rest only to the participants they admit. */
export function admits(rule: VisibilityRule, member: StoredParticipant | undefined): boolean {
  if (rule.kind === "members") return true;
  if (!member) return false;
  if (rule.kind === "country") return rule.countries.includes(member.country);
  if (rule.kind === "memberOf") return member.memberOf?.participantId === rule.communityId || member.id === rule.communityId;
  return rule.participantIds.includes(member.id);
}

export function describeVisibility(rule: VisibilityRule, participantName: (id: string) => string): CatalogueOffering["visibility"] {
  if (rule.kind === "members") return { openToAllMembers: true, conditions: [MEMBERS] };
  if (rule.kind === "country") return { openToAllMembers: false, conditions: [`Country: ${rule.countries.map((c) => regions.of(c) ?? c).join(" or ")}`] };
  if (rule.kind === "memberOf") return { openToAllMembers: false, conditions: [`Community: ${participantName(rule.communityId)}`] };
  return { openToAllMembers: false, conditions: [`Participant: ${rule.participantIds.map(participantName).join(", ")}`] };
}

/** The catalogue service crawls every connector once an hour. */
export function lastCrawl(): string {
  const d = new Date();
  d.setUTCMinutes(0, 0, 0);
  return d.toISOString();
}

function describedOfferings(): IndexedOffering[] {
  return [
    {
      id: "o-soilsense-moisture",
      datasetId: "soil-moisture-nl",
      providerId: "p-soilsense",
      title: "Soil moisture time series, Netherlands",
      description:
        "Hourly volumetric soil moisture at 10, 30 and 60 cm from 420 probes on arable and grassland plots across the Netherlands, with probe location and soil type.",
      keywords: ["soil", "sensor data", "water"],
      mediaTypes: ["text/csv"],
      license: CC_BY,
      spatial: "Netherlands",
      bbox: COUNTRIES.NL,
      temporal: { start: "2021-01-01T00:00:00Z" },
      landingPage: "https://soilsense.example/open-data/soil-moisture",
      rule: { kind: "members" },
      offers: [offer("soil-moisture-nl:members", [MEMBERS])],
      modified: daysFromNow(-1),
    },
    {
      id: "o-soilsense-nutrients",
      datasetId: "soil-nutrient-maps",
      providerId: "p-soilsense",
      title: "Soil nutrient maps of cooperative fields",
      description: "Nitrogen, phosphorus and potassium maps at 10 m resolution for the fields of AgriLink members, from laboratory samples and probe data.",
      keywords: ["soil", "fertilisation", "maps"],
      mediaTypes: ["image/tiff", "application/geo+json"],
      spatial: "Netherlands, Belgium",
      bbox: union(COUNTRIES.NL, COUNTRIES.BE),
      temporal: { start: "2024-03-01T00:00:00Z" },
      rule: { kind: "members" },
      offers: [
        offer("soil-nutrient-maps:on-request", [MEMBERS, AUTHORIZED], { onRequest: true, usageTerms: [NO_REDISTRIBUTION, "Deletion: 24 months after the transfer"] }),
        offer("soil-nutrient-maps:agrilink", ["Participant: AgriLink Cooperative Network CV", "Assurance level: substantial"]),
      ],
      modified: daysFromNow(-12),
    },
    {
      id: "o-pcss-weather",
      datasetId: "weather-wielkopolska",
      providerId: "p-pcss",
      title: "Weather station observations, Wielkopolska",
      description:
        "Air temperature, humidity, precipitation, wind and solar radiation every ten minutes from 38 agrometeorological stations in the Wielkopolska region.",
      keywords: ["weather", "sensor data"],
      mediaTypes: ["application/json", "text/csv"],
      license: CC_BY,
      conformsTo: "https://www.w3.org/TR/vocab-ssn/",
      spatial: "Wielkopolska, Poland",
      bbox: PL_REGIONS.Wielkopolska,
      temporal: { start: "2019-05-01T00:00:00Z" },
      landingPage: "https://pcss.example/data/agrometeo",
      rule: { kind: "members" },
      offers: [offer("weather-wielkopolska:members", [MEMBERS])],
      modified: daysFromNow(0),
    },
    {
      id: "o-pcss-ndvi",
      datasetId: "sentinel2-ndvi-pl",
      providerId: "p-pcss",
      title: "Sentinel-2 vegetation index composites, Poland",
      description: "Ten-day NDVI composites derived from Sentinel-2 imagery at 10 m resolution, cloud-masked, for the agricultural area of Poland.",
      keywords: ["remote sensing", "crops", "maps"],
      mediaTypes: ["image/tiff"],
      license: CC_BY,
      spatial: "Poland",
      bbox: COUNTRIES.PL,
      temporal: { start: "2022-04-01T00:00:00Z" },
      rule: { kind: "members" },
      offers: [
        offer("sentinel2-ndvi-pl:members", [MEMBERS]),
        offer("sentinel2-ndvi-pl:research", [MEMBERS, "Holders of a DataSharingInitiativeCredential", "Until 31 Dec 2027"], { usageTerms: ["Purpose: non-commercial research"] }),
      ],
      modified: daysFromNow(-4),
    },
    {
      id: "o-ebro-irrigation",
      datasetId: "irrigation-ebro",
      providerId: "p-ebro",
      title: "Irrigation water use in the Ebro valley",
      description: "Monthly water withdrawals per irrigation community and crop group in the Ebro basin, with the irrigated area and the irrigation method.",
      keywords: ["water", "irrigation", "statistics"],
      mediaTypes: ["text/csv"],
      license: CC_BY,
      spatial: "Ebro basin, Spain",
      bbox: EBRO_BASIN,
      temporal: { start: "2015-01-01T00:00:00Z", end: "2025-12-31T00:00:00Z" },
      rule: { kind: "members" },
      offers: [offer("irrigation-ebro:members", [MEMBERS])],
      modified: daysFromNow(-30),
    },
    {
      id: "o-ebro-phenology",
      datasetId: "crop-phenology-iberia",
      providerId: "p-ebro",
      title: "Crop phenology observations",
      description: "Field observations of growth stages (BBCH) for cereals, maize and fruit trees, recorded weekly by advisers of the institute.",
      keywords: ["crops", "field observations"],
      mediaTypes: ["application/json"],
      spatial: "Spain, Portugal",
      bbox: union(COUNTRIES.ES, COUNTRIES.PT),
      temporal: { start: "2020-02-01T00:00:00Z" },
      rule: { kind: "country", countries: ["ES", "PT"] },
      offers: [offer("crop-phenology-iberia:iberia", ["Country: Spain or Portugal"])],
      modified: daysFromNow(-7),
    },
    {
      id: "o-terra-telemetry",
      datasetId: "fleet-telemetry",
      providerId: "p-terra",
      title: "Tractor telemetry, anonymised",
      description: "Engine load, fuel use, working width and position at one-second intervals from Terra Machina tractors whose owners consented to sharing.",
      keywords: ["machinery", "sensor data"],
      mediaTypes: ["application/json"],
      spatial: "Italy, Austria",
      bbox: union(COUNTRIES.IT, COUNTRIES.AT),
      temporal: { start: "2023-01-01T00:00:00Z" },
      rule: { kind: "members" },
      offers: [
        offer("fleet-telemetry:dsi", [MEMBERS, "Holders of a DataSharingInitiativeCredential"], { usageTerms: [NO_REDISTRIBUTION] }),
        offer("fleet-telemetry:on-request", [MEMBERS, AUTHORIZED], { onRequest: true, usageTerms: [NO_REDISTRIBUTION] }),
      ],
      modified: daysFromNow(-2),
    },
    {
      id: "o-kadr-holdings",
      datasetId: "holdings-by-region",
      providerId: "p-kadr",
      title: "Agricultural holdings by region",
      description: "Number of agricultural holdings, utilised agricultural area and livestock units per voivodeship and county, updated after each census round.",
      keywords: ["statistics", "holdings"],
      mediaTypes: ["text/csv"],
      license: "CC0-1.0",
      spatial: "Poland",
      bbox: COUNTRIES.PL,
      temporal: { start: "2010-01-01T00:00:00Z" },
      landingPage: "https://dane.kadr.gov.example/gospodarstwa",
      rule: { kind: "members" },
      offers: [offer("holdings-by-region:members", [MEMBERS])],
      modified: daysFromNow(-45),
    },
    {
      id: "o-kadr-parcels",
      datasetId: "lpis-extract",
      providerId: "p-kadr",
      title: "Land parcel identification system extract",
      description: "Reference parcels with their geometry, eligible area and land cover class, for applications under the common agricultural policy.",
      keywords: ["land parcels", "maps"],
      mediaTypes: ["application/geo+json"],
      spatial: "Poland",
      bbox: COUNTRIES.PL,
      rule: { kind: "country", countries: ["PL"] },
      offers: [offer("lpis-extract:pl", ["Country: Poland", "Assurance level: substantial"])],
      modified: daysFromNow(-20),
    },
    {
      id: "o-agrilink-milk",
      datasetId: "milk-collection",
      providerId: "p-agrilink",
      title: "Milk collection volumes of member farms",
      description: "Daily collected volume, fat and protein content per member farm of the cooperative, as recorded at collection.",
      keywords: ["dairy", "farm records"],
      mediaTypes: ["text/csv"],
      spatial: "Belgium, Netherlands",
      bbox: union(COUNTRIES.BE, COUNTRIES.NL),
      temporal: { start: "2024-01-01T00:00:00Z" },
      rule: { kind: "memberOf", communityId: "p-agrilink" },
      offers: [offer("milk-collection:members-of-agrilink", ["Community: AgriLink Cooperative Network CV"], { usageTerms: ["Purpose: milk quality assurance", NO_REDISTRIBUTION] })],
      modified: daysFromNow(-1),
    },
    {
      id: "o-hofstede-records",
      datasetId: "farm-records-hofstede",
      providerId: "p-hofstede",
      title: "Field and herd records of a dairy holding",
      description: "Parcel operations, fertiliser applications and daily milk yield of Melkveebedrijf Hofstede, as recorded in its farm management system.",
      keywords: ["dairy", "farm records"],
      mediaTypes: ["application/json"],
      spatial: "Friesland, Netherlands",
      bbox: NL_PROVINCES.Friesland,
      temporal: { start: "2025-01-01T00:00:00Z" },
      rule: { kind: "members" },
      offers: [offer("farm-records-hofstede:on-request", [MEMBERS, AUTHORIZED], { onRequest: true, usageTerms: [NO_REDISTRIBUTION, "Deletion: 12 months after the transfer"] })],
      modified: daysFromNow(-5),
    },
    {
      id: "o-agrosure-claims",
      datasetId: "crop-claims",
      providerId: "p-agrosure",
      title: "Crop insurance claims statistics",
      description: "Number and value of crop insurance claims per region, peril and crop.",
      keywords: ["insurance", "statistics"],
      mediaTypes: ["text/csv"],
      spatial: "Germany",
      bbox: COUNTRIES.DE,
      rule: { kind: "members" },
      offers: [offer("crop-claims:members", [MEMBERS])],
      modified: daysFromNow(-60),
    },
  ];
}

/** The image is optional in the metadata, so some offerings have none and the catalogue shows its placeholder. */
const IMAGES: Record<string, [PreviewKind, Ramp?]> = {
  "soil-moisture-nl": ["series"],
  "soil-nutrient-maps": ["raster", "soil"],
  "weather-wielkopolska": ["stations"],
  "sentinel2-ndvi-pl": ["raster", "vegetation"],
  "holdings-by-region": ["bars"],
  "lpis-extract": ["parcels"],
  "milk-collection": ["area"],
  "crop-claims": ["bars"],
};

interface Series {
  providerId: string;
  name: string;
  values: string[];
  title: (v: string) => string;
  description: (v: string) => string;
  keywords: string[];
  mediaTypes: string[];
  spatial: (v: string) => string;
  area: (v: string) => Bbox;
  temporal: (v: string) => { start: string; end?: string };
  image?: [PreviewKind, Ramp?];
  license?: string;
  rule?: VisibilityRule;
  conditions?: string[];
}

const since = (year: number) => () => ({ start: `${year}-01-01T00:00:00Z` });
const season = (v: string) => ({ start: `${v}-04-01T00:00:00Z`, end: `${v}-10-31T00:00:00Z` });

/** Families of similar offerings, one per region, crop or year, so the catalogue has enough entries to page through. */
const SERIES: Series[] = [
  {
    providerId: "p-pcss",
    name: "weather",
    values: ["Mazowsze", "Pomorze", "Małopolska", "Dolny Śląsk", "Lubelskie", "Podlasie", "Kujawy", "Warmia"],
    title: (v) => `Weather station observations, ${v}`,
    description: (v) => `Air temperature, humidity, precipitation, wind and solar radiation every ten minutes from the agrometeorological stations in ${v}.`,
    keywords: ["weather", "sensor data"],
    mediaTypes: ["application/json", "text/csv"],
    spatial: (v) => `${v}, Poland`,
    area: (v) => PL_REGIONS[v],
    temporal: since(2019),
    image: ["stations"],
    license: CC_BY,
  },
  {
    providerId: "p-pcss",
    name: "ndvi",
    values: ["2022", "2023", "2024", "2025"],
    title: (v) => `Sentinel-2 vegetation index composites, ${v} season`,
    description: (v) => `Ten-day NDVI composites at 10 m resolution for the agricultural area of Poland, April to October ${v}, cloud-masked.`,
    keywords: ["remote sensing", "crops", "maps"],
    mediaTypes: ["image/tiff"],
    spatial: () => "Poland",
    area: () => COUNTRIES.PL,
    temporal: season,
    image: ["raster", "vegetation"],
    license: CC_BY,
  },
  {
    providerId: "p-pcss",
    name: "evapotranspiration",
    values: ["Wielkopolska", "Mazowsze", "Lubelskie", "Pomorze"],
    title: (v) => `Actual evapotranspiration estimates, ${v}`,
    description: (v) => `Daily actual evapotranspiration at 30 m resolution from satellite land surface temperature and station data for ${v}.`,
    keywords: ["water", "remote sensing", "maps"],
    mediaTypes: ["image/tiff"],
    spatial: (v) => `${v}, Poland`,
    area: (v) => PL_REGIONS[v],
    temporal: since(2021),
    license: CC_BY,
  },
  {
    providerId: "p-soilsense",
    name: "soil-temperature",
    values: ["Groningen", "Friesland", "Drenthe", "Overijssel", "Gelderland", "Utrecht", "Zeeland", "Limburg"],
    title: (v) => `Soil temperature profiles, ${v}`,
    description: (v) => `Hourly soil temperature at 5, 10, 30 and 60 cm from probes on arable and grassland plots in ${v}.`,
    keywords: ["soil", "sensor data"],
    mediaTypes: ["text/csv"],
    spatial: (v) => `${v}, Netherlands`,
    area: (v) => NL_PROVINCES[v],
    temporal: since(2022),
    image: ["series"],
    license: CC_BY,
  },
  {
    providerId: "p-ebro",
    name: "et0",
    values: ["Zaragoza", "Huesca", "Lleida", "Navarra", "La Rioja"],
    title: (v) => `Reference evapotranspiration, ${v}`,
    description: (v) => `Daily reference evapotranspiration (FAO-56 Penman–Monteith) from the agroclimatic stations in ${v}.`,
    keywords: ["water", "irrigation", "weather"],
    mediaTypes: ["text/csv"],
    spatial: (v) => `${v}, Spain`,
    area: (v) => ES_PROVINCES[v],
    temporal: since(2016),
    image: ["series"],
    license: CC_BY,
  },
  {
    providerId: "p-ebro",
    name: "growth-stages",
    values: ["cereals", "maize", "olive groves", "vineyards", "stone fruit"],
    title: (v) => `Growth stage observations, ${v}`,
    description: (v) => `Weekly BBCH growth stages of ${v}, recorded by advisers of the institute with the plot location and variety.`,
    keywords: ["crops", "field observations"],
    mediaTypes: ["application/json"],
    spatial: () => "Spain, Portugal",
    area: () => union(COUNTRIES.ES, COUNTRIES.PT),
    temporal: since(2020),
    rule: { kind: "country", countries: ["ES", "PT"] },
    conditions: ["Country: Spain or Portugal"],
  },
  {
    providerId: "p-terra",
    name: "field-operations",
    values: ["tractors", "combine harvesters", "sprayers", "seed drills"],
    title: (v) => `Field operation records, ${v}`,
    description: (v) => `Worked area, speed, fuel use and track of anonymised Terra Machina ${v}, aggregated per field operation.`,
    keywords: ["machinery", "sensor data"],
    mediaTypes: ["application/json"],
    spatial: () => "Italy, Austria",
    area: () => union(COUNTRIES.IT, COUNTRIES.AT),
    temporal: since(2023),
    image: ["track"],
  },
  {
    providerId: "p-kadr",
    name: "holdings",
    values: ["Wielkopolskie", "Mazowieckie", "Lubelskie", "Podlaskie", "Łódzkie", "Kujawsko-pomorskie", "Małopolskie", "Pomorskie"],
    title: (v) => `Agricultural holdings by county, ${v}`,
    description: (v) => `Number of agricultural holdings, utilised agricultural area and livestock units per county of the ${v} voivodeship.`,
    keywords: ["statistics", "holdings"],
    mediaTypes: ["text/csv"],
    spatial: (v) => `${v}, Poland`,
    area: (v) => PL_REGIONS[v],
    temporal: since(2010),
    image: ["bars"],
    license: "CC0-1.0",
  },
  {
    providerId: "p-kadr",
    name: "livestock",
    values: ["2020", "2021", "2022", "2023", "2024"],
    title: (v) => `Livestock census ${v}`,
    description: (v) => `Cattle, pigs, sheep and poultry per county from the ${v} census round.`,
    keywords: ["statistics", "livestock"],
    mediaTypes: ["text/csv"],
    spatial: () => "Poland",
    area: () => COUNTRIES.PL,
    temporal: (v) => ({ start: `${v}-01-01T00:00:00Z`, end: `${v}-12-31T00:00:00Z` }),
    license: "CC0-1.0",
  },
  {
    providerId: "p-agrilink",
    name: "milk-quality",
    values: ["Flanders", "Wallonia", "Limburg", "North Brabant"],
    title: (v) => `Milk quality indicators, ${v}`,
    description: (v) => `Somatic cell count, fat and protein content per collection round for the member farms in ${v}.`,
    keywords: ["dairy", "farm records"],
    mediaTypes: ["text/csv"],
    spatial: (v) => v,
    area: (v) => BENELUX_REGIONS[v],
    temporal: since(2024),
    image: ["area"],
    rule: { kind: "memberOf", communityId: "p-agrilink" },
    conditions: ["Community: AgriLink Cooperative Network CV"],
  },
];

function datasetSlug(value: string): string {
  return value
    .toLowerCase()
    .replace(/ł/g, "l")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "-");
}

function seriesOfferings(): IndexedOffering[] {
  return SERIES.flatMap((s, si) =>
    s.values.map((v, vi) => {
      const datasetId = `${s.name}-${datasetSlug(v)}`;
      const rule: VisibilityRule = s.rule ?? { kind: "members" };
      return {
        id: `o-${datasetId}`,
        datasetId,
        providerId: s.providerId,
        title: s.title(v),
        description: s.description(v),
        keywords: s.keywords,
        mediaTypes: s.mediaTypes,
        license: s.license,
        spatial: s.spatial(v),
        bbox: s.area(v),
        temporal: s.temporal(v),
        image: s.image && preview(s.image[0], datasetId, s.image[1]),
        rule,
        offers: [offer(`${datasetId}:offer`, s.conditions ?? [MEMBERS])],
        modified: daysFromNow(-((si * 11 + vi * 17) % 120)),
      };
    }),
  );
}

export function buildCatalogue(): IndexedOffering[] {
  const described = describedOfferings().map((o) => {
    const image = IMAGES[o.datasetId];
    return image ? { ...o, image: preview(image[0], o.datasetId, image[1]) } : o;
  });
  return [...described, ...seriesOfferings()];
}

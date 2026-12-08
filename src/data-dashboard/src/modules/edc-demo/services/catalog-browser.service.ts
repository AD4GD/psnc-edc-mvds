import {HttpClient, HttpErrorResponse, HttpHeaders} from '@angular/common/http';
import {Inject, Injectable} from '@angular/core';
import {EMPTY, Observable, of} from 'rxjs';
import {catchError, map, switchMap} from 'rxjs/operators';
import {Catalog} from '../models/catalog';
import {CatalogFilter, CatalogPage} from '../models/catalog-filter';
import {ContractOffer} from '../models/contract-offer';
import {offerDistributions} from '../models/offer-distributions';
import {
  ContractNegotiationService,
  MANAGEMENT_API_CONTEXT,
  QUERY_LIMIT,
  TransferProcessService,
} from "../../management-api-client";
import { OAuthService } from 'angular-oauth2-oidc';
import { AppConfigService } from '../../app/app-config.service';
import { TokenClaimsService } from '../../app/auth/token-claims.service';
// import TypeEnum = Policy.TypeEnum; //TODO Use TypeEnum https://github.com/Think-iT-Labs/edc-connector-client/issues/103
import {
  ContractNegotiationRequest,
  ContractNegotiation,
  PolicyInput,
  TransferProcess,
  TransferProcessInput
} from "../../management-api-client/model";
import { CriterionInput } from '@think-it-labs/edc-connector-client';
import { ManagementRouteService } from 'src/modules/management-api-client/common/managementRoute.service';
import { ParticipantSettingsService } from './participant-settings.service';



/**
 * Combines several services that are used from the {@link CatalogBrowserComponent}
 */
@Injectable({
  providedIn: 'root'
})
export class CatalogBrowserService {

  // (e.g. "dcat:dataset") and fully expanded (e.g. "http://www.w3.org/ns/dcat#dataset")
  // responses. The "edc:" base matches METADATA_CONTEXT ("https://w3id.org/edc/v0.0.1/ns/...").
  private static readonly DATASET_COUNT = "https://w3id.org/psnc/catalog/v1/count";
  private static readonly PAGE_CATALOGS = { "@type": "Criterion", operandLeft: "*", operator: "page:catalogs", operandRight: "true" } as CriterionInput;

  private static readonly PREFIX_IRIS: { [prefix: string]: string } = {
    "dcat:": "http://www.w3.org/ns/dcat#",
    "odrl:": "http://www.w3.org/ns/odrl/2/",
    "dspace:": "https://w3id.org/dspace/2025/1/",
    "edc:": "https://w3id.org/edc/v0.0.1/ns/",
  };

  constructor(
    private httpClient: HttpClient,
    private transferProcessService: TransferProcessService,
    private negotiationService: ContractNegotiationService,
    private managementRouteService: ManagementRouteService,
    private appConfig: AppConfigService,
    private oauthService: OAuthService,
    private tokenClaims: TokenClaimsService,
    private settingsService: ParticipantSettingsService
  ) { }

  getContractOffers(filter: CatalogFilter = {}, page?: CatalogPage): Observable<ContractOffer[]> {
    return this.requestCatalog(this.toFilterExpression(filter, page != null), page)
      .pipe(map(catalog => this.providerCatalogs(catalog).flatMap(provider => this.offersOf(provider))));
  }

  /** A page of offers and how many datasets the filter matches, both from one catalog request. */
  getContractOfferPage(filter: CatalogFilter, page: CatalogPage): Observable<{ offers: ContractOffer[]; total?: number }> {
    return this.requestCatalog(this.toFilterExpression(filter, true), page).pipe(map(catalog => ({
      offers: this.providerCatalogs(catalog).flatMap(provider => this.offersOf(provider)),
      total: this.datasetCount(catalog),
    })));
  }

  /** The offers of these datasets (asset ids) from every provider, without loading the rest of the catalog. */
  getContractOffersForAssets(assetIds: string[]): Observable<ContractOffer[]> {
    return this.getContractOffers({ assetIds }, { offset: 0, limit: QUERY_LIMIT });
  }

  /** Participant ids (DIDs) of every catalog the federated catalog knows, including catalogs without offers. */
  getParticipantIds(): Observable<string[]> {
    // per catalog: paged by offer, the catalog drops providers without offers visible to us
    return this.requestCatalog([CatalogBrowserService.PAGE_CATALOGS]).pipe(
      map(catalog => this.providerCatalogs(catalog)
        .map(provider => this.getCatalogParticipantId(provider))
        .filter((id): id is string => typeof id === "string" && id.trim() !== "")),
      map(ids => [...new Set(ids)].sort())
    );
  }

  // The selected Federated Catalog, asked by this connector with its own credentials: each provider's catalog
  // comes nested in one catalog. No catalog configured gives an empty catalog.
  private requestCatalog(filterExpression: CriterionInput[] = [], page?: CatalogPage): Observable<any> {
    // a page of datasets is ordered by name (the catalog orders by id otherwise); whole catalogs by newest first
    const querySpec = {
      "@context": [MANAGEMENT_API_CONTEXT],
      "@type": "QuerySpec",
      limit: page?.limit ?? QUERY_LIMIT,
      offset: page?.offset ?? 0,
      ...(page ? { sortField: "edc:name", sortOrder: "ASC" as const } : { sortOrder: "DESC" as const }),
      filterExpression
    };
    return this.settingsService.federatedCatalogs().pipe(switchMap(catalogs => {
      const name = this.settingsService.selectedCatalog(catalogs);
      if (name == null) {
        return of({});
      }
      const url = `${this.managementRouteService.getManagementBaseUrl()}/federated-catalogs/${encodeURIComponent(name)}/request`;
      return this.httpClient.post<any>(url, querySpec, { headers: this.buildCatalogRequestAuthHeaders() });
    }));
  }

  private providerCatalogs(catalog: any): any[] {
    const nested = this.getItemProperties(catalog, "catalog", "dcat:");
    return (Array.isArray(nested) ? nested : [nested]).filter((c: any) => c != null);
  }

  // the total the Federated Catalog adds to its catalog: a number, or {"@value": n} when not compacted
  private datasetCount(catalog: any): number | undefined {
    const value = catalog?.[CatalogBrowserService.DATASET_COUNT] ?? catalog?.["count"];
    const count = typeof value === "object" && value !== null ? value["@value"] : value;
    return typeof count === "number" ? count : (count != null && !isNaN(Number(count)) ? Number(count) : undefined);
  }

  private offersOf(catalog: any): ContractOffer[] {
    // NOTE: The catalog comes as *compacted* JSON-LD (e.g. keys like "dcat:dataset"
    // and @vocab terms like "name"), not expanded-IRI keys.
    const dcatPrefix = "dcat:";
    const odrlPrefix = "odrl:";
    const arr = Array<ContractOffer>();
    let datasets = this.getItemProperties(catalog, "dataset", dcatPrefix);
    if (!Array.isArray(datasets)) {
      datasets = [datasets];
    }

    // Skip catalogs that have no datasets (e.g. federated catalog service entries)
    datasets = datasets.filter((d: any) => d != null && d["@id"] != null);
    if (datasets.length === 0) {
      return arr;
    }

    for(let i = 0; i < datasets.length; i++) {
      const dataSet: any = datasets[i];
      const properties: { [key: string]: string; } = {
        id: dataSet["@id"],
        // the DSP catalog compacts it to "Dataset", the catalog API to "dcat:Dataset"
        type: String(dataSet["@type"] ?? "").replace(/^dcat:/, ""),
        // These are @vocab terms in the returned compacted JSON-LD, so they appear unprefixed.
        name: this.getItemProperty(dataSet, "name", ""),
        version: this.getItemProperty(dataSet, "version", ""),
        contentType: this.getItemProperty(dataSet, "contenttype", ""),
        proxyPath: this.getItemProperty(dataSet, "proxyPath", ""),
        proxyQueryParams: this.getItemProperty(dataSet, "proxyQueryParams", ""),
        baseUrl: this.getItemProperty(dataSet, "baseUrl", ""),
      }
      const assetId = dataSet["@id"];

      const hasPolicy = this.getFirstPolicy(this.getItemProperty(dataSet, "hasPolicy", odrlPrefix));

      // Skip datasets with no policy
      if (!hasPolicy) {
        continue;
      }

      const policy: PolicyInput = {
        //currently hardcoded to Set since parsed type is {"@policytype": "set"}
        "@type": "Set", //TODO Use TypeEnum https://github.com/Think-iT-Labs/edc-connector-client/issues/103
        "@context" : "http://www.w3.org/ns/odrl.jsonld",
        "uid": hasPolicy["@id"],
        "assignee": this.getPartyId(hasPolicy, "assignee"),
        "assigner": this.getPartyId(hasPolicy, "assigner"),
        "obligation": this.getItemProperties(hasPolicy, "obligation", odrlPrefix),
        "permission": this.getItemProperties(hasPolicy, "permission", odrlPrefix),
        "prohibition": this.getItemProperties(hasPolicy, "prohibition", odrlPrefix),
        "target": this.getItemProperty(hasPolicy, "target", odrlPrefix)
      };

      const participantId = this.getCatalogParticipantId(catalog) ?? '';

      const newContractOffer: ContractOffer = {
        assetId: assetId,
        properties: properties,
        "http://www.w3.org/ns/dcat#service": this.getItemProperty(catalog, "service", dcatPrefix),
        "http://www.w3.org/ns/dcat#dataset": datasets,
        id: hasPolicy["@id"],
        // originator is also an @vocab term in this compacted JSON-LD response.
        originator: this.getItemProperty(catalog, "originator", ""),
        policy: policy,
        participantId: participantId,
      };

      arr.push(newContractOffer)
    }
    return arr;
  }

  // operators of the Federated Catalog's catalog-geo-spatial-filtering extension; the management context
  // defines operandLeft/operator/operandRight only for criteria typed as "Criterion"
  private toFilterExpression(filter: CatalogFilter, perDataset: boolean): CriterionInput[] {
    const criteria: (CriterionInput & { "@type": string })[] = [];
    if (perDataset) {
      // limit/offset then count datasets, one per returned catalog, instead of whole provider catalogs
      criteria.push({ "@type": "Criterion", operandLeft: "*", operator: "page:datasets", operandRight: "true" });
    }
    const text = filter.text?.trim();
    if (text) {
      criteria.push({ "@type": "Criterion", operandLeft: "*", operator: "text:contains", operandRight: text });
    }
    if (filter.location) {
      criteria.push({
        "@type": "Criterion",
        operandLeft: "dct:spatial",
        operator: `geo:${filter.location.relation}`,
        operandRight: filter.location.wkt
      });
    }
    if (filter.assetIds?.length) {
      criteria.push({ "@type": "Criterion", operandLeft: "datasets.id", operator: "in", operandRight: filter.assetIds });
    }
    return criteria;
  }

  // {"@id": ...} under "dspace:participantId" or its full IRI, a plain string from older catalogs
  private getCatalogParticipantId(catalog: any): string | undefined {
    const value = this.getItemProperty(catalog, "participantId", "dspace:");
    return typeof value === "object" && value !== null ? value["@id"] : value;
  }

  // ODRL parties come compacted as a plain string or as {"@id": ...}, under "assignee" or "odrl:assignee"
  private getPartyId(policy: any, party: "assignee" | "assigner"): string | undefined {
    const value = this.getItemProperty(policy, party, "odrl:");
    const id = typeof value === "object" && value !== null ? value["@id"] : value;
    return typeof id === "string" && id !== "" ? id : undefined;
  }

  private buildCatalogRequestAuthHeaders(): HttpHeaders {
    const config = this.appConfig.getConfig();
    const accessToken = this.oauthService.getAccessToken();

    let headers = new HttpHeaders({ "Content-Type": "application/json" });

    if (accessToken != null && accessToken !== "") {
      headers = headers.set('Authorization', `Bearer ${accessToken}`);
      return headers;
    }

    if (config?.edcApiKey != null && config.edcApiKey !== "") {
      headers = headers.set('X-Api-Key', config.edcApiKey);
    }

    return headers;
  }

  requestDatasetById(counterPartyAddress: string, counterPartyId: string, datasetId: string): Observable<any> {
    const baseUrl = this.managementRouteService.getManagementBaseUrl();
    const url = `${baseUrl}/catalog/dataset/request`;

    const body = {
      "@context": [MANAGEMENT_API_CONTEXT],
      "@type": "DatasetRequest",
      counterPartyAddress: counterPartyAddress,
      counterPartyId: counterPartyId,
      "@id": datasetId,
      protocol: 'dataspace-protocol-http:2025-1',
    };

    return this.httpClient.post<any>(url, body, {
      headers: this.buildCatalogRequestAuthHeaders()
    });
  }

  requestDatasetOfferById(counterPartyAddress: string, datasetId: string, participantId: string): Observable<ContractOffer> {
    return this.requestDatasetById(counterPartyAddress, participantId, datasetId)
      .pipe(
        map(payload => this.buildContractOfferFromDataset(payload, datasetId, counterPartyAddress, participantId))
      );
  }

  initiateTransfer(transferRequest: TransferProcessInput): Observable<string> {
    return this.transferProcessService.initiateTransfer(transferRequest).pipe(map(t => t.id!))
  }

  getTransferProcessesById(id: string): Observable<TransferProcess> {
    return this.transferProcessService.getTransferProcess(id);
  }

  initiateNegotiation(initiate: ContractNegotiationRequest): Observable<string> {
    return this.negotiationService.initiateContractNegotiation(initiate).pipe(map(t => t['@id']!))
  }

  getNegotiationState(id: string): Observable<ContractNegotiation> {
    return this.negotiationService.getNegotiation(id);
  }

  private getFirstPolicy(hasPolicy: any): any {
    if (Array.isArray(hasPolicy)) {
      return hasPolicy[0];
    }
    return hasPolicy;
  }

  private getItemProperties(item: any, property: string, prefix: string): any {
    const fieldValue = this.getJsonLdField(item, property, prefix);
    return fieldValue;
  }

  private getItemProperty(item: any, property: string, prefix: string): any {
    const fieldValue = this.getJsonLdField(item, property, prefix);
    
    let result;

    if (Array.isArray(fieldValue)) {
      result = fieldValue[0];
    } else {
      result = fieldValue;
    }

    if (result === undefined || result === null) {
      return result;
    }

    if (result["@value"] !== undefined) {
      return result["@value"];
    }
    return result;
  }

  private getJsonLdField(item: any, property: string, prefix: string): any {
    if (item == null) {
      return undefined;
    }

    // 1) Try compact form: e.g. "dcat:dataset" or "odrl:hasPolicy"
    if (prefix != null && prefix !== "") {
      const compactKey = `${prefix}${property}`;
      if (Object.prototype.hasOwnProperty.call(item, compactKey)) {
        return item[compactKey];
      }

      // 2) If @context maps the prefix to an IRI, try expanded key too.
      // Example: @context.dcat = "http://www.w3.org/ns/dcat#" -> "http://www.w3.org/ns/dcat#dataset"
      if (prefix.endsWith(":")) {
        const ctx = item["@context"];
        const ctxPrefix = prefix.substring(0, prefix.length - 1);
        const iriBase = ctx != null && !Array.isArray(ctx) ? ctx[ctxPrefix] : undefined;
        if (typeof iriBase === "string" && iriBase.length > 0) {
          const expandedKey = `${iriBase}${property}`;
          if (Object.prototype.hasOwnProperty.call(item, expandedKey)) {
            return item[expandedKey];
          }
        }
      }

      // 2b) Try the known expanded IRI for this prefix, e.g.
      // "dcat:dataset" -> "http://www.w3.org/ns/dcat#dataset",
      // "odrl:hasPolicy" -> "http://www.w3.org/ns/odrl/2/hasPolicy".
      // Covers fully expanded JSON-LD responses (EDC v0.17.0 / protocol 2025-1).
      const knownIriBase = CatalogBrowserService.PREFIX_IRIS[prefix];
      if (knownIriBase != null) {
        const knownExpandedKey = `${knownIriBase}${property}`;
        if (Object.prototype.hasOwnProperty.call(item, knownExpandedKey)) {
          return item[knownExpandedKey];
        }
      }
    }

    // 3) EDC-namespace fallbacks for unprefixed properties (e.g. "name", "originator",
    // "baseUrl"). Newer responses serialize these as "edc:name" or the expanded EDC IRI.
    const edcCompactKey = `edc:${property}`;
    if (Object.prototype.hasOwnProperty.call(item, edcCompactKey)) {
      return item[edcCompactKey];
    }
    const edcExpandedKey = `${CatalogBrowserService.PREFIX_IRIS["edc:"]}${property}`;
    if (Object.prototype.hasOwnProperty.call(item, edcExpandedKey)) {
      return item[edcExpandedKey];
    }

    // 4) Try @vocab term (unprefixed), e.g. "name", "originator", "proxyPath"
    if (Object.prototype.hasOwnProperty.call(item, property)) {
      return item[property];
    }

    return undefined;
  }

  private buildContractOfferFromDataset(payload: any, datasetId: string, originator: string, participantId: string): ContractOffer {
    const dcatPrefix = "dcat:";
    const odrlPrefix = "odrl:";
    const dspacePrefix = "dspace:";

    const dataset = this.findDatasetInPayload(payload, datasetId);
    if (!dataset) {
      throw new Error(`Dataset ${datasetId} not found in response`);
    }

    const properties: { [key: string]: string } = {
      id: dataset["@id"] ?? datasetId,
      type: dataset["@type"],
      name: this.getItemProperty(dataset, "name", ""),
      version: this.getItemProperty(dataset, "version", ""),
      contentType: this.getItemProperty(dataset, "contenttype", ""),
      proxyPath: this.getItemProperty(dataset, "proxyPath", ""),
      proxyQueryParams: this.getItemProperty(dataset, "proxyQueryParams", ""),
      baseUrl: this.getItemProperty(dataset, "baseUrl", ""),
    };

    const hasPolicy = this.getFirstPolicy(this.getItemProperty(dataset, "hasPolicy", odrlPrefix));

    const policy: PolicyInput = {
      "@type": "Set",
      "@context": "http://www.w3.org/ns/odrl.jsonld",
      "uid": hasPolicy?.["@id"] ?? datasetId,
      "assignee": this.getPartyId(hasPolicy, "assignee"),
      "assigner": this.getPartyId(hasPolicy, "assigner"),
      "obligation": this.getItemProperties(hasPolicy, "obligation", odrlPrefix),
      "permission": this.getItemProperties(hasPolicy, "permission", odrlPrefix),
      "prohibition": this.getItemProperties(hasPolicy, "prohibition", odrlPrefix),
      "target": this.getItemProperty(hasPolicy, "target", odrlPrefix) ?? datasetId
    };

    const rawDatasets = payload?.["dcat:dataset"] ?? payload?.["http://www.w3.org/ns/dcat#dataset"];
    const datasetList = Array.isArray(rawDatasets)
      ? rawDatasets
      : rawDatasets
        ? [rawDatasets]
        : [dataset];

    return {
      assetId: dataset["@id"] ?? datasetId,
      properties: properties,
      "http://www.w3.org/ns/dcat#service": this.getItemProperty(payload, "service", dcatPrefix),
      "http://www.w3.org/ns/dcat#dataset": datasetList,
      id: hasPolicy?.["@id"] ?? datasetId,
      originator: this.getItemProperty(payload, "originator", "") ?? originator,
      policy: policy,
      participantId: participantId,
      distributions: offerDistributions(dataset),
    };
  }

  private findDatasetInPayload(payload: any, datasetId: string): any | null {
    if (!payload) {
      return null;
    }

    const datasetKeys = [
      "dcat:dataset",
      "http://www.w3.org/ns/dcat#dataset",
      "dataset"
    ];

    for (const key of datasetKeys) {
      if (payload[key]) {
        const datasets = Array.isArray(payload[key]) ? payload[key] : [payload[key]];
        const match = datasets.find((_asset: any) => _asset?.["@id"] === datasetId || _asset?.id === datasetId);
        return match ?? datasets[0];
      }
    }

    if (payload["@id"] === datasetId) {
      return payload;
    }

    return null;
  }

  private catchError<T>(observable: Observable<T>, url: string, method: string): Observable<T> {
    return observable
      .pipe(
        catchError((httpErrorResponse: HttpErrorResponse) => {
          if (httpErrorResponse.error instanceof Error) {
            console.error(`Error accessing URL '${url}', Method: 'GET', Error: '${httpErrorResponse.error.message}'`);
          } else {
            console.error(`Unsuccessful status code accessing URL '${url}', Method: '${method}', StatusCode: '${httpErrorResponse.status}', Error: '${httpErrorResponse.error?.message}'`);
          }

          return EMPTY;
        }));
  }
}

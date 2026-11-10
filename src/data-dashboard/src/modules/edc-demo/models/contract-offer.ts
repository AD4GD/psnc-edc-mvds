import {DataService} from "./data-service";
import {PolicyInput} from "../../management-api-client/model";
import {OfferDistributions} from "./offer-distributions";

export interface ContractOffer {
  id: string;
  assetId: string;
  properties: any;
  "http://www.w3.org/ns/dcat#dataset": Array<any>;
  "http://www.w3.org/ns/dcat#service": DataService;
  policy: PolicyInput;
  originator: string;
  participantId: string;
  /** Only from the provider's own catalog: a federated catalog may trim the entries. */
  distributions?: OfferDistributions;
}

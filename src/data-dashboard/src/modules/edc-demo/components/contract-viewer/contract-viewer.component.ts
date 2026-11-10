import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectorRef, Component, Inject, OnDestroy, OnInit } from '@angular/core';
import {
  ContractAgreementService,
  fileExtensionFor,
  TransferProcessService
} from "../../../management-api-client";
import { asyncScheduler, forkJoin, Observable, of, scheduled, Subscription, throwError } from "rxjs";
import { ContractAgreement, TransferProcessInput, IdResponse, TransferProcess } from "../../../management-api-client/model";
import { ContractOffer } from "../../models/contract-offer";
import {
  downloadName, offerDistributions, PULL, TransferChoice, transferOptions
} from "../../models/offer-distributions";
import { catchError, debounceTime, distinctUntilChanged, filter, first, map, switchMap, tap } from "rxjs/operators";
import { CatalogBrowserTransferDialog } from "../catalog-browser-transfer-dialog/catalog-browser-transfer-dialog.component";
import { MatDialog } from "@angular/material/dialog";
import { Router } from "@angular/router";
import { TransferProcessStates } from "../../models/transfer-process-states";
import { AppConfigService } from '../../../app/app-config.service';
import { DATASET_CONTEXT, METADATA_CONTEXT, STORAGE_TYPE } from 'src/modules/app/variables';
import { EdrService } from 'src/modules/management-api-client/api/edr.service';
import { PublicService } from 'src/modules/management-api-client/api/public.service';
import { EdcConnectorClientContext } from '@think-it-labs/edc-connector-client';
import { CatalogBrowserService, NotificationService, UtilService } from '../../services';
import { MetadataDisplayComponent } from '../common/metadata-display/metadata-display.component';
import { PageEvent } from '@angular/material/paginator';
import { Subject } from 'rxjs';
import { takeUntil } from 'rxjs/operators';
import { textSearchCriteria } from '../../../management-api-client/common/query';
import { UnauthorizedStateService } from 'src/modules/app/auth/unauthorized-state.service';

interface RunningTransferProcess {
  processId: string;
  contractId: string;
  state: TransferProcessStates;
  storageType: string;
  proxyDataAddressOptions: any;
  declaredContentType?: string;
  isTransferStarted: boolean;
}

interface ContractAgreementWithOfferData extends ContractAgreement {
  contractOffer: ContractOffer | null;
}

@Component({
  selector: 'app-contract-viewer',
  templateUrl: './contract-viewer.component.html',
  styleUrls: ['./contract-viewer.component.scss']
})

export class ContractViewerComponent implements OnInit, OnDestroy {
  paginationState = {
    pagedList: [] as ContractAgreementWithOfferData[],
    pageIndex: 0,
    pageSize: 20
  };
  totalContracts = 0;
  searchText = '';
  isUnauthorized = false;
  private runningTransfers: RunningTransferProcess[] = [];
  private pollingHandleTransfer?: any;
  private readonly searchChanges = new Subject<string>();
  private loading?: Subscription;
  private readonly destroy$ = new Subject<void>();

  constructor(
    private contractAgreementService: ContractAgreementService,
    private edrService: EdrService,
    private publicService: PublicService,
    public dialog: MatDialog,
    private readonly metadataViewDialog: MatDialog,
    private transferService: TransferProcessService,
    private catalogService: CatalogBrowserService,
    private router: Router,
    private notificationService: NotificationService,
    private appConfigService: AppConfigService,
    private readonly cdref: ChangeDetectorRef,
    public readonly utilService: UtilService,
    private readonly unauthorizedState: UnauthorizedStateService,
    @Inject('HOME_CONNECTOR_STORAGE_ACCOUNT') private homeConnectorStorageAccount: string,
  ) { }

  private static isFinishedState(state: string): boolean {
    return ["STARTED", "COMPLETED", "ENDED", "ERROR", "TERMINATED"].includes(state);
  }

  private static isAllowed(flag: any): boolean {
    return flag === true || String(flag).toLowerCase() === 'true';
  }

  loadContractAgreements() {
    const { pageIndex, pageSize } = this.paginationState;
    const search = { filterExpression: textSearchCriteria(this.searchText) };
    // a newer search or page supersedes a request still running
    this.loading?.unsubscribe();
    this.loading = forkJoin([
      this.contractAgreementService.queryAllAgreements({
        ...search,
        limit: pageSize + 1,   // one extra to detect a next page when the connector cannot count
        offset: pageIndex * pageSize,
        sortField: 'contractSigningDate',
        sortOrder: 'DESC',
      }),
      this.contractAgreementService.countAgreements(search),
    ]).pipe(
      switchMap(([agreements, total]) => {
        const hasMore = agreements.length > pageSize;
        const page = hasMore ? agreements.slice(0, pageSize) : agreements;
        this.totalContracts = total ?? (hasMore
          ? (pageIndex + 2) * pageSize
          : pageIndex * pageSize + page.length);
        return this.withOffers(page);
      })
    ).subscribe({
      next: contracts => this.paginationState.pagedList = contracts,
      error: (err: HttpErrorResponse) => {
        if (this.unauthorizedState.isUnauthorized('management')) {
          return;
        }
        this.notificationService.showError('Failed to load contracts');
        console.error(err);
      }
    });
  }

  ngOnInit(): void {
    this.searchChanges
      .pipe(debounceTime(300), distinctUntilChanged(), takeUntil(this.destroy$))
      .subscribe(() => {
        this.paginationState.pageIndex = 0;
        this.loadContractAgreements();
      });

    this.unauthorizedState
      .isUnauthorized$('management')
      .pipe(takeUntil(this.destroy$))
      .subscribe((isUnauthorized) => {
        this.isUnauthorized = isUnauthorized;
        if (isUnauthorized) {
          this.paginationState.pagedList = [];
        }
      });

    this.loadContractAgreements();
  }

  ngOnDestroy(): void {
    this.loading?.unsubscribe();
    this.destroy$.next();
    this.destroy$.complete();
  }

  onSearch() {
    this.searchChanges.next(this.searchText.trim());
  }

  onPageChange(event: PageEvent) {
    this.paginationState.pageIndex = event.pageIndex;
    this.paginationState.pageSize = event.pageSize;
    this.loadContractAgreements();
  }

  // the catalog offers of this page's assets only: the cards show their metadata and a transfer needs the provider's address
  private withOffers(agreements: ContractAgreement[]): Observable<ContractAgreementWithOfferData[]> {
    const assetIds = [...new Set(agreements.map(agreement => agreement.assetId).filter((id): id is string => !!id))];
    const offers = assetIds.length
      ? this.catalogService.getContractOffersForAssets(assetIds).pipe(catchError(() => of([] as ContractOffer[])))
      : of([] as ContractOffer[]);
    return offers.pipe(map(found => agreements.map(agreement =>
      Object.assign(agreement, { contractOffer: this.offerOf(agreement, found) }))));
  }

  // an asset id is unique only within its provider's catalog
  private offerOf(agreement: ContractAgreement, offers: ContractOffer[]): ContractOffer | null {
    const ofAsset = offers.filter(offer => offer.assetId === agreement.assetId);
    return ofAsset.find(offer => offer.participantId === agreement.providerId) ?? ofAsset[0] ?? null;
  }

  asDate(epochSeconds?: number): string {
    if(epochSeconds){
      const d = new Date(0);
      d.setUTCSeconds(epochSeconds);
      return d.toLocaleString();
    }
    return '';
  }

  onTransferClicked(contract: ContractAgreementWithOfferData) {
    const offer = contract.contractOffer!;
    // the distributions come from the provider: the federated catalog may have trimmed them
    this.catalogService.requestDatasetOfferById(offer.originator, offer.assetId, offer.participantId)
      .pipe(catchError(() => of(offer)))
      .subscribe(current => this.openTransferDialog(contract, current));
  }

  private openTransferDialog(contract: ContractAgreementWithOfferData, offer: ContractOffer) {
    const dialogRef = this.dialog.open(CatalogBrowserTransferDialog, {
      data: {
        isProxyPath: ContractViewerComponent.isAllowed(offer.properties.proxyPath),
        isProxyQueryParams: ContractViewerComponent.isAllowed(offer.properties.proxyQueryParams),
        distributions: offer.distributions ?? offerDistributions(undefined),
      }
    });

    dialogRef.afterClosed().pipe(first()).subscribe((choice?: TransferChoice) => {
      if (!choice?.destination) {
        return;
      }

      const proxyDataAddressOptions: any = transferOptions(choice);
      this.createTransferRequest(contract, choice, proxyDataAddressOptions)
        .pipe(switchMap(trq => this.transferService.initiateTransfer(trq)))
        .subscribe(transferId => {
          this.startPolling(transferId, contract.id ?? contract["@id"]!, choice.destination, proxyDataAddressOptions, offer.properties.contentType);
        }, error => {
          console.error(error);
          this.notificationService.showError("Error initiating transfer");
        });
    });
  }

  isTransferInProgress(contractId: string): boolean {
    return !!this.runningTransfers.find(rt => rt.contractId === contractId);
  }

  private createTransferRequest(contract: ContractAgreementWithOfferData, choice: TransferChoice, proxyDataAddressOptions: any): Observable<TransferProcessInput> {
    const offer = contract.contractOffer
      ? of(contract.contractOffer)
      : throwError(() => new Error(`No offer found for asset ID ${contract.assetId}`));
    return offer.pipe(map(contractOffer => {
      const backendUrl = this.appConfigService.getConfig()?.backendUrl;

      const callbackAddresses = [];

      if (choice.destination == STORAGE_TYPE) {
        callbackAddresses.push(
          {
            "@type": "CallbackAddress",
            "transactional": false,
            "events": [
              "transfer.process.started"
            ],
            "uri": this.getCallbackUrl(backendUrl!, proxyDataAddressOptions, contractOffer.properties.contentType),
            // EDC forwards the header named by authKey, resolving its value from
            // the consumer connector's vault under authCodeId. Full IRIs: the
            // management/v2 context does not define these terms and drops them.
            "https://w3id.org/edc/v0.0.1/ns/authKey": "X-Api-Key",
            "https://w3id.org/edc/v0.0.1/ns/authCodeId": "consumer-callback-api-key"
          }
        )
      }

      const counterPartyAddress = contractOffer?.originator.includes('2025-1') ? 
                            contractOffer?.originator : 
                            `${contractOffer?.originator}/2025-1`;

      const iniateTransfer : any = {
        '@context': ['https://w3id.org/edc/connector/management/v2'],
        '@type': 'TransferRequest',
        counterPartyAddress: counterPartyAddress,
        contractId: contract.id ?? contract["@id"]!,
        transferType: PULL,
        protocol: 'dataspace-protocol-http:2025-1',
        callbackAddresses: callbackAddresses
      };

      return iniateTransfer;
    }));

  }

  private startPolling(transferProcessId: IdResponse, contractId: string, storageType: string, proxyDataAddressOptions: any, declaredContentType?: string) {

    // track this transfer process
    this.runningTransfers.push({
      processId: transferProcessId.id!,
      state: TransferProcessStates.REQUESTED,
      contractId: contractId,
      storageType: storageType,
      proxyDataAddressOptions: proxyDataAddressOptions,
      declaredContentType: declaredContentType,
      isTransferStarted: false,
    });

    if (!this.pollingHandleTransfer) {
      console.log(proxyDataAddressOptions.proxyPath);
      this.pollingHandleTransfer = setInterval(this.pollRunningTransfers(), 1000);
    }

  }

  private pollRunningTransfers() {
    return () => {
      scheduled(this.runningTransfers, asyncScheduler) //create from array
        .pipe(switchMap(runningTransferProcess => this.catalogService.getTransferProcessesById(runningTransferProcess.processId).pipe(
          map(transferProcess => ({ runningTransferProcess, transferProcess })) // Combine both into an object
          )
        ),
        filter(({ runningTransferProcess, transferProcess }) => 
          ContractViewerComponent.isFinishedState(transferProcess.state!) && !runningTransferProcess.isTransferStarted),
          tap(({ runningTransferProcess, transferProcess }) => {
            if (transferProcess.state === 'ERROR' || transferProcess.state === 'TERMINATED') {
              this.runningTransfers = this.runningTransfers.filter(rtp => rtp.processId !== transferProcess.id);
              const detail = (transferProcess as any).errorDetail;
              const reason = Array.isArray(detail) ? detail[0] : detail;
              this.notificationService.showError(reason ? `Transfer failed: ${reason}` : 'Transfer failed');
              return;
            }
            try {
              runningTransferProcess.isTransferStarted = true;
              this.processStartedTransfer(transferProcess, runningTransferProcess);
            } catch {
              runningTransferProcess.isTransferStarted = false;
            }
          })
        )
        .subscribe(() => {
        // clear interval if necessary
        if (this.runningTransfers.length === 0) {
          clearInterval(this.pollingHandleTransfer);
          this.pollingHandleTransfer = undefined;
        }
      }, error => this.notificationService.showError(error))
    }
  }

  private processStartedTransfer = (transfer: TransferProcess, running: RunningTransferProcess) => {

    if (running.storageType == STORAGE_TYPE) {
      this.completeTransfer(transfer);
      return;
    }

    this.processStartedLocalTransfer(transfer, running.proxyDataAddressOptions, running.declaredContentType);
  }

  private processStartedLocalTransfer = async (transfer: TransferProcess, proxyDataAddressOptions: any, declaredContentType?: string) => {
    console.log('[Transfer] Starting local transfer for:', transfer);
    try {
      const address = await this.edrService.requestDataAddress(transfer.id).toPromise();
      const endpoint = address.endpoint;
      const authCode = address.authorization;

      const adjustedEndpoint = this.adjustServiceUrl(endpoint);
      this.completeTransfer(transfer);
      for (const path of proxyDataAddressOptions.paths as string[]) {
        const publicEndpoint = this.getUrlWithQueryParams(adjustedEndpoint, { ...proxyDataAddressOptions, proxyPath: path });
        console.log(publicEndpoint);

        const context = new EdcConnectorClientContext(undefined, {
          public: publicEndpoint
        });
        try {
          const data: Response = await this.publicService.getTransferredData(authCode, context).toPromise();
          console.log(data);
          await this.saveFileToDownloads(data, transfer, publicEndpoint, declaredContentType, downloadName(transfer.assetId, path));
        } catch (e: any) {
          this.notificationService.showError(`${path || 'Download'}: ${(e as Error).message}`);
        }
      }
    } catch (e: any) {
      const message = (e as Error).message;
      console.log(e);
      this.runningTransfers = this.runningTransfers.filter(rtp => rtp.processId !== transfer.id);
      this.notificationService.showError(message);
    }
  }

  private saveFileToDownloads = async (data: Response, transfer: TransferProcess, endpointUrl: string, declaredContentType: string | undefined, name: string) => {
    try {
      const contentType = data.headers.get('Content-Type');
      console.log('[Download] Content-Type:', contentType);
      console.log('[Download] Declared content type:', declaredContentType);
      console.log('[Download] Endpoint URL:', endpointUrl);

      const blob = await data.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;

      const extension = await fileExtensionFor(blob, declaredContentType, contentType, endpointUrl);
      a.download = `${name}${extension}`;
    
      document.body.appendChild(a);
      a.click();
      URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      console.error('[Download] Error:', err);
      this.notificationService.showError('Download failed');
    }
  };
  
  private adjustServiceUrl = (url: string): string => {
    try {
      return new URL(url).toString();
    } catch (error) {
      console.error('Invalid URL provided:', error);
      return url; 
    }
  }

  private completeTransfer = (transferProcess: any) => {
    // remove from in-progress
    this.runningTransfers = this.runningTransfers.filter(rtp => rtp.processId !== transferProcess.id)
    this.notificationService.showInfo(`Transfer [${transferProcess.id}] complete!`, "Show me!", () => {
      this.router.navigate(['/transfer-history'])
    })
  }

  private getUrlWithQueryParams(url: string, proxyDataAddressOptions: any) {
    const proxyPath = proxyDataAddressOptions.proxyPath.replace(/\s/g, "");
    const proxyQueryParams: { key: string; value: string }[] = proxyDataAddressOptions.proxyQueryParams;

    let result = url;
    if (proxyPath != undefined && proxyPath != '') {
      if (proxyPath[0] != '/') {
        result += '/';
      }
      result += `${proxyPath}`;
    }
    if (proxyQueryParams != undefined && proxyQueryParams.length > 0) {
      const proxyQueryParamsStr = proxyQueryParams
        .map(x => `${x.key.replace(/\s/g, "")}=${x.value.replace(/\s/g, "")}`)
        .join("&");
      result += `?${proxyQueryParamsStr}`;
    }

    return result;
  }

  private getCallbackUrl(url: string, proxyDataAddressOptions: any, assetContentType?: string) {
    const callbackUrl = new URL(this.getUrlWithQueryParams(url, proxyDataAddressOptions));
    if (proxyDataAddressOptions.bundle.length) {
      // the consumer backend fetches each of them and writes a manifest next to the files
      callbackUrl.searchParams.set('distributions', JSON.stringify(proxyDataAddressOptions.bundle));
    }
    const connectorId = this.appConfigService.getConfig()?.connectorId || 'consumer';
    callbackUrl.searchParams.set('requester', connectorId);
    if (assetContentType) {
      callbackUrl.searchParams.set('assetContentType', assetContentType);
    }
    return callbackUrl.toString();
  }

  public getContractSigningDate(contract: ContractAgreementWithOfferData) {
    return this.asDate(
      contract["edc:contractSigningDate"] ??
      contract.contractSigningDate);
  }

  onSelect(offer: ContractOffer) {
    const dialogRef = this.metadataViewDialog.open(MetadataDisplayComponent, {
      data: { 
        metadata: this.findMetadataForAsset(offer),
        asset_name: offer.properties.name || offer.assetId,
      },
    });
    dialogRef.afterClosed().subscribe( );
  }

  shouldDisplayMetadata(offer : ContractOffer) : boolean {
    if (!offer) return false;
    const metadata = this.findMetadataForAsset(offer)
    for (var prop in metadata) {
      if(metadata.hasOwnProperty(prop) && metadata[prop] !== null )
        return true;
    }
    return false;
  }

  findMetadataForAsset(offer: ContractOffer) {
    return offer[DATASET_CONTEXT].filter((_asset : any) => {
      return _asset['@id'] === offer.assetId || _asset.id === offer.assetId;
    })?.[0]?.[METADATA_CONTEXT]?.[0] || {};
  }

  ngAfterContentChecked() {
    this.cdref.detectChanges();
  }
}

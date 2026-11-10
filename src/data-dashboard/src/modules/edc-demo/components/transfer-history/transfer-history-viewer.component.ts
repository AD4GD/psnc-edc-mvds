import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnDestroy, OnInit } from '@angular/core';
import { AssetService, TransferProcessService } from "../../../management-api-client";
import { CatalogBrowserService } from "../../services/catalog-browser.service";
import { UtilService } from '../../services';
import { TransferProcess } from "../../../management-api-client/model";
import { AppConfigService } from "../../../app/app-config.service";
import { PageEvent } from '@angular/material/paginator';
import { forkJoin, of, Subject, Subscription } from 'rxjs';
import { catchError, debounceTime, distinctUntilChanged, map, switchMap, takeUntil } from 'rxjs/operators';
import { dateRangeError, EMPTY_TRANSFER_FILTER, transferHistoryQuery } from '../../models/transfer-history-query';
import { UnauthorizedStateService } from 'src/modules/app/auth/unauthorized-state.service';

@Component({
  selector: 'edc-demo-transfer-history',
  templateUrl: './transfer-history-viewer.component.html',
  styleUrls: ['./transfer-history-viewer.component.scss']
})
export class TransferHistoryViewerComponent implements OnInit, OnDestroy {
  paginationState = {
    filteredList: [] as TransferProcess[],
    pagedList: [] as TransferProcess[],
    pageIndex: 0,
    pageSize: 20
  };
  columns: string[] = ['id', 'state', 'lastUpdated', 'connectorId', 'assetId', 'contractId', 'action'];
  totalTransfers = 0;
  searchText = '';
  // names of the assets the shown page refers to, by id; an asset that is neither ours nor offered stays an id
  assetNames: Record<string, string> = {};
  dateFrom: Date | null = null;
  dateTo: Date | null = null;
  private readonly textChanges = new Subject<string>();
  private loading?: Subscription;
  storageExplorerLinkTemplate: string | undefined;
  isUnauthorized = false;
  private readonly destroy$ = new Subject<void>();

  constructor(
    private transferProcessService: TransferProcessService,
    private assetService: AssetService,
    private catalogService: CatalogBrowserService,
    public readonly utilService: UtilService,
    private appConfigService: AppConfigService,
    private readonly unauthorizedState: UnauthorizedStateService,
  ) { }

  ngOnInit(): void {
    this.textChanges
      .pipe(debounceTime(300), distinctUntilChanged(), takeUntil(this.destroy$))
      .subscribe(() => this.onFilterChange());

    this.unauthorizedState
      .isUnauthorized$('management')
      .pipe(takeUntil(this.destroy$))
      .subscribe((isUnauthorized) => {
        this.isUnauthorized = isUnauthorized;
        if (isUnauthorized) {
          this.totalTransfers = 0;
          this.paginationState.filteredList = [];
          this.paginationState.pagedList = [];
        }
      });

    this.loadTransferProcesses();
    this.storageExplorerLinkTemplate = this.appConfigService.getConfig()?.storageExplorerLinkTemplate
  }

  ngOnDestroy(): void {
    this.loading?.unsubscribe();
    this.destroy$.next();
    this.destroy$.complete();
  }

  showStorageExplorerLink(transferProcess: TransferProcess) {
    return transferProcess.dataDestination?.properties?.type === 'AzureStorage' && transferProcess.state === 'COMPLETED';
  }

  get rangeError(): string | null {
    return dateRangeError(this.dateFrom, this.dateTo);
  }

  hasFilter(): boolean {
    return !!(this.searchText.trim() || this.dateFrom || this.dateTo);
  }

  onSearch() {
    this.textChanges.next(this.searchText.trim());
  }

  onFilterChange() {
    this.paginationState.pageIndex = 0;
    this.loadTransferProcesses();
  }

  clearFilters() {
    this.searchText = '';
    this.dateFrom = this.dateTo = null;
    this.onFilterChange();
  }

  loadTransferProcesses() {
    if (this.rangeError) {
      return;
    }
    const { pageIndex, pageSize } = this.paginationState;
    const filter = { ...EMPTY_TRANSFER_FILTER, text: this.searchText, from: this.dateFrom, to: this.dateTo };
    const query = transferHistoryQuery(filter, pageIndex, pageSize);
    // a newer filter or page supersedes a request still running
    this.loading?.unsubscribe();
    this.loading = forkJoin([
      this.transferProcessService.queryAllTransferProcesses(query),
      this.transferProcessService.countTransferProcesses(query),
    ]).subscribe({
      next: ([transferProcesses, total]) => {
        // one row more than the page tells that a next page exists when the connector cannot count
        const hasMore = transferProcesses.length > pageSize;
        const page = hasMore ? transferProcesses.slice(0, pageSize) : transferProcesses;
        this.paginationState.pagedList = page;
        this.paginationState.filteredList = page;
        this.totalTransfers = total ?? (hasMore ? (pageIndex + 2) * pageSize : pageIndex * pageSize + page.length);
        this.loadAssetNames(page);
      },
      error: (err: HttpErrorResponse) => {
        if (this.unauthorizedState.isUnauthorized('management')) {
          return;
        }
        console.error(err);
      }
    });
  }

  // The transfer carries only the asset id. A provider finds the names among its own assets, a consumer in the
  // catalog; a failed lookup leaves the ids.
  private loadAssetNames(transferProcesses: TransferProcess[]) {
    const ids = [...new Set(transferProcesses.map(transfer => transfer.assetId).filter((id): id is string => !!id))];
    if (!ids.length) {
      return;
    }
    this.assetService.requestAssets({
      limit: ids.length,
      offset: 0,
      filterExpression: [{ operandLeft: 'id', operator: 'in', operandRight: ids }],
    }).pipe(
      map(assets => assets.map(asset => [asset.id, asset.properties?.optionalValue<string>('edc', 'name')] as [string, string | undefined])),
      switchMap(local => {
        const names: Record<string, string> = Object.fromEntries(local.filter((entry): entry is [string, string] => !!entry[1]));
        const missing = ids.filter(id => !names[id]);
        return missing.length
          ? this.catalogService.getContractOffersForAssets(missing).pipe(
              map(offers => ({ ...Object.fromEntries(offers.filter(offer => offer.properties?.name).map(offer => [offer.assetId, offer.properties.name])), ...names })),
              catchError(() => of(names)))
          : of(names);
      }),
      takeUntil(this.destroy$),
    ).subscribe({
      next: names => this.assetNames = { ...this.assetNames, ...names },
      error: err => console.error(err),
    });
  }

  onPageChange(event: PageEvent) {
    this.paginationState.pageIndex = event.pageIndex;
    this.paginationState.pageSize = event.pageSize;
    this.loadTransferProcesses();
  }

  asDate(epochMillis?: number) {
    return epochMillis ? new Date(epochMillis).toLocaleString() : '';
  }
}

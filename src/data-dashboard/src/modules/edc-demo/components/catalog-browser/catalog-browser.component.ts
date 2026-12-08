import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, ChangeDetectorRef, Component, OnDestroy, OnInit } from '@angular/core';
import { CatalogBrowserService, NotificationService, ParticipantSettingsService, UtilService } from "../../services";
import { FederatedCatalog } from "../../models/federated-catalogs";
import { Router } from "@angular/router";
import { ContractOffer } from "../../models/contract-offer";
import { CatalogFilter, LocationRelation } from "../../models/catalog-filter";
import { PageEvent } from '@angular/material/paginator';
import { Subject, of } from 'rxjs';
import { catchError, debounceTime, distinctUntilChanged, switchMap, takeUntil } from 'rxjs/operators';
import { UnauthorizedStateService } from 'src/modules/app/auth/unauthorized-state.service';

type LocationMode = 'area' | 'point';

import { ACCESSIBILITY_HINT } from '../accessibility/accessibility.component';
@Component({
  selector: 'edc-demo-catalog-browser',
  templateUrl: './catalog-browser.component.html',
  styleUrls: ['./catalog-browser.component.scss'],
  changeDetection: ChangeDetectionStrategy.OnPush
})
export class CatalogBrowserComponent implements OnInit, OnDestroy {
  readonly accessibilityHint = ACCESSIBILITY_HINT;
  paginationState = {
    pagedList: [] as ContractOffer[],
    pageIndex: 0,
    pageSize: 20
  };
  totalOffers = 0;
  searchText = '';
  isUnauthorized = false;
  isLoading = true;
  // undefined until the settings are read
  catalogs?: FederatedCatalog[];
  selectedCatalog?: string;

  locationMode: LocationMode = 'area';
  locationRelation: LocationRelation = 'intersects';
  west: number | null = null;
  south: number | null = null;
  east: number | null = null;
  north: number | null = null;
  longitude: number | null = null;
  latitude: number | null = null;
  locationError = '';
  appliedLocation?: { summary: string, filter: NonNullable<CatalogFilter['location']> };

  private readonly searchChanges = new Subject<string>();
  private readonly reloads = new Subject<void>();
  private readonly destroy$ = new Subject<void>();

  constructor(
    private apiService: CatalogBrowserService,
    private router: Router,
    private notificationService: NotificationService,
    public readonly utilService: UtilService,
    private readonly unauthorizedState: UnauthorizedStateService,
    private readonly settingsService: ParticipantSettingsService,
    private readonly cdr: ChangeDetectorRef
  ) { }

  ngOnInit(): void {
    this.unauthorizedState
      .isUnauthorized$('catalog')
      .pipe(takeUntil(this.destroy$))
      .subscribe((isUnauthorized) => {
        this.isUnauthorized = isUnauthorized;
        if (isUnauthorized) {
          this.paginationState.pagedList = [];
          this.totalOffers = 0;
        }
        this.cdr.markForCheck();
      });

    this.searchChanges
      .pipe(debounceTime(300), distinctUntilChanged(), takeUntil(this.destroy$))
      .subscribe(() => this.reload());

    // switchMap drops the response of a request a newer filter or page has superseded
    this.reloads
      .pipe(
        switchMap(() => {
          this.isLoading = true;
          this.cdr.markForCheck();
          const { pageIndex, pageSize } = this.paginationState;
          const filter = this.currentFilter();
          // one offer more than the page holds, to learn whether a next page exists when the total is unknown
          const page = { offset: pageIndex * pageSize, limit: pageSize + 1 };
          return this.apiService.getContractOfferPage(filter, page).pipe(
            catchError((err: HttpErrorResponse) => {
              if (!this.unauthorizedState.isUnauthorized('catalog')) {
                this.notificationService.showError('Failed to load catalog');
                console.error(err);
              }
              return of({ offers: [] as ContractOffer[], total: undefined });
            })
          );
        }),
        takeUntil(this.destroy$)
      )
      .subscribe(({ offers: contractOffers, total }) => {
        const { pageIndex, pageSize } = this.paginationState;
        const hasNextPage = contractOffers.length > pageSize;
        this.isLoading = false;
        this.paginationState.pagedList = contractOffers.slice(0, pageSize);
        this.totalOffers = total ?? (hasNextPage
          ? (pageIndex + 2) * pageSize
          : pageIndex * pageSize + this.paginationState.pagedList.length);
        this.cdr.markForCheck();
      });

    this.settingsService.federatedCatalogs().pipe(takeUntil(this.destroy$)).subscribe({
      next: catalogs => {
        this.catalogs = catalogs;
        this.selectedCatalog = this.settingsService.selectedCatalog(catalogs);
        this.cdr.markForCheck();
        if (catalogs.length > 0) {
          this.reload();
        }
      },
      error: (err: HttpErrorResponse) => {
        this.isLoading = false;
        this.cdr.markForCheck();
        this.notificationService.showError('Failed to load the Federated Catalog settings');
        console.error(err);
      }
    });
  }

  ngOnDestroy(): void {
    this.destroy$.next();
    this.destroy$.complete();
  }

  onSearch() {
    this.searchChanges.next(this.searchText.trim());
  }

  onCatalogChange(name: string) {
    this.settingsService.selectCatalog(name);
    this.selectedCatalog = name;
    this.reload();
  }

  clearSearch() {
    this.searchText = '';
    this.onSearch();
  }

  applyLocationFilter() {
    const location = this.buildLocationFilter();
    if (!location) {
      this.cdr.markForCheck();
      return;
    }
    this.appliedLocation = location;
    this.reload();
  }

  clearLocationFilter() {
    this.west = this.south = this.east = this.north = this.longitude = this.latitude = null;
    this.locationError = '';
    if (this.appliedLocation) {
      this.appliedLocation = undefined;
      this.reload();
    }
  }

  trackByAssetId(index: number, item: ContractOffer): string {
    return item.assetId;
  }

  onPageChange(event: PageEvent) {
    // on a page size change the paginator already moved pageIndex to keep the first offer in view
    this.paginationState.pageIndex = event.pageIndex;
    this.paginationState.pageSize = event.pageSize;
    this.reloads.next();
  }

  onOfferClicked(contractOffer: ContractOffer): void {
    this.router.navigate(['/offer', contractOffer.assetId], {
      queryParams: {
        participantId: contractOffer.participantId,
        originator: contractOffer.originator
      }
    });
  }

  private reload() {
    this.paginationState.pageIndex = 0;
    this.reloads.next();
  }

  private currentFilter(): CatalogFilter {
    return { text: this.searchText, location: this.appliedLocation?.filter };
  }

  private buildLocationFilter(): CatalogBrowserComponent['appliedLocation'] {
    this.locationError = '';
    if (this.locationMode === 'point') {
      const { longitude, latitude } = this;
      if (!this.isLongitude(longitude) || !this.isLatitude(latitude)) {
        this.locationError = 'Enter a longitude between -180 and 180 and a latitude between -90 and 90.';
        return undefined;
      }
      return {
        summary: `Contains point ${longitude}, ${latitude}`,
        filter: { relation: 'intersects', wkt: `POINT(${longitude} ${latitude})` }
      };
    }

    const { west, south, east, north } = this;
    if (!this.isLongitude(west) || !this.isLongitude(east) || !this.isLatitude(south) || !this.isLatitude(north)) {
      this.locationError = 'Enter west/east longitudes between -180 and 180 and south/north latitudes between -90 and 90.';
      return undefined;
    }
    if (west >= east || south >= north) {
      this.locationError = 'West must be less than east, and south less than north.';
      return undefined;
    }
    const verb = this.locationRelation === 'within' ? 'Inside' : 'Overlaps';
    return {
      summary: `${verb} ${west}, ${south} – ${east}, ${north}`,
      filter: {
        relation: this.locationRelation,
        wkt: `POLYGON((${west} ${south}, ${east} ${south}, ${east} ${north}, ${west} ${north}, ${west} ${south}))`
      }
    };
  }

  private isLongitude(value: number | null): value is number {
    return value !== null && Number.isFinite(value) && value >= -180 && value <= 180;
  }

  private isLatitude(value: number | null): value is number {
    return value !== null && Number.isFinite(value) && value >= -90 && value <= 90;
  }
}

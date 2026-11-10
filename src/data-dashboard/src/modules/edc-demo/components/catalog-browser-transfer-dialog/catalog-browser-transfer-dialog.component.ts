import {Component, Inject} from '@angular/core';
import {MAT_DIALOG_DATA, MatDialogRef} from '@angular/material/dialog';
import {StorageType} from '../../models/storage-type';
import {OfferDistributions, TransferChoice} from '../../models/offer-distributions';

export interface TransferDialogData {
  isProxyPath: boolean;
  isProxyQueryParams: boolean;
  distributions: OfferDistributions;
}

@Component({
  selector: 'edc-demo-catalog-browser-transfer-dialog',
  templateUrl: './catalog-browser-transfer-dialog.component.html',
  styleUrls: ['./catalog-browser-transfer-dialog.component.scss']
})
export class CatalogBrowserTransferDialog {

  storageTypeId = '';
  selected = new Set<string>();

  proxyUrlPath: string = '';
  proxyQueryParams: { key: string; value: string }[] = [];

  readonly isProxyPath: boolean;
  readonly isProxyQueryParams: boolean;
  readonly distributions: OfferDistributions;

  constructor(@Inject('STORAGE_TYPES') public destinations: StorageType[],
              private dialogRef: MatDialogRef<CatalogBrowserTransferDialog>,
              @Inject(MAT_DIALOG_DATA) data: TransferDialogData) {
    this.isProxyPath = data.isProxyPath;
    this.isProxyQueryParams = data.isProxyQueryParams;
    this.distributions = data.distributions;
  }

  get needsSelection(): boolean {
    if (this.selected.size > 0 || !this.distributions.sources.length) {
      return false;
    }
    const customPath = this.isProxyPath && this.proxyUrlPath.trim() !== '';
    return !this.distributions.hasGeneric || (!this.distributions.baseDownloadable && !customPath);
  }

  get canTransfer(): boolean {
    return !!this.storageTypeId && !this.needsSelection;
  }

  toggle(id: string, checked: boolean) {
    if (checked) {
      this.selected.add(id);
    } else {
      this.selected.delete(id);
    }
  }

  addQueryParam() {
    this.proxyQueryParams.push({ key: '', value: '' });
  }

  removeQueryParam(index: number) {
    this.proxyQueryParams.splice(index, 1);
  }

  onTransfer() {
    const choice: TransferChoice = {
      destination: this.storageTypeId,
      distributions: this.distributions.sources.filter(source => this.selected.has(source.id)),
      proxyPath: this.selected.size ? '' : this.proxyUrlPath,
      proxyQueryParams: this.proxyQueryParams,
    };
    this.dialogRef.close(choice);
  }

}

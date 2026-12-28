import { HttpErrorResponse } from '@angular/common/http';
import { Component, EventEmitter, Input, Output } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import {
  apiKeySetting,
  CatalogRow,
  CatalogRowErrors,
  catalogRowErrors,
  catalogRows,
  catalogSettingsPatch,
  FEDERATED_CATALOGS,
  ParticipantSettings,
} from '../../models/federated-catalogs';
import { NotificationService, ParticipantSettingsService } from '../../services';
import { ConfirmationDialogComponent, ConfirmDialogModel } from '../confirmation-dialog/confirmation-dialog.component';

@Component({
  selector: 'edc-demo-federated-catalog-settings',
  templateUrl: './federated-catalog-settings.component.html',
  styleUrls: ['./federated-catalog-settings.component.scss']
})
export class FederatedCatalogSettingsComponent {
  @Output() settingsChange = new EventEmitter<ParticipantSettings>();

  rows: CatalogRow[] = [];
  errors: CatalogRowErrors[] = [];
  serverErrors: string[] = [];
  isSaving = false;

  private current: ParticipantSettings = {};
  private pristine = '[]';

  constructor(
    private readonly settingsService: ParticipantSettingsService,
    private readonly notificationService: NotificationService,
    private readonly dialog: MatDialog,
  ) { }

  @Input() set settings(settings: ParticipantSettings) {
    this.current = settings;
    this.rows = catalogRows(settings);
    this.pristine = JSON.stringify(this.rows);
    this.validate();
  }

  get isDefault(): boolean {
    return this.current[FEDERATED_CATALOGS]?.default === true;
  }

  get isDirty(): boolean {
    return JSON.stringify(this.rows) !== this.pristine;
  }

  get isValid(): boolean {
    return this.errors.every(e => Object.keys(e).length === 0);
  }

  hasStoredKey(row: CatalogRow): boolean {
    return this.current[apiKeySetting(row.name)]?.set === true;
  }

  readonly shownKeys = new Set<CatalogRow>();

  /** Shows or hides the key; a stored key is read from the connector the first time it is shown. */
  toggleKey(row: CatalogRow): void {
    if (this.shownKeys.delete(row)) {
      return;
    }
    if (row.apiKey !== '' || !this.hasStoredKey(row)) {
      this.shownKeys.add(row);
      return;
    }
    this.settingsService.secret(apiKeySetting(row.name)).subscribe({
      next: key => {
        row.apiKey = key;
        this.pristine = JSON.stringify(JSON.parse(this.pristine).map((saved: CatalogRow) =>
          saved.name === row.name ? { ...saved, apiKey: key } : saved));
        this.shownKeys.add(row);
      },
      error: () => this.notificationService.showError('Could not read the stored API key'),
    });
  }

  validate(): void {
    this.errors = catalogRowErrors(this.rows);
  }

  add(): void {
    this.rows.push({ name: '', label: '', type: 'dsp', address: '', id: '', apiKey: '' });
    this.validate();
  }

  remove(index: number): void {
    this.rows.splice(index, 1);
    this.validate();
  }

  discard(): void {
    this.settings = this.current;
    this.serverErrors = [];
  }

  save(): void {
    this.apply(catalogSettingsPatch(this.rows, this.current), 'Federated Catalogs saved');
  }

  resetToDefault(): void {
    const confirm = new ConfirmDialogModel('Reset to default',
      'Replace the Federated Catalogs of this participant with the ones of the connector configuration?');
    confirm.confirmText = 'Reset';
    confirm.confirmColor = 'warn';
    this.dialog.open(ConfirmationDialogComponent, { data: confirm }).afterClosed().subscribe(confirmed => {
      if (confirmed) {
        this.apply({ [FEDERATED_CATALOGS]: null }, 'Federated Catalogs reset to the connector default');
      }
    });
  }

  private apply(changes: Record<string, unknown>, done: string): void {
    this.isSaving = true;
    this.serverErrors = [];
    this.settingsService.updateSettings(changes).subscribe({
      next: settings => {
        this.isSaving = false;
        this.settings = settings;
        this.settingsChange.emit(settings);
        this.notificationService.showInfo(done);
      },
      error: (err: HttpErrorResponse) => {
        this.isSaving = false;
        this.serverErrors = errorMessages(err);
      }
    });
  }
}

// the connector answers a rejected change with an array of EDC errors, each with a message
export function errorMessages(err: HttpErrorResponse): string[] {
  const messages = Array.isArray(err.error)
    ? err.error.map((e: any) => e?.message).filter((m: unknown): m is string => typeof m === 'string')
    : [];
  return messages.length > 0 ? messages : [`Saving failed: ${err.status} ${err.statusText}`.trim()];
}

import { HttpErrorResponse } from '@angular/common/http';
import { COMMA, ENTER, SPACE } from '@angular/cdk/keycodes';
import { Component, OnInit } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { Observable } from 'rxjs';
import { AppConfigService } from 'src/modules/app/app-config.service';
import { DataspaceDescription, DataspaceDraft, DataspaceView, descriptionOf, differences, draftOf, withIssuers, withTypes } from '../../models/dataspace';
import { DataspaceService, NotificationService } from '../../services';
import { ConfirmationDialogComponent, ConfirmDialogModel } from '../confirmation-dialog/confirmation-dialog.component';
import { errorMessages } from './federated-catalog-settings.component';

/** Whom this connector trusts; its users edit the list or import it. */
@Component({
  selector: 'edc-demo-dataspace-settings',
  templateUrl: './dataspace-settings.component.html',
  styleUrls: ['./federated-catalog-settings.component.scss', './dataspace-settings.component.scss']
})
export class DataspaceSettingsComponent implements OnInit {
  view?: DataspaceView;
  draft: DataspaceDraft = draftOf(null);
  importUrl = '';
  serverErrors: string[] = [];
  isBusy = false;
  /** Only iSHARE credentials name the data space and the catalog's role. */
  readonly ishare: boolean;
  readonly typeSeparators = [ENTER, COMMA, SPACE];

  constructor(
    private readonly dataspaceService: DataspaceService,
    private readonly notificationService: NotificationService,
    private readonly dialog: MatDialog,
    appConfigService: AppConfigService,
  ) {
    this.ishare = appConfigService.getConfig()?.credentialProfile === 'ishare';
  }

  ngOnInit(): void {
    this.run(this.dataspaceService.get(), view => this.show(view));
  }

  /** What saving would change, to check before it does. */
  get changes(): string[] {
    return differences(this.view?.runtime ?? null, descriptionOf(this.draft));
  }

  importAll(url = this.importUrl): void {
    this.run(this.dataspaceService.fetch(url.trim()), published => this.draft = draftOf(published));
  }

  importIssuers(): void {
    this.run(this.dataspaceService.fetch(this.importUrl.trim()),
      published => this.draft = withIssuers(this.draft, published.trustedIssuers));
  }

  addIssuer(): void {
    this.draft.issuers.push({ id: '', types: [] });
  }

  addTypes(issuer: DataspaceDraft['issuers'][number], typed: string): void {
    issuer.types = withTypes(issuer.types, typed);
  }

  removeType(issuer: DataspaceDraft['issuers'][number], type: string): void {
    issuer.types = issuer.types.filter(t => t !== type);
  }

  removeIssuer(index: number): void {
    this.draft.issuers.splice(index, 1);
  }

  discard(): void {
    this.draft = draftOf(this.view?.runtime ?? null);
    this.serverErrors = [];
  }

  save(): void {
    const description: DataspaceDescription = descriptionOf(this.draft);
    this.run(this.dataspaceService.save(description), view => {
      this.show(view);
      this.notificationService.showInfo('Data space saved, it applies at once');
    });
  }

  reset(): void {
    const confirm = new ConfirmDialogModel('Remove the list',
      'Trust only the issuers of the connector configuration? Credentials of the others stop being accepted at once.');
    confirm.confirmText = 'Remove';
    confirm.confirmColor = 'warn';
    this.dialog.open(ConfirmationDialogComponent, { data: confirm }).afterClosed().subscribe(confirmed => {
      if (confirmed) {
        this.run(this.dataspaceService.reset(), view => this.show(view));
      }
    });
  }

  private show(view: DataspaceView): void {
    this.view = view;
    this.draft = draftOf(view.runtime);
    this.importUrl = view.runtime?.sourceUrl ?? this.importUrl;
  }

  private run<T>(call: Observable<T>, done: (answer: T) => void): void {
    this.isBusy = true;
    this.serverErrors = [];
    call.subscribe({
      next: answer => {
        this.isBusy = false;
        done(answer);
      },
      error: (err: HttpErrorResponse) => {
        this.isBusy = false;
        this.serverErrors = errorMessages(err);
      }
    });
  }
}

import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit } from '@angular/core';
import { UnauthorizedStateService } from 'src/modules/app/auth/unauthorized-state.service';
import { TokenClaimsService } from 'src/modules/app/auth/token-claims.service';
import { ParticipantSettings } from '../../models/federated-catalogs';
import { NotificationService, ParticipantSettingsService } from '../../services';

/** The settings page: the participant's own settings, a section each, and the connector's data space. */
@Component({
  selector: 'edc-demo-settings',
  templateUrl: './settings.component.html',
  styleUrls: ['./settings.component.scss']
})
export class SettingsComponent implements OnInit {
  settings?: ParticipantSettings;
  isLoading = true;
  isUnauthorized = false;

  constructor(
    private readonly settingsService: ParticipantSettingsService,
    private readonly notificationService: NotificationService,
    private readonly unauthorizedState: UnauthorizedStateService,
    private readonly tokenClaims: TokenClaimsService,
  ) { }

  ngOnInit(): void {
    if (this.tokenClaims.getClaims()?.['role'] === 'provisioner') { // the connector's admin, who is no participant
      this.isLoading = false;
      return;
    }
    this.settingsService.getSettings().subscribe({
      next: settings => {
        this.settings = settings;
        this.isLoading = false;
      },
      error: (err: HttpErrorResponse) => {
        this.isLoading = false;
        this.isUnauthorized = this.unauthorizedState.isUnauthorized('management');
        if (!this.isUnauthorized) {
          this.notificationService.showError('Failed to load the settings');
          console.error(err);
        }
      }
    });
  }
}

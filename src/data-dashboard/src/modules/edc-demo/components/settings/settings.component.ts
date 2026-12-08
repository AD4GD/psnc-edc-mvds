import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit } from '@angular/core';
import { UnauthorizedStateService } from 'src/modules/app/auth/unauthorized-state.service';
import { ParticipantSettings } from '../../models/federated-catalogs';
import { NotificationService, ParticipantSettingsService } from '../../services';

/** The participant settings page; each section edits its own settings of the one settings document. */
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
  ) { }

  ngOnInit(): void {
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

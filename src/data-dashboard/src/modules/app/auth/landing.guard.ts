import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AppConfigService } from '../app-config.service';

export const landingGuard: CanActivateFn = () => {
  if (inject(AppConfigService).getBrand()?.landing) {
    return true;
  }
  return inject(Router).parseUrl('/introduction');
};

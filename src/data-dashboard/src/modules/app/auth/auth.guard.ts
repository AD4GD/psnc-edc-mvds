import { inject } from '@angular/core';
import { CanActivateFn, Router, ActivatedRouteSnapshot, RouterStateSnapshot } from '@angular/router';
import { OAuthService } from 'angular-oauth2-oidc';
import { AppConfigService } from '../app-config.service';
import { AuthSessionService } from './auth-session.service';

const clearUrlFromKeycloakParams = () => {
  setTimeout(() => {
    const href = window.location.href
      .replace(/[&?]code=[^&$]*/, '')
      .replace(/[&?]scope=[^&$]*/, '')
      .replace(/[&?]state=[^&$]*/, '')
      .replace(/[&?]iss=[^&$]*/, '')
      .replace(/[&?]session_state=[^&$]*/, '');
    history.replaceState(null, window.name, href);
  }, 100);
}

export const authGuard: CanActivateFn = async (route: ActivatedRouteSnapshot, state: RouterStateSnapshot) => {

  const appConfig = inject(AppConfigService);
  if (!appConfig.isOAuthConfigured()) {
    return true;
  }

  const oauthService = inject(OAuthService);
  const router = inject(Router);

  await inject(AuthSessionService).tryLogin();

  if (oauthService.hasValidAccessToken()) {
    clearUrlFromKeycloakParams();
    return true;
  } else {
    sessionStorage.setItem('auth_return_url', state.url);
    oauthService.initLoginFlow();
    return false;
  }
};
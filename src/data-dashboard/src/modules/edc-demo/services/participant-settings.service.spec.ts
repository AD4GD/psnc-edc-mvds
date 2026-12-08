import { TestBed } from '@angular/core/testing';
import { HttpClientTestingModule, HttpTestingController } from '@angular/common/http/testing';
import { ManagementRouteService } from 'src/modules/management-api-client/common/managementRoute.service';
import { ParticipantSettingsService } from './participant-settings.service';

const URL = 'http://connector/v5beta/participants/p/settings';
const settings = (name: string) => ({ federatedCatalogs: { value: [{ name, type: 'dsp', address: 'http://fc', id: 'did:web:fc' }] } });

describe('ParticipantSettingsService', () => {
  let service: ParticipantSettingsService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [HttpClientTestingModule],
      providers: [{ provide: ManagementRouteService, useValue: { getManagementBaseUrl: () => 'http://connector/v5beta/participants/p' } }],
    });
    service = TestBed.inject(ParticipantSettingsService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('shares one request between the prefetch and later readers', () => {
    const names: string[] = [];
    service.prefetch();
    service.federatedCatalogs().subscribe(c => names.push(c[0].name));
    http.expectOne(URL).flush(settings('default'));
    service.federatedCatalogs().subscribe(c => names.push(c[0].name));

    expect(names).toEqual(['default', 'default']);
  });

  it('asks again after a failure', () => {
    service.prefetch();
    http.expectOne(URL).flush('down', { status: 502, statusText: 'Bad Gateway' });
    service.federatedCatalogs().subscribe();
    http.expectOne(URL).flush(settings('default'));
  });

  it('serves the saved list without another request', () => {
    let name = '';
    service.updateSettings({}).subscribe();
    http.expectOne(req => req.method === 'PATCH').flush(settings('saved'));
    service.federatedCatalogs().subscribe(c => name = c[0].name);

    expect(name).toBe('saved');
  });
});

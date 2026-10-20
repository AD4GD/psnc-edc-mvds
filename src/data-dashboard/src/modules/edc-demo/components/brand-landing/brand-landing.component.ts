import {Component} from '@angular/core';
import {AppConfigService} from '../../../app/app-config.service';
import {BrandConfig, BrandLanding} from '../../../app/brand';

@Component({
  selector: 'app-brand-landing',
  templateUrl: './brand-landing.component.html',
  styleUrls: ['./brand-landing.component.scss']
})
export class BrandLandingComponent {
  readonly brand: BrandConfig = this.configService.getBrand()!;
  readonly landing: BrandLanding = this.brand.landing!;

  constructor(private readonly configService: AppConfigService) {}

  hostOf(url: string): string {
    return new URL(url).host;
  }
}

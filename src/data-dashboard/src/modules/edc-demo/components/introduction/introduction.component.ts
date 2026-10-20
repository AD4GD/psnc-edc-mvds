import {Component} from '@angular/core';
import {AppConfigService} from '../../../app/app-config.service';

@Component({
  selector: 'edc-demo-introduction',
  templateUrl: './introduction.component.html',
  styleUrls: ['./introduction.component.scss']
})
export class IntroductionComponent {
  readonly hasLanding = !!this.configService.getBrand()?.landing;

  constructor(private readonly configService: AppConfigService) {}
}

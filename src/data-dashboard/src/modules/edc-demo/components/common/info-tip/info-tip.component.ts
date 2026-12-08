import { Component, Input } from '@angular/core';

/** An info icon whose tooltip opens on hover, focus, click and tap, and is read out through its label. */
@Component({
  selector: 'info-tip',
  template: `
    <button type="button" class="info-tip" [attr.aria-label]="text"
            [matTooltip]="text" matTooltipPosition="below" matTooltipClass="long-text-tooltip"
            #tip="matTooltip" (click)="tip.toggle(); $event.stopPropagation()">
      <mat-icon inline>info_outline</mat-icon>
    </button>`,
  styles: [`
    .info-tip {
      background: none;
      border: 0;
      padding: 0 0 0 4px;
      color: inherit;
      cursor: help;
      vertical-align: middle;
      line-height: 1;
    }
  `]
})
export class InfoTipComponent {
  @Input() text = '';
}

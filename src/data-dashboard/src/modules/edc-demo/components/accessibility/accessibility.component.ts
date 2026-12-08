import { ChangeDetectorRef, Component, Input, OnChanges, OnDestroy } from '@angular/core';
import { Subscription } from 'rxjs';
import { Accessibility, accessibilityFor } from '../../models/participant-restriction';
import { ParticipantSettingsService } from '../../services/participant-settings.service';

export const ACCESSIBILITY_HINT = "Whether the offer's contract policy lets you access it";

/** Whether this participant can access an offer under its contract policy; the conditions behind an info icon. */
@Component({
  selector: 'accessibility',
  templateUrl: './accessibility.component.html',
  styleUrls: ['./accessibility.component.scss']
})
export class AccessibilityComponent implements OnChanges, OnDestroy {
  @Input() policy: any;

  result: Accessibility = { verdict: 'unknown' };
  private did?: string;
  private readonly subscription: Subscription;

  constructor(settings: ParticipantSettingsService, changeDetector: ChangeDetectorRef) {
    // the DID arrives after the first render, and the Catalog Browser is OnPush
    this.subscription = settings.participantId().subscribe(did => {
      this.did = did;
      this.ngOnChanges();
      changeDetector.markForCheck();
    });
  }

  ngOnChanges(): void {
    this.result = accessibilityFor(this.policy, this.did);
  }

  ngOnDestroy(): void {
    this.subscription.unsubscribe();
  }

  get label(): string {
    switch (this.result.verdict) {
      case 'yes': return 'Granted';
      case 'no': return 'Denied';
      case 'conditional': return `Conditional (${this.result.conditions.length})`;
      default: return 'Unknown';
    }
  }

  get details(): string | undefined {
    switch (this.result.verdict) {
      case 'conditional': return this.result.conditions.join('\n');
      case 'unknown': return "This connector couldn't establish its own identity";
      default: return undefined;
    }
  }
}

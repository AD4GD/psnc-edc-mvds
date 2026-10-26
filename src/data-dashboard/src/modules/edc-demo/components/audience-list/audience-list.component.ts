import { Component, Input, OnChanges } from '@angular/core';
import { audienceSummary } from '../../models/participant-restriction';
import { UtilService } from '../../services';

/** The participants a policy applies to. */
@Component({
  selector: 'audience-list',
  templateUrl: './audience-list.component.html',
  styleUrls: ['./audience-list.component.scss']
})
export class AudienceListComponent implements OnChanges {
  @Input() policy: any;
  /** one line, so cards keep the same height: the first participant and "+N more", all of them on hover */
  @Input() compact = false;

  heading?: string;
  participants: string[] = [];

  constructor(public readonly utilService: UtilService) {
  }

  ngOnChanges(): void {
    ({ heading: this.heading, participants: this.participants } = audienceSummary(this.policy));
  }

  get summary(): string {
    return [this.heading, this.participants[0]].filter(Boolean).join(' ');
  }

  get moreCount(): number {
    return Math.max(0, this.participants.length - 1);
  }

  get everyone(): string {
    return [this.heading, ...this.participants].filter(Boolean).join('\n');
  }
}

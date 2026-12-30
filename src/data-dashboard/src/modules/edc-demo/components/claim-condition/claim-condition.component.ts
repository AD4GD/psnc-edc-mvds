import { Component, EventEmitter, OnInit, Output } from '@angular/core';
import { JsonLdObject } from '@think-it-labs/edc-connector-client';
import { Claim, CLAIM_OPERATORS, claimPermission, ClaimOperator, conditionWarnings, CredentialClaims, takesList } from '../../models/credential-claims';
import { DataspaceService } from '../../services';

/** Builds a rule on a claim of a trusted credential; emits it whenever it is complete, undefined while it is not. */
@Component({
  selector: 'edc-demo-claim-condition',
  templateUrl: './claim-condition.component.html',
  styleUrls: ['./claim-condition.component.scss']
})
export class ClaimConditionComponent implements OnInit {
  @Output() ruleChange = new EventEmitter<JsonLdObject | undefined>();

  readonly operators = CLAIM_OPERATORS;
  credentials?: CredentialClaims[];
  loadError = false;

  credential?: CredentialClaims;
  path = '';
  operator: ClaimOperator = 'eq';
  /** Typed values, separated by commas when the operator takes several. */
  text = '';
  selected: string[] = [];

  constructor(private readonly dataspaceService: DataspaceService) { }

  ngOnInit(): void {
    this.dataspaceService.claims().subscribe({
      // nobody but the catalog holds it, and the catalog sees every offer anyway
      next: credentials => this.credentials = credentials.filter(c => c.type !== 'FederatedCatalogCredential'),
      error: err => {
        this.loadError = true;
        console.error(err);
      }
    });
  }

  get claim(): Claim | undefined {
    return this.credential?.claims.find(c => c.path === this.path);
  }

  get matchingClaims(): Claim[] {
    const query = this.path.trim().toLowerCase();
    const claims = this.credential?.claims ?? [];
    return this.claim ? claims : claims.filter(c => c.path.toLowerCase().includes(query));
  }

  get severalValues(): boolean {
    return takesList(this.operator);
  }

  get warnings(): string[] {
    return conditionWarnings(this.credential, this.path);
  }

  onCredentialChange(): void {
    this.path = '';
    this.onClaimChange();
  }

  onClaimChange(): void {
    this.path = this.path.trim();
    this.text = '';
    this.selected = [];
    if (this.claim) {
      this.operator = this.claim.list ? 'isAnyOf' : 'eq';
    }
    this.emit();
  }

  onOperatorChange(): void {
    if (!this.severalValues) {
      this.selected = this.selected.slice(0, 1);
    }
    this.emit();
  }

  emit(): void {
    const values = this.claim?.values.length ? this.selected : this.severalValues ? this.text.split(',') : [this.text];
    this.ruleChange.emit(claimPermission({ type: this.credential?.type ?? '', path: this.path, operator: this.operator, values }) as JsonLdObject | undefined);
  }
}

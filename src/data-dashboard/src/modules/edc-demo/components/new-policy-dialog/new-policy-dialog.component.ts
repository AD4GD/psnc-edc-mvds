import {Component, Inject, OnInit, Optional} from '@angular/core';
import { PolicyDefinitionInput } from "../../../management-api-client/model";
import { MAT_DIALOG_DATA, MatDialogRef } from "@angular/material/dialog";
import { JsonLdObject, Policy } from '@think-it-labs/edc-connector-client';
import { AppConfigService } from 'src/modules/app/app-config.service';
import { OBLIGATION_RULE, PERMISSION_RULE, PROHIBITION_RULE } from 'src/modules/app/policy-rule-types';
import { CatalogBrowserService } from '../../services';
import { participantPermission, participantsOfPermission } from '../../models/participant-restriction';
import { Conditions, describeRule, isPlainRule, LOCATIONS, noConditions, permissionsFor, PURPOSES, ROLES, takePermission } from '../../models/policy-conditions';
import { first } from 'rxjs/operators';
import { COMMA, ENTER } from '@angular/cdk/keycodes';

/** A rule the form has no field for: added under Advanced or found in the edited policy. */
interface OtherRule {
  typeId: string;
  odrl: any;
  text: string;
  /** Kept as it was saved, but nothing to show or change. */
  plain: boolean;
  shown: boolean;
}

@Component({
  selector: 'app-new-policy-dialog',
  templateUrl: './new-policy-dialog.component.html',
  styleUrls: ['./new-policy-dialog.component.scss']
})
export class NewPolicyDialogComponent implements OnInit {
  editMode: boolean = false;

  policy: Policy = new Policy();
  policyDefinition: PolicyDefinitionInput = {
    "policy": this.policy,
  } as PolicyDefinitionInput;
  name = '';
  private privateProperties: Record<string, any> = {};

  conditions: Conditions = noConditions();
  readonly locations = LOCATIONS;
  readonly purposes = PURPOSES;
  readonly roles = ROLES;
  /** The connector refuses role and legal adherence on a data space without iSHARE credentials. */
  readonly ishare: boolean;

  otherRules: OtherRule[] = [];
  readonly ruleTypes = [PERMISSION_RULE, PROHIBITION_RULE, OBLIGATION_RULE];
  adding?: 'claim' | 'odrl';
  newRuleType = PERMISSION_RULE.id;
  newRule: JsonLdObject | undefined;
  readonly emptyRule = {} as JsonLdObject;

  participants: string[] = [];
  participantText = '';
  readonly participantSeparators = [ENTER, COMMA];
  participantOptions: string[] = [];
  filteredParticipantOptions: string[] = [];

  constructor(
    private dialogRef: MatDialogRef<NewPolicyDialogComponent>,
    private catalogBrowserService: CatalogBrowserService,
    appConfigService: AppConfigService,
    @Optional() @Inject(MAT_DIALOG_DATA) private readonly existingPolicyDefinition: any | null) {
    this.ishare = appConfigService.getConfig()?.credentialProfile === 'ishare';
  }

  ngOnInit(): void {
    if (this.existingPolicyDefinition) {
      this.editMode = true;
      this.prefillFromPolicyDefinition(this.existingPolicyDefinition);
    }
    this.loadParticipantOptions();
  }

  // a typed or pasted list becomes chips up to its last separator; the rest stays in the input
  onParticipantInput(input: HTMLInputElement) {
    const parts = input.value.split(/[\s,]+/);
    if (parts.length > 1) {
      input.value = parts.pop() ?? '';
      this.addParticipants(parts.join(','));
    }
    this.participantText = input.value;
    this.filterParticipantOptions(this.participantText);
  }

  /** Adds the DIDs in a typed, pasted or selected text; several can be separated by commas or spaces. */
  addParticipants(text: string | null | undefined) {
    for (const did of (text ?? '').split(/[\s,]+/)) {
      if (did && !this.participants.includes(did)) {
        this.participants.push(did);
      }
    }
    this.participantText = '';
    this.filterParticipantOptions('');
  }

  removeParticipant(did: string) {
    this.participants = this.participants.filter(participant => participant !== did);
    this.filterParticipantOptions(this.participantText);
  }

  filterParticipantOptions(text: string | undefined) {
    const query = (text ?? '').trim().toLowerCase();
    this.filteredParticipantOptions = this.participantOptions
      .filter(id => !this.participants.includes(id) && id.toLowerCase().includes(query));
  }

  private loadParticipantOptions() {
    // suggestions only: any DID can still be typed in when the federated catalog is unavailable
    this.catalogBrowserService.getParticipantIds().pipe(first()).subscribe({
      next: ids => {
        this.participantOptions = ids;
        this.filterParticipantOptions(this.participantText);
      },
      error: err => console.warn('Could not load participants for the suggestions', err)
    });
  }

  private prefillFromPolicyDefinition(policyDefinition: any): void {
    this.policyDefinition.id = policyDefinition.id ?? policyDefinition['@id'] ?? '';
    this.policyDefinition['@id'] = this.policyDefinition.id;
    this.privateProperties = policyDefinition.privateProperties ?? {};
    this.name = this.privateProperties['name'] ?? '';

    const existingPolicy = policyDefinition.policy ?? {};
    // a single ODRL assignee from before participant lists is converted to the list when the policy is saved
    this.addParticipants(existingPolicy.assignee);
    const permissions = this.toRuleArray(existingPolicy.permissions ?? existingPolicy.permission).filter(rule => {
      const participants = participantsOfPermission(rule);
      participants?.forEach(did => this.addParticipants(did));
      return !participants && !takePermission(this.conditions, rule);
    });

    const others = [
      { rules: permissions, typeId: PERMISSION_RULE.id },
      { rules: this.toRuleArray(existingPolicy.prohibitions ?? existingPolicy.prohibition), typeId: PROHIBITION_RULE.id },
      { rules: this.toRuleArray(existingPolicy.obligations ?? existingPolicy.obligation), typeId: OBLIGATION_RULE.id },
    ];
    this.otherRules = others.flatMap(({ rules, typeId }) => rules.map(rule => this.otherRule(typeId, rule)));
  }

  private otherRule(typeId: string, odrl: any): OtherRule {
    return { typeId, odrl, text: describeRule(odrl), plain: isPlainRule(odrl), shown: false };
  }

  private toRuleArray(value: any): any[] {
    if (Array.isArray(value)) return value;
    return value ? [value] : [];
  }

  get visibleRules(): OtherRule[] {
    return this.otherRules.filter(rule => !rule.plain);
  }

  get periodError(): boolean {
    const { from, until } = this.conditions;
    return !!from && !!until && new Date(from) >= new Date(until);
  }

  get locationHint(): string {
    const { locations, locationOperator } = this.conditions;
    if (locationOperator === 'eq') {
      return 'The participant processes the data in this place and declared no other.';
    }
    return locations.includes('EU')
      ? 'European Union means participants registered for the EU as a whole. Add single countries too if they should match.'
      : 'Where the participant processes the data. Any of the chosen ones will do.';
  }

  get purposeHint(): string {
    return this.conditions.purposeOperator === 'eq'
      ? 'The participant declared this purpose and no other.'
      : 'What the participant declared to use data for. Any of the chosen ones will do.';
  }

  startRule(kind: 'claim' | 'odrl') {
    this.adding = kind;
    this.newRuleType = PERMISSION_RULE.id;
    this.newRule = undefined;
  }

  addRule() {
    this.otherRules.push(this.otherRule(this.newRuleType, this.newRule));
    this.adding = undefined;
  }

  removeRule(rule: OtherRule) {
    this.otherRules = this.otherRules.filter(other => other !== rule);
  }

  onSave() {
    const others = (typeId: string) => this.otherRules.filter(rule => rule.typeId === typeId).map(rule => rule.odrl);
    this.policy.permission = [...permissionsFor(this.conditions), ...others(PERMISSION_RULE.id)];
    this.policy.prohibition = others(PROHIBITION_RULE.id);
    this.policy.obligation = others(OBLIGATION_RULE.id);

    // a DID typed without pressing Enter still counts
    this.addParticipants(this.participantText);
    // the participants go into a constraint: an ODRL assignee holds a single participant
    delete this.policy.assignee;
    const restriction = participantPermission(this.participants);
    if (restriction) {
      this.policy.permission.push(restriction);
    }

    const USE_PERMISSION = [{ action: 'use' }];

    // defaults are only applied on creation; saving an edited policy must not add rules it never had
    if (!this.editMode) {
      if (this.policy.permission.length == 0) {
        this.policy.permission.push(...USE_PERMISSION);
      }

      if (this.policy.prohibition.length == 0) {
        this.policy.prohibition.push(...USE_PERMISSION);
      }
    }

    this.policy["@type"]="Set";
    this.policy["@context"]="http://www.w3.org/ns/odrl.jsonld";

    this.dialogRef.close({
      policy : this.policyDefinition.policy,
      privateProperties: { ...this.privateProperties, ...(this.name ? { name: this.name } : {}) },
      // a new policy gets its id from the connector
      ...(this.editMode ? { '@id': this.policyDefinition.id } : {})
    })
  }
}

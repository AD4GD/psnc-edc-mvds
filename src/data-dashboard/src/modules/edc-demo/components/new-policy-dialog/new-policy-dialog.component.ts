import {Component, Inject, OnInit, Optional} from '@angular/core';
import { PolicyDefinitionInput } from "../../../management-api-client/model";
import { MAT_DIALOG_DATA, MatDialogRef } from "@angular/material/dialog";
import { JsonLdObject, Policy } from '@think-it-labs/edc-connector-client';
import { PolicyPresetType } from '../../models/policy-preset-type';
import { CLAIM_PRESET, CUSTOM_PRESET, DPV_PURPOSES } from 'src/modules/app/policy-presets';
import { OBLIGATION_RULE, PERMISSION_RULE, PROHIBITION_RULE } from 'src/modules/app/policy-rule-types';
import { PolicyPresetsService, DateTimeService, CatalogBrowserService } from '../../services';
import { participantPermission, participantsOfPermission } from '../../models/participant-restriction';
import { first } from 'rxjs/operators';
import { COMMA, ENTER } from '@angular/cdk/keycodes';

interface RuleItem {
  presetTypeId: string,
  policyRuleTypeId: string,
  odrlJson: JsonLdObject,
  allowedLocation: string,
  allowedPurpose: string,
  credentialType: string,
  allowedRoles: string,
  fromDateString: string,
  toDateString: string,
}

interface RuleListItem extends RuleItem {
  isShowOdrl: boolean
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

  addedRulesList: RuleListItem[] = [];

  participants: string[] = [];
  participantText = '';
  readonly participantSeparators = [ENTER, COMMA];
  readonly dpvPurposes = DPV_PURPOSES;
  participantOptions: string[] = [];
  filteredParticipantOptions: string[] = [];

  availablePresetTypes: PolicyPresetType[] = [];
  currentRuleItem: RuleItem | null = null;

  constructor(
    @Inject("POLICY_PRESETS") private policyPresetTypes: PolicyPresetType[],
    @Inject("POLICY_RULE_TYPES") public policyRuleTypes: any[],
    private dialogRef: MatDialogRef<NewPolicyDialogComponent>,
    private policyPresetsService: PolicyPresetsService,
    private dateTimeService: DateTimeService,
    private catalogBrowserService: CatalogBrowserService,
    @Optional() @Inject(MAT_DIALOG_DATA) private readonly existingPolicyDefinition: any | null) {
  }

  ngOnInit(): void {
    this.availablePresetTypes = [...this.policyPresetTypes];
    this.currentRuleItem = null;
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
      return !participants;
    });

    // existing rules are shown as raw ODRL items; they can be removed and new ones added
    const ruleGroups = [
      { rules: permissions, typeId: PERMISSION_RULE.id },
      { rules: this.toRuleArray(existingPolicy.prohibitions ?? existingPolicy.prohibition), typeId: PROHIBITION_RULE.id },
      { rules: this.toRuleArray(existingPolicy.obligations ?? existingPolicy.obligation), typeId: OBLIGATION_RULE.id },
    ];
    this.addedRulesList = ruleGroups.flatMap(group => group.rules.map(rule => ({
      presetTypeId: CUSTOM_PRESET.id,
      policyRuleTypeId: group.typeId,
      odrlJson: rule,
      allowedLocation: '',
      allowedPurpose: '',
      credentialType: '',
      allowedRoles: '',
      fromDateString: '',
      toDateString: '',
      isShowOdrl: false,
    })));
  }

  private toRuleArray(value: any): any[] {
    if (Array.isArray(value)) return value;
    return value ? [value] : [];
  }

  createItem() {
    this.currentRuleItem = {
      presetTypeId: this.availablePresetTypes[0].id,
      policyRuleTypeId: this.policyRuleTypes[0].id,
      odrlJson: JSON.parse(this.availablePresetTypes[0].odrlJsonString),
      allowedLocation: '',
      allowedPurpose: '',
      credentialType: '',
      allowedRoles: '',
      fromDateString: '',
      toDateString: '',
    };

    console.log(this.currentRuleItem);
  }

  onPolicyRuleTypeIdChange(newType: string) {
    if (this.currentRuleItem == null) {
      return;
    }

    if (newType == PERMISSION_RULE.id) {
      this.availablePresetTypes = [...this.policyPresetTypes];
    }
    else {
      this.availablePresetTypes = [CUSTOM_PRESET];
    }
    this.createItem();
    this.currentRuleItem.policyRuleTypeId = newType;
  }

  addItem() {
    if (this.currentRuleItem == null) {
      return;
    }

    console.log(this.currentRuleItem);
    if (this.currentRuleItem.presetTypeId != CUSTOM_PRESET.id) {
      this.policyPresetsService.fillOdrlTemplate(this.currentRuleItem);
    }
    this.addedRulesList.push({ ...this.currentRuleItem, isShowOdrl: false });
    this.resetCurrentItem();
  }

  cancelItem() {
    this.resetCurrentItem();
  }

  removeItem(index: number) {
    this.addedRulesList.splice(index, 1);
  }

  /** A claim rule can be added once it is complete. */
  get canAddItem(): boolean {
    const item = this.currentRuleItem;
    return !!item?.presetTypeId && (item.presetTypeId !== CLAIM_PRESET.id || 'constraint' in item.odrlJson);
  }

  onJsonLdUpdated(updatedJson: any) {
    if (this.currentRuleItem == null) {
      return;
    }
    this.currentRuleItem.odrlJson = updatedJson;
  }

  toggleIsShowOdrl(ruleListItem: any) {
    ruleListItem.isShowOdrl = !ruleListItem.isShowOdrl;
  }

  setNowFromDate() {
    if (this.currentRuleItem == null) {
      return;
    }
    this.currentRuleItem.fromDateString = this.dateTimeService.getCurrentLocalTimeString();
  }

  setNowToDate() {
    if (this.currentRuleItem == null) {
      return;
    }
    this.currentRuleItem.toDateString = this.dateTimeService.getCurrentLocalTimeString();
  }

  onPresetTypeChange(newType: string) {
    if (this.currentRuleItem == null) {
      return;
    }

    if (newType == CUSTOM_PRESET.id) {
      this.currentRuleItem.odrlJson = JSON.parse(CUSTOM_PRESET.odrlJsonString);
    }
    else {
      this.currentRuleItem.odrlJson = this.findFirstOdrlAndGetJson(newType);
    }
  }

  resetCurrentItem() {
    if (this.currentRuleItem == null) {
      return;
    }

    this.currentRuleItem = null;
    this.availablePresetTypes = [...this.policyPresetTypes];
  }

  onSave() {
    const rulesDictionary: any = {};
    rulesDictionary[PERMISSION_RULE.id] = [];
    rulesDictionary[PROHIBITION_RULE.id] = [];
    rulesDictionary[OBLIGATION_RULE.id] = [];

    this.addedRulesList.forEach(rule => {
      const rulesList = rulesDictionary[rule.policyRuleTypeId];
      rulesList.push(rule.odrlJson);
    });

    this.policy.permission = rulesDictionary[PERMISSION_RULE.id];
    this.policy.prohibition = rulesDictionary[PROHIBITION_RULE.id];
    this.policy.obligation = rulesDictionary[OBLIGATION_RULE.id];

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

  private findFirstOdrlAndGetJson(id: string) {
    return JSON.parse(this.policyPresetTypes.find(x => x.id == id)!.odrlJsonString);
  }
}

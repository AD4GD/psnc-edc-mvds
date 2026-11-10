import {ChangeDetectorRef, Component, Inject, OnInit} from '@angular/core';
import {MAT_DIALOG_DATA, MatDialogRef} from '@angular/material/dialog';
import {
  AssetService, PolicyService,
} from "../../../management-api-client";
import { Asset, ContractDefinitionInput, PolicyDefinition } from "../../../management-api-client/model"
import { UtilService } from '../../services';


@Component({
  selector: 'edc-demo-contract-definition-editor-dialog',
  templateUrl: './contract-definition-editor-dialog.component.html',
  styleUrls: ['./contract-definition-editor-dialog.component.scss']
})
export class ContractDefinitionEditorDialog implements OnInit {

  policies: Array<PolicyDefinition> = [];
  availableAssets: Asset[] = [];
  name: string = '';
  editMode = false;
  accessPolicy?: PolicyDefinition;
  contractPolicy?: PolicyDefinition;
  assets: Asset[] = [];
  // a new contract definition gets its id from the connector
  contractDefinition = {
    assetsSelector: [],
    accessPolicyId: undefined!,
    contractPolicyId: undefined!
  } as ContractDefinitionInput;

  constructor(
    private policyService: PolicyService,
    private assetService: AssetService,
    private dialogRef: MatDialogRef<ContractDefinitionEditorDialog>,
    private readonly cdref: ChangeDetectorRef,
    public readonly utilService: UtilService,
    @Inject(MAT_DIALOG_DATA) contractDefinition?: ContractDefinitionInput,
  ) {
    if (contractDefinition) {
      this.contractDefinition = contractDefinition;
      this.editMode = true;
    }
  }

  ngOnInit(): void {
    this.policyService.queryAllPolicies({
      limit: 500,
      offset: 0,
    }).subscribe(policyDefinitions => {
      this.policies = policyDefinitions;
      this.accessPolicy = this.policies.find(policy => policy['@id'] === this.contractDefinition.accessPolicyId);
      this.contractPolicy = this.policies.find(policy => policy['@id'] === this.contractDefinition.contractPolicyId);
    });
    this.assetService.requestAssets({
      limit: 500,
      offset: 0,
      sortField: 'edc:name',
      sortOrder: 'ASC'
    }).subscribe(assets => {
      this.availableAssets = assets;
      // preselection; operandRight is an array for 'in' criteria and a scalar for '=' criteria
      if (this.contractDefinition) {
        const assetIds = this.contractDefinition.assetsSelector.flatMap(criterion =>
          Array.isArray(criterion.operandRight)
            ? criterion.operandRight.map(value => `${value}`)
            : [criterion.operandRight?.toString()]);
        this.assets = this.availableAssets.filter(asset => assetIds.includes(asset.id));
      }
    })
  }

  policyName(policy: PolicyDefinition): string {
    return (policy as any).privateProperties?.name || policy['@id'];
  }

  assetName(asset: Asset): string {
    return asset.properties?.optionalValue('edc', 'name') || asset.id;
  }

  onSave() {
    // keep the current ids when the referenced policy is not part of the loaded selection list
    this.contractDefinition.accessPolicyId = this.accessPolicy?.['@id'] ?? this.contractDefinition.accessPolicyId;
    this.contractDefinition.contractPolicyId = this.contractPolicy?.['@id'] ?? this.contractDefinition.contractPolicyId;
    this.contractDefinition.assetsSelector = [];

    const ids = this.assets.map(asset => asset.id);
    this.contractDefinition.assetsSelector = [...this.contractDefinition.assetsSelector, {
      operandLeft: 'https://w3id.org/edc/v0.0.1/ns/id',
      operator: 'in',
      operandRight: ids,
    }];

    this.dialogRef.close({
      "contractDefinition": this.contractDefinition
    });
  }

  ngAfterContentChecked() {
    this.cdref.detectChanges();
  }
}

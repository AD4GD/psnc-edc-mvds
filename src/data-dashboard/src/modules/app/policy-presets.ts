import { PolicyPresetType } from "../edc-demo/models/policy-preset-type"

// NOTE: EDC 0.17.0 validates the raw policy JSON against a JSON Schema
// (management-api-schema-validator -> dspace contract-schema) BEFORE JSON-LD expansion.
// That schema requires:
//   - "constraint" to be an ARRAY of constraints
//   - "operator" to be a BARE enum string ("eq","gteq","lteq",...) — NOT "odrl:eq" and NOT {"@id":"odrl:eq"}
//   - the property key "leftOperand" (not "odrl:leftOperand")
// See src/edc-connector/extensions/policy-engine for the matching evaluation keys.

export const LOCATION_PRESET: PolicyPresetType = {
    id: 'location',
    name: 'Location',
    odrlJsonString:
    `
    {
        "action": "use",
        "constraint": [
            {
                "leftOperand": "https://w3id.org/edc/v0.0.1/ns/regionLocation",
                "operator": "eq",
                "rightOperand": "{{location}}"
            }
        ]
    }
    `
}

// The purposes the Data Space Hub puts into a DataProcessorCredential (api/core/dataspace_credentials.py).
export const DPV_PURPOSES = [
    'ScientificResearch', 'AcademicResearch', 'CommercialResearch', 'NonCommercialResearch', 'ResearchAndDevelopment',
    'CommercialPurpose', 'NonCommercialPurpose', 'PublicBenefit',
].map(term => `https://w3id.org/dpv#${term}`)

export const PURPOSE_PRESET: PolicyPresetType = {
    id: 'purpose',
    name: 'Purpose',
    odrlJsonString:
    `
    {
        "action": "use",
        "constraint": [
            {
                "leftOperand": "https://w3id.org/edc/v0.0.1/ns/purpose",
                "operator": "eq",
                "rightOperand": "{{purpose}}"
            }
        ]
    }
    `
}

// Time format is yyyy-mm-ddThh:mm:ss.sssZ (UTC)
export const TIME_INTERVAL_PRESET: PolicyPresetType = {
    id: 'timeinterval',
    name: 'Time interval',
    odrlJsonString:
    `
    {
        "action": "use",
        "constraint": [
            {
                "leftOperand": "https://w3id.org/edc/v0.0.1/ns/timeInterval",
                "operator": "gteq",
                "rightOperand": {
                    "@type": "xsd:date",
                    "@value": "{{timeFrom}}"
                }
            },
            {
                "leftOperand": "https://w3id.org/edc/v0.0.1/ns/timeInterval",
                "operator": "lteq",
                "rightOperand": {
                    "@type": "xsd:date",
                    "@value": "{{timeTo}}"
                }
            }
        ]
    }
    `
}


export const MEMBERSHIP_PRESET: PolicyPresetType = {
    id: 'membership',
    name: 'Dataspace membership',
    odrlJsonString:
    `
    {
        "action": "use",
        "constraint": [
            {
                "leftOperand": "https://w3id.org/psnc/policy/v1/membership",
                "operator": "eq",
                "rightOperand": "active"
            }
        ]
    }
    `
}

export const CREDENTIAL_PRESET: PolicyPresetType = {
    id: 'credential',
    name: 'Credential type',
    odrlJsonString:
    `
    {
        "action": "use",
        "constraint": [
            {
                "leftOperand": "https://w3id.org/psnc/policy/v1/credential",
                "operator": "eq",
                "rightOperand": "{{credentialType}}"
            }
        ]
    }
    `
}

export const ROLE_PRESET: PolicyPresetType = {
    id: 'role',
    name: 'iSHARE role',
    odrlJsonString:
    `
    {
        "action": "use",
        "constraint": [
            {
                "leftOperand": "https://w3id.org/psnc/policy/v1/role",
                "operator": "isAnyOf",
                "rightOperand": "{{roles}}"
            }
        ]
    }
    `
}

export const LEGAL_ADHERENCE_PRESET: PolicyPresetType = {
    id: 'legaladherence',
    name: 'iSHARE legal adherence',
    odrlJsonString:
    `
    {
        "action": "use",
        "constraint": [
            {
                "leftOperand": "https://w3id.org/psnc/policy/v1/legalAdherence",
                "operator": "eq",
                "rightOperand": "true"
            }
        ]
    }
    `
}

// built by ClaimConditionComponent from the claims the connector lists
export const CLAIM_PRESET: PolicyPresetType = {
    id: 'claim',
    name: 'Credential claim',
    odrlJsonString: "{}"
}

export const CUSTOM_PRESET: PolicyPresetType = {
    id: 'custom',
    name: 'Custom',
    odrlJsonString: "{}"
}

// The connector rejects (400) a constraint its credential profile cannot evaluate; offer only the ones it can.
export function presetsForProfile(profile: 'dsh' | 'ishare' = 'dsh'): PolicyPresetType[] {
    const profileSpecific = profile === 'ishare' ? [ROLE_PRESET, LEGAL_ADHERENCE_PRESET] : [];
    return [TIME_INTERVAL_PRESET, LOCATION_PRESET, PURPOSE_PRESET, ...profileSpecific, MEMBERSHIP_PRESET, CREDENTIAL_PRESET, CLAIM_PRESET, CUSTOM_PRESET];
}

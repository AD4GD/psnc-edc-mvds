TEMPLATE = """
{
  "credentialSubject": [
    {credential_props}
  ],
  "id": {vc_id},
  "type": {credential_types},
  "issuer": {
    "id": {issuer_did},
    "additionalProperties": {}
  },
  "issuanceDate": {issuance_date},
  "expirationDate": {expiration_date},
  "credentialStatus": null,
  "description": null,
  "name": null
}
"""
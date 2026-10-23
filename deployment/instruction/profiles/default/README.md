# Profile: default

The default profile (`latest`) with no data space preset. `ISSUER_DID` /
`issuer_did`, the federated catalog address and the Data Space Hub address are `CHANGE_ME_...`
placeholders: set them to the values your data space operator gives you. The dashboard keeps its
stock look; to brand it, set `DASHBOARD_BRAND_ID` / `dashboard_brand` to a brand the image carries
(`sage`, `ceads`). `make render` (docker) and
`make deploy-env` (kubernetes) refuse to run while any `CHANGE_ME` is left.

Apply it with `make init` (or `make init PROFILE=default`) in [docker](../../docker/README.md) or
[kubernetes](../../kubernetes/README.md).

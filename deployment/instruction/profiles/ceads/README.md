# Profile: ceads

The CEADS data space. The connector is the same image as the other profiles; the profile sets the
dashboard brand to `ceads` (`DASHBOARD_BRAND_ID=ceads` / `dashboard_brand: "ceads"`), which the
image carries under `assets/brand/ceads`. There is no iSHARE integration and nothing
profile-specific to set up beyond the data space addresses the profile already carries.

Apply it with `make init PROFILE=ceads` in [docker](../../docker/README.md) or
[kubernetes](../../kubernetes/README.md).

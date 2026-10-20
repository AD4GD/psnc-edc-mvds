# Profiles

A profile carries what differs between data spaces; the deployment instructions in
[docker](../docker/README.md) and [kubernetes](../kubernetes/README.md) are otherwise the same.
`make init PROFILE=<name>` applies one.

| Profile | Data space | Image tag | iSHARE |
| --- | --- | --- | --- |
| [default](default/README.md) | any (fill in the addresses) | `main-latest` | no |
| [ceads](ceads/README.md) | CEADS | `ceads-latest` | no |
| [sage](sage/README.md) | SAGE | `sage-latest` | yes |

Each profile directory holds:

- `profile.env`: appended to `.env` by the docker instruction
- `shared_vars.yaml`: appended to `vars/shared_vars.base.yaml` to make `vars/shared_vars.yaml` in
  the kubernetes instruction
- `README.md`, plus `docker.md` / `kubernetes.md` when the profile needs extra steps

To add a data space, copy `default/`, set its values and add a row above.

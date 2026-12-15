---
name: red-team
description: Security red team for this repo - triage the scanners, review code by attack surface and attack the LOCAL devstack only, have a separate agent try to refute every finding, and file the confirmed ones as DEM tickets under epic DEM-858. Use for "/red-team", a security sweep or pentest of the data space, "znajdź podatności", the weekly scheduled security run, or "/red-team verify DEM-<n>" to re-run a finding's proof of concept.
argument-hint: "[next | all | diff <ref> | <surface>... | verify DEM-<n>] [--dry-run]"
disable-model-invocation: true
hooks:
  PreToolUse:
    - matcher: "Bash|PowerShell|Write|Edit|MultiEdit|NotebookEdit|WebFetch|mcp__.*"
      hooks:
        - type: command
          command: 'bash "${CLAUDE_PROJECT_DIR}/.claude/hooks/red-team-guard.sh" --enforce'
---

# Red team

Finds vulnerabilities in this repository and the data space it builds, proves them on the local
devstack, and records each confirmed one as a ticket under epic **DEM-858** ("MVDS Security
Vulnerabilities"). It does not fix anything: that is `/blue-team`.

## Rules

- **Targets: the local devstack only.** Never staging, production or a partner's environment, not
  even an unauthenticated GET. The guard (below) enforces it; never work around a block. If
  something you need is blocked, stop and tell the user.
- **Findings live only in DEM-858 tickets.** The repository and its GitHub mirror
  (AD4GD/psnc-edc-mvds) are public, and so is every pushed branch. Never put a finding, proof of
  concept or exploit detail into the repo, a commit, a branch, a GitLab issue or MR, release notes,
  memory files or another skill. The chat report names tickets with one line each.
- **Redact secrets** in tickets and reports: tokens, passwords, private keys, data address
  secrets. Give their location and the first four characters at most.
- **The devstack may be shared** with other sessions. Do not `down`, wipe volumes, restart services
  or rebuild images unless this run started the stack. Name everything you create `redteam-<...>`
  and delete it at the end.
- **Spawn only `red-team-attacker` and `red-team-verifier` agents.** They carry the guard; other
  agent types do not.

## Guard

`.claude/hooks/red-team-guard.sh` checks every Bash, PowerShell, Write, Edit, WebFetch and browser
call of this skill (its frontmatter hook) and of the red-team agents (`.claude/settings.json`, which
matches their `agent_type`, and their frontmatter). It allows `*.localhost`,
loopback, docker networks (172.16/12), devstack container names, `support.pcss.pl/rest/api/2/`,
`gitlab.pcss.pl/api/v4/projects/1573/`, public vulnerability databases and the vocabulary hosts that
JSON-LD bodies name (`w3id.org`, `www.w3.org`, `purl.org`, ...). It blocks every other host
and `kubectl`, `oc`, `helm`, `ansible`, `ssh`, `nmap`, proxies and `curl --resolve`. It cannot see
hosts that only exist in variables, so proofs of concept keep their base URLs as literal constants.
Write a script longer than a line to a file under `$RUN` and run the file: the guard checks the
file when it is written. In an interactive session the guard stays on until the session ends.

**Check it first, every run:** run `curl -s --max-time 2 https://guard-check.invalid/` with Bash. It
must be blocked with "red-team guard: ...". If the command runs instead, stop and tell the user that
the guard is not active. (`.invalid` never resolves, so the check sends nothing anywhere.)

## Arguments

`$ARGUMENTS`, default `next`:

| argument | scope |
| --- | --- |
| `next` | two surfaces from [surfaces.md](surfaces.md) by ISO week: `W=$(date +%V); i=$(( (2*(10#$W-1)) % 10 ))`, surfaces `i+1` and `i+2` |
| `all` | every surface; long, for before a release |
| `diff <ref>` | the code changed in `git diff <ref>...HEAD`, reviewed against every surface it touches |
| `<name>...` | the named surfaces (`management-api`, `hub`, ...) |
| `verify DEM-<n>` | only re-run that ticket's proof of concept, see the last section |
| `--dry-run` | report candidates and verdicts in chat, create no tickets |

## Run

Work from WSL on Windows (`wsl.exe -e bash -lc '...'`, see the devstack skill). Evidence refers to
the commit under review: `git rev-parse --short HEAD`.

1. **Guard check** as above.
2. **Run directory**, outside the repository:
   `RUN=$HOME/.local/state/edc-security/runs/$(date -u +%Y%m%dT%H%M%SZ)`. Scanner output, proofs of
   concept and notes go there. Tickets carry everything later steps need, so old runs may be deleted.
3. **Known findings.** Every issue under the epic, in any status, with its description:
   `jira "$J/search?jql=%22Epic%20Link%22%3DDEM-858&fields=summary,status,resolution,description&maxResults=200"`
   (jira skill). Open MRs and their source branches (gitlab skill), and local branches named after
   DEM-858 tickets. Give the agents the summaries so they do not report those again.
4. **Devstack.** There is one per machine, and it belongs to the checkout that created it, usually
   not this worktree (whose `bin/secrets` is empty):
   `STACK=$(dirname "$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' edc_connector_devstack-traefik-1)")`.
   Run every `devstack` command from `$STACK/bin`, never from here. Save the running set:
   `docker ps --filter label=com.docker.compose.project=edc_connector_devstack --format '{{.Names}}' > "$RUN/running-before"`.
   If a service your surfaces need is Exited (after a Docker restart the vaults, Identity Hubs,
   connectors and hub stay Exited), run `./devstack start`, which unseals the vaults and starts the
   existing containers without recreating them. With no containers at all, ask the user before
   `./devstack up -d` and `./configure-dataspace`. If it cannot start, review code only and say so.
   Note devstack images older than the last commit to their component
   (`docker image inspect -f '{{.Created}}'`): attacks on them test old code, so the report says so
   and the tickets give the image dates.
5. **Scan** (not for `diff`), after step 4 so that the image scan sees the whole stack:
   `bash .claude/skills/red-team/scripts/full-scan.sh "$RUN/scan"`. It runs gitleaks over the whole
   history, Semgrep over all code, Trivy over dependencies, configuration and the images of the
   running devstack. Triage the reports: a finding is a candidate only when it is reachable in the
   way we build and deploy; group by root cause. Count the rest by kind for the report. The image
   scan cannot read the libraries inside the Java images' `/app/app.jar`; the Java CVEs it lists
   come from the Gradle cache in the image. Check a Java library's runtime version with the module's
   `dependencies` Gradle task before calling a hit build-only.
6. **Attack.** One `red-team-attacker` per surface, at most four at a time. Give each its section of
   [surfaces.md](surfaces.md), the triaged scanner candidates for that surface, the known-findings
   summaries, `$RUN/<surface>` as its working folder and, for `diff`, the changed files. They
   return candidates in the format below.
7. **Verify.** Give each candidate, without the attacker's reasoning, to a `red-team-verifier`
   (up to five candidates per verifier), with `$RUN/verify-<n>` as its folder. Verdicts:
   `confirmed`, `refuted`, `inconclusive`.
8. **Deduplicate** confirmed candidates against the known findings: same root cause, same finding.
   A known finding resolved `Gotowe` that reproduces is a regression: new ticket, linked to the old
   one with "relates to". One resolved `Won't Do` or `Not A Bug`: no ticket; mention it in the
   report only if the new evidence changes the picture.
9. **Tickets** for the confirmed, new findings (not with `--dry-run`), see below.
10. **Clean up** what the run created on the devstack (`redteam-*`), then stop exactly the containers
    that are running now and were not in `$RUN/running-before` (`docker stop`), so the stack is as
    the run found it.
11. **Report:** surfaces covered, tickets created (key, link, severity, one line each),
    inconclusive candidates of high or critical severity, the number refuted, scanner counts, and
    what could not be tested (devstack down, stale images, blocked targets).

## Candidate format

What attackers return and verifiers receive:

```
title:        one line: component, weakness, consequence
surface:      surfaces.md name
severity:     critical | high | medium | low (rubric below)
claim:        what an attacker can do, from which starting position
evidence:     file:line at <commit>; requests and responses, redacted
preconditions: accounts, roles, configuration
poc:          path of the proof of concept in $RUN, or "none: code evidence only"
reproduced:   yes | no
remediation:  suggested fix
```

**Proof of concept:** one self-contained bash or python3 script, base URLs as literal constants at
the top, devstack default credentials. It prints what it does and exits `0` when the attack works,
`1` when it does not, `2` when setup failed. It goes into the ticket as it is, so that
`/red-team verify` can re-run it and `/blue-team` can turn it into a regression test.

**Severity:**

- critical: impersonating another participant, reading or changing another participant's data,
  contracts, credentials or keys, without an account or with any account; secrets usable in
  production; remote code execution
- high: the same from a low-privileged account of the same participant, privilege escalation
  (participant to provisioner or admin), SSRF to internal services, script injection on a UI that
  shows other participants' content
- medium: disclosure of internals, tokens without expiry or binding, one-request denial of service,
  missing hardening with a realistic path to harm
- low: hardening gaps without a concrete path

## Tickets

Create through the jira skill, one per finding:

- type `Błąd w programie` (`{"id": "10200"}`), component `14023`, priority `{"id": "2"}` (Wysoki),
  CC the project owner who is not the token owner, Epic Link `customfield_10100` = `"DEM-858"`
- summary in English: the weakness and its consequence, e.g. "Virtual connector: a tenant token
  can read other tenants' contract agreements"
- description in Jira wiki markup:

```
h3. Summary
h3. Severity
<level>: <one sentence why>
h3. Evidence
<files and lines at commit {{<sha>}}; scanner rule if any>
h3. Reproduction
<devstack prerequisites>
{code:language=bash}<proof of concept>{code}
<expected output when the attack works>
h3. Expected impact
h3. Remediation
<suggestion; not started>
h3. Found by
/red-team <arguments>, <date>, surface <name>, verifier: confirmed
```

Without a proof of concept, write "Not reproduced on the devstack" under Reproduction and say why.

## verify DEM-<n>

Used by `/blue-team` and by hand. Read the ticket, write the proof of concept from its Reproduction
block to `$RUN/poc-DEM-<n>`, check that it only targets the devstack, and run it. Report one of:
`reproduces` (exit 0), `does not reproduce` (exit 1), `setup failed` (exit 2, with the output).
Say which images the devstack ran (`docker ps --format '{{.Names}} {{.Image}}'`, and the image
creation dates): a fix counts only when the stack ran images built from the fixed code. Do not
change the ticket.

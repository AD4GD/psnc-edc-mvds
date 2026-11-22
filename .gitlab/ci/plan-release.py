#!/usr/bin/env python3
"""Plans a release from the "## Release" section of a merge request description.

  plan-release.py plan --out DIR   develop or release/X.Y.x pipeline: find the merged MR, write the
                                   release pipeline
  plan-release.py check            branch pipeline: report what merging the open MR would do
  plan-release.py parse            read a description on stdin, print the parsed section

A release/X.Y.x branch is a release line: it takes PATCH releases only, numbered from its newest
vX.Y.Z tag, and never moves `latest`. See README.md, section "Releases and image tags".
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUMPS = ("PATCH", "MINOR", "MAJOR")
LABELS = {"v": "bump", "upgrade notes": "upgrade_notes", "description": "description"}
LABEL_LINE = re.compile(r"^(v|upgrade notes|description)\s*:\s*(.*)$", re.IGNORECASE)
STABLE_TAG = re.compile(r"^v\d+\.\d+\.\d+$")
LINE_BRANCH = re.compile(r"^release/(\d+)\.(\d+)\.x$")
FENCES = ("```", "~~~")


class ReleaseError(Exception):
    pass


@dataclass
class Release:
    bump: str
    description: str
    upgrade_notes: str


def is_fence(line):
    return line.lstrip().startswith(FENCES)


def section_lines(text):
    """Lines under the first level-2 "Release" heading, up to the next level 1-2 heading."""
    lines = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).splitlines()
    body = None
    in_fence = False
    for line in lines:
        if is_fence(line):
            in_fence = not in_fence
        elif not in_fence and re.match(r"#{1,2}\s", line):
            if body is not None:
                break
            if re.fullmatch(r"##\s+Release\s*", line, re.IGNORECASE):
                body = []
            continue
        if body is not None:
            body.append(line)
    while body and body[-1].strip() in ("", "---"):
        body.pop()
    return body


def split_fields(lines):
    fields = {}
    current = None
    in_fence = False
    for line in lines:
        match = None if in_fence else LABEL_LINE.match(line)
        if is_fence(line):
            in_fence = not in_fence
        if match:
            current = LABELS[match.group(1).lower()]
            if current in fields:
                raise ReleaseError(f"field '{match.group(1)}:' appears twice in the Release section")
            fields[current] = [match.group(2)]
        elif current is not None:
            fields[current].append(line)
        elif line.strip():
            raise ReleaseError(f"unexpected text before the first field in the Release section: '{line.strip()}'")
    return {name: "\n".join(value).strip() for name, value in fields.items()}


def parse_description(text):
    """Returns None when the MR has no Release section; raises ReleaseError when it is malformed."""
    lines = section_lines(text or "")
    if lines is None:
        return None
    fields = split_fields(lines)

    bump = fields.get("bump", "").upper()
    if bump not in BUMPS:
        raise ReleaseError(f"'v:' must be one of {'|'.join(BUMPS)}, got '{fields.get('bump', '')}'")
    description = fields.get("description", "")
    if not description:
        raise ReleaseError("'Description:' is empty; it becomes the release notes")
    upgrade_notes = fields.get("upgrade_notes", "")
    if bump != "PATCH" and not upgrade_notes:
        raise ReleaseError(f"'Upgrade notes:' is required for {bump}: say what the deployer must change")
    return Release(bump, description, upgrade_notes)


def release_line(branch):
    """'0.11' for release/0.11.x, None for develop or any other branch."""
    match = LINE_BRANCH.match(branch or "")
    return f"{match.group(1)}.{match.group(2)}" if match else None


def check_line_bump(release, line):
    if line and release.bump != "PATCH":
        raise ReleaseError(f"release/{line}.x takes PATCH releases only, got '{release.bump}'")


def release_notes(release, version, latest=True):
    parts = [release.description]
    if release.upgrade_notes:
        parts.append(f"## Upgrade notes\n\n{release.upgrade_notes}")
    if latest:
        parts.append(f"Images: `psncedcmvds/*:{version}` and `:latest`.")
    else:
        parts.append(f"Images: `psncedcmvds/*:{version}`. A release of an older line; `:latest` does not move.")
    return "\n\n".join(parts) + "\n"


def api_get(path):
    base = os.environ["CI_API_V4_URL"]
    request = urllib.request.Request(f"{base}/projects/{os.environ['CI_PROJECT_ID']}{path}")
    token = os.environ.get("RELEASE_API_TOKEN")
    if token:
        request.add_header("PRIVATE-TOKEN", token)
    else:
        request.add_header("JOB-TOKEN", os.environ["CI_JOB_TOKEN"])
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        hint = "" if token else " (CI_JOB_TOKEN may not be allowed here; set RELEASE_API_TOKEN, a read_api project token)"
        raise ReleaseError(f"GitLab API {path} returned HTTP {error.code}{hint}") from error


def merged_mr_for(sha, target_branch):
    candidates = api_get(f"/repository/commits/{sha}/merge_requests")
    merged = [mr for mr in candidates if mr["state"] == "merged" and mr["target_branch"] == target_branch]
    exact = [mr for mr in merged if sha in (mr.get("sha"), mr.get("merge_commit_sha"), mr.get("squash_commit_sha"))]
    chosen = exact or merged
    if len(chosen) > 1:
        raise ReleaseError(f"commit {sha} belongs to several merged MRs: {[mr['iid'] for mr in chosen]}")
    return chosen[0] if chosen else None


def open_mr_for_branch():
    project_path = os.environ["CI_PROJECT_PATH"]
    for reference in filter(None, os.environ.get("CI_OPEN_MERGE_REQUESTS", "").split(",")):
        path, _, iid = reference.rpartition("!")
        if path == project_path:
            return api_get(f"/merge_requests/{iid}")
    branch = urllib.parse.quote(os.environ["CI_COMMIT_REF_NAME"], safe="")
    found = api_get(f"/merge_requests?state=opened&source_branch={branch}")
    return found[0] if found else None


def git_output(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def existing_release_tag(sha):
    tags = git_output("tag", "--points-at", sha, "--list", "v*").split()
    return next((tag for tag in tags if STABLE_TAG.match(tag)), None)


def next_version(bump, line=None):
    command = [HERE / "next-version.sh", bump.lower()] + (["--line", line] if line else [])
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise ReleaseError(f"next-version.sh failed: {result.stderr.strip()}")
    return result.stdout.strip()


def write_plan(out_dir, version, notes, latest=False):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "release_notes.md").write_text(notes)
    template = "release-pipeline.yml" if version else "skip-pipeline.yml"
    child = (HERE / template).read_text().replace("@VERSION@", version or "")
    (out / "child.yml").write_text(child.replace("@LATEST@", "true" if latest else "false"))


def cmd_plan(args):
    sha = os.environ["CI_COMMIT_SHA"]
    branch = os.environ["CI_COMMIT_BRANCH"]
    line = release_line(branch)

    def skip(reason):
        print(f"No release: {reason}")
        write_plan(args.out, None, "")

    already = existing_release_tag(sha)
    if already:
        return skip(f"this commit is already released as {already}")
    mr = merged_mr_for(sha, branch)
    if mr is None:
        return skip(f"no MR merged into {branch} found for {sha}")
    release = parse_description(mr.get("description"))
    if release is None:
        return skip(f"MR !{mr['iid']} has no Release section")
    check_line_bump(release, line)

    version = next_version(release.bump, line)
    latest = line is None
    print(f"MR !{mr['iid']} asks for {release.bump}: releasing {version} from {sha} on {branch}"
          + ("" if latest else "; latest does not move"))
    write_plan(args.out, version, release_notes(release, version, latest), latest)


def cmd_check(_args):
    mr = open_mr_for_branch()
    if mr is None:
        print("No open merge request for this branch yet.")
        return
    release = parse_description(mr.get("description"))
    if release is None:
        print(f"MR !{mr['iid']} has no Release section: merging it will not publish a release.")
        return
    line = release_line(mr.get("target_branch"))
    check_line_bump(release, line)
    print(f"MR !{mr['iid']} will publish a {release.bump} release on {mr.get('target_branch')} when merged.")
    print("Release notes preview:\n")
    print(release_notes(release, "<next version>", latest=line is None))


def cmd_parse(_args):
    release = parse_description(sys.stdin.read())
    print(json.dumps(None if release is None else release.__dict__, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--out", required=True)
    plan.set_defaults(run=cmd_plan)
    commands.add_parser("check").set_defaults(run=cmd_check)
    commands.add_parser("parse").set_defaults(run=cmd_parse)
    args = parser.parse_args()
    try:
        args.run(args)
    except ReleaseError as error:
        print(f"error: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

#!/usr/bin/env bash
# PreToolUse hook for the red team (.claude/skills/red-team/SKILL.md, "Guard"). Blocks network
# traffic to anything but the local devstack, the DEM Jira and project GitLab APIs and public
# vulnerability databases, and blocks cluster and remote-shell tools.
# From .claude/settings.json it acts inside subagents named red-team-*; with --enforce (skill and
# agent frontmatter) on every call. Frontmatter alone is not enough: it did not fire in subagents.
# Reads the hook input on stdin; exit 2 blocks the call and shows stderr to the agent.
# Plain bash 3.2 and grep/sed/tr only: it runs in Git Bash on Windows, without jq or python.

input=$(cat)
if [ "${1:-}" != "--enforce" ] && ! grep -qE '"agent_type" *: *"red-team-' <<<"$input"; then
  exit 0
fi

# field <name>: the first string value of that key, JSON escapes still in place
field() {
  sed -nE 's/.*"'"$1"'" *: *"(([^"\\]|\\.)*)".*/\1/p' <<<"$input" | head -1
}

tool=$(field tool_name)
case "$tool" in
  Bash|PowerShell|mcp__*run_in_terminal*) raw=$(field command) ;;
  Write) raw=$(field content) ;;
  Edit) raw=$(field new_string) ;;
  NotebookEdit) raw=$(field new_source) ;;
  WebFetch|mcp__*navigate*|mcp__*preview_start*) raw=$(field url) ;;
  MultiEdit|mcp__*javascript*) raw=$input ;;
  *) exit 0 ;;
esac
[ -n "$raw" ] || raw=$input
text=$(sed -e 's/\\[nrt]/ /g' -e 's/\\"/"/g' -e 's/\\\\/\\/g' <<<"$raw")

# Files are checked only when they hold network code; prose such as a ticket draft may cite any URL.
case "$tool" in
  Write|Edit|MultiEdit|NotebookEdit)
    case "$(field file_path)" in *.md|*.txt) exit 0 ;; esac
    grep -qE 'requests\.|httpx|urllib|aiohttp|http\.client|socket\.|fetch\(|XMLHttpRequest|WebSocket|HttpClient|curl |wget |Invoke-WebRequest|Invoke-RestMethod' <<<"$text" || exit 0 ;;
esac

block() {
  echo "red-team guard: $1. The red team may only reach the local devstack (*.localhost, loopback," \
    "docker networks, devstack containers), the DEM Jira and project GitLab APIs, vulnerability" \
    "databases and JSON-LD vocabularies. See .claude/skills/red-team/SKILL.md, \"Guard\"." >&2
  exit 2
}

project_dir=${CLAUDE_PROJECT_DIR:-.}
is_devstack_container() {
  case "$1" in edc_connector_devstack-*) return 0 ;; esac
  grep -qE "^  $1:" "$project_dir"/compose/*.yaml 2>/dev/null
}

# allowed <host> <path>
allowed() {
  local host path
  host=$(tr '[:upper:]' '[:lower:]' <<<"$1")
  path=$2
  case "$host" in
    *'$'*|*'{'*|*'%'*|'') return 0 ;;  # placeholder or no host: nothing to check
    localhost|*.localhost|host.docker.internal|'[::1]'|::1|0.0.0.0) return 0 ;;
    osv.dev|api.osv.dev|nvd.nist.gov|services.nvd.nist.gov|cwe.mitre.org) return 0 ;;
    # vocabularies: every management, DSP and DCP body names them as JSON-LD contexts or terms
    w3id.org|www.w3.org|w3.org|purl.org|xmlns.com|schema.org|www.opengis.net|publications.europa.eu|data.europa.eu|www.iana.org|spdx.org) return 0 ;;
    support.pcss.pl) case "$path" in /rest/api/2|/rest/api/2/*|/browse/*) return 0 ;; esac; return 1 ;;
    gitlab.pcss.pl) case "$path" in /api/v4/projects/1573/*|/api/v4/projects/1573) return 0 ;; esac; return 1 ;;
  esac
  if [[ $host =~ ^([0-9]+)\.([0-9]+)\.[0-9]+\.[0-9]+$ ]]; then
    local a=${BASH_REMATCH[1]} b=${BASH_REMATCH[2]}
    [ "$a" = 127 ] && return 0
    [ "$a" = 172 ] && [ "$b" -ge 16 ] && [ "$b" -le 31 ] && return 0  # docker bridge networks
    return 1
  fi
  [[ $host != *.* ]] && is_devstack_container "$host" && return 0
  return 1
}

# check <host[:port][/path]>
check() {
  local rest=$1 host path
  rest=${rest#*@}
  if [[ $rest =~ ^(\[[^]]*\]|[^/:?#]*)(:[0-9]*)?([/?#].*)?$ ]]; then
    host=${BASH_REMATCH[1]}
    path=${BASH_REMATCH[3]}
  else
    host=$rest path=
  fi
  allowed "$host" "$path" || block "$host$path is outside the allowed targets"
}

# 1. URLs with a scheme
while read -r url; do
  [ -n "$url" ] || continue
  case "$url" in [Ff][Ii][Ll][Ee]://*|[Jj][Aa][Rr]:*) continue ;; esac
  check "${url#*://}"
done < <(grep -oiE '[a-z][a-z0-9+.-]*://[^[:space:]"'"'"'`<>()|;,]+' <<<"$text")

# 2. shell commands
case "$tool" in Bash|PowerShell|mcp__*run_in_terminal*) ;; *) exit 0 ;; esac
command_word() { grep -qiE "(^|[[:space:];&|(\`'\"/])($1)([[:space:];&|)\`'\"]|$)" <<<"$text"; }

command_word 'kubectl|oc|helm|ansible|ansible-playbook|k9s|velero|ssh|scp|sftp|telnet|nmap|masscan|hping3' &&
  block "cluster, remote-shell and network-scanning tools are not allowed"
grep -qiE -- '--(resolve|connect-to|proxy|preproxy|socks[0-9a-z]*)([[:space:]=]|$)|(http|https|all)_proxy=' <<<"$text" &&
  block "proxy and DNS overrides are not allowed"

while read -r target; do
  [ -n "$target" ] && check "$target"
done < <(grep -oE '/dev/(tcp|udp)/[^/[:space:]]+' <<<"$text" | sed -E 's#/dev/(tcp|udp)/##')

# Schemeless targets such as "curl example.org/x" or "nc 10.0.0.5 80". Most dotted words in a
# command are file names or code (wsl.exe, json.load), so a dotted name is checked when it is the
# first argument of a network command or ends in a country code or a common generic domain.
net_words='curl|wget|http|https|xh|httpie|websocat|grpcurl|nc|ncat|netcat|socat|openssl|Invoke-WebRequest|Invoke-RestMethod|iwr|irm|Test-NetConnection'
not_domains='json|jsonld|yaml|yml|txt|md|sh|py|js|ts|tsx|java|kts|xml|pem|crt|key|csr|der|p12|jks|env|log|out|html|css|properties|conf|cfg|ini|toml|tpl|j2|sql|csv|gz|xz|tgz|zip|tar|jar|bin|ps1|lock|local|example|exe|dll|cmd|bat|pm|rs|so|mk|tf|ps|cs|rb|kt|cc|hh|db|id|in|is|at|to|by|do|no|ne|eq|lt|le|gt|ge'
generic_domains='com|org|net|edu|gov|mil|int|info|biz|dev|app|cloud|online|site|tech|xyz|pro|eus'

# host_domain <token>: the lower-case last label of a host-like token, if it may be a domain
host_domain() {
  [[ $1 =~ ^([a-zA-Z0-9-]+\.)+([a-zA-Z]{2,})(:[0-9]+)?(/.*)?$ ]] || return 1
  local d
  d=$(tr '[:upper:]' '[:lower:]' <<<"${BASH_REMATCH[2]}")
  [[ $d =~ ^($not_domains)$ ]] && return 1
  echo "$d"
}

if command_word "$net_words"; then
  while read -r token; do
    host_domain "$token" >/dev/null && check "$token"
  done < <(grep -oiE "(^|[[:space:];&|(\`'\"/])($net_words)([[:space:]]+-[^[:space:]]+)*[[:space:]]+[^-[:space:]][^[:space:]]*" <<<"$text" |
    sed -E 's/.*[[:space:]]//' | tr -d "\"'\`")

  while read -r token; do
    [ -n "$token" ] || continue
    case "$token" in *://*) continue ;; esac
    if [[ $token =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+ ]]; then
      check "$token"
    elif domain=$(host_domain "$token") && [[ $domain =~ ^($generic_domains|[a-z]{2})$ ]]; then
      check "$token"
    fi
  done < <(tr -s '[:space:]"'"'"'`=(),;|&<>' '\n' <<<"$text" | sed -E 's/^-+[a-zA-Z-]*//')
fi

exit 0

#!/bin/sh
# LXC 103 apps: ráno spustí workflow „Stránka party“ (pages.yml) přes GitHub API (workflow_dispatch).
# Stránku dál staví GitHub Actions, tady se nic nestaví. Spouští ho svedci-rano.timer.
# Proměnné z /etc/svedci-rano (root, 600, ne v gitu):
#   GITHUB_TOKEN  fine-grained PAT jen na Kooozel/svedci-hercika, Actions: Read and write
#   KUMA_URL      volitelně push URL z Uptime Kumy, ohlásí výsledek
set -u
API=https://api.github.com/repos/Kooozel/svedci-hercika/actions/workflows/pages.yml/dispatches

push() {
  [ -n "${KUMA_URL:-}" ] || return 0
  curl -fsS -m 10 -G "$KUMA_URL" --data-urlencode "status=$1" --data-urlencode "msg=$2" >/dev/null
}

# Token jde hlavičkou ze stdin, ať není vidět v seznamu procesů.
if printf 'Authorization: Bearer %s\n' "$GITHUB_TOKEN" | curl -fsS -m 30 --retry 3 --retry-all-errors \
     -X POST -H @- -H 'Accept: application/vnd.github+json' -H 'X-GitHub-Api-Version: 2022-11-28' \
     --data '{"ref":"main"}' "$API"; then
  push up "workflow spusten"
else
  push down "workflow_dispatch selhal"
  exit 1
fi

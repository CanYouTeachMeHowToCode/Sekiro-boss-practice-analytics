#!/usr/bin/env bash
# Updates the server to the latest commit of its branch and restarts what changed (deploy/README.md). It refuses
# while recordings wait or are being analysed, since a restart would start their analysis over.
#
#   deploy/deploy.sh            update and restart
#   deploy/deploy.sh --force    even with recordings in the queue
set -euo pipefail
cd "$(dirname "$0")/.."

# only on a server checkout: its .env names deploy/compose.server.yml (deploy/setup.sh)
if ! grep -q '^COMPOSE_FILE=.*deploy/compose.server.yml' .env 2>/dev/null; then
    echo "not a server checkout: .env has no COMPOSE_FILE with deploy/compose.server.yml (deploy/setup.sh)"
    exit 1
fi
force=false
[ "${1:-}" = "--force" ] && force=true

if [ -n "$(docker compose ps --status running -q postgres)" ]; then
    busy=$(echo "select count(*) from recordings where status in ('uploaded', 'checking', 'queued', 'processing');" \
        | docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAq' 2>/dev/null || true)
    if [ -n "$busy" ] && [ "$busy" != "0" ] && ! $force; then
        echo "$busy recording(s) waiting or being analysed: deploy later, or with --force"
        exit 1
    fi
fi

git pull --ff-only
docker compose up -d --build --remove-orphans
docker image prune -f >/dev/null

# Caddy reads deploy/Caddyfile through a single-file mount: on Linux, once git pull replaces the file, the running
# container keeps the old one, and compose does not recreate Caddy for it (2026-11-30: the companion app's endpoints stayed behind the
# password). So compare the file Caddy is running with the repository's, whoever pulled (also a pull by hand before
# this script, or an earlier deploy that stopped) and when Caddy is not running (no hash). When they differ, check the
# new file in a fresh container first, since a broken one would take the site down, then recreate Caddy; its
# certificate stays in its volume. No docker command here reads stdin, so the script also runs from `ssh ... bash -s`.
running=$(docker compose exec -T caddy sha256sum /etc/caddy/Caddyfile </dev/null 2>/dev/null | cut -d' ' -f1 || true)
if [ "$running" != "$(sha256sum deploy/Caddyfile | cut -d' ' -f1)" ]; then
    validate="caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile"
    if ! out=$(docker compose run -T --rm --no-deps caddy $validate </dev/null 2>&1); then
        echo "$out"
        echo "the new deploy/Caddyfile is not valid: Caddy keeps running the old one"
        exit 1
    fi
    docker compose up -d --force-recreate --no-deps caddy </dev/null
    echo "caddy: recreated with the new Caddyfile"
fi

# the backend applies the migrations on start
for i in $(seq 90); do
    if docker compose exec -T backend python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" 2>/dev/null; then
        break
    fi
    if [ "$i" = 90 ]; then
        echo "the backend did not come up: docker compose logs backend"
        exit 1
    fi
    sleep 2
done
echo "backend: up"

# the worker analyses only when it decodes video exactly as the research did (analysis/README.md)
docker compose exec -T worker python -m sekiro_analysis.decode
# the worker logs the pipeline it runs once it has loaded it, which can take longer than a few seconds (version 4
# took more than 5 s, 2026-11-20); wait up to a minute, and go on to the remaining checks either way
line=""
for i in $(seq 30); do
    line=$(docker compose logs worker 2>/dev/null | grep "pipeline:" | tail -1 || true)
    [ -n "$line" ] && break
    sleep 2
done
echo "${line:-the worker has not logged its pipeline within a minute: docker compose logs worker}"

# HTTPS through Caddy (the first start may still be getting the certificate)
site=$(grep '^SITE_ADDRESS=' .env | cut -d= -f2)
code=$(curl -s -o /dev/null -w '%{http_code}' "https://$site/" || true)
echo "https://$site/: $code (401 expected without the shared password)"
code=$(curl -s -o /dev/null -w '%{http_code}' "https://$site/api/companion/version" || true)
echo "https://$site/api/companion/version: $code (200 expected: the companion app's endpoints skip the password)"
git log --oneline -1

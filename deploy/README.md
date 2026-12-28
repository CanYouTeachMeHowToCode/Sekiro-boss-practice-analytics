# deploy: the private test server

The app on one x86_64 Linux server with Docker Compose, for the V4 M4 private test (plan, in Chinese: `plan_m4.md`).
`compose.server.yml` adds Caddy in front of `docker-compose.yml`: HTTPS with a certificate it gets by itself, and a
shared password for the whole site, so only invited testers reach the app. Nothing else is reachable from outside.

| File | Use |
|---|---|
| `compose.server.yml` | the server's additions to `docker-compose.yml` |
| `Caddyfile` | HTTPS, the shared password (not for the companion app's endpoints), the proxy to the frontend |
| `env.server.example` | the shape of the server's `.env` (`setup.sh` writes the real one) |
| `setup.sh` | once, on a fresh Ubuntu 24.04 server: Docker, the repository, `.env`, the daily backup |
| `deploy.sh` | every update: pull, build, restart, check |
| `backup.sh` | the daily database dump (cron), the last 7 kept |

Never commit the server's `.env`, its IP, the project ID or any password: the repository is public.

## 1. The server (Google Cloud)

With the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) logged in (`gcloud init`) on the project:

```bash
REGION=us-east1
ZONE=us-east1-b      # another zone of the region if this one has no capacity
gcloud services enable compute.googleapis.com
gcloud compute addresses create sekiro-test --region=$REGION
gcloud compute instances create sekiro-test --zone=$ZONE --machine-type=e2-standard-4 \
    --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
    --boot-disk-size=100GB --boot-disk-type=pd-balanced \
    --address=sekiro-test --tags=web
gcloud compute firewall-rules create sekiro-web --allow=tcp:80,tcp:443 --target-tags=web
```

SSH (port 22) is open through the default network's `default-allow-ssh` rule; `gcloud compute ssh` manages the keys.
Without a domain, the site's address is the static IP with dashes on sslip.io:

```bash
IP=$(gcloud compute addresses describe sekiro-test --region=$REGION --format='value(address)')
SITE_ADDRESS=${IP//./-}.sslip.io
```

## 2. Set up

```bash
gcloud compute scp deploy/setup.sh sekiro-test:~ --zone=$ZONE
gcloud compute ssh sekiro-test --zone=$ZONE --command "SITE_ADDRESS=$SITE_ADDRESS BRANCH=dev bash setup.sh"
```

`BRANCH` is the branch the server runs. The testers' user name is `tester`; the shared password is in
`/srv/sekiro/site-password.txt` on the server.

Upload the analysis data folder (`analysis/README.md`, about 820 MB since version 5) from the computer that has it:

```bash
gcloud compute scp --recurse <folder>/* sekiro-test:/srv/sekiro/analysis-data/ --zone=$ZONE
```

Upload the moveset's clips the same way (about 100 MB; game footage, so never in the repository or the image). The
folder holds one `<sha256>.mp4` per clip that `backend/seed/move_clips.json` lists, and `.env` names it in `MOVE_CLIPS`.
Each file's SHA-256 must equal its name: the backend finds a move's clip by the hash in the database, and a file that
is missing only means that move shows no clip.

```bash
gcloud compute ssh sekiro-test --zone=$ZONE --command "mkdir -p /srv/sekiro/move-clips"
gcloud compute scp <folder>/*.mp4 sekiro-test:/srv/sekiro/move-clips/ --zone=$ZONE
gcloud compute ssh sekiro-test --zone=$ZONE --command "cd /srv/sekiro/move-clips && for f in *.mp4; do [ \"\$(sha256sum \$f | cut -c1-64).mp4\" = \"\$f\" ] || echo BAD \$f; done"
```

## 3. Deploy and check

```bash
gcloud compute ssh sekiro-test --zone=$ZONE --command "/srv/sekiro/app/deploy/deploy.sh"
```

The first run builds every image (15–20 minutes). It ends with the worker's decode check, its `pipeline:` line
(`v2 on cpu` when it will analyse) and the site's HTTPS status (401 without the password). Before giving the address
to testers, also check by hand:

- an uploaded test recording gives exactly the research tools' report (`plan_m4.md`, step 1.6);
- an unrelated video is rejected;
- two accounts do not see each other's recordings;
- after `sudo reboot`, recordings, reports and clips are still there.

## Updates

```bash
gcloud compute ssh sekiro-test --zone=$ZONE --command "/srv/sekiro/app/deploy/deploy.sh"
```

It pulls the branch and rebuilds what changed: 2–3 minutes for code, 5–10 for the worker's dependencies, with
10–30 seconds of downtime. When the `Caddyfile` Caddy is running differs from the repository's (whoever pulled), it
checks the new one and recreates Caddy, since the running container would keep the old file; a file that does not
validate stops the deploy with the old one still running.
It ends by checking that `/` asks for the shared password (401) and `/api/companion/version` does not (200). It refuses while recordings wait or are being analysed (`--force` overrides). After a new
version of the analysis data, upload the folder again and run `docker compose restart worker` in `/srv/sekiro/app`.

## The companion app

The app's endpoints (`/api/companion/*`) skip the shared password in the `Caddyfile`: the app cannot send it, and they
have their own protection (uploading needs the app's token; creating or revoking a token needs a logged-in session).

The Companion App page's download button points to `COMPANION_DOWNLOAD_URL` in the server's `.env`, the exe of a
GitHub release (`companion/app/README.md`, Releasing). After changing it or `COMPANION_MIN_VERSION`, run
`docker compose up -d backend` in `/srv/sekiro/app`. Before sending the app to testers, check by hand: download it from
the site, connect it with a code from the Companion App page, play a fight, and see its report and the summary.

## Backups

`backup.sh` dumps the database every day at 08:15 UTC into `/srv/sekiro/backups` and keeps 7 dumps. Videos and clips
are not in it. To restore a dump into an empty database:

```bash
gunzip -c /srv/sekiro/backups/sekiro-<date>.sql.gz | docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

## Rollback

Back to the previous commit after a deploy that went wrong, without losing data. Rehearsed on 2026-12-26 (from
`072592c` back to `b329e58` and forward again, times below). Every command runs in `/srv/sekiro/app`; the database and
its user are `POSTGRES_DB` and `POSTGRES_USER` of the server's `.env` (`sekiro` for both by default).

**Before every deploy** that might need it, dump the database and note what it holds (`deploy.sh` does not dump):

```bash
docker compose exec -T postgres pg_dump -U sekiro sekiro | gzip > /srv/sekiro/backups/pre-deploy-$(date -u +%Y%m%dT%H%MZ).sql.gz
```

with the row counts and the latest `created_at` of `users`, `companion_tokens`, `companion_logs`, `recordings`,
`recording_failures`, `attempts`, `fights` and the `fight_*` tables, and the upload folder's file count, size and
newest file (`docker compose exec -T worker sh -c 'cd "$RECORDINGS_DIR" && find . -type f | wc -l && du -sb .'`).

**The rule.** The pre-deploy dump may replace the live database only when no user data was written since it: the
counts, latest times and upload folder above are unchanged (a new login session does not count; it only means logging
in again). Otherwise do not overwrite: restore the dump into a separate database and reconcile by hand. Never delete the
worker's data folder or uploaded files.

Restoring also puts the id sequences back to the dump's values, so the user and fight ids used after the dump are handed
out again, and uploads are stored by those ids (`fights/<user id>/`, `<fight id>-clips/`, `<fight id>-video-*`,
`companion-logs/<user id>/`). Before restoring, every file written after the dump must be gone with its data (as with a
test upload deleted afterwards) or moved out of the upload folder; otherwise a new upload could land in an old folder.

1. Check the dump restores, while the site is still up:

   ```bash
   docker compose exec -T postgres psql -U sekiro -d postgres -c "CREATE DATABASE sekiro_restore_check OWNER sekiro;"
   gunzip -c /srv/sekiro/backups/pre-deploy-<time>.sql.gz | docker compose exec -T postgres psql -U sekiro -d sekiro_restore_check -v ON_ERROR_STOP=1 -q -o /dev/null
   # compare its row counts with the ones noted, then
   docker compose exec -T postgres psql -U sekiro -d postgres -c "DROP DATABASE sekiro_restore_check;"
   ```

2. Stop writes once the queue is empty and no tester is uploading (`docker compose logs --since 10m frontend` shows
   who is on the site). The site is down from here:

   ```bash
   docker compose stop backend worker
   ```

3. Dump the live database too, and keep it until the owner decides:

   ```bash
   docker compose exec -T postgres pg_dump -U sekiro sekiro | gzip > /srv/sekiro/backups/pre-rollback-$(date -u +%Y%m%dT%H%MZ).sql.gz
   ```

4. Check the rule against the noted values (the upload folder with the worker stopped:
   `docker compose run --rm --no-deps -T worker sh -c '...'`). If it does not hold, start the backend and worker again
   and stop here.

5. Replace the database with the pre-deploy dump:

   ```bash
   docker compose exec -T postgres psql -U sekiro -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE sekiro WITH (FORCE);" -c "CREATE DATABASE sekiro OWNER sekiro;"
   gunzip -c /srv/sekiro/backups/pre-deploy-<time>.sql.gz | docker compose exec -T postgres psql -U sekiro -d sekiro -v ON_ERROR_STOP=1 -q -o /dev/null
   ```

   Restore the database before starting the old code: a dump taken before the deploy has the old code's schema, and the
   old code must never meet a newer one.

6. Back to the previous commit. `deploy.sh` cannot do it, since it pulls the branch, so by hand:

   ```bash
   git checkout --detach <previous commit>
   docker compose up -d --build --remove-orphans
   ```

   then the checks `deploy.sh` ends with: `/health` answers inside the backend, `docker compose exec -T worker python -m
   sekiro_analysis.decode`, the worker's `pipeline:` line, `/` gives 401 and `/api/companion/version` 200, and
   `docker compose exec -T backend alembic current` names the old head.

7. Check the data against the noted values (counts, every fight's failures and hits; every report opens). The site is up
   again on the old commit. Before the next `deploy.sh`, return to the branch: `git checkout dev`.

To go forward again: `git checkout dev && deploy/deploy.sh`.

The rehearsal of 2026-12-26 (UTC; a schema-compatible pair, so no migration either way; images already built):

| Step | Time | Took |
|---|---|---|
| 1. check the dump restores (site up) | 06:32:41–06:32:45 | 4 s |
| 2. stop backend and worker | 06:33:09–06:33:19 | 10 s |
| 3. pre-rollback dump | 06:33:19–06:33:21 | 2 s |
| 4. check the rule (by hand) | 06:33:21–06:33:43 | 22 s |
| 5. replace the database | 06:33:43–06:33:44 | 1 s |
| 6. old commit, rebuild, start (backend up 06:33:53), checks | 06:33:44–06:33:55 | 11 s |
| 7. check the data against the pre-deploy values | 06:34:08–06:34:16 | 8 s |
| forward again with `deploy.sh` | 06:34:38–06:34:59 | 21 s |

The site was down 44 s for the rollback (06:33:09–06:33:53) and at most 21 s going forward. Data after the rollback
equalled the pre-deploy values exactly (row counts, latest times, every fight's failures, occurrences and hits, the
upload folder, every report byte for byte), and after going forward equalled the first deploy's. A rollback that must
rebuild images or undo a migration takes longer: for a migration, the pre-deploy dump already holds the old schema, so
step 5 undoes it; do not run `alembic downgrade` on data written by the new version.

The `pre-deploy-*` and `pre-rollback-*` dumps are not rotated by `backup.sh`: delete them by hand, at the latest with
the rest at the end of the test.

## End of the test

Testers' recordings, the companion app's fight logs, the app logs testers sent (`companion_logs`, files under
`companion-logs/`) and every report are deleted when the test ends (`plan_m4.md`). If the server is not kept:

```bash
gcloud compute instances delete sekiro-test --zone=$ZONE
gcloud compute addresses delete sekiro-test --region=$REGION
gcloud compute firewall-rules delete sekiro-web
```

## Trying the server setup locally

Its own Compose project and ports, so the local stack and database are untouched. Caddy serves `localhost` with its
own local certificate (`curl -k`):

```bash
docker compose -p sekiro-deploy-check --env-file <env file> -f docker-compose.yml -f deploy/compose.server.yml up -d --build
```

with `HTTP_PORT` and `HTTPS_PORT` set to free ports and `SITE_ADDRESS=localhost` in the env file.

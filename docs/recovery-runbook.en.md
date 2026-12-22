# Recovery Runbook — maxzolotoy.com

**English** · [Русский](recovery-runbook.md)

Initial version: **2026-09-01**. Updated from GitHub and migration history: **2026-10-31**.

> **Historical operational record.** The translation preserves the original dated procedure. Later December work superseded the old Ubuntu version, direct root SSH, deployment transaction, backup layout and retention/timer commands. Do not execute those historical instructions against the current host. Use the current [infrastructure acceptance index](https://github.com/Officialsayp/personal-infra/blob/main/docs/runbooks/operational-acceptance.md) and [independent recovery rehearsal](https://github.com/Officialsayp/personal-infra/blob/main/docs/runbooks/independent-recovery-rehearsal.md) for active recovery.

> **State at the original update:** Nginx on Selectel VPS, Cloudflare as authoritative DNS. Caddy profile remains in Git for history/rollback. Production deploy `ac8a30af87caffb898b3f7c1425077d62be7ca46` passed GitHub Actions and origin smoke; this does **not** establish actual Nginx configuration paths, renewal method or last server-side backup contents. Verify via SSH before recovery. Treat September 1 values as historical until reverified.

> **Instruction precedence:** for the current system, use Nginx, deploy, release-lock, TLS and DNS sections; section 4 preserves Cloudflare/Caddy chronology and does not prescribe returning Caddy to production. Nginx fragments and checks: [deploy/nginx/README.md](../deploy/nginx/README.md).

This document is intended for recovery of maxzolotoy.com production after VPS loss, configuration damage, failed deployment or migration.

> Secrets are deliberately not stored here. S3 Access Key, S3 Secret Key, RESTIC_PASSWORD, private SSH keys and GitHub Secrets must be stored separately.

## 1. Architecture

```text
GitHub: Officialsayp/maxzolotoy-com
        │ push → main
        ▼
GitHub Actions
        │ SSH (deploy)
        ▼
Selectel VDS — 135.106.186.27
Ubuntu 24.04 LTS
        │
        ├─ Nginx (активный профиль)
        ├─ /var/www/maxzolotoy/releases/<commit>
        └─ /var/www/maxzolotoy/current -> active release
        │
        ▼
maxzolotoy.com
www.maxzolotoy.com
origin.maxzolotoy.com
```

Backup:

```text
Selectel VDS (Москва)
   ├─ /var/backups/maxzolotoy
   └─ restic (encrypted)
          ▼
Selectel S3 ru-1 (Санкт-Петербург)
bucket: maxzolotoy-backups-s3
```

Cloudflare is **DNS only**, without web proxy.

## 2. Main resources

- Production: `https://maxzolotoy.com`
- WWW: `https://www.maxzolotoy.com`
- Staging/origin: `https://origin.maxzolotoy.com`
- VPS IP: `135.106.186.27`
- Hostname: `maxzolotoy-origin`
- VPS: Moscow, Ubuntu 24.04 LTS, 1 vCPU, 1 GB RAM, 10 GB NVMe (historical)
- GitHub: `Officialsayp/maxzolotoy-com`
- Main branch: `main`
- Local repo on Mac: `~/maxzolotoy-card`
- S3 bucket: `maxzolotoy-backups-s3`
- S3 endpoint: `s3.ru-1.storage.selcloud.ru`
- S3 region: `ru-1`
- S3 service user: `maxzolotoy-backup`
- S3 role: `s3.bucket.user`

## 3. DNS

Web records:

```text
maxzolotoy.com         A  135.106.186.27  DNS only
www.maxzolotoy.com     A  135.106.186.27  DNS only
origin.maxzolotoy.com  A  135.106.186.27  DNS only
```

When restoring the web server, **do not change** Proton Mail records: MX, SPF, DKIM, DMARC, Proton verification. Do not remove Yandex verification either.

## 4. Cloudflare: previous configuration and migration to Selectel

This section records the pre-migration Cloudflare state, diagnostic changes for Russian networks and the transition to direct Selectel origin.

### 4.1. Cloudflare's role before migration

Cloudflare performed two functions:

```text
1. Authoritative DNS для maxzolotoy.com
2. Hosting/proxy production-сайта через Cloudflare Workers
```

Zone:

```text
maxzolotoy.com
```

Authoritative nameservers:

```text
celeste.ns.cloudflare.com
yew.ns.cloudflare.com
```

The zone was **not deleted** after migration. It still serves domain DNS, including Proton Mail.

### 4.2. Worker saypix

Production was hosted in Cloudflare Workers Static Assets.

```text
Worker: saypix
workers.dev: https://saypix.officialsayp.workers.dev
```

The path was:

```text
GitHub main
→ Cloudflare build
→ npm run build
→ dist/
→ Worker saypix / Workers Static Assets
→ Cloudflare edge
→ visitor
```

Main wrangler.jsonc:

```json
{
  "$schema": "node_modules/wrangler/config-schema.json",
  "name": "saypix",
  "compatibility_date": "2026-08-23",
  "workers_dev": true,
  "preview_urls": false,
  "assets": {
    "directory": "./dist"
  }
}
```

Apex was connected through **Custom Domain**:

```text
maxzolotoy.com → Worker saypix
```

Cloudflare DNS showed a locked record:

```text
Name: maxzolotoy.com
Type: Worker
Content: saypix
Proxy: Proxied
```

While Custom Domain was attached, the record could not be replaced with a normal A record.

### 4.3. WWW before migration

The technical record for www.maxzolotoy.com was:

```text
Type: A
Name: www
Content: 192.0.2.0
Proxy status: Proxied
TTL: Auto
```

192.0.2.0 was not the origin server. It was used with Cloudflare proxy and Redirect Rule.

Redirect Rule:

```text
www.maxzolotoy.com/* → https://maxzolotoy.com/<тот же path/query>
```

Path and query string were preserved. After Selectel migration this redirect is no longer needed: www reaches the Selectel web server (now Nginx), which redirects to apex.

### 4.4. Language logic tested on Cloudflare

Geo logic used/tested before migration:

```text
RU / BY / KZ → русская версия
прочие страны → английская версия
```

Because Cloudflare was unstable for Russian networks, forced RU/BY/KZ redirection was disabled.

Critical rule:

```text
/ru/ не должен принудительно переводиться на /en/
/en/ не должен принудительно переводиться на /ru/
```

After Selectel migration, geo-IP routing is unnecessary. Nginx now selects root language by the beginning of Accept-Language using deploy/nginx/http-maps.conf (ru → /ru/, otherwise /en/).

### 4.5. Why Cloudflare proxy was disabled

Failure reproduced specifically on the Russian ISP/DPI → Cloudflare path.

Observed:

```text
DNS/TCP/TLS/TTFB → быстрые
HTTP response → начинается нормально
после ~16–19 KB → передача зависает/обрывается
```

Example, approximately 105 KB file without VPN:

```text
Cloudflare:
HTTP 200
получено ~17–19 KB
15 s timeout
curl exit=28
```

The same file downloaded fully from direct Selectel:

```text
105216 bytes
примерно 0.16–0.23 s
HTTP 200
```

Cloudflare worked normally through European VPN routes. This justified removing Cloudflare from the web data path.

### 4.6. Frontend mitigation before final migration

- /ru/ and /en/ became usable without JavaScript;
- boot code reduced;
- curtain moved to a separate lazy-loaded module;
- alternate-language fragment loaded lazily;
- fingerprinted assets;
- shorter initial critical path;
- size budgets.

These remain useful but could not repair the systemic ISP → Cloudflare route.

### 4.7. Preparing direct origin

Staging before production cutover:

```text
origin.maxzolotoy.com
```

DNS:

```text
origin.maxzolotoy.com
A
135.106.186.27
DNS only
```

Cloudflare proxy was **not enabled** for origin.

Origin checks covered Caddy, TLS, HTTP/1.1 and HTTP/2, full HTML/assets downloads, large files, /ru/ and /en/, /_health, GitHub Actions deploy, atomic release switch and cache headers.

Origin intentionally receives:

```text
X-Robots-Tag: noindex, nofollow
```

### 4.8. Final cutover from Worker to Selectel

Historical order:

#### 4.8.1. Removed Worker Custom Domain

In Cloudflare:

```text
Workers & Pages
→ saypix
→ Domains
→ Custom Domains and Routes
→ maxzolotoy.com
→ Remove/Delete Custom Domain
```

Only this association was removed:

```text
maxzolotoy.com ↔ Worker saypix
```

Worker saypix and

```text
https://saypix.officialsayp.workers.dev
```

remained available as fallback. The locked Worker DNS record disappeared.

#### 4.8.2. Moved apex to Selectel

Created:

```text
Type: A
Name: @
Content: 135.106.186.27
Proxy status: DNS only
TTL: Auto
```

Result:

```text
maxzolotoy.com → 135.106.186.27 напрямую
```

#### 4.8.3. Moved WWW to Selectel

Old record:

```text
www
A
192.0.2.0
Proxied
```

Replaced with:

```text
www
A
135.106.186.27
DNS only
```

Initially Caddy redirected after migration; current production uses Nginx.

#### 4.8.4. Origin remained direct

```text
origin
A
135.106.186.27
DNS only
```

### 4.9. Cloudflare state

Cloudflare is **authoritative DNS only**.

Web DNS:

```text
maxzolotoy.com         A  135.106.186.27  DNS only
www.maxzolotoy.com     A  135.106.186.27  DNS only
origin.maxzolotoy.com  A  135.106.186.27  DNS only
```

Check authoritative DNS:

```bash
dig @celeste.ns.cloudflare.com +short maxzolotoy.com A
dig @celeste.ns.cloudflare.com +short www.maxzolotoy.com A
```

Check public resolver:

```bash
dig @1.1.1.1 +short maxzolotoy.com A
dig @1.1.1.1 +short www.maxzolotoy.com A
```

Expected:

```text
135.106.186.27
```

Check absence of proxy:

```bash
curl -I https://maxzolotoy.com/ru/ | grep -Ei 'server|cf-ray'
```

Expected:

```text
server: nginx (если заголовок Server публикуется)
```

No Cloudflare proxy indications (server: cloudflare, cf-ray). Do not rely only on Server: it can be hidden or overridden. Verify DNS-only and actual HTTPS response.

### 4.10. What not to re-enable

Without separate justification, **do not enable orange cloud / Proxied** for:

```text
maxzolotoy.com
www.maxzolotoy.com
origin.maxzolotoy.com
```

Otherwise traffic again traverses Cloudflare edge and the original Russian-network issue may return.

Do not reattach maxzolotoy.com as Worker Custom Domain, add Cloudflare Tunnel before Selectel, proxy origin.maxzolotoy.com or restore RU/BY/KZ geo-IP redirect without a distinct need.

### 4.11. Mail DNS is independent of web cutover

Do not touch:

```text
MX
SPF
DKIM
DMARC
protonmail-verification
Yandex verification
```

Migration did not require Proton Mail changes.

### 4.12. Emergency rollback to Worker

Emergency fallback only; may reproduce earlier Russian Cloudflare problems. Separate authorization required.

1. Check fallback Worker:

```text
https://saypix.officialsayp.workers.dev
```

2. In Workers & Pages → saypix → Domains add

```text
maxzolotoy.com
```

as Custom Domain.

3. If necessary restore old WWW:

```text
www  A  192.0.2.0  Proxied
```

4. Restore Redirect Rule:

```text
www → https://maxzolotoy.com
preserve path/query
```

5. Verify production:

```bash
curl -I https://maxzolotoy.com/ru/
```

Cloudflare rollback again permits headers:

```text
server: cloudflare
cf-ray: ...
```

6. After Selectel recovery restore DNS-only architecture.

## 5. SSH

**Historical SSH examples only. Direct root SSH has since been disabled.** Use verified owner console/maxim + sudo, not the old policy below.

Root from home Mac (historical):

```bash
ssh -i ~/.ssh/id_ed25519 root@135.106.186.27
```

Deploy user:

```bash
ssh -i ~/.ssh/maxzolotoy_github_actions \
  -o IdentitiesOnly=yes \
  deploy@135.106.186.27
```

Hardening path:

```text
/etc/ssh/sshd_config.d/00-maxzolotoy-hardening.conf
```

Former policy:

```text
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
PermitRootLogin prohibit-password
```

Checks:

```bash
sshd -t

sshd -T | grep -E \
'passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|permitrootlogin'
```

Former expected values:

```text
passwordauthentication no
kbdinteractiveauthentication no
pubkeyauthentication yes
permitrootlogin without-password
```

Reload (authorized only after syntax/alternative access validation):

```bash
systemctl reload ssh
```

## 6. UFW

Allowed:

```text
22/tcp
80/tcp
443/tcp
```

Check:

```bash
ufw status verbose
```

Expected: Status: active, default incoming deny.

## 7. Nginx — active web server

Git contains **fragments**, not the complete production host configuration:

```text
deploy/nginx/http-maps.conf  # включить один раз внутри http {}
deploy/nginx/site.conf       # внутри server {} для apex и origin
```

TLS certificates, renew hooks, listen, apex/www redirects and ACME webroot are managed separately. Their real paths and renewal method cannot be inferred from this repository alone. Verify actual configuration by SSH before intervention; nginx -T can include sensitive information, do not publish raw output:

```bash
sudo nginx -t
systemctl status nginx --no-pager
systemctl is-active caddy || true
ss -lntp | grep -E ':80|:443'
systemctl list-timers --all | grep -Ei 'certbot|acme|letsencrypt|certificate|nginx' || true
```

Before change/recovery, store actual host config and TLS material in protected storage. **Do not replace host config using only repository fragments**: TLS/listener/renewal are absent. For a new host prepare full config with existing certificate management; Run `nginx -t` before `systemctl reload nginx`. Start/reload only with valid config and certificates. Check /_health, both locales, HTTPS and X-Robots-Tag on origin.

Caddy in deploy/caddy/ is **historical/rollback reference**. Do not run `systemctl enable caddy` or apply old Caddy files to active Nginx without a separately approved migration plan.

## 8. Language routing

Root / selects by Accept-Language:

```text
ru* → /ru/
остальные → /en/
```

Explicit /ru/ and /en/ are not redirected.

RU verification:

```bash
curl -I \
  -H 'Accept-Language: ru-RU,ru;q=0.9,en;q=0.8' \
  https://maxzolotoy.com/
```

Expected:

```text
HTTP/2 302
location: /ru/
```

EN verification:

```bash
curl -I \
  -H 'Accept-Language: en-US,en;q=0.9,ru;q=0.8' \
  https://maxzolotoy.com/
```

Expected:

```text
HTTP/2 302
location: /en/
```

## 9. Cache-Control

For /assets/*:

```text
public, max-age=31536000, immutable
```

For HTML and mutable resources:

```text
public, max-age=0, must-revalidate
```

## 10. Origin / staging

Health:

```bash
curl -i https://origin.maxzolotoy.com/_health
```

Expected:

```text
HTTP/2 200

ok
```

Origin is excluded from indexing:

```bash
curl -I https://origin.maxzolotoy.com/ru/ | grep -i robots
```

Expected:

```text
x-robots-tag: noindex, nofollow
```

Production must be indexable:

```bash
curl -I https://maxzolotoy.com/ru/ | grep -i robots
```

Expected: empty output.

## 11. Releases

```text
/var/www/maxzolotoy/
├── releases/
└── current -> releases/<active-commit>
```

Active release:

```bash
readlink -f /var/www/maxzolotoy/current
```

List:

```bash
ls -lt /var/www/maxzolotoy/releases
```

## 12. GitHub Actions deploy

The original main workflow runs npm test and npm run check:nginx after installing Nginx/headers-more in CI, archives dist, sends via SSH, switches current under flock and checks origin. This verifies profile/origin responses, not complete server backup or certificate renewal. The verified-artifact transactional deployment later replaced this historical flow; see [direct-origin deployment](direct-origin-deployment.md).

Workflow:

```text
.github/workflows/deploy-direct-origin.yml
```

Repository variable:

```text
DIRECT_ORIGIN_DEPLOY_ENABLED=true
```

Environment:

```text
direct-origin
```

Environment secrets:

```text
VPS_HOST
VPS_USER
VPS_SSH_KEY
VPS_KNOWN_HOSTS
VPS_ORIGIN_HOST
```

Non-secret values:

```text
VPS_HOST=135.106.186.27
VPS_USER=deploy
VPS_ORIGIN_HOST=origin.maxzolotoy.com
```

Historical flow:

```text
push main
→ npm ci
→ npm test
→ npm run build
→ SCP dist
→ /var/www/maxzolotoy/releases/<GITHUB_SHA>
→ flock on releases/.deploy-maxzolotoy.lock
→ atomic current symlink switch
→ smoke test origin
```

Historical forced deployment (do not manufacture empty commits to bypass the current PR gates):

```bash
cd ~/maxzolotoy-card
git commit --allow-empty -m "Trigger direct origin deploy"
git push origin main
```

## 13. Rollback

List releases:

```bash
ls -lt /var/www/maxzolotoy/releases
```

Switch current **atomically, under the same lock as deploy/rotation**, using an identity with site directory permissions. Historical example; current transactional rollback-pending protocol takes precedence.

```bash
(
  set -eu
  base=/var/www/maxzolotoy
  previous="$base/releases/<PREVIOUS_COMMIT_SHA>"
  lock="$base/releases/.deploy-maxzolotoy.lock"
  test -d "$previous" || { echo "Previous release missing" >&2; exit 1; }
  test ! -L "$lock" || { echo "Refusing symlinked lock" >&2; exit 1; }
  exec 9>"$lock"
  flock -w 120 9
  ln -sfn "$previous" "$base/current.next"
  mv -Tf "$base/current.next" "$base/current"
  readlink -f "$base/current"
)  # Подоболочка завершится и освободит lock после переключения.
```

Run in a separate SSH session after checking PREVIOUS_COMMIT_SHA, target release and disk. Do not switch during cleanup or concurrent deployment or replace current outside the lock. Check origin/public URLs after switch; restore formerly active release under the same lock if needed.

Verify:

```bash
readlink -f /var/www/maxzolotoy/current
curl -I https://maxzolotoy.com/ru/
curl -I https://origin.maxzolotoy.com/ru/
```

## 14. Release rotation

Historical script:

```text
/usr/local/sbin/maxzolotoy-release-cleanup
```

Historical systemd:

```text
maxzolotoy-release-cleanup.service
maxzolotoy-release-cleanup.timer
```

Original policy: current + nine previous releases. Actual script/timer must be checked on VPS. Cleanup must take **the same** /var/www/maxzolotoy/releases/.deploy-maxzolotoy.lock and protect active release. Review implementation before manual run. Do not manually delete releases without approved retention/lock verification. The current shared prune timer supersedes these legacy names.

## 15. Automatic security updates

Check:

```bash
cat /etc/apt/apt.conf.d/20auto-upgrades

systemctl list-timers --all | grep -E 'apt-daily|apt-daily-upgrade'
```

Automatic reboot disabled at the historical observation.

Check whether reboot required:

```bash
if [ -f /var/run/reboot-required ]; then
  cat /var/run/reboot-required
else
  echo "Reboot not required"
fi
```

## 16. Local config backup

Historical directory:

```text
/var/backups/maxzolotoy
```

Script:

```text
/usr/local/sbin/maxzolotoy-config-backup
```

Systemd:

```text
maxzolotoy-config-backup.service
maxzolotoy-config-backup.timer
```

Retention: last 14 archives.

Check (historical layout):

```bash
ls -lh /var/backups/maxzolotoy

LATEST=$(ls -1t /var/backups/maxzolotoy/config-*.tar.gz | head -1)
tar -tzf "$LATEST" | head -50
```

September 2026 sample archive listed **Caddy**, SSH config, authorized_keys, UFW, unattended-upgrades, custom systemd units/scripts. **This does not prove current Nginx host config, TLS certs, keys and renewal are backed up.** Inspect actual script and latest archive before the next failure:

```bash
LATEST=$(ls -1t /var/backups/maxzolotoy/config-*.tar.gz | head -1)
tar -tzf "$LATEST" | grep -Ei '(^|/)(nginx|letsencrypt|certbot|acme|ssl|systemd)/' || true
```

If current files absent, revise manifest and test recovery separately. Private keys and Restic password must be stored separately with correct permissions; never add to Git. The new shared Recovery Set procedure supersedes this old layout.

Excluded:

```text
/root/.config/restic/maxzolotoy.env
```

## 17. Restic + S3

Credentials path:

```text
/root/.config/restic/maxzolotoy.env
```

Permissions:

```bash
chmod 600 /root/.config/restic/maxzolotoy.env
```

Variables:

```text
AWS_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY
AWS_DEFAULT_REGION=ru-1
RESTIC_REPOSITORY
RESTIC_PASSWORD
```

Repository (historical recorded endpoint; verify privately):

```text
s3:https://s3.ru-1.storage.selcloud.ru/maxzolotoy-backups-s3
```

Options:

```text
-o s3.bucket-lookup=dns
-o s3.region=ru-1
```

## 18. Off-site backup

Script:

```text
/usr/local/sbin/maxzolotoy-offsite-backup
```

Systemd:

```text
maxzolotoy-offsite-backup.service
maxzolotoy-offsite-backup.timer
```

**Historical retention proposal, not current authorization to prune:**

```text
--keep-daily 14
--keep-weekly 8
--keep-monthly 12
--prune
```

Check (only when separately authorized and not already running):

```bash
systemctl start maxzolotoy-offsite-backup.service
systemctl status maxzolotoy-offsite-backup.service --no-pager -l
```

For oneshot after execution, successful result is inactive (dead) and status=0/SUCCESS. Fresh timestamps and actual remote retrieval are required for current acceptance.

## 19. Restic integrity check

Script:

```text
/usr/local/sbin/maxzolotoy-restic-check
```

Systemd:

```text
maxzolotoy-restic-check.service
maxzolotoy-restic-check.timer
```

Check:

```bash
/usr/local/sbin/maxzolotoy-restic-check
```

Expected:

```text
no errors were found
```

## 20. Custom timers

```bash
systemctl list-timers --all | grep maxzolotoy
```

Historical expected timers, not a command to re-enable obsolete units:

```text
maxzolotoy-release-cleanup.timer
maxzolotoy-config-backup.timer
maxzolotoy-offsite-backup.timer
maxzolotoy-restic-check.timer
```

# Disaster Recovery

## 21. Complete VPS loss

> **Historical single-site procedure. Do not run these commands against the current host or blindly apply this old procedure on a replacement.** The later guarded dual-site infrastructure runbook is the current entry point. The original revision was oriented toward Nginx, not unchecked Caddy restore or changing production DNS before new origin testing. Real host config/TLS references require pre-incident inventory.

### 21.1. Create a new VPS

Original recommended baseline:

```text
Ubuntu 24.04 LTS
Москва
1 vCPU
1 GB RAM
10 GB NVMe
Public IPv4
```

Add the owner's public SSH key when creating the VPS.

### 21.2. Connect and update

Historical initial host bootstrap example (new isolated host only):

```bash
ssh -i ~/.ssh/id_ed25519 root@<NEW_IP>

apt update
apt full-upgrade -y
```

### 21.3. Install base components

```bash
apt install -y curl git ufw unattended-upgrades restic nginx libnginx-mod-http-headers-more-filter
```

Installed Nginx needs **actual host config** (listeners, certificates, HTTP→HTTPS, WWW→apex, ACME/renewal) from verified backup. deploy/nginx/http-maps.conf and site.conf are fragments only. Do not start Caddy as default recovery. Current dual-site bootstrap additionally accounts for the required Nginx modules and owners.

### 21.4. Firewall

```bash
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable
```

### 21.5. Deploy user

```bash
adduser --disabled-password --gecos "" deploy

install -d -m 0700 -o deploy -g deploy /home/deploy/.ssh
```

Restore **verified** GitHub Actions public key in:

```text
/home/deploy/.ssh/authorized_keys
```

Permissions:

```bash
chown deploy:deploy /home/deploy/.ssh/authorized_keys
chmod 600 /home/deploy/.ssh/authorized_keys
```

Web directories:

```bash
install -d -m 0755 -o deploy -g deploy /var/www/maxzolotoy
install -d -m 0755 -o deploy -g deploy /var/www/maxzolotoy/releases
```

### 21.6. Restore Restic credentials

```bash
install -d -m 0700 /root/.config/restic
nano /root/.config/restic/maxzolotoy.env
chmod 600 /root/.config/restic/maxzolotoy.env
```

Restore from password manager: S3 Access Key, S3 Secret Key, RESTIC_PASSWORD.

Non-secret values:

```text
AWS_DEFAULT_REGION='ru-1'
RESTIC_REPOSITORY='s3:https://s3.ru-1.storage.selcloud.ru/maxzolotoy-backups-s3'
```

Load:

```bash
set -a
source /root/.config/restic/maxzolotoy.env
set +a
```

Check:

```bash
restic \
  -o s3.bucket-lookup=dns \
  -o s3.region=ru-1 \
  snapshots
```

### 21.7. Restore config backup

Historical restore-latest example, superseded by exact snapshot and private selective staging in current DR runbook. Do not execute it for current recovery.

```bash
mkdir -p /tmp/maxzolotoy-restore

restic \
  -o s3.bucket-lookup=dns \
  -o s3.region=ru-1 \
  restore latest \
  --target /tmp/maxzolotoy-restore
```

Find archive:

```bash
find /tmp/maxzolotoy-restore -name 'config-*.tar.gz' -type f
```

Inspect selected archive:

```bash
RESTORED_ARCHIVE="<PATH_TO_CONFIG_ARCHIVE>"
tar -tzf "$RESTORED_ARCHIVE" | head -50
```

**Do not blindly extract old archive into /**: it may contain Caddy and omit current Nginx/TLS. Original proposal: extract into quarantine, compare contents with actual Nginx, selectively restore reviewed SSH/UFW/systemd/Nginx/TLS to original paths. The current strict selective tools must be used instead of the legacy unrestricted tar extraction below.

```bash
install -d -m 0700 /tmp/maxzolotoy-config-inspect
tar -xzf "$RESTORED_ARCHIVE" -C /tmp/maxzolotoy-config-inspect
find /tmp/maxzolotoy-config-inspect -maxdepth 4 -type f | sort
```

After selective recovery verify private-key permissions, actual host Nginx config and TLS renewal, then systemctl daemon-reload. If backup lacks current Nginx/TLS files, obtain them from separate protected source; do not reconstruct working HTTPS from Git fragments alone.

### 21.8. Verify config before reload

SSH:

```bash
sshd -t
```

Nginx after complete host config/certificates:

```bash
nginx -t
```

Check http-maps.conf included once in http {}, site.conf in correct content server {}, TLS/renewal and libnginx-mod-http-headers-more-filter. Do not start/reload if nginx -t fails.

Keep the current administrative session until a second SSH login is verified.

### 21.9. Start timers

Historical timer list: do not re-enable obsolete units. Use current verified units from infrastructure runbook.

```bash
systemctl enable --now nginx

systemctl enable --now maxzolotoy-config-backup.timer
systemctl enable --now maxzolotoy-release-cleanup.timer
systemctl enable --now maxzolotoy-offsite-backup.timer
systemctl enable --now maxzolotoy-restic-check.timer
```

### 21.10. Update GitHub for new IP

Environment: direct-origin. Change:

```text
VPS_HOST=<NEW_IP>
```

Get new host key:

```bash
ssh-keyscan -t ed25519 <NEW_IP>
```

**Verify fingerprint through trusted provider console/channel; do not trust unauthenticated ssh-keyscan alone.** Update:

```text
VPS_KNOWN_HOSTS
```

### 21.11. Prepare and verify new origin first

Before production release independently verify Nginx/TLS. If necessary, with separate authorization, first move only origin.maxzolotoy.com to new VPS:

```text
origin.maxzolotoy.com A <NEW_IP> DNS only
```

Verify authoritative DNS and path to **new** IP, not old host:

```bash
dig @1.1.1.1 +short origin.maxzolotoy.com A
curl --resolve origin.maxzolotoy.com:443:<NEW_IP> \
  -i https://origin.maxzolotoy.com/_health
```

HTTPS checks only after certificate restored/issued and successful nginx -t; **do not disable TLS validation with -k** to obtain a green response. Before production DNS change test new origin both locales, headers, noindex, redirects and TLS. If certificate missing, solve issuance/transfer first; ordering depends on actual ACME/renewal config, not fixed by repo.

### 21.12. GitHub deploy to new VPS

Confirm VPS_HOST and verified VPS_KNOWN_HOSTS point to new host; VPS_ORIGIN_HOST resolves to verified new origin. Otherwise workflow smoke could hit old VPS and give false confirmation.

Initiate authorized main deployment (e.g. new verified commit) and wait for successful verify, atomic switch and Smoke test direct origin. Confirm over SSH:

```bash
readlink -f /var/www/maxzolotoy/current
curl -i https://origin.maxzolotoy.com/_health
```

Confirm current points to expected SHA and public origin served by new VPS. Do not change apex/www until confirmed. First-install recovery now requires reviewed existing release/pointer and the current transaction's prerequisites.

### 21.13. Production only afterwards

Only after successful origin smoke:

```text
maxzolotoy.com     A <NEW_IP> DNS only
www.maxzolotoy.com A <NEW_IP> DNS only
```

Do not change Proton Mail DNS.

# 22. Final smoke test

```bash
curl -I https://maxzolotoy.com/ru/
curl -I https://maxzolotoy.com/en/
curl -I https://www.maxzolotoy.com/ru/
curl -i https://origin.maxzolotoy.com/_health
```

RU root routing:

```bash
curl -I \
  -H 'Accept-Language: ru-RU,ru;q=0.9,en;q=0.8' \
  https://maxzolotoy.com/
```

EN root routing:

```bash
curl -I \
  -H 'Accept-Language: en-US,en;q=0.9' \
  https://maxzolotoy.com/
```

Check absence of Cloudflare proxy:

```bash
curl -I https://maxzolotoy.com/ru/ | grep -Ei 'server|cf-ray'
```

Expected successful HTTPS from actual Nginx origin/production without cf-ray; Server is optional and may be hidden. Verify certificate/content, not header alone.

# 23. Emergency diagnostics

Site:

```bash
systemctl status nginx --no-pager
journalctl -u nginx -n 100 --no-pager
nginx -t
ss -lntp | grep -E ':80|:443'
ufw status verbose
```

DNS:

```bash
dig @1.1.1.1 +short maxzolotoy.com A
dig @1.1.1.1 +short origin.maxzolotoy.com A
```

Restic:

```bash
systemctl status maxzolotoy-offsite-backup.service --no-pager -l

journalctl \
  -u maxzolotoy-offsite-backup.service \
  -n 100 \
  --no-pager -l
```

# 24. Secrets outside VPS

Store separately:

```text
Selectel S3 Access Key
Selectel S3 Secret Key
RESTIC_PASSWORD
```

Also ensure independent protected private SSH key copies:

```text
~/.ssh/id_ed25519
~/.ssh/maxzolotoy_github_actions
```

Never commit private keys.

# 25. Monthly health check

Historical command list; check actual current units/paths against infrastructure runbook.

```bash
apt list --upgradable
ufw status verbose
systemctl --failed
systemctl list-timers --all | grep maxzolotoy
systemctl status nginx --no-pager
nginx -t
systemctl list-timers --all | grep -Ei 'certbot|acme|letsencrypt|certificate|nginx' || true
df -h
readlink -f /var/www/maxzolotoy/current
ls -lh /var/backups/maxzolotoy
```

Restic:

```bash
set -a
source /root/.config/restic/maxzolotoy.env
set +a

restic \
  -o s3.bucket-lookup=dns \
  -o s3.region=ru-1 \
  snapshots
```

Confirm latest Verify static site and Deploy direct origin GitHub Actions green.

# 26. Main disaster recovery rule

Do not switch production DNS immediately.

```text
1. Новый VPS
2. SSH + UFW + Nginx + проверенная TLS/renewal конфигурация
3. Restic restore
4. GitHub deploy
5. origin.maxzolotoy.com
6. Полный smoke-test
7. Только затем maxzolotoy.com + www
```

This lets you verify new infrastructure first and then safely switch production.

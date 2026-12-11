# План устойчивости российских сетей и прямого origin deployment

[English](ru-network-resilience.md) · **Русский**

> **ИСТОРИЧЕСКОЕ ИССЛЕДОВАНИЕ / ПЛАН МИГРАЦИИ.** Исходная диагностика Cloudflare Workers и предложение cutover на Caddy. Переход впоследствии завершён. На 2026-10-31 сайт обслуживается напрямую Selectel с Nginx-профилем [deploy/nginx/](../deploy/nginx/README.ru.md); Cloudflare только authoritative DNS. Текущие операции и recovery — в [recovery runbook](recovery-runbook.md). **Не** выполнять Caddy setup/cutover ниже на live Nginx. TLS/renewal требуют прямой проверки VPS.

## Область и диагностика

Production статический. **При исходном расследовании** путь запроса:

```text
GitHub main -> Cloudflare build -> dist/ -> Workers Static Assets -> Cloudflare proxy -> visitor
```

**После миграции:**

```text
GitHub main -> GitHub Actions -> Selectel releases/current -> Nginx -> visitor
Cloudflare -> DNS only (no web proxy)
```

Проверки repo/production не показывали медленный Worker, backend, DNS, TCP, TLS или генерацию HTML. Предоставленные замеры с российского IP изолировали сбой: HTTP/2 доставка прежнего app.js 21 742 байта останавливалась около 17–18 КБ и истекал timeout, HTTP/1.1 завершался. Cloudflare документировал throttling российских ISP после первых 16 КБ. Frontend может снизить вероятность/последствия, но не чинит ISP/Cloudflare путь.

Разделять:

- **Mitigation:** prerendered no-JS pages, очень маленький bootstrap, lazy curtain code/content, fingerprinted assets и immutable cache.
- **Окончательное сетевое решение:** web traffic напрямую VPS, DNS only в Cloudflare, после проверки unproxied origin из России и Европы.

## Baseline (commit 76aa624)

npm test и npm run build прошли до правок. Исходный request graph:

```text
/ru/ or /en/
├── /styles.css                     12,561 B
└── /app.js                         21,742 B
    ├── /render.js                   4,428 B
    │   └── /content.js              8,962 B
    └── /curtain-math.js               938 B
```

App.js 21,7 КБ, но static module graph требовал 36 070 байт JS при первом load. Assets имели stable names, production Cache-Control public, max-age=0, must-revalidate для HTML/CSS/JS.

Исходные размеры:

| Файл | Raw | Gzip | Brotli | Initial? |
|---|---:|---:|---:|---|
| `ru/index.html` | 14,536 B | 3,713 B | 3,010 B | да |
| `en/index.html` | 12,619 B | 3,248 B | 2,559 B | да |
| `styles.css` | 12,561 B | 3,647 B | 3,122 B | да |
| `app.js` | 21,742 B | 5,789 B | 5,004 B | да |
| `render.js` | 4,428 B | 1,360 B | 1,115 B | да, импорт |
| `content.js` | 8,962 B | 2,995 B | 2,427 B | да, импорт |
| `curtain-math.js` | 938 B | 399 B | 347 B | да, импорт |

Локализованный контент уже prerendered HTML. Дефект — весь enhancement code и второй язык оставались в initial JS dependency graph.

## Реализованная frontend architecture

```text
/ru/ or /en/
├── fingerprinted, minified base CSS
├── full localized HTML (usable without JavaScript)
└── tiny fingerprinted boot module
    └── only after pointerenter, focus, or pointerdown:
        ├── dynamic import: fingerprinted curtain module
        └── fetch: fingerprinted alternate-language HTML fragment
```

Import и fragment request параллельны. Bootstrap не блокирует обычную language-link navigation при недоступном enhancement. При сбое lazy-запроса /ru/ и /en/ обычные ссылки. При prefers-reduced-motion: reduce шторка не загружается, используется семантическая навигация.

Generated HTML сохраняет весь видимый текст, About/Stack/Projects/Contacts, anchors и project/contact links, настоящие /ru/ и /en/, canonical/hreflang/Open Graph/Twitter/JSON-LD.

Alternate fragment inert до вставки в существующий aria-hidden/inert layer. Сохранены 50% threshold, velocity-aware snap, Pointer Events, keyboard fallback, geometry sync, Safari workarounds и local language preference.

## Asset и cache policy

Build output минифицирован без минификации sources. CSS/bootstrap/curtain/fragments — content-fingerprinted.

Бюджеты исторического этапа scripts/check-sizes.mjs:

| Ресурс | Raw budget | Loading class |
|---|---:|---|
| RU HTML | 14 KiB | initial |
| EN HTML | 12 KiB | initial |
| CSS | 12 KiB | initial |
| bootstrap JS | 2 KiB | initial |
| curtain JS | 12 KiB | lazy |
| каждый language fragment | 8 KiB | lazy |

RU требует 14 KiB для UTF-8 и полного SEO/JSON-LD. Не удалять информацию ради произвольных 12 KiB, ослабляя no-JS и SEO.

Browser cache:

- /assets/*: public, max-age=31536000, immutable;
- HTML/stable names: public, max-age=0, must-revalidate.

Cloudflare Workers Static Assets позволяет переопределять default cache header generated _headers. Immutable безопасен только при fingerprinted всех /assets/.

## Canonical redirect policy

Историческая source of truth language aliases:

- / → /en/;
- /ru, /ru.html, /ru/index, /ru/index.html → /ru/;
- /en, /en.html, /en/index, /en/index.html → /en/.

Hosting нормализует только host/protocol: HTTP→HTTPS и www.maxzolotoy.com→maxzolotoy.com с URI. Не добавлять ещё dashboard rule для /, /ru, /en. Проверять, что старый Cloudflare root redirect disabled и не конфликтует с src/_redirects. Дополнительные redirect layers не решают ISP failure. Текущий root Accept-Language описан ниже.

## Direct-origin files

Первоначальный Caddy plan (история/reference-only):

- deploy/caddy/Caddyfile.origin для origin.maxzolotoy.com;
- deploy/caddy/Caddyfile.production для apex/www;
- deploy/caddy/site.caddy для shared behavior.

Оба: /var/www/maxzolotoy/current, HTTP/1.1 и HTTP/2 при диагностике, automatic HTTPS, canonical locale URLs/query, security/cache, /_health, скрытые _headers/_redirects, Zstandard/gzip. Origin дополнительно X-Robots-Tag: noindex, nofollow, чтобы не конкурировать с canonical pages.

## VPS provisioning (исторический Caddy plan — не исполнять на текущем Nginx)

Поддерживаемый Debian/Ubuntu, адаптировать package commands.

1. Создать non-root deploy с SSH key.
2. Проверить вторую key-authenticated SSH session, затем PermitRootLogin no, PasswordAuthentication no, KbdInteractiveAuthentication no.
3. Firewall только TCP 22,80,443. UDP443 не нужен при disabled HTTP/3.
4. Automatic security updates.
5. Caddy из официального repo.
6. Release dirs readable caddy:

```bash
   sudo install -d -o deploy -g caddy -m 0755 /var/www/maxzolotoy
   sudo install -d -o deploy -g caddy -m 0755 /var/www/maxzolotoy/releases
   ```

7. site.caddy и Caddyfile.origin в /etc/caddy, origin как /etc/caddy/Caddyfile.
8. Validate до reload:

```bash
   sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
   sudo systemctl reload caddy
   ```

Caddy читает /var/www, не home. Нет app secrets и Node production server. При key-only SSH/restricted firewall fail2ban опционален; пересмотреть при sustained authentication attacks.

## Staging DNS и GitHub Actions (исторические pre-cutover steps)

Перед apex:

```text
origin.maxzolotoy.com  A     <VPS IPv4>   DNS only
origin.maxzolotoy.com  AAAA  <VPS IPv6>   DNS only (only if IPv6 is configured)
```

Grey cloud DNS only, не orange. AAAA только если IPv6 firewall/routing/listener работает.

Environment direct-origin:

- VPS_HOST — SSH hostname/IP;
- VPS_USER — non-root deployment user;
- VPS_SSH_KEY — private deploy key;
- VPS_KNOWN_HOSTS — out-of-band verified host key;
- VPS_ORIGIN_HOST — origin.maxzolotoy.com.

DIRECT_ORIGIN_DEPLOY_ENABLED=true только после readiness VPS, DNS-only origin, TLS, permissions. Иначе verification без deployment, чтобы не нарушить прежний Cloudflare path.

Исторический deployment sequence:

```text
push main -> npm ci -> npm test -> build -> tar dist
          -> upload release -> extract to releases/<commit>
          -> atomic current symlink replacement -> remote smoke test
```

Секреты не хранятся в repo.

## Origin comparison test

Из российского и европейского IP/VPN. Повторить запросы, фиксировать полный byte count. Заменить asset paths текущими fingerprinted bootstrap/lazy curtain из npm run build.

```bash
curl --http1.1 -sS -o /dev/null -w 'code=%{http_code} bytes=%{size_download} ttfb=%{time_starttransfer} total=%{time_total}\n' https://maxzolotoy.com/ru/
curl --http2 -sS -o /dev/null -w 'code=%{http_code} bytes=%{size_download} ttfb=%{time_starttransfer} total=%{time_total}\n' https://maxzolotoy.com/ru/
curl --http1.1 -sS -o /dev/null -w 'code=%{http_code} bytes=%{size_download} ttfb=%{time_starttransfer} total=%{time_total}\n' https://origin.maxzolotoy.com/ru/
curl --http2 -sS -o /dev/null -w 'code=%{http_code} bytes=%{size_download} ttfb=%{time_starttransfer} total=%{time_total}\n' https://origin.maxzolotoy.com/ru/
node scripts/check-remote.mjs https://origin.maxzolotoy.com
```

Скачать все referenced /assets/* обоими protocols. Успех — ожидаемый размер без timeout в повторных runs. Стабильный DNS-only origin из России при зависающем proxied host подтверждает диагноз.

HTTP/3 можно временно выключить для сравнения, но сбой возникает и на HTTP/2. Не считать HTTP/3 единственной причиной или обещать исправление.

## Safe production cutover (завершено; только история)

После origin comparison:

1. Record/export DNS и redirect settings.
2. Verify MX/SPF/DKIM/DMARC/Proton verification, не менять.
3. Заранее уменьшить TTL только web A/AAAA/CNAME.
4. Deploy/test exact candidate на origin.maxzolotoy.com.
5. Установить/validate Caddyfile.production; не reload до готовности apex/www DNS для automatic HTTPS либо безопасно pre-stage certificates.
6. Только web records: apex A/AAAA→VPS DNS only; www→VPS/apex DNS only.
7. Reload Caddy, verify issuance, /ru/, /en/, /robots.txt, /sitemap.xml, assets, redirects, /_health.
8. Повторить HTTP/1.1, HTTP/2, browser из России/Европы.
9. Проверить Yandexbot/Googlebot и Webmaster/Search Console.
10. Оставить previous Workers deployment на период observation.

Первоначальный /→/en/ фиксированный. Current Nginx deploy/nginx/http-maps.conf выбирает /ru/ только если Accept-Language начинается с ru (региональные/quality формы); иначе /en/. Explicit /ru/ и /en/ не geo-forced. External GeoIP API не нужен.

## Rollback

Frontend:

1. Revert через Git и deploy last known-good commit.
2. Fingerprinted names исключают смешение старых/новых HTML/assets; atomic release исключает partial copy.

Direct origin (исторический план; действующий release-lock/transaction имеет приоритет):

1. Атомарно current на previous release.
2. Reload не нужен только при switch symlink.
3. node scripts/check-remote.mjs против origin.

DNS rollback (отдельное разрешение):

1. Восстановить сохранённые apex/www Cloudflare-proxied web records.
2. Не трогать Proton Mail.
3. Verify Workers, TLS, /ru/, /en/ до завершения.

DNS caches не гарантируют мгновенный rollback; поэтому снижается TTL и оба origins остаются healthy при observation.

## Оставшиеся внешние работы на момент исходного плана

Границы исходного плана, **не утверждение, что cutover ещё pending**. Live ops требуют host access для TLS/services/network.

Repo work сам не может provision/secure VPS, создать DNS-only origin, выпустить первый TLS до DNS, тестировать реальный российский ISP, проверять/удалять конфликтующие dashboard redirects, toggle HTTP/3 и безопасно провести final apex cutover без owner credentials. Эти шаги намеренно owner-controlled, граница mitigation и definitive network fix.

## Основные источники

- [Cloudflare: российские пользователи и throttling 16 KB](https://blog.cloudflare.com/russian-internet-users-are-unable-to-access-the-open-internet/)
- [Workers Static Assets: custom _headers](https://developers.cloudflare.com/workers/static-assets/headers/)
- [Caddy protocols h1/h2/h3](https://caddyserver.com/docs/caddyfile/options#protocols)
- [Caddy static file server](https://caddyserver.com/docs/caddyfile/directives/file_server)
- [Caddy redirect URI preservation](https://caddyserver.com/docs/caddyfile/directives/redir)

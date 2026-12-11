# Профиль статического сайта Nginx — production

[English](README.md) · **Русский**

> Русский перевод. Даты, технические контракты и исходные ограничения сохранены; для операций сверяйтесь с действующим оригиналом и runbook.

**Статус (2026-10-31):** Nginx — активный production-профиль Selectel VPS по истории завершённой миграции и deployment. Caddy неактивен, исторический/rollback-ориентир. Успешный GitHub Actions deploy и origin smoke подтверждают маршрут сайта, **не** инвентарь процессов хоста, TLS renewal, пути сертификатов/ключей или покрытие backup. Перед обслуживанием или DR проверьте SSH.

Общая политика соответствует проверенной конфигурации миграции 30 октября 2026 года. Сохраняет схему релизов: workflow загружает в `/var/www/maxzolotoy/releases/<commit>` и атомарно переключает current.

- Загружайте установленный headers-more module в основном контексте; Ubuntu предоставляет `libnginx-mod-http-headers-more-filter`.
- Подключайте `http-maps.conf` один раз в контексте `http {}`.
- Подключайте `site.conf` в content `server {}` для `maxzolotoy.com` и `origin.maxzolotoy.com` после `root /var/www/maxzolotoy/current;`.
- Origin получает `X-Robots-Tag: noindex, nofollow` из host map.
- Сохраняйте отдельно управляемые TLS-сертификаты, HTTP→HTTPS, www→apex, ACME webroot и TLS renewal. Эти два include не создают сертификаты и не меняют listeners.

`deploy/caddy/` остаётся rollback/reference. Установка профиля или переключение веб-сервера требует отдельного разрешения. Исторические Caddy-процедуры из исследования сетевой устойчивости не применяются к Nginx. Точка входа оператора — [Recovery Runbook](../../docs/recovery-runbook.md).

## Локальная проверка и CI

```sh
npm ci
npm test
npm run check:nginx
```

Последняя команда требует Nginx (`NGINX_BIN` задаёт бинарник). `NGINX_MIME_TYPES` переопределяет путь mime.types, `NGINX_HEADERS_MORE_MODULE` выбирает динамический модуль. Ubuntu CI устанавливает nginx и libnginx-mod-http-headers-more-filter.
Runner валидирует временный конфиг `nginx -t`, запускает собственный непривилегированный HTTP-сервер на свободном loopback-порту и выполняет существующий remote smoke плюс прямые проверки route/header/body: оба языка, aliases с query, выбор языка, HEAD, реальные assets, cache, own-ETag, Range/416, скрытые metadata и origin noindex. Gzip проверяется декомпрессией настоящего ответа; клиент, предлагающий только zstd, получает корректное identity-представление. Завершается только созданный процесс, временные файлы удаляются.

Тест не меняет и не перезагружает установленный Nginx, не обращается к публичным сайтам и не проверяет production TLS/DNS. Live acceptance миграции дополнительно использует матрицу HTTPS-ответов Caddy/Nginx и публичные HTTPS-проверки.

## Read-only production verification

На VPS **до** изменений:

```sh
sudo nginx -t
systemctl status nginx --no-pager
systemctl is-active caddy || true
ss -lntp | grep -E ':80|:443'
systemctl list-timers --all | grep -Ei 'certbot|acme|letsencrypt|certificate|nginx' || true
readlink -f /var/www/maxzolotoy/current
```

Проверяйте файлы и snippets через `nginx -T` только на доверенном VPS; вывод может содержать чувствительную конфигурацию, просматривайте локально. `http-maps.conf` один раз в http, `site.conf` в нужных content server. Репозиторий **не содержит** полный конфиг хоста/TLS renewal; не угадывайте пути и не reload непроверенный восстановленный конфиг.

Workflow удерживает общий lock `/var/www/maxzolotoy/releases/.deploy-maxzolotoy.lock` при извлечении и переключении current. Cleanup и ручной rollback обязаны брать тот же lock, чтобы не конфликтовать с deployment. Проверьте активные unit/script очистки на VPS; репозиторий не доказывает текущее содержимое.

## Защита CSS-layout от регрессий

Chromium/WebKit CI включает `scripts/check-stack-browser.mjs`, проверяющий оси About/Contacts относительно заголовков, Stack/Projects и размещение кода на узких ширинах (320/333/334px). `scripts/check-compact-density.mjs` добавляет Chromium-проверки тех же ограничений. Они независимы от профиля веб-сервера.

## Markdown-ресурсы

Сборка создаёт `/llms.txt`, `/ru/index.md`, `/en/index.md`. Canonical HTML и языковые редиректы без изменений. Точные Markdown locations в site.conf отражают Selectel-конфиг, проверенный по SSH 2026-12-09. Оба content hosts отдают UTF-8 `text/markdown` и HTTP Link canonical к соответствующему apex HTML, не к origin. Stable paths сохраняют revalidation; origin — noindex. Изолированный Nginx CI проверяет GET, HEAD, conditional GET (304), Range (206), invalid Range (416), content, MIME, canonical, security headers и неизменный HTML при `Accept: text/markdown`. Deploy smoke проверяет live Markdown/llms.txt. Markdown не canonical sitemap entries.

**Граница deployment:** загрузка релиза не устанавливает Nginx-конфиг. До публикации проверьте exact locations, UTF-8 MIME и локализованный canonical Link. Если их нет, уполномоченный администратор сохраняет backup, применяет проверенный scoped location к существующему content profile, запускает `nginx -t` и reload только при успехе. Сохраняйте TLS/listener/ACME.

Post-release acceptance (из независимой сети):

```sh
curl -fsSI https://maxzolotoy.com/llms.txt
curl -fsSI https://maxzolotoy.com/ru/index.md
curl -fsSI https://maxzolotoy.com/en/index.md
curl -fsS https://maxzolotoy.com/ru/ | grep -o 'rel="alternate" type="text/markdown"[^>]*'
```

Ожидается HTTP 200, text/plain для llms.txt, `text/markdown; charset=utf-8` для обоих Markdown; `Link: <https://maxzolotoy.com/ru/>; rel="canonical"` или EN URL. Проверьте содержание и discovery обоих HTML и origin с noindex. Контракт уже реализован по аудиту 2026-12-09; повторный reload только ради соответствия репозитория не нужен.

## E2 live security policy — 2026-12-10

На 2026-12-10 HTTPS apex и технический origin использовали strict CSP и начальный HSTS max-age=300. Отдельный HTTPS www redirect устанавливал HSTS max-age=300 через headers-more перед return 308. HTTP/ACME listeners без HSTS. includeSubDomains/preload не включены. На VPS проверенные директивы встроены в nginx.conf; профиль репозитория — эквивалентный несекретный reference, не полный installer хоста. Локальная HTTP-fixture проверяет HTTPS-profile directives без изменения production listeners.

Chrome/WebKit CSP lifecycle и negative inline-script controls прошли CI. Отдельная loopback TLS fixture — 29 проверок, scoped live rollout — 29 HTTP/TLS-проверок, включая redirect, Markdown Link, range и noindex. После reload дождитесь ожидаемых headers от нового worker перед acceptance/rollback; первый запрос может попасть на старый worker. При rollout это наблюдалось: timed rollback вернул прежний config, затем повтор с readiness прошёл. Текущий max-age намеренно наблюдательный. При будущем увеличении обновляйте профиль, тесты и проверенную политику хоста вместе.

**2026-12-12 МСК, этап HSTS 1:** все три HTTPS-имени Saypix теперь отправляют `max-age=604800` после успешного контролируемого продления production-сертификатов. Без `includeSubDomains` и `preload`. HTTP/ACME без изменений. Наблюдать семь дней перед следующим согласованным увеличением. Полностью автономная выдача остаётся отдельным будущим наблюдением. См. [индекс эксплуатационной приёмки](https://github.com/Officialsayp/zolotoy-dev-infra/blob/main/docs/runbooks/operational-acceptance.ru.md).

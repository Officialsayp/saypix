# Проверенное прямое развёртывание на origin

[English](direct-origin-deployment.md) · **Русский**

> Русский перевод. Даты, технические контракты и исходные ограничения сохранены; для операций сверяйтесь с действующим оригиналом и runbook.

Процедура заменяет историческое inline tar extraction в `.github/workflows/deploy-direct-origin.yml`. Она не устанавливает Nginx, не меняет DNS/TLS, не создаёт привилегированную учётную запись и не меняет retention.

Workflow собирает один раз в verify job, выполняет npm/static и изолированные Nginx-проверки на этом результате, проверяет tracked dist и упаковывает проверенные файлы. Manifest фиксирует commit, run, attempt и SHA-256 каждого файла. Deploy job скачивает точный immutable GitHub artifact ID этого job и проверяет SHA-256 архива, происхождение и manifest локально и на сервере. Retention артефакта — семь дней. SHA-256 доказывает целостность относительно доверенного результата CI, не криптографическую подпись или независимую аттестацию.

Четыре существующих обязательных check names не меняются. Только deploy job использует production concurrency group; запускается для разрешённых push в main, не PR или manual dispatch. Runner проверяет текущую вершину main непосредственно перед SSH; устаревший queued/retried job завершается отказом. Более новый merge возможен во время публикации: следующий сериализованный deploy должен пройти штатно. Не обходите контроль ручным запуском старых версий workflow.

SSH использует существующего непривилегированного deploy и pinned known_hosts со strict host-key checking. Ограниченный архив передаётся потоком без общего имени /tmp. Сервер проверяет архив, записывает закрытую временную папку на release filesystem и переименовывает в существующую SHA-схему. Существующий SHA не перезаписывается; только полностью совпадающее дерево можно использовать снова. Deploy не удаляет релизы.

Общий постоянный deployment lock удерживается с начала проверки релиза до конца локального TLS smoke/rollback. Это тот же inode, что у root-owned release-prune script. Current уже должен указывать на безопасный SHA-каталог: first-install recovery отдельна. Оба content hosts проверяются через loopback с настоящим TLS SNI и проверкой сертификата, включая bytes, assets, Markdown, headers, discovery, языковые редиректы и www redirect. Идентификатор релиза — current SHA pointer и точные bytes ответа; нового web endpoint или публичного internal manifest нет. Прежний релиз проверяется по собственным файлам, включая legacy без Markdown. Public smoke выполняется отдельно после фиксации локальной транзакции; внешний сетевой сбой не откатывает иначе проверенный локальный релиз.

## Прерывание и rollback

Перед переключением current транзакция создаёт видимый symlink rollback-pending на предыдущий релиз. Prune защищает цели site-level symlinks. SIGTERM, SIGINT, SIGHUP и локальный smoke failure запускают атомарное восстановление и проверку предыдущего релиза. Сбой rollback явно сообщается, marker сохраняется. SIGKILL, отключение питания или crash невозможно перехватить внутри процесса; marker блокирует последующий deployment и защищает rollback target от обычного prune. Это не гарантия zero downtime или crash-durable fsync при потере питания.

При наличии marker остановите публикацию. Под общим lock проверьте current, rollback-pending, записанный предыдущий релиз и фактические TLS responses, затем атомарно восстановите current при необходимости. Удалите только marker после подтверждения работоспособности выбранного релиза. Не удаляйте lock inode и релизы, не выводите успех из одного symlink. Используйте [recovery runbook](recovery-runbook.md) для разрешённого владельцем восстановления.

Активный root отдаёт только собственные fingerprinted assets. Клиенты со старым HTML могут запросить старый asset после switch. Транзакция сообщает пути прежних assets, отсутствующие в новом релизе; не ослабляет immutable caching и не копирует непроверенные старые assets. Cross-release asset-serving — отдельная задача с cache/routing tests.

## Проверка

Стандартные npm tests и изолированная transaction suite:

    npm ci
    npm test
    python3 -B scripts/test_release.py
    npm run check:nginx

Тесты используют временные папки, не production root, проверяют реальные filesystem operations и flock. Smoke failure injection не публикует дефектный сайт. Изолированные Nginx-тесты проверяют HTTP profile; production TLS и workflow/SSH integration требуют контролируемого реального deployment. Перед merge проверьте CI и текущий live release: merge в main может запустить production.

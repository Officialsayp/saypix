# Curtain V2 — перетаскивание с привязкой к указателю (реализовано)

[English](curtain-pointer-lock-v2.md) · **Русский**

> Русский перевод. Даты, технические контракты и исходные ограничения сохранены; для операций сверяйтесь с действующим оригиналом и runbook.

## Статус

- **Интегрировано в main:** PR [#36](https://github.com/Officialsayp/maxzolotoy-com/pull/36) влит 2026-10-29 (merge commit `143bd110a91ec80b44e985f78e302855e2c8bd23`). `codex/curtain-pointer-lock-v2` — исходная экспериментальная ветка, **не** prerequisite активного релиза.
- Production baseline при создании эксперимента: `fed7d9e4c23d6c4887e99072adf62d3c55604497`; исторические замеры ниже относятся к эксперименту и его продолжению.
- Реализация сохраняет оба слоя RU/EN, semantic links, scroll restoration, snap/fling, keyboard и reduced-motion.
- Физическая задержка Safari/trackpad pointer-to-display **не проверена** CI; синтетические DOM-замеры 0–0,75px нельзя интерпретировать как реальную задержку устройства.

## Подтверждённые причины в V1

1. Разделитель стартует с внутреннего края языкового элемента, хотя захват ближе к центру; начальное смещение 22–24 CSS-px сохраняется при drag.
2. Движение от 48 CSS-px запускает искусственную catch-up animation 1,6 CSS-px/ms. Разделитель может отставать на много кадров.
3. Обычные обновления запланированы через requestAnimationFrame, что добавляет scheduling latency. Эксперимент выставляет transform на каждом доставленном pointermove без layout reads внутри handler.
4. Нативный курсор может композититься вне браузера; физический zero-lag не имеет смысла как гарантия. Практический критерий — совпадение с последней доставленной координатой PointerEvent.

## V2

- `pointerProgress(clientX, stageLeft, stageWidth)` напрямую отображает событие на границу.
- Однопиксельный разделитель центрируется по hotspot события.
- Нет `INPUT_JUMP_PX`, `inputCatchUp`, spring и анимации движения input.
- Используется фактическое начало viewport `#site-shell`.
- Плавающий language badge независимо удерживается в viewport.
- Исходный post-release easing сохранён; при drag не применяется.
- Нет новых runtime libraries.

## Автоматические измерения (2026-10-29)

Workflow: Experimental V2 pointer-locked curtain.

- `npm test`: зелёный, включая размеры, SEO, accessibility invariants и deployment policy.
- Chromium: 375, 560, 768, 1024, 1512, 1920 CSS-px, RU → EN и EN → RU: максимальная ошибка DOM-position 0 CSS-px в восьми точках каждого drag.
- WebKit: те же случаи, максимум 0,75 CSS-px.
- Все переходы завершились на корректных страницах. Strict Compact B RU/EN geometry + dragging также прошли Chromium.
- Тесты **не** измеряют физическую задержку mouse-to-display и не гарантируют 120Hz на MacBook владельца.

## Жизненный цикл отмены и индикация языка

Исчезновение подсказки ТЯНУТЬ / DRAG воспроизведено в Chromium и WebKit: `showCurtain()` постоянно добавлял `has-used-curtain` при первом горизонтальном preview, отмена очищала только временные классы шторки. После возврата подсказка оставалась с `opacity: 0`.

- Теперь подсказка следует `is-curtain-moving`: исчезает при жесте и settling, возвращается при cancellation cleanup. Успешная навигация скрывает её до загрузки целевого документа с собственной локализованной подсказкой. При ширине <=1450px статический chevron внутрь под целевым language control заменяет текст. Тот же cancellation lifecycle, декоративный, не перехватывает clicks.
- Заливка текущего языка использует статический `aria-current="page"`: выбранный RU/EN сразу спокойно серый даже без JS. Другой сохраняет тёмный фон и тонкий outline. Preview не меняет current document.
- Release с пустым `getCoalescedEvents()` теперь добавляет собственный sample. Пауза перед release обнуляет устаревшую fling velocity, поэтому неподвижный release ниже midpoint возвращает исходный язык.
- Cancellation подавляет trailing pointer click. WebKit может доставить его исходной языковой ссылке после capture loss и release в другом месте. Guard действует до click или следующего primary pointerdown; keyboard activation сразу доступна.

`scripts/check-curtain-lifecycle.mjs` работает в обычных Chromium/WebKit CI: оба языка на 375/1512/1920px, повторные return-to-origin, release ниже threshold после паузы, отмена до/во время/после threshold, native capture loss с delayed release, вертикальное прерывание, resize, успешный переход и последующий fast fling. Также обычный click, keyboard после cancellation, reduced motion, no-JS links, focus и current-language fill на desktop/mobile.

`pointercancel` проверяется полными синтетическими touch sessions, потому что Playwright не имеет cross-browser native cancellation command. Fast fling — синтетическая 32ms touch sequence, чтобы задержка CI-команд не превращала его в release после паузы. Capture loss, snap-back, обычные успешные mouse drags, releases и clicks используют browser input. Реальные touch cancellation и физическая задержка cursor-to-display требуют теста владельца.

Pointer-lock regression теперь измеряет 24 быстрых разворота **внутри того же pointermove dispatch**, после listener приложения, на каждой ширине и языке. Это выявляет deferred rAF/catch-up loop, даже если линия догонит курсор до более позднего snapshot. Input-position/rendering path не меняется: нет нового smoothing, scheduling или layout reads при движении.

### Дополнительная проверка macOS (2026-10-29)

- npm test прошёл; generated output перегенерирован, бюджеты без изменений.
- Chromium/WebKit: все описанные lifecycle/current-language checks, включая native capture loss с release и повторный input.
- Pointer lock 375/560/768/1024/1512/1920px в обе стороны: максимум 0px Chromium и 0,75px WebKit; все 288 samples быстрых разворотов на движок совпали синхронно с 0px.
- Strict bilingual geometry и curtain: Chromium, все заданные ширины (320–1920px).
- Scroll restoration: все 12 bidirectional desktop/mobile cases в каждом движке. Индикация RU/EN, hover и pressed также визуально проверены на локальных browser captures.
- Нет заявления о физической display latency; дальнейшие изменения input/rendering не обоснованы замерами. Safari/trackpad владельца остаётся release gate.

## Приёмка на настоящем Mac

1. Checkout текущего main (эксперимент влит). `npm ci && npm run preview`; открыть `http://127.0.0.1:4173/ru/` в Safari.
2. Сравнить **на том же физическом Mac** с production в отдельных вкладках:
   - drag EN ← на RU-странице; RU → на EN;
   - начать из центра/внутреннего/наружного края language button;
   - плавно, затем быстрые скачки 400–800 px и резкие развороты;
   - full-screen Safari, половина экрана рядом, resized windows, вертикальная прокрутка;
   - обычный scaling и нормальный масштаб системы владельца.
3. Первый drag после cold load (без hover), затем повторные warm drags.
4. Trackpad и физическая мышь, если есть; разделитель не должен зависать после release.
5. Сравнить 60Hz/120Hz, если доступны.
6. Локализованный контент неподвижен при пересечении края шторки, особенно абзацы и project bullets.
7. Только keyboard language change, Escape/gesture cancellation где применимо, reduced motion, mobile portrait/landscape, zoom/resize.

## Метрики и оговорки

- При captured pointer events центр линии отклоняется <=1 CSS-px от `clientX` внутри viewport; edge clamping около 0/W допустим.
- Нет намеренного easing, catch-up frames или positional lag при удерживаемом drag.
- Нет новых видимых tears/frame stalls относительно production baseline.
- Нет ошибок, лишних event listeners, сломанного scroll restoration или изменившегося RU/EN layout.
- Физическая pointer-to-light latency не может быть нулевой из-за устройства и display pipeline.

## Следующие улучшения только по данным реального устройства

1. Если задержан первый drag, раньше prefetch fragment/module шторки и pre-measure geometry. Оценить initial payload/Lighthouse до принятия.
2. Если быстрые движения показывают frame pacing issues, профиль записей performance: main-thread, compositor rasterization и дорогие `syncNavigation` при пересечении языковой границы.
3. Сравнить immediate transform с one-rAF-per-refresh при контролируемом high-frequency input; оставить лучшее воспринимаемое tracking **на реальном Mac**.
4. Не зависеть от `pointerrawupdate` в Safari: поддержка ограничена; допустим опциональный Chromium benchmark, но не Safari requirement.

## История релиза и будущие изменения

Эксперимент reviewed/merged как PR #36 2026-10-29. Будущие изменения input, timing, visual geometry проходят обычный PR workflow: воспроизведение на реальном оборудовании при проблеме latency, постоянные Chromium/WebKit regression checks, review, merge, atomic deploy, production smoke. Не развёртывать историческую экспериментальную ветку как более новый main.

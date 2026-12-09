import { siteContent, contactLinks } from './content.js';

const TECH_ICON_IDS = Object.freeze({
  Go: 'go',
  PostgreSQL: 'postgresql',
  Docker: 'docker',
  Git: 'git',
  Kafka: 'kafka',
  gRPC: 'grpc',
  Redis: 'redis',
  'REST API': 'rest-api',
  Grafana: 'grafana',
  Nginx: 'nginx',
  'GitHub Actions': 'github-actions',
  'Linux / systemd': 'linux-systemd',
  Caddy: 'caddy',
});

function renderTechChip(name, techIconsPath) {
  const iconId = TECH_ICON_IDS[name];
  if (!iconId) throw new Error(`Missing technology icon: ${name}`);
  return `<span class="chip"><svg class="chip__icon" viewBox="0 0 24 24" aria-hidden="true"><use href="${techIconsPath}#tech-${iconId}"></use></svg>${name}</span>`;
}

const CONTACT_ICON_IDS = Object.freeze({
  email: 'email',
  telegram: 'telegram',
  github: 'github',
});

function renderContactLink(kind, label, href, iconsPath) {
  const iconId = CONTACT_ICON_IDS[kind];
  if (!iconId) throw new Error(`Missing contact icon: ${kind}`);

  const content = `
    <svg class="contact-link__icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <use href="${iconsPath}#contact-${iconId}"></use>
    </svg>
    <span class="contact-link__label">${label}</span>
  `;

  if (!href) {
    return `<span class="button button--ghost contact-link" aria-disabled="true">${content}</span>`;
  }

  const external = href.startsWith('http');
  return `<a class="button button--ghost contact-link" href="${href}"${external ? ' target="_blank" rel="noreferrer"' : ''}>${content}</a>`;
}


function renderHeroTitle(title) {
  const [firstName, ...lastNameParts] = title.trim().split(/\s+/);
  const lastName = lastNameParts.join(' ');
  return `<span>${firstName}</span>${lastName ? `<span>${lastName}</span>` : ''}`;
}

export function renderNavigation(lang) {
  const c = siteContent[lang];
  if (!c) throw new Error(`Unsupported language: ${lang}`);

  const alternateLang = lang === 'ru' ? 'en' : 'ru';
  const alternateNav = siteContent[alternateLang].nav;

  return `<nav class="nav" aria-label="${lang === 'ru' ? 'Основная навигация' : 'Main navigation'}">${c.nav
    .map(([label, id], index) => {
      const [alternateLabel, alternateId] = alternateNav[index] || [];
      if (alternateId !== id) throw new Error(`Navigation mismatch: ${id}`);
      const ruLabel = lang === 'ru' ? label : alternateLabel;
      const enLabel = lang === 'en' ? label : alternateLabel;
      return `<a href="#${id}-${lang}" data-ru="${ruLabel}" data-en="${enLabel}">${label}</a>`;
    })
    .join('')}</nav>`;
}

export function renderPage(lang, { techIconsPath } = {}) {
  const c = siteContent[lang];
  if (!c) throw new Error(`Unsupported language: ${lang}`);
  if (!techIconsPath) throw new Error('Technology icon sprite path is required');

  const projects = c.projects.cards.map(card => `
    <article class="project-card">
      <div class="project-card__content">
        <h3>${card.name}</h3>
        <p>${card.description}</p>
        <ul class="project-card__highlights">
          ${card.highlights.map(highlight => `<li>${highlight}</li>`).join('')}
        </ul>
        <div class="project-card__tags">${card.tags.map(tag => `<span class="project-card__tag">${tag}</span>`).join('')}</div>
      </div>
      <div class="project-card__meta">
        <span class="project-card__status">${card.status}</span>
        <a class="project-card__link" href="${card.url}" target="_blank" rel="noreferrer">${card.linkLabel}<span aria-hidden="true"> ↗</span></a>
        ${card.codeRepository ? `<a class="project-card__link" href="${card.codeRepository}" target="_blank" rel="noreferrer">${card.codeLinkLabel}<span aria-hidden="true"> ↗</span></a>` : ''}
      </div>
    </article>`).join('');

  return `
    <div class="page" lang="${lang}">
      <main id="main-${lang}">
        <section class="hero" id="top-${lang}">
          <div class="container hero__grid">
            <div class="hero__content">
              ${c.hero.eyebrow ? `<div class="eyebrow">${c.hero.eyebrow}</div>` : ''}
              <h1>${renderHeroTitle(c.hero.title)}</h1>
              <p class="hero__lead">${c.hero.lead}</p>
              <div class="hero__actions">
                <a class="button button--primary" href="#projects-${lang}">${c.hero.primary}</a>
                <a class="button button--ghost" href="#contacts-${lang}">${c.hero.secondary}</a>
              </div>
            </div>
            <div class="hero__visual">
              <div class="hero__visual-code">
                <button class="code-copy" type="button" data-copy-code aria-label="${lang === 'ru' ? 'Скопировать код' : 'Copy code'}">
                  <span class="code-copy__icons" aria-hidden="true">
                    <svg class="code-copy__icon code-copy__icon--copy" viewBox="0 0 24 24">
                      <rect x="8" y="8" width="14" height="14" rx="2"></rect>
                      <path d="M16 8V4a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h4"></path>
                    </svg>
                    <svg class="code-copy__icon code-copy__icon--check" viewBox="0 0 24 24">
                      <path d="M5 12.5l4.5 4.5L19 7"></path>
                    </svg>
                  </span>
                  <span class="code-copy__tooltip" aria-hidden="true">Copied!</span>
                </button>
                <span class="visually-hidden" data-copy-status role="status" aria-live="polite" aria-atomic="true"></span>
                <div class="hero__visual-code-content" data-copy-source><strong>package</strong> main<br><br><strong>func</strong> main() {<br>&nbsp;&nbsp;profile := []byte{<br>&nbsp;&nbsp;&nbsp;&nbsp;0x6d, 0x61, 0x78, 0x7a, 0x6f, 0x6c,<br>&nbsp;&nbsp;&nbsp;&nbsp;0x6f, 0x74, 0x6f, 0x79, 0x2e, 0x63,<br>&nbsp;&nbsp;&nbsp;&nbsp;0x6f, 0x6d, 0x20, 0x2d, 0x20, 0x67,<br>&nbsp;&nbsp;&nbsp;&nbsp;0x6f, 0x20, 0x62, 0x61, 0x63, 0x6b,<br>&nbsp;&nbsp;&nbsp;&nbsp;0x65, 0x6e, 0x64, 0x20, 0x65, 0x6e,<br>&nbsp;&nbsp;&nbsp;&nbsp;0x67, 0x69, 0x6e, 0x65, 0x65, 0x72,<br>&nbsp;&nbsp;}<br><br>&nbsp;&nbsp;println(string(profile))<br>}</div>
              </div>
            </div>
          </div>
        </section>

        <section class="section" id="about-${lang}">
          <div class="container">
            <div class="section__head"><div class="kicker">${c.about.kicker}</div><h2>${c.about.title}</h2></div>
            <div class="section__body">${(Array.isArray(c.about.body) ? c.about.body : [c.about.body]).map(paragraph => `<p>${paragraph}</p>`).join('')}</div>
          </div>
        </section>

        <section class="section" id="stack-${lang}">
          <div class="container">
            <div class="section__head"><div class="kicker">${c.stack.kicker}</div><h2>${c.stack.title}</h2></div>
            <div class="stack-list">
              ${c.stack.groups.map(group => `
                <div class="stack-group">
                  <div class="stack-group__content">
                    <h3>${group.title}</h3>
                    <div class="chips">${group.items.map(item => renderTechChip(item, techIconsPath)).join('')}</div>
                  </div>
                </div>`).join('')}
            </div>
          </div>
        </section>

        <section class="section" id="projects-${lang}">
          <div class="container">
            <div class="section__head"><div class="kicker">${c.projects.kicker}</div><h2>${c.projects.title}</h2></div>
            <div class="project-list">${projects}</div>
          </div>
        </section>

        <section class="section" id="contacts-${lang}">
          <div class="container">
            <div class="section__head"><div class="kicker">${c.contacts.kicker}</div><h2>${c.contacts.title}</h2></div>
            <div class="contacts__links">
              ${renderContactLink('email', c.contacts.email, contactLinks.email ? `mailto:${contactLinks.email}` : '', techIconsPath)}
              ${renderContactLink('telegram', c.contacts.telegram, contactLinks.telegram, techIconsPath)}
              ${renderContactLink('github', c.contacts.github, contactLinks.github, techIconsPath)}
            </div>
            <div class="contacts__links">
              <a rel="privacy-policy" href="/privacy.html#${lang}">${lang === 'ru' ? 'Политика конфиденциальности' : 'Privacy policy'}</a>
            </div>
          </div>
        </section>
      </main>
    </div>`;
}

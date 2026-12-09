import { siteContent, contactLinks } from './content.js';

const SITE_URL = 'https://maxzolotoy.com';

function mdText(value) { return String(value).replace(/[\\`*_[\]<>]/g, '\\$&').replace(/\r?\n/g, ' '); }

function mdLink(label,url){return `[${mdText(label)}](${url})`;}

export function renderMarkdown(lang){
  const c=siteContent[lang];
  if(!c)throw new Error(`Unsupported Markdown language: ${lang}`);
  const ru=lang==='ru';
  const lines=[
    `# ${mdText(c.hero.title)}`,'',`> ${mdText(c.hero.lead)}`,'',
    `${ru?'Оригинал страницы':'Canonical HTML'}: ${mdLink(`${SITE_URL}/${lang}/`,`${SITE_URL}/${lang}/`)}`,'',
    `## ${mdText(c.about.title)}`,'',
    ...c.about.body.flatMap(p=>[mdText(p),'']),
    `## ${mdText(c.stack.title)}`,'',
  ];
  for(const group of c.stack.groups)lines.push(`### ${mdText(group.title)}`,'',...group.items.map(item=>`- ${mdText(item)}`),'');
  lines.push(`## ${mdText(c.projects.title)}`,'');
  for(const project of c.projects.cards){
    lines.push(`### ${mdText(project.name)}`,'',mdText(project.description),'',
      `${ru?'Статус':'Status'}: ${mdText(project.status)}`,'',
      ...project.highlights.map(item=>`- ${mdText(item)}`),'',
      `${ru?'Технологии':'Technologies'}: ${project.tags.map(mdText).join(', ')}`,'',
      `- ${mdLink(project.linkLabel,project.url)}`);
    if(project.codeRepository)lines.push(`- ${mdLink(project.codeLinkLabel,project.codeRepository)}`);
    lines.push('');
  }
  lines.push(`## ${mdText(c.contacts.title)}`,'');
  if(contactLinks.email)lines.push(`- ${mdLink(c.contacts.email,`mailto:${contactLinks.email}`)}`);
  if(contactLinks.telegram)lines.push(`- ${mdLink(c.contacts.telegram,contactLinks.telegram)}`);
  if(contactLinks.github)lines.push(`- ${mdLink(c.contacts.github,contactLinks.github)}`);
  lines.push(`- ${mdLink(ru?'Политика конфиденциальности':'Privacy policy',`${SITE_URL}/privacy.html#${lang}`)}`,'');
  return lines.join('\n');
}

export function renderLlmsTxt(){
  return [
    '# Maxim Zolotoy — maxzolotoy.com','',
    '> Bilingual personal portfolio of Maxim Zolotoy (Максим Золотой), focused on Go backend engineering, technology and personal software projects.','',
    'The Russian and English pages describe the same profile. Choose one language; the HTML pages are the canonical sources. The Markdown files contain the corresponding public portfolio content, including project statuses.','',
    '## Portfolio','',
    `- [English portfolio (Markdown)](${SITE_URL}/en/index.md): Profile, technology stack, projects and contacts.`,
    `- [Русское портфолио (Markdown)](${SITE_URL}/ru/index.md): Об авторе, технологии, проекты и контакты.`,
    `- [English portfolio (HTML)](${SITE_URL}/en/): Canonical English page.`,
    `- [Русское портфолио (HTML)](${SITE_URL}/ru/): Каноническая русская страница.`,'',
    '## Projects','',
    ...siteContent.en.projects.cards.map(p=>`- ${mdLink(p.name,p.url)}: ${p.description}`),
    ...siteContent.en.projects.cards.filter(p=>p.codeRepository).map(p=>`- ${mdLink(`${p.name} source repository`,p.codeRepository)}`),'',
    '## Other resources','',
    `- [GitHub profile](${contactLinks.github}): Public repositories and profile.`,
    `- [Privacy policy](${SITE_URL}/privacy.html): Website privacy information in Russian and English.`,
    `- [Sitemap](${SITE_URL}/sitemap.xml): Canonical portfolio URLs.`,'',
  ].join('\n');
}

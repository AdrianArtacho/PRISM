const one = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));
const languages = all('.lang button');
const input = one('input[type="search"]');
const searchText = text => text.toLowerCase().normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '').replace(/ß/g, 'ss').replace(/[-_]/g, ' ');

const translations = all('[data-en]').map(el => ({ el, de: el.textContent, en: el.dataset.en }));
const cards = all('article').map(el => {
  const english = Array.from(el.querySelectorAll('[data-en]'), node => node.dataset.en);
  return { el, index: searchText([el.textContent, el.dataset.tags, ...english].join(' ')) };
});

// A removed project may have been the last member of a filter.
const groups = all('.filters button').filter(button => {
  const group = button.dataset.group;
  if (group === 'all' || cards.some(({ el }) => el.dataset.group === group)) return true;
  button.remove();
  return false;
});

const params = new URLSearchParams(location.search);
let group = groups.find(btn => btn.dataset.group === params.get('group'))?.dataset.group || 'all';
let lang = params.get('lang') === 'en' ? 'en' : 'de';
input.value = params.get('q') || '';

function filter() {
  const words = searchText(input.value).trim().split(/\s+/);
  let count = 0;
  for (const { el, index } of cards) {
    el.hidden = (group !== 'all' && group !== el.dataset.group) || !words.every(word => index.includes(word));
    if (!el.hidden) count++;
  }
  for (const btn of groups) btn.setAttribute('aria-pressed', btn.dataset.group === group);
  one('#count').textContent = count;
  one('#empty').hidden = count > 0;
}

function update() {
  filter();
  const url = new URL(location.href);
  for (const [key, value] of Object.entries({
    lang: lang === 'de' ? '' : lang,
    group: group === 'all' ? '' : group,
    q: input.value.trim()
  })) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  history.replaceState(null, '', url);
}

function translate() {
  document.documentElement.lang = lang;
  document.title = lang === 'en' ? 'PRISM — Teaching and playing music · Adrián Artacho'
                                 : 'PRISM — Musik unterrichten und spielen · Adrián Artacho';
  for (const item of translations) item.el.textContent = item[lang];
  for (const btn of languages) btn.setAttribute('aria-pressed', btn.lang === lang);
  input.placeholder = lang === 'en' ? 'Search the collection' : 'Sammlung durchsuchen';
  input.setAttribute('aria-label', input.placeholder);
  for (const link of all('.source')) {
    link.setAttribute('aria-label', link.closest('article').querySelector('h3').textContent + ' · GitHub');
  }
}

for (const btn of groups) btn.addEventListener('click', () => {
  group = btn.dataset.group;
  update();
});
for (const btn of languages) btn.addEventListener('click', () => {
  lang = btn.lang;
  translate();
  update();
});
input.addEventListener('input', update);
one('#empty button').addEventListener('click', () => {
  input.value = '';
  group = 'all';
  update();
  input.focus();
});

translate();
filter();
for (const el of all('.lang, .search, .filters')) el.hidden = false;

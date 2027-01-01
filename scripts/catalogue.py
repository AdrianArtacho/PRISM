"""Render public GitHub submodules into a copy of the static PRISM site."""
import json
import re
import shutil
import subprocess
from html import escape
from pathlib import Path
from urllib.parse import urljoin

SLUG = r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+"
FILTER = '<!-- submodule filter -->'
CARDS = '<!-- submodule cards -->'


def github_slug(url):
    """Recognise GitHub remotes, including relative sibling URLs in .gitmodules."""
    if url.startswith(('../', './')):
        url = urljoin('https://github.com/AdrianArtacho/PRISM/', url)
    match = re.fullmatch(
        rf'(?:git@github\.com:|(?:https?|git|ssh)://(?:git@)?github\.com(?::22)?/)({SLUG})/?',
        url, re.I)
    if not match:
        return None
    slug = match[1].removesuffix('.git')
    return None if slug.split('/')[1] in ('', '.', '..') else slug


def submodules():
    """Only use configured submodules with a corresponding gitlink in this checkout."""
    if not Path('.gitmodules').is_file():
        return
    links = subprocess.check_output(['git', 'ls-files', '--stage', '-z']).decode().split('\0')
    paths = {line.split('\t', 1)[1] for line in links if line.startswith('160000 ')}
    config = subprocess.check_output(['git', 'config', '--file', '.gitmodules', '-z', '--list'])
    entries = {}
    for pair in config.decode().split('\0'):
        key, _, value = pair.partition('\n')
        section, _, field = key.rpartition('.')
        if section.startswith('submodule.'):
            entries.setdefault(section, {})[field] = value
    for entry in entries.values():
        if entry.get('path') in paths:
            slug = github_slug(entry.get('url', ''))
            if slug:
                yield slug


def metadata(slug):
    # gh follows repository transfers. Do not fetch or execute submodule code.
    result = subprocess.run(['gh', 'api', f'repos/{slug}'], capture_output=True, text=True, timeout=30)
    if result.returncode:
        if 'HTTP 404' in result.stderr or 'HTTP 451' in result.stderr:
            return None
        # A failed lookup (e.g. a rate limit) must not publish a partial catalogue.
        raise RuntimeError('GitHub metadata request failed. Retry the catalogue workflow.')
    return json.loads(result.stdout)


def card(repo, number):
    name = repo['full_name']
    owner, title = name.split('/')
    description = ' '.join((repo.get('description') or '').split())
    if len(description) > 180:
        description = description[:177].rsplit(' ', 1)[0] + '…'
    summary = escape(description) or (
        f'<span data-en="Explore {title} on GitHub.">{title} auf GitHub entdecken.</span>')
    tags = escape(' '.join([name, *repo.get('topics', [])]))
    return f'''        <article data-group="more" data-tags="{tags}">
          <div class="print" aria-hidden="true">
            <span>{number:02}</span><svg><use href="assets/figures.svg#code"/></svg>
          </div>
          <div class="info">
            <h3><a href="https://github.com/{name}">{title}<svg aria-hidden="true"><use href="#out"/></svg></a></h3>
            <p>{summary}</p>
            <div class="meta"><span>@{owner}</span><span>GitHub</span></div>
          </div>
        </article>'''


def render(template, slugs, lookup=metadata):
    for marker in (FILTER, CARDS):
        if template.count(marker) != 1:
            raise ValueError(f'Expected exactly one {marker}')
    # A hand-written link to the source repository takes precedence over a generic card.
    listed = {s.lower() for s in re.findall(rf'href="https://github\.com/({SLUG})/?"', template)}
    count = template.count('<article ')
    cards = []
    for slug in dict.fromkeys(slugs):
        if slug.lower() in listed:
            continue
        repo = lookup(slug)
        if not repo or repo.get('visibility') != 'public' or repo.get('private') is not False:
            continue
        name = repo['full_name']
        if not re.fullmatch(SLUG, name):
            raise ValueError('Invalid GitHub repository name')
        if name.lower() in listed:
            continue
        listed.update((name.lower(), slug.lower()))
        cards.append(card(repo, count + len(cards) + 1))

    button = ('<button type="button" data-group="more" aria-pressed="false" '
              'data-en="More projects">Weitere Projekte</button>') if cards else ''
    return template.replace(FILTER, button).replace(CARDS, '\n'.join(cards))


if __name__ == '__main__':
    source = Path('site')
    output = Path('dist')
    page = render((source / 'index.html').read_text(encoding='utf-8'), submodules())
    shutil.copytree(source, output, dirs_exist_ok=True)
    (output / 'index.html').write_text(page, encoding='utf-8')
    total = page.count('<article ')
    added = page.count('<article data-group="more"')
    print(f'Catalogue ready with {total} resources, {added} automatically added.')

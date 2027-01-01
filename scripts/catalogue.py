"""Render public GitHub submodules into a copy of the static PRISM site."""
import argparse
import json
import re
import shutil
import subprocess
from html import escape, unescape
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


def registered_modules():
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
                yield entry['path'], slug


def submodules():
    return (slug for _, slug in registered_modules())


def github_request(endpoint, *options):
    # gh follows repository transfers. Do not fetch or execute submodule code.
    result = subprocess.run(['gh', 'api', endpoint, *options], capture_output=True, text=True, timeout=30)
    if result.returncode:
        if 'HTTP 404' in result.stderr or 'HTTP 451' in result.stderr:
            return None
        # A failed lookup (e.g. a rate limit) must not publish a partial catalogue.
        raise RuntimeError('GitHub metadata request failed. Retry the catalogue workflow.')
    return result.stdout


def metadata(slug):
    raw = github_request(f'repos/{slug}')
    return json.loads(raw) if raw else None


def has_preview(name):
    return github_request(f'repos/{name}/contents/img/gui.png', '--silent') is not None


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


def public_projects(slugs, lookup):
    """Match both the registered URL and the current GitHub name after a transfer."""
    projects, aliases = {}, {}
    for slug in dict.fromkeys(slugs):
        repo = lookup(slug)
        if not repo or repo.get('visibility') != 'public' or repo.get('private') is not False:
            continue
        name = repo['full_name']
        if not re.fullmatch(SLUG, name):
            raise ValueError('Invalid GitHub repository name')
        key = name.lower()
        projects[key] = repo
        aliases[slug.lower()] = aliases[key] = key
    return projects, aliases


# The template uses one non-nested article per resource. Only a repository-root
# link binds a card to a submodule. Links to files in PRISM are standalone.
ARTICLE = re.compile(r'<article\b.*?</article>', re.DOTALL)
SOURCE = re.compile(rf'''\bhref\s*=\s*["']https://github\.com/({SLUG})/?(?:[?#][^"']*)?["']''', re.I)
NUMBER = re.compile(r'(<div class="print"[^>]*>\s*<span>)\d+(</span>)')


def render(template, slugs, lookup=metadata):
    return render_page(template, *public_projects(slugs, lookup))


def render_page(template, projects, aliases):
    for marker in (FILTER, CARDS):
        if template.count(marker) != 1:
            raise ValueError(f'Expected exactly one {marker}')
    listed = set()
    count = 0

    def custom_card(match):
        nonlocal count
        article = match.group()
        source = SOURCE.search(article)
        if source:
            slug = source[1].lower().removesuffix('.git')
            key = aliases.get(slug)
            if key is None or key in listed:
                return ''
            listed.add(key)
        count += 1
        return NUMBER.sub(rf'\g<1>{count:02}\g<2>', article, count=1)

    # Keep custom artwork, translations and demo links in the template so that
    # re-registering a project restores its original card on the next build.
    template = ARTICLE.sub(custom_card, template)
    cards = []
    for key, repo in projects.items():
        if key not in listed:
            cards.append(card(repo, count + len(cards) + 1))

    button = ('<button type="button" data-group="more" aria-pressed="false" '
              'data-en="More projects">Weitere Projekte</button>') if cards else ''
    return template.replace(FILTER, button).replace(CARDS, '\n'.join(cards))


def card_descriptions(page, aliases):
    """Reuse the English copy from custom cards for new README entries."""
    descriptions = {}
    for article in ARTICLE.findall(page):
        source = SOURCE.search(article)
        summary = re.search(r'<p data-en="([^"]+)"', article)
        if source and summary:
            key = aliases.get(source[1].lower().removesuffix('.git'))
            if key:
                descriptions[key] = unescape(summary[1])
    return descriptions


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--readme', action='store_true', help='Also synchronise README.md')
    args = parser.parse_args()
    source = Path('site')
    output = Path('dist')
    modules = list(registered_modules())
    projects, aliases = public_projects((slug for _, slug in modules), metadata)
    page = render_page((source / 'index.html').read_text(encoding='utf-8'), projects, aliases)
    shutil.copytree(source, output, dirs_exist_ok=True)
    (output / 'index.html').write_text(page, encoding='utf-8')
    total = page.count('<article ')
    added = page.count('<article data-group="more"')
    print(f'Catalogue ready with {total} resources, {added} automatically added.')

    if args.readme:
        from readme_catalogue import render_readme

        readme = Path('README.md')
        original = readme.read_bytes().decode('utf-8')
        updated = render_readme(original, modules, projects, aliases,
                                 card_descriptions(page, aliases), has_preview)
        if updated != original:
            readme.write_bytes(updated.encode('utf-8'))
        print(f'README table contains {len(projects)} public projects.')

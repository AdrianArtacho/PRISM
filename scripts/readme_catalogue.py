"""Synchronise only the marked submodule table in PRISM's README."""
import re
from html import escape
from pathlib import PurePosixPath

BEGIN = '<!-- BEGIN: SUBMODULE_TABLE -->'
END = '<!-- END: SUBMODULE_TABLE -->'
HEADER = ['| Name | Description | Preview |', '| --- | --- | :---: |']
ROW = re.compile(r'\| \[.*?\]\(https://github\.com/([^/ )]+/[^/ )]+)/?\) \| (.*) \| (.*) \|')


def plain_text(value):
    """Keep external metadata on one line and escape Markdown table syntax."""
    value = escape(' '.join(value.split()), quote=False)
    return re.sub(r'([\\|`\[\]*_~])', r'\\\1', value)


def existing_rows(body, aliases):
    """Retain the two editable cells for each remaining project, even after a transfer."""
    lines = body.strip().splitlines()
    if lines and lines[:2] != HEADER:
        raise ValueError('Unexpected submodule table header')
    saved = {}
    for line in lines[2:]:
        match = ROW.fullmatch(line)
        if not match:
            raise ValueError('Unexpected Markdown row in the submodule table')
        slug, description, preview = match.groups()
        key = aliases.get(slug.lower().removesuffix('.git'))
        if key:
            saved[key] = (description, preview)
    return saved


def render_readme(text, modules, projects, aliases, descriptions, has_preview):
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        raise ValueError('Expected exactly one ordered pair of SUBMODULE_TABLE markers')
    prefix, rest = text.split(BEGIN)
    body, suffix = rest.split(END)
    saved = existing_rows(body, aliases)
    rows = HEADER.copy()
    seen = set()
    for path, slug in sorted(modules, key=lambda entry: entry[0].replace('\ufe0f', '').casefold()):
        key = aliases.get(slug.lower())
        if key is None or key in seen:
            continue
        seen.add(key)
        repo = projects[key]
        name = repo['full_name']
        label = PurePosixPath(path).name
        if key in saved:
            description, preview = saved[key]
        else:
            description = plain_text(descriptions.get(key) or repo.get('description') or '–')
            preview = '–'
            if has_preview(name):
                alt = escape(' '.join(label.split())).replace('|', '&#124;')
                preview = (f'<img src="https://raw.githubusercontent.com/{name}/HEAD/img/gui.png" '
                           f'width="140" alt="{alt} GUI">')
        rows.append(f'| [{plain_text(label)}](https://github.com/{name}) | {description} | {preview} |')
    newline = '\r\n' if body.startswith('\r\n') else '\n'
    return prefix + BEGIN + newline + newline.join(rows) + newline + END + suffix

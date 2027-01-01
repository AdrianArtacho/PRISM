import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from catalogue import CARDS, FILTER, github_slug, metadata, render, submodules


def public(name):
    return {'full_name': name, 'visibility': 'public', 'private': False}


class CatalogueTests(unittest.TestCase):
    def test_remotes(self):
        for url in ('https://github.com/AdrianArtacho/Tool.git', 'git@github.com:AdrianArtacho/Tool',
                    'ssh://git@github.com/AdrianArtacho/Tool.git', '../Tool.git'):
            self.assertEqual(github_slug(url), 'AdrianArtacho/Tool')
        self.assertEqual(github_slug('../../Other/Tool.git'), 'Other/Tool')
        for url in ('https://github.com.evil.example/a/b', 'file:///local', '../..', 'git@other:a/b'):
            self.assertIsNone(github_slug(url))

    def test_only_registered_gitlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            previous = os.getcwd()
            try:
                os.chdir(folder)
                subprocess.run(['git', 'init', '-q'], check=True)
                self.assertEqual(list(submodules()), [])
                Path('.gitmodules').write_text(
                    '[submodule "example.one"]\npath = Tools/🕹 New\nurl = ../New.git\n'
                    '[submodule "unused"]\npath = Other\nurl = ../Other.git\n')
                subprocess.run(['git', 'update-index', '--add', '--cacheinfo',
                                '160000', '1' * 40, 'Tools/🕹 New'], check=True)
                self.assertEqual(list(submodules()), ['AdrianArtacho/New'])
            finally:
                os.chdir(previous)

    def test_auto_card_search_and_escaping(self):
        info = dict(public('New/Music'), description='<b>Play</b> & learn', topics=['piano', 'midi'])
        text = render('<article data-group="play"></article>' + FILTER + CARDS,
                      ['Old/Music', 'New/Music', 'Old/Music'], lambda _: info)
        self.assertIn('data-en="More projects"', text)
        self.assertIn('>02</span>', text)
        self.assertIn('New/Music piano midi', text)
        self.assertIn('&lt;b&gt;Play&lt;/b&gt; &amp; learn', text)
        self.assertEqual(text.count('https://github.com/New/Music'), 1)
        self.assertNotIn('Old/Music', text)

    def test_private_missing_or_ambiguous_never_listed(self):
        for info in (None, {}, {'private': False}, dict(public('X/Y'), visibility='internal'),
                     dict(public('X/Y'), private=True)):
            self.assertEqual(render(FILTER + CARDS, ['X/Y'], lambda _: info), '')

    def test_curated_and_transferred_projects_keep_their_cards(self):
        original = '<article data-group="play"><a href="https://github.com/Org/New">Demo</a></article>'
        text = render(original + FILTER + CARDS, ['Org/Old', 'Org/New'], lambda _: public('org/new'))
        self.assertEqual(text, original)

    def test_removal_and_restoration_keep_custom_content(self):
        custom = ('<article data-group="play"><div class="print"><span>01</span></div>'
                  '<a href="https://example.org/play">Demo</a>'
                  '<a class="source" href="https://github.com/Test/Play">GitHub</a></article>')
        guide = ('<article data-group="teach"><div class="print"><span>02</span></div>'
                 '<a href="https://github.com/AdrianArtacho/PRISM/blob/main/UE/Computermusik.md">'
                 'Computermusik</a></article>')
        template = FILTER + custom + guide + CARDS
        before = render(template, ['Test/Play', 'Test/Other'], public)
        self.assertIn(custom + guide, before)
        self.assertIn('>03</span>', before)
        removed = render(template, ['Test/Other'], public)
        self.assertNotIn('Test/Play', removed)
        self.assertNotIn('example.org/play', removed)
        self.assertIn(guide.replace('02', '01'), removed)
        self.assertIn('>02</span>', removed)
        self.assertNotIn('>03</span>', removed)
        self.assertEqual(render(template, [], public), guide.replace('02', '01'))
        self.assertEqual(render(template, ['Test/Other', 'Test/Play'], public), before)

    def test_custom_card_requires_a_public_module(self):
        template = FILTER + '<article><a href="https://github.com/Org/Tool">Tool</a></article>' + CARDS
        for repo in [None, dict(public('Org/Tool'), private=True), {'private': False}]:
            self.assertEqual(render(template, ['Org/Tool'], lambda _: repo), '')

    def test_transfer_matches_either_source_url_and_excludes_unrelated_links(self):
        for path in ('Old/Name.git', 'new/tool/', 'New/Tool#readme'):
            custom = f'<article><a href="https://github.com/{path}">Demo</a></article>'
            template = '<header><a href="https://github.com/Org/Other">Other</a></header>' + custom
            text = render(template + FILTER + CARDS, ['Old/Name', 'Org/Other'],
                          lambda slug: public('New/Tool' if slug == 'Old/Name' else slug))
            self.assertIn(custom, text)
            self.assertEqual(text.count('<article'), 2)
            self.assertIn('data-tags="Org/Other"', text)

    @patch('catalogue.subprocess.run')
    def test_api_errors(self, request):
        request.return_value = subprocess.CompletedProcess([], 1, stderr='gh: Not Found (HTTP 404)')
        self.assertIsNone(metadata('X/Y'))
        request.return_value = subprocess.CompletedProcess([], 1, stderr='gh: API rate limit (HTTP 403)')
        with self.assertRaises(RuntimeError):
            metadata('X/Y')

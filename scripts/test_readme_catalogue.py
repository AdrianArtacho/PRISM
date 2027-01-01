import unittest
from unittest.mock import Mock

from catalogue import card_descriptions, public_projects
from readme_catalogue import BEGIN, END, render_readme


README = f'Intro\n\n{BEGIN}\n{END}\n\nAfter\n'
PUBLIC = {'full_name': 'Org/Tool', 'private': False, 'visibility': 'public'}


def update(text, modules, lookup=lambda _: PUBLIC, images=lambda _: False, descriptions=None):
    projects, aliases = public_projects((slug for _, slug in modules), lookup)
    return render_readme(text, modules, projects, aliases, descriptions or {}, images)


class TableTests(unittest.TestCase):
    def test_add_remove_and_repeat(self):
        modules = [('Coding/💻Tool', 'Org/Tool')]
        empty = update(README, [])
        table = update(empty, modules, images=lambda _: True)
        self.assertIn('[💻Tool](https://github.com/Org/Tool)', table)
        self.assertIn('raw.githubusercontent.com/Org/Tool/HEAD/img/gui.png', table)
        self.assertEqual(update(table, modules, images=Mock(side_effect=AssertionError)), table)
        self.assertEqual(update(table, []), empty)
        self.assertTrue(table.startswith('Intro\n\n' + BEGIN))
        self.assertTrue(table.endswith(END + '\n\nAfter\n'))

    def test_transfer_keeps_edited_cells_once_and_updates_path(self):
        old = update(README, [('Folder/Old', 'Org/Tool')])
        old = old.replace('Org/Tool)', 'Old/Tool.git)').replace(' | – | – |', ' | **Handwritten** | ![img](demo.png) |')
        table = update(old, [('A/New', 'Old/Tool'), ('B/Other', 'Org/Tool')])
        self.assertIn('[New](https://github.com/Org/Tool) | **Handwritten** | ![img](demo.png)', table)
        self.assertEqual(table.count('https://github.com/'), 1)

    def test_skip_missing_and_private_including_old_rows(self):
        modules = [('Tool', 'Org/Tool')]
        old = update(README, modules)
        for info in (None, {}, dict(PUBLIC, private=True), dict(PUBLIC, visibility='internal')):
            table = update(old, modules, lookup=lambda _: info, images=Mock(side_effect=AssertionError))
            self.assertEqual(table, update(README, []))

    def test_untrusted_description_and_label_stay_in_one_row(self):
        info = dict(PUBLIC, description='a | b\n[link](outside) <img> **bold**')
        table = update(README, [('Tools/A|B]', 'Org/Tool')], lookup=lambda _: info)
        self.assertIn(r'[A\|B\]]', table)
        self.assertIn(r'a \| b \[link\](outside) &lt;img&gt; \*\*bold\*\*', table)
        self.assertEqual(update(table, [('Tools/A|B]', 'Org/Tool')]), table)

    def test_custom_description_for_new_row(self):
        page = '<article><a href="https://github.com/Org/Tool">A</a><p data-en="Sound &amp; light">B</p></article>'
        text = card_descriptions(page, {'org/tool': 'org/tool'})
        table = update(README, [('Tool', 'Org/Tool')], descriptions=text)
        self.assertIn(' | Sound &amp; light | ', table)

    def test_refuse_to_overwrite_malformed_table(self):
        for text in ('Intro', BEGIN + BEGIN + END, END + BEGIN, BEGIN + 'notes' + END,
                     update(README, []).replace(END, 'unrecognised row\n' + END)):
            with self.assertRaises(ValueError):
                update(text, [])

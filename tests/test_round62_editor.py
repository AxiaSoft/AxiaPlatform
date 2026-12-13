# Round 62, part 7: the article editor.
#
# The ask was "Word-like and feature-rich". The editor already had a toolbar
# over a contenteditable surface, a word count, a preview and an autosave; what
# it did not have was an editor. Every button that needed an argument opened
# window.prompt() - one blocking question at a time, in the browser's font and
# the browser's language, with no way to correct an earlier answer. A
# three-by-three table asked thirteen of them in a row.
#
# What this suite pins down is the rule that replaced them (the console's own
# dialog, every field on screen) and the things the old toolbar could not do at
# all: character styles, undo, and a table whose cells can be edited after the
# shape changes. The rendering is proved in the jsdom suites; the source rules
# that must not come back are here.
import os
import re
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as fh:
        return fh.read()


JS = read('public/admin/admin.js')
CSS = read('public/admin/admin.css')


def strip_comments(text):
    """The editor's doc comments talk about window.prompt() on purpose - they
    explain why it went. The check has to be on code, not on prose."""
    text = re.sub(r'/\*[\s\S]*?\*/', '', text)
    return re.sub(r'(?m)^\s*//.*$', '', text)


CODE = strip_comments(JS)


class NoBrowserWidgetsInTheEditor(unittest.TestCase):
    """A dialog the console draws is a dialog the console can translate, style,
    and let the operator correct."""

    def test_the_editor_opens_no_prompts(self):
        self.assertNotIn('prompt(', CODE,
                         'a browser prompt is back in the editor')

    def test_it_opens_no_confirms_or_alerts(self):
        self.assertNotIn('window.confirm', CODE)
        self.assertNotIn('window.alert', CODE)

    def test_the_three_inserts_use_the_console_dialog(self):
        for kind in ('link', 'image', 'table'):
            self.assertIn(f"openEditorDialog('{kind}')", JS)

    def test_the_dialog_is_the_shared_modal(self):
        """All three inserts are the console's own modal, not a widget drawn by
        the browser - that is the whole point of replacing the prompts."""
        fn = JS[JS.index('function openEditorDialog'):]
        fn = fn[:fn.index('\n}\n')]
        for kind in ('Add a link', 'Add an image', 'Add a table'):
            self.assertIn(f"T('{kind}')", fn)
        self.assertGreaterEqual(fn.count('showModal('), 3)

    def test_the_dialog_can_be_cancelled(self):
        fn = JS[JS.index('function openEditorDialog'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertGreaterEqual(fn.count('data-act="backdrop-close"'), 3)


class TheTableSurvivesBecomingATable(unittest.TestCase):
    """The old flow could not be edited - thirteen answers, final. The new one
    grows its cell inputs, and resizing must not throw away what is typed."""

    def grid(self):
        fn = JS[JS.index('function editorTableGrid'):]
        return fn[:fn.index('\n}\n')]

    def test_the_shape_is_read_from_the_two_numbers(self):
        self.assertIn("querySelector('#ed-table-cols')", self.grid())
        self.assertIn("querySelector('#ed-table-rows')", self.grid())

    def test_typed_cells_are_read_before_the_rebuild(self):
        self.assertIn('before[i.dataset.cell]=i.value', self.grid())

    def test_typed_cells_are_written_back_after(self):
        self.assertIn("before[r+':'+c]", self.grid())

    def test_the_counts_are_clamped(self):
        """Six columns is a table a blog page can show; twenty rows is a table
        somebody will actually write. Outside that, the dialog and the rendered
        page disagree."""
        grid = self.grid()
        self.assertIn('Math.min(6', grid)
        self.assertIn('Math.min(20', grid)

    def test_the_grid_is_drawn_when_the_dialog_opens(self):
        """`return showModal(...)` leaves the function before the grid is built,
        which is how the dialog came out with no cells at all."""
        fn = JS[JS.index('function openEditorDialog'):]
        fn = fn[:fn.index('\n/* The table')]
        self.assertIn('editorTableGrid();', fn,
                      'the grid is never drawn on open')

    def test_resizing_is_listened_for_on_input(self):
        """A number field fires input while typing and change only on blur; a
        click listener sees neither, which left the grid stuck at 3 columns."""
        self.assertRegex(JS, r"document\.addEventListener\('input'")
        listener = JS[JS.index("document.addEventListener('input'"):]
        listener = listener[:listener.index('\n});')]
        self.assertIn("'ed-table-cols'", listener)
        self.assertIn("'ed-table-rows'", listener)

    def test_a_pipe_inside_a_cell_does_not_add_a_column(self):
        """A pipe ends a column, so "Ada|Lovelace" used to arrive as two cells.
        Escaping it is the whole reason the installer escapes; the reader has to
        honour the escape or the escape is decoration."""
        renderer = JS[JS.index('function markdownToEditorHTML'):]
        renderer = renderer[:renderer.index('function applyFormat')]
        self.assertIn('splitRow', renderer)
        self.assertIn("ch==='\\\\'&&row[i+1]==='|'", renderer)

    def test_the_installer_escapes_pipes(self):
        fn = JS[JS.index('function insertFromEditorDialog'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn(r"replace(/\|/g,'\\|')", fn)


class TheToolbarIsGroupedLikeAWordProcessor(unittest.TestCase):
    """A flat row of eighteen identical buttons is a wall. Word, Pages and
    Google Docs all group them, and so does this now."""

    def test_the_tools_come_in_groups(self):
        self.assertIn('ARTICLE_TOOL_GROUPS', JS)
        self.assertRegex(JS, r'const ARTICLE_TOOL_GROUPS=\[([\s\S]*?)\];')

    def test_the_flat_list_is_derived_not_maintained(self):
        """Two lists is two lists to forget one of; the flat one is built from
        the groups so a new tool is added once."""
        self.assertIn('const ARTICLE_TOOLS=ARTICLE_TOOL_GROUPS.flat()', JS)

    def test_the_groups_are_separated_by_a_rule(self):
        self.assertIn('.rte-group + .rte-group', CSS)
        self.assertRegex(CSS, r'\.rte-group \+ \.rte-group\{[^}]*border-inline-start:1px solid')

    def test_the_toolbar_is_a_toolbar_to_a_screen_reader(self):
        self.assertIn('role="toolbar"', JS)
        self.assertRegex(JS, r'role="toolbar"[^>]*aria-label=')

    def test_every_button_is_named(self):
        bar = JS[JS.index('role="toolbar"'):]
        bar = bar[:bar.index('</div>')]
        self.assertIn('aria-label="${esc(T(label))}"', bar)
        self.assertIn('title="${esc(T(label))}"', bar)

    def test_a_paragraph_style_can_be_put_back(self):
        """Heading twice returns to a paragraph - and without this tool there
        was no way back at all."""
        self.assertIn("['paragraph','Paragraph','paragraph']", JS)
        self.assertIn("if(cmd==='paragraph'){document.execCommand('formatBlock',false,'p')", JS)


class TheMissingToolsAreThere(unittest.TestCase):
    """The five a writer reaches for that the toolbar did not have."""

    def test_character_styles(self):
        self.assertIn("if(cmd==='strike'){document.execCommand('strikeThrough')", JS)
        self.assertIn("if(cmd==='codeinline'){wrapSelection('code')", JS)

    def test_undo_and_redo(self):
        """The editor kept no history of its own, so removing something was
        permanent - in a field that autosaves to localStorage."""
        self.assertIn("if(cmd==='undo'){document.execCommand('undo')", JS)
        self.assertIn("if(cmd==='redo'){document.execCommand('redo')", JS)

    def test_a_task_list(self):
        self.assertIn("if(cmd==='tasklist')", JS)
        self.assertIn('rte-tasks', JS)

    def test_all_of_them_are_on_the_toolbar(self):
        bar = JS[JS.index('const ARTICLE_TOOL_GROUPS'):]
        bar = bar[:bar.index('const ARTICLE_TOOLS')]
        for cmd in ('paragraph', 'strike', 'codeinline', 'tasklist', 'undo', 'redo'):
            self.assertIn(f"'{cmd}'", bar, f'{cmd} has no button')

    def test_every_tool_has_a_glyph(self):
        """A button pointing at a glyph that does not exist renders an empty
        32px box, which reads as a broken toolbar rather than a missing icon."""
        bar = JS[JS.index('const ARTICLE_TOOL_GROUPS'):]
        bar = bar[:bar.index('const ARTICLE_TOOLS')]
        start = JS.index('const EDITOR_GLYPHS')
        glyphs = JS[start:JS.index('\n};', start)]
        tools = re.findall(r"\['([a-z0-9]+)','[A-Z][^']*','([a-z]+)'\]", bar)
        self.assertGreaterEqual(len(tools), 18, 'the toolbar lost tools')
        for cmd, glyph in tools:
            self.assertIn(glyph + ':', glyphs, f'{cmd} has no path data for {glyph}')

    def test_the_glyphs_are_all_in_one_place(self):
        """They used to be split between the literal and an Object.assign
        below it, which is how two of them went missing from the first read of
        the map."""
        self.assertNotIn('Object.assign(EDITOR_GLYPHS', JS)

    def test_wrapping_keeps_the_selection(self):
        """Applying a character style and then typing must continue inside it,
        which is what every word processor does and what the old toolbar - which
        had no character styles beyond bold and italic - never had to think
        about."""
        fn = JS[JS.index('function wrapSelection'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('addRange', fn)
        self.assertIn('selectNodeContents', fn)

    def test_wrapping_survives_a_range_that_spans_elements(self):
        """surroundContents throws on a range that starts inside a bold word
        and ends outside it. Losing the selection there would mean 'inline
        code' silently doing nothing on half the paragraphs people try it on."""
        fn = JS[JS.index('function wrapSelection'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('try{', fn)
        self.assertIn('extractContents', fn)


class TheEditorStillWritesWhatTheRendererReads(unittest.TestCase):
    """Every insert has to round-trip, or the console preview and the published
    page disagree - which is the bug this editor was rebuilt to avoid."""

    def test_the_inserts_stay_markdown_shaped(self):
        """The table is assembled as pipe rows - header, separator, body - and
        then handed to the same converter the loaded article uses. Writing HTML
        here instead would let this dialog drift from the renderer."""
        fn = JS[JS.index('function insertFromEditorDialog'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn("head.join(' | ')", fn)
        self.assertIn("map(()=>'---')", fn)
        self.assertIn('markdownToEditorHTML(md)', fn)

    def test_an_image_becomes_a_figure_with_a_caption(self):
        fn = JS[JS.index('function insertFromEditorDialog'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('rte-figure', fn)
        self.assertIn('figcaption', fn)

    def test_an_image_always_carries_alt_text(self):
        """The alt is the caption and it is what a screen reader reads; an image
        inserted without one is an image nobody who cannot see it can use."""
        fn = JS[JS.index('function insertFromEditorDialog'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('alt="${esc(alt)}"', fn)

    def test_the_link_falls_back_to_its_address_as_its_text(self):
        fn = JS[JS.index('function insertFromEditorDialog'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('||url', fn)

    def test_every_insert_is_escaped(self):
        fn = JS[JS.index('function insertFromEditorDialog'):]
        fn = fn[:fn.index('\n}\n')]
        self.assertNotRegex(fn, r'href="\$\{url\}"')
        self.assertNotRegex(fn, r'src="\$\{url\}"')
        self.assertIn('href="${esc(url)}"', fn)
        self.assertIn('src="${esc(url)}"', fn)


if __name__ == '__main__':
    unittest.main()

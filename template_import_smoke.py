"""Exercise actual packaged folder import, parsers and confirmed deduplication."""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest


def run(result_path):
    import __main__
    if hasattr(__main__, 'MainWindow'):
        sys.modules['app'] = __main__
    from test_template_folder_import import FolderImportTests
    from test_gui_template_import import FolderImportUI
    suite = unittest.TestSuite([
        unittest.defaultTestLoader.loadTestsFromTestCase(FolderImportTests),
        FolderImportUI('test_folder_menu_import_and_confirmed_duplicate_cleanup'),
        FolderImportUI('test_full_popup_and_tab_imported_modality'),
    ])
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    if not result.wasSuccessful() or result.testsRun != 8:
        raise RuntimeError('Packaged import test failed.\n' + stream.getvalue())
    Path(result_path).write_text(json.dumps({
        'packaged_template_import_editor': 'ok',
        'tests_run': result.testsRun,
        'folder_import': True,
        'exact_duplicate_confirmation': True,
        'draft_unchanged': True,
        'persistent_selection': True,
        'unknown_modality_isolated': True,
        'whole_popup_modality': True,
        'tab_modality': True,
        'named_collection_exclusions': True,
        'format_parsers': ['DOCX', 'ODT', 'RTF', 'TXT', 'PDF', 'ZIP'],
    }), encoding='utf8')

"""Frozen executable opt-in editor check, isolated DB and synthetic templates."""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest


def run(result_path):
    import __main__
    # The frozen entry point owns MainWindow and bundled_data_path. Avoid
    # importing a second app module with different settings or database paths.
    if hasattr(__main__, 'MainWindow'):
        sys.modules['app'] = __main__
    from test_gui_source_transition import SourceTransitionUITest
    stream = io.StringIO()
    stdout = io.StringIO()
    suite = unittest.TestSuite([SourceTransitionUITest('test_optin_actual_editor_ranking_and_tab')])
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stream):
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    if not result.wasSuccessful() or result.testsRun != 1:
        raise RuntimeError('Packaged opt-in test failed.\n' + stream.getvalue())
    max_gap = next((line.split()[-1] for line in stdout.getvalue().splitlines() if line.startswith('transition_gui_tick_max_ms ')), None)
    Path(result_path).write_text(json.dumps({
        'packaged_source_transition_editor': 'ok',
        'tests_run': result.testsRun,
        'default_disabled': True,
        'background_index_fallback': True,
        'actual_tab': True,
        'disabled_restores_baseline': True,
        'max_gui_tick_gap_ms': float(max_gap) if max_gap is not None else None,
    }, ensure_ascii=False), encoding='utf-8')

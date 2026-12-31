"""Frozen smoke test: use the real profile resolver, never patch app_data_dir."""
import json
from pathlib import Path
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication


def run(result_path):
    import __main__ as module
    application = QApplication.instance() or QApplication([])
    application.setApplicationName(module.APP_NAME)
    expected = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)).resolve() / 'RadiologyAssistantExperimentalOptIn'
    assert module.app_data_dir() == expected
    assert module.database_path() == expected / 'radiology_library.sqlite3'
    window = module.MainWindow()
    window.show(); application.processEvents()
    try:
        assert window.library.path == expected / 'radiology_library.sqlite3'
        assert window.glossary.path == expected / 'med_glossary.json'
        assert window.library.db.execute('SELECT count(*) FROM templates').fetchone()[0] == 497
        assert window.library.get_setting('source_transition_rank') != '1'
        window.set_source_transition_enabled(True)
        assert window.library.get_setting('source_transition_rank') == '1'
        window.set_source_transition_enabled(False)
        window.editor.setPlainText('Синтетический тест изоляции, без данных пациентов.')
        window.editor.document().setModified(True)
        window.autosave_draft()
        assert (expected/'autosave-draft.txt').read_text(encoding='utf8') == window.editor.toPlainText()
        window.glossary.save('тестовый термин','синтетическое определение','CI',verified=False)
        assert (expected/'med_glossary.json').is_file()
        assert not window.library.db.execute("SELECT 1 FROM sqlite_master WHERE name='production_sentinel'").fetchone()
        assert window.library.get_setting('source_transition_rank') == '0'
    finally:
        window.editor.document().setModified(False);window.close();application.processEvents()
    Path(result_path).write_text(json.dumps({'profile_isolation_smoke':'ok','catalogue':497,
        'private_profile_database':True,'private_profile_autosave':True,'private_profile_glossary':True,
        'no_production_migration':True,'default_disabled':True},ensure_ascii=False),encoding='utf8')

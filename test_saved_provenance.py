"""Regression through real document actions, using synthetic prose only."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox,QInputDialog
from PySide6.QtGui import QTextCursor
import app

QT=QApplication.instance() or QApplication([])
BASE='Описание:\nконтрольная учебная формулировка остаётся в локальном примере'
REWRITE='Описание:\nКонтрольная учебная формулировка применяется для отдельной проверки.'

class SavedProvenance(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)
        self.override=patch.object(app,'app_data_dir',return_value=self.path)
        self.override.start()
        self.w=app.MainWindow()
    def tearDown(self):
        self.w.editor.document().setModified(False)
        self.w.close();QT.processEvents()
        self.override.stop();self.tmp.cleanup()
    def open(self,path):
        self.w.editor.document().setModified(False)
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(path),'')):
            self.w.open_file()
    def rows(self,source):
        return self.w.library.db.execute('SELECT count(*) FROM adaptive_continuations WHERE source=?',(source,)).fetchone()[0]
    def popup(self,text):
        self.w.editor.setPlainText(text)
        c=self.w.editor.textCursor();c.movePosition(QTextCursor.MoveOperation.End);self.w.editor.setTextCursor(c)
        self.w.update_suggestions()
        return [label for label in self.w._adaptive_options if label.startswith("Продолжить — личный стандарт (Tab): ")]
    def test_untouched_open_save_export_no_learning_then_edit_and_clear(self):
        source=self.path/'source.txt';source.write_text(BASE,encoding='utf-8')
        self.open(source)
        self.assertTrue(self.w.save_file())  # automatic formatting is not user evidence
        self.assertEqual(self.w.library.adaptive.count(),0)
        self.w.export_to_path(self.path/'save-as.docx')
        self.assertEqual(self.w.library.adaptive.count(),0)
        self.assertEqual(self.w.library.db.execute('SELECT count(*) FROM ai_sources').fetchone()[0],0)
        self.open(self.path/'save-as.docx')
        self.assertTrue(self.w.save_file())
        self.assertEqual(self.w.library.adaptive.count(),0)
        self.w.editor.setPlainText(REWRITE)
        self.assertTrue(self.w.save_file())
        saved=self.rows('saved');self.assertGreater(saved,0)
        self.assertEqual(self.rows('explicit_verified'),0)
        self.assertEqual(self.rows('verified'),0)
        self.assertTrue(self.w.save_file());self.assertEqual(self.rows('saved'),saved)
        # A routine save never appears in the personal-standard popup.
        self.assertFalse(self.popup('Контрольная учебная '))
        self.w.editor.setPlainText(REWRITE);self.w.learn_confirmed_description()
        explicit=self.rows('explicit_verified');self.assertGreater(explicit,0)
        self.assertTrue(self.popup('Контрольная учебная '))
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            self.w.clear_adaptive()
        self.assertEqual(self.rows('saved'),0);self.assertEqual(self.rows('explicit_verified'),explicit)
        self.assertTrue(self.popup('Контрольная учебная '))
    def test_favorite_open_unchanged_and_disabled_save_are_not_edits(self):
        self.w.editor.setPlainText(BASE)
        self.w.favorites.store('Учебный пример','ГМ',self.w.editor.toHtml())
        self.w.editor.document().setModified(False)
        self.w.favorites.items.setCurrentRow(0);self.w.favorites.open_current()
        self.w.export_to_path(self.path/'favorite.docx')
        self.assertEqual(self.w.library.adaptive.count(),0)
        self.w.library.set_setting('self_learning','0');self.w.editor.setPlainText(REWRITE)
        self.w.export_to_path(self.path/'disabled.docx')
        self.w.library.set_setting('self_learning','1');self.w.export_to_path(self.path/'unchanged.docx')
        self.assertEqual(self.w.library.adaptive.count(),0)
    def test_novel_rewrite_requires_explicit_curated_phrase_for_full_recall(self):
        phrase='Учебная контрольная формулировка применяется для отдельной проверки.'
        prefix='Учебная контрольная '
        idx=self.w.completion_index
        def matches():
            return [c for c in idx.suggest(prefix,'','ГМ','МРТ',30) if c['phrase']==phrase]
        self.assertFalse(matches())
        self.w.editor.setPlainText(phrase)
        self.w.export_to_path(self.path/'new.docx')
        self.assertFalse(matches())
        self.w.favorites.store('Учебный пример','ГМ',self.w.editor.toHtml())
        self.assertFalse(matches())
        cursor=self.w.editor.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        self.w.add_selection_to_quick_lines(cursor)
        self.assertEqual(self.w.library.get_quick_scope(phrase),'Не определён')
        self.assertFalse(matches())
        self.w.show_quick_lines()
        for i in range(self.w.quick_listing.count()):
            if self.w.quick_listing.item(i).text()==phrase:
                self.w.quick_listing.setCurrentRow(i)
                break
        else:self.fail('Missing explicitly curated quick line')
        with patch.object(QInputDialog,'getItem',return_value=('МРТ',True)):
            self.w.edit_quick_scope()
        rows=matches()
        self.assertTrue(rows)
        self.assertEqual(rows[0]['source'],'Моя быстрая строка')
        self.assertEqual(rows[0]['suffix'].strip(),phrase[len(prefix):])
        self.assertGreater(len(rows[0]['suffix'].strip()),20)
        self.w.editor.document().setModified(False);self.w.close();QT.processEvents()
        self.w=app.MainWindow()
        self.assertTrue(any(c['phrase']==phrase for c in self.w.completion_index.suggest(prefix,'','ГМ','МРТ',30)))

    def test_legacy_rows_survive_restart_without_personal_label(self):
        self.w.editor.setPlainText(REWRITE);self.w.learn_confirmed_description()
        self.w.library.db.execute("UPDATE adaptive_continuations SET source='verified'")
        import hashlib,re
        self.w.library.db.execute("UPDATE adaptive_documents SET source='verified',signature=?",(hashlib.sha256(("verified\n"+re.sub(r"\s+"," ",REWRITE).strip()).encode()).hexdigest(),))
        self.w.library.db.commit();old=self.rows('verified')
        self.assertGreater(old,0)
        self.w.editor.document().setModified(False);self.w.close();QT.processEvents()
        self.w=app.MainWindow()
        self.assertEqual(self.rows('verified'),old)
        self.assertFalse(self.popup('Контрольная учебная '))
        self.w.editor.setPlainText(REWRITE);self.w.learn_confirmed_description()
        self.assertTrue(self.popup('Контрольная учебная '))
        self.assertEqual(self.rows('verified'),old)

if __name__=='__main__':unittest.main()

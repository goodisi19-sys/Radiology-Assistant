"""End-to-end experimental hook on actual Qt actions; no production edits."""
import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication,QFileDialog,QInputDialog,QMessageBox
from PySide6.QtGui import QTextCursor
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import app,source_transition_runtime
from style_memory import StyleMemory,StyleSession
from correction_learning import CorrectionLearning

A='Учебная контрольная формулировка применяется для отдельной проверки.'
B='Учебная контрольная формулировка подготовлена для отдельной проверки.'
P='Учебная контрольная '
HEAD='МРТ ГМ\nОписание:\n'
AREA='ГМ';MODE='МРТ'

class ShadowWindow(app.MainWindow):
    """Hooks derive actual origin and success from the editor, not supplied gold labels."""
    def __init__(self,memory):
        self.shadow=StyleSession(memory)
        super().__init__()
    def scope(self):
        state=self.protocol_context.update(self.editor.toPlainText(),self.editor.document().revision())
        return state.area,state.modality
    def open_file(self):
        old=(self.current_file,self.editor.document().revision())
        super().open_file()
        if self.current_file and old!=(self.current_file,self.editor.document().revision()):
            self.shadow.opened(self.editor.toPlainText())
    def save_file(self):
        result=super().save_file()
        if result:self.shadow.saved(self.current_file,self.editor.toPlainText(),*self.scope())
        return result

class TestShadowQt(unittest.TestCase):
    def test_real_save_favorite_correction_and_popup(self):
        qt=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp,patch.object(app,'app_data_dir',return_value=Path(tmp)):
            path=Path(tmp);mem=StyleMemory(path/'private-style.sqlite');w=ShadowWindow(mem)
            enabled=[False]
            try:
                # Two pre-existing hypothetical candidate lines in temporary library.
                for phrase in (A,B):
                    w.library.db.execute('INSERT INTO templates(title,category,content,source) VALUES(?,?,?,?)',('МРТ ГМ — учебный пример',AREA,HEAD+phrase,'Synthetic fixture'))
                w.library.db.commit();w.completion_index.sync()
                base=w.completion_index.suggest(P,'',AREA,MODE,30)
                options=[c for c in base if c['phrase'] in (A,B)]
                self.assertEqual(len(options),2)
                self.assertEqual([x['phrase'] for x in base[:2]],[c['phrase'] for c in options])
                old,new=[x['phrase'] for x in options]
                document=path/'test.txt';document.write_text(HEAD+old,encoding='utf-8')
                with patch.object(QFileDialog,'getOpenFileName',return_value=(str(document),'')):w.open_file()
                self.assertTrue(w.save_file())
                self.assertEqual(mem.score(old,AREA,MODE),0)
                snap=w.shadow.baseline
                # Actual favorite store: use the committed row ID only.
                existing_store=w.favorites.store
                def store(title,category,html):
                    existing_store(title,category,html)
                    fid=w.library.db.execute('SELECT id FROM favorites WHERE title=? AND category=?',(title,category)).fetchone()[0]
                    w.shadow.starred(fid,w.editor.toPlainText(),*w.scope())
                with patch.object(w.favorites,'store',side_effect=store):
                    with patch.object(QInputDialog,'getText',side_effect=[('Synthetic',True),(AREA,True)]):w.favorites.save_current()
                self.assertEqual(mem.score(old,AREA,MODE),0)
                self.assertEqual(w.shadow.baseline,snap)
                w.editor.setPlainText(HEAD+new)
                w.autosave_draft();self.assertEqual(mem.score(new,AREA,MODE),0)
                self.assertTrue(w.save_file());self.assertEqual(mem.score(new,AREA,MODE),2)
                with patch.object(w.favorites,'store',side_effect=store):
                    with patch.object(QInputDialog,'getText',side_effect=[('Revised',True),(AREA,True)]):w.favorites.save_current()
                self.assertEqual(mem.score(new,AREA,MODE),2)
                # Reopen actual file; unchanged save should preserve prior evidence.
                w.editor.document().setModified(False)
                with patch.object(QFileDialog,'getOpenFileName',return_value=(str(document),'')):w.open_file()
                self.assertTrue(w.save_file());self.assertEqual(mem.score(new,AREA,MODE),2)
                # Real confirmed spelling correction and undo-before-deadline control.
                clock=[0.];w.correction_learning=CorrectionLearning(w,lambda:clock[0])
                original_confirm=w.library.ai.confirm_correction
                def confirm(a,b,*args,**kwargs):
                    original_confirm(a,b,*args,**kwargs);mem.correction('actual-correction',a,b,*w.scope(),True)
                def correct():
                    w.editor.setPlainText(HEAD+'Последователно')
                    c=w.editor.textCursor();c.movePosition(QTextCursor.MoveOperation.End);c.movePosition(QTextCursor.MoveOperation.PreviousWord,QTextCursor.MoveMode.KeepAnchor)
                    self.assertTrue(w.live_spelling.replace(c,'Последователно','Последовательно'))
                with patch.object(w.library.ai,'confirm_correction',side_effect=confirm):
                    correct();w.editor.undo();clock[0]=11;w.correction_learning.flush()
                    self.assertEqual(mem.score('Последовательно',AREA,MODE),0)
                    correct();clock[0]=22;w.correction_learning.flush();self.assertEqual(mem.score('Последовательно',AREA,MODE),3)
                # Shadow ranking on the real popup path, no new candidate introduced.
                existing_rank=source_transition_runtime.rank_completion_candidates
                def rank(candidates,score,**kwargs):
                    ordered=existing_rank(candidates,score,**kwargs)
                    return mem.rank(ordered,kwargs['typed_prefix'],kwargs['area'],kwargs['modality'],enabled=enabled[0])
                def popup():
                    w.editor.setPlainText(HEAD+'\n'*7+P)
                    cursor=w.editor.textCursor();cursor.movePosition(QTextCursor.MoveOperation.End);w.editor.setTextCursor(cursor)
                    w.completion_timer.stop();w.update_suggestions();qt.processEvents()
                    return [v['phrase'] for v in w._library_options.values() if v['phrase'] in (A,B)]
                w.show();qt.processEvents()
                with patch.object(source_transition_runtime,'rank_completion_candidates',side_effect=rank):
                    self.assertEqual(popup(),[old,new]);enabled[0]=True
                    self.assertEqual(popup(),[new,old])
                    labels=[k for k,v in w._library_options.items() if v['phrase']==new]
                    self.assertTrue(labels)
                    idx=w.completion_model.stringList().index(labels[0])
                    w.completer.popup().setCurrentIndex(w.completer.popup().model().index(idx,0))
                    QTest.keyClick(w.editor,Qt.Key.Key_Tab)
                    self.assertIn(new,w.editor.toPlainText())
                    w.editor.undo();self.assertTrue(w.editor.toPlainText().endswith(P));qt.processEvents()
                    enabled[0]=False;self.assertEqual(popup(),[old,new])
                # Retraction of favorite evidence after actual removal.
                fid=w.library.db.execute("SELECT id FROM favorites WHERE title='Revised'").fetchone()[0]
                w.favorites.refresh()
                for row in range(w.favorites.items.count()):
                    if w.favorites.items.item(row).data(Qt.ItemDataRole.UserRole)==fid:w.favorites.items.setCurrentRow(row);break
                with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):w.favorites.remove()
                self.assertIsNone(w.library.db.execute('SELECT id FROM favorites WHERE id=?',(fid,)).fetchone())
                w.shadow.removed(fid);self.assertEqual(mem.score(new,AREA,MODE),2)
            finally:
                w.editor.document().setModified(False);w.close();qt.processEvents();mem.close()
if __name__=='__main__':unittest.main()

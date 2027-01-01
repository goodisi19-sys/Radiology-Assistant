"""Research harness: exercise real app actions, then shadow-capture evidence.
Not a patch of app.py and not a production learning hook.
"""
import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication,QInputDialog,QMessageBox
from PySide6.QtGui import QTextCursor,QTextDocument
from PySide6.QtCore import Qt
import app
from correction_learning import CorrectionLearning
from evidence import Evidence

class ShadowUI(unittest.TestCase):
 def test_save_favorite_correction_cancel_restart(self):
  qt=QApplication.instance() or QApplication([])
  with tempfile.TemporaryDirectory() as td,patch.object(app,'app_data_dir',return_value=Path(td)):
   path=Path(td);w=app.MainWindow();e=Evidence(path/'shadow.sqlite')
   area,mode='ГМ','МРТ'
   old='Выполнено плановое описание.';new='Выполнено последовательное описание.'
   base='МРТ ГМ\nОписание:\n'+old;final='МРТ ГМ\nОписание:\n'+new
   def save_shadow():
    self.assertTrue(w.save_file())
    e.saved(str(w.current_file),w.editor.toPlainText(),area,mode,base)
   try:
    # Auto-save and canceled file selection must never enter shadow ledger.
    w.editor.setPlainText(base);w.editor.document().setModified(True);w.autosave_draft()
    self.assertEqual(e.score(old,area,mode),0)
    with patch('PySide6.QtWidgets.QFileDialog.getSaveFileName',return_value=('','')):
     w.current_file=None;self.assertFalse(w.save_file())
    self.assertEqual(e.score(old,area,mode),0)
    w.editor.setPlainText(final);w.current_file=str(path/'test.txt');save_shadow()
    score=e.score(new,area,mode);self.assertEqual(score,2);self.assertEqual(e.score(old,area,mode),0)
    save_shadow();self.assertEqual(e.score(new,area,mode),score)
    # Actual UI favorite workflow: cancellation creates no row.
    with patch.object(QInputDialog,'getText',return_value=('',False)):w.favorites.save_current()
    self.assertEqual(w.library.db.execute('SELECT count(*) FROM favorites').fetchone()[0],0)
    with patch.object(QInputDialog,'getText',side_effect=[('Synthetic',True),(area,True)]):w.favorites.save_current()
    fid,html=w.library.db.execute('SELECT id,html FROM favorites').fetchone()
    doc=QTextDocument();doc.setHtml(html);e.favorited(str(fid),doc.toPlainText(),area,mode)
    self.assertEqual(e.score(new,area,mode),score)
    # Actual selected favorite removal and shadow retraction.
    w.favorites.refresh();w.favorites.items.setCurrentRow(0)
    with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):w.favorites.remove()
    self.assertEqual(w.library.db.execute('SELECT count(*) FROM favorites').fetchone()[0],0)
    e.remove('favorite',str(fid));self.assertEqual(e.score(new,area,mode),score)
    # Real delayed correction path: only surviving choices are emitted.
    now=[0.];w.correction_learning=CorrectionLearning(w,lambda:now[0]);original='Последователно';replacement='Последовательно'
    def replace_in_editor():
     w.editor.setPlainText(original);cursor=w.editor.textCursor();cursor.setPosition(0);cursor.setPosition(len(original),QTextCursor.MoveMode.KeepAnchor)
     self.assertTrue(w.live_spelling.replace(cursor,original,replacement))
    ai=w.library.ai;original_confirm=ai.confirm_correction
    def confirmed(a,b,*args,**kwargs):
     original_confirm(a,b,*args,**kwargs);e.corrected('correction-state',a,b,area,mode,True)
    with patch.object(ai,'confirm_correction',side_effect=confirmed) as spy:
     replace_in_editor();w.editor.undo();now[0]=11;w.correction_learning.flush();spy.assert_not_called()
     self.assertEqual(e.score(replacement,area,mode),0)
     replace_in_editor();now[0]=22;w.correction_learning.flush();spy.assert_called_once()
     self.assertEqual(e.score(replacement,area,mode),3)
    e.close();e=Evidence(path/'shadow.sqlite')
    self.assertEqual(e.score(new,area,mode),score);self.assertEqual(e.score(replacement,area,mode),3)
    # Cold-start and adapted ordering in synthetic tied choices.
    options=[old,new];self.assertEqual(sorted(options,key=lambda x:-e.score(x,area,mode))[0],new)
    e.remove('save',str(w.current_file));self.assertEqual(e.score(new,area,mode),0)
    self.assertEqual(sorted(options,key=lambda x:-e.score(x,area,mode))[0],old)
   finally:
    e.close();w.editor.document().setModified(False);w.close();qt.processEvents()
if __name__=='__main__':unittest.main()

"""Actual editor route with an isolated experimental hook; not a runtime patch."""
import os,sys,tempfile,unittest,time,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox
from PySide6.QtGui import QTextCursor
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import app
from scoped_slots import ScopedCurated,propose
P='На данном уровне '
SOURCE=P+'дополнительно визуализируется грыжа справа протяженностью 12 мм.'
OLD=P+'визуализируется протрузия слева размерами 5 мм.'
AREA='Позвоночник';MODE='МРТ'
def header(mode):return mode+' позвоночника\nОписание:\n'+'\n'*7

class TestScopedQt(unittest.TestCase):
 def test_novel_rewrite_scope_and_actual_tab_slots(self):
  qt=QApplication.instance() or QApplication([])
  with tempfile.TemporaryDirectory() as td,patch.object(app,'app_data_dir',return_value=Path(td)):
   folder=Path(td);w=app.MainWindow();store=ScopedCurated(folder/'curated-research.sqlite')
   enabled=[False]
   try:
    # Actual opening and successful save. No synthetic baseline injection:
    # the origin is the loaded text, not the preselected rewritten line.
    file=folder/'origin.txt';file.write_text(header(MODE)+OLD,encoding='utf-8')
    with patch.object(QFileDialog,'getOpenFileName',return_value=(str(file),'')):w.open_file()
    baseline=w.editor.toPlainText()
    self.assertTrue(w.save_file())
    self.assertIsNone(propose(OLD,baseline,P,AREA,MODE,explicit_action=True,origin='save'))
    w.editor.setPlainText(header(MODE)+SOURCE);self.assertTrue(w.save_file())
    proposal=propose(w.editor.toPlainText().splitlines()[-1],baseline,P,AREA,MODE,explicit_action=True,origin='save')
    self.assertIsNotNone(proposal)
    expected=proposal.suffix
    # Candidate must be truly absent from stock and ordinary saved memory.
    def match_stock(mode):
     return [c for c in w.completion_index.suggest(P,'',AREA,mode,30) if c['suffix'].lstrip()==expected.lstrip()]
    self.assertFalse(match_stock(MODE))
    self.assertFalse(store.approve(proposal,approved=False))
    self.assertFalse(store.suggest(P,'',AREA,MODE,'description',enabled=True))
    self.assertTrue(store.approve(proposal,approved=True))
    self.assertEqual(len(store.suggest(P,'',AREA,MODE,'description',enabled=True)),1)
    self.assertFalse(store.suggest(P,'',AREA,'КТ','description',enabled=True))
    # Shadow the real candidate entry point; retain existing candidates, no
    # generated text. Only enabled, exact-scope curated items are appended.
    query=w.completion_index.suggest
    def wrapped(before,after='',area='',kind='',limit=8):
     rows=query(before,after,area,kind,limit)
     state=w.protocol_context.at_qt(w.editor.textCursor().position())
     personal=store.suggest(before,after,area,kind,state['section'],enabled=enabled[0])
     for item in personal:item['lexical_score']=1000.;item['id']=-item['id']
     return personal+rows
    def popup(mode):
     w.editor.setPlainText(header(mode)+P)
     cursor=w.editor.textCursor();cursor.movePosition(QTextCursor.MoveOperation.End);w.editor.setTextCursor(cursor)
     w.editor.setFocus();w.completion_timer.stop();w.update_suggestions();qt.processEvents()
     return [label for label,value in w._library_options.items() if value.get('source_id','').startswith('curated:')]
    w.show();qt.processEvents()
    with patch.object(w.completion_index,'suggest',side_effect=wrapped):
     self.assertFalse(popup(MODE));enabled[0]=True
     self.assertFalse(popup('КТ'))
     labels=popup(MODE);self.assertEqual(len(labels),1)
     row=w.completion_model.stringList().index(labels[0])
     w.completer.popup().setCurrentIndex(w.completer.popup().model().index(row,0))
     QTest.keyClick(w.editor,Qt.Key.Key_Tab);qt.processEvents()
     text=w.editor.toPlainText()
     for marker in ('[находка]','[сторона]','[размер]'):self.assertIn(marker,text)
     for value in ('грыжа','справа','12 мм'):self.assertNotIn(value,text)
     self.assertEqual(w.editor.textCursor().selectedText(),'[находка]')
     # Required values: user types each, no values synthesized.
     c=w.editor.textCursor();c.insertText('учебный вариант');w.editor.setTextCursor(c);w.completer.popup().hide()
     QTest.keyClick(w.editor,Qt.Key.Key_Tab);qt.processEvents()
     self.assertEqual(w.editor.textCursor().selectedText(),'[сторона]')
     c=w.editor.textCursor();c.insertText('условная сторона');w.editor.setTextCursor(c);w.completer.popup().hide()
     QTest.keyClick(w.editor,Qt.Key.Key_Tab);qt.processEvents()
     self.assertEqual(w.editor.textCursor().selectedText(),'[размер]')
     c=w.editor.textCursor();c.insertText('условное значение');w.editor.setTextCursor(c);qt.processEvents()
     self.assertNotIn('[',w.editor.toPlainText())
     enabled[0]=False;self.assertFalse(popup(MODE))
    # Compare with existing real Quick Lines entry: also recovers new
    # phrase, but loose modality is inherited because line lacks modality.
    w.editor.setPlainText(SOURCE);c=w.editor.textCursor();c.select(QTextCursor.SelectionType.Document)
    w.add_selection_to_quick_lines(c)
    quick_mr=[c for c in match_stock(MODE) if c.get('source')=='Моя быстрая строка']
    quick_ct=[c for c in match_stock('КТ') if c.get('source')=='Моя быстрая строка']
    self.assertTrue(quick_mr);self.assertTrue(quick_ct)
    # Cold restart local store, including disable/re-enable.
    store.close();store=ScopedCurated(folder/'curated-research.sqlite')
    self.assertTrue(store.suggest(P,'',AREA,MODE,'description',enabled=True))
    self.assertFalse(store.suggest(P,'',AREA,MODE,'description',enabled=False))
    self.assertFalse(store.suggest(P,'',AREA,'КТ','description',enabled=True))
    print(json.dumps({'stock_recall':0,'explicit_curated_recall':1,'quick_line_recall':1,
      'wrong_modality_curated':0,'wrong_modality_quick_line':1,'typed_literal_chars_saved':len(__import__('slot_phrases').SLOT_RE.sub('',expected))},ensure_ascii=False))
   finally:
    w.editor.document().setModified(False);w.close();qt.processEvents();store.close()
if __name__=='__main__':unittest.main()

"""Actual editor actions for scoped personal quick lines, synthetic content only."""
import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication,QInputDialog,QMessageBox
from PySide6.QtGui import QTextCursor
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from quick_line_scope import header_scope
import app
QT=QApplication.instance() or QApplication([])
P='Учебная контрольная '
MR=P+'формулировка используется в отдельной проверке.'
CT=P+'формулировка применяется для отдельной проверки.'
MIX='Учебная специальная формулировка остаётся в локальном примере.'
LEGACY='Учебная общая формулировка сохраняется для учебного примера.'
class HeaderScope(unittest.TestCase):
 def test_header_not_comparison_and_ambiguity(self):
  self.assertEqual(header_scope('МРТ ГМ\nОписание:\nВ сравнении с КТ.'),'МРТ')
  self.assertEqual(header_scope('КТ ГМ\nОписание:\nВ сравнении с МРТ.'),'КТ')
  self.assertEqual(header_scope('Протокол исследования\nМетодика: МРТ головного мозга\nОписание:'),'МРТ')
  self.assertEqual(header_scope('МРТ и КТ\nОписание:'),'Не определён')
  self.assertIsNone(header_scope('Учебное описание\nСравнение с КТ.'))
  self.assertIsNone(header_scope(''))
class QuickScopeUI(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)
  self.override=patch.object(app,'app_data_dir',return_value=self.path);self.override.start()
  self.w=app.MainWindow()
 def tearDown(self):
  self.w.editor.document().setModified(False);self.w.close();QT.processEvents();self.override.stop();self.tmp.cleanup()
 def add(self,header,line):
  self.w.editor.setPlainText(header+'\nОписание:\n'+line)
  c=self.w.editor.textCursor();c.movePosition(QTextCursor.MoveOperation.End);c.select(QTextCursor.SelectionType.BlockUnderCursor)
  self.w.editor.setTextCursor(c);self.w.add_selection_to_quick_lines(c)
 def popup(self,header,prefix=P,comparison=''):
  self.w.editor.setPlainText(header+'\nОписание:\n'+comparison+'\n'*7+prefix)
  c=self.w.editor.textCursor();c.movePosition(QTextCursor.MoveOperation.End);self.w.editor.setTextCursor(c)
  self.w.completion_timer.stop();self.w.update_suggestions();QT.processEvents()
  return {x['phrase'] for x in self.w._library_options.values() if x.get('source')=='Моя быстрая строка'}
 def select(self,text):
  self.w.show_quick_lines()
  for i in range(self.w.quick_listing.count()):
   if self.w.quick_listing.item(i).text()==text:self.w.quick_listing.setCurrentRow(i);return
  self.fail('missing quick line')
 def test_actual_scope_selection_comparison_and_popup(self):
  self.add('МРТ ГМ',MR);self.add('КТ ГМ',CT)
  self.assertEqual(self.w.library.get_quick_scope(MR),'МРТ')
  self.assertEqual(self.w.library.get_quick_scope(CT),'КТ')
  for header,expected,other in [('МРТ ГМ',MR,CT),('КТ ГМ',CT,MR)]:
   got=self.popup(header)
   self.assertIn(expected,got);self.assertNotIn(other,got)
  self.assertIn(MR,self.popup('МРТ ГМ',comparison='В сравнении с КТ.'))
  self.assertNotIn(CT,self.popup('МРТ ГМ',comparison='В сравнении с КТ.'))
  self.assertNotIn(MR,self.popup('ГМ'));self.assertNotIn(CT,self.popup('МРТ и КТ ГМ'))
  self.assertTrue(self.w.library.add_quick_line(LEGACY,'ГМ'))
  self.assertIn(LEGACY,self.popup('МРТ ГМ','Учебная общая '))
  self.assertIn(LEGACY,self.popup('КТ ГМ','Учебная общая '))
  # New ambiguous header: deliberately stored but not offered in either.
  self.add('МРТ и КТ ГМ',MIX)
  self.assertEqual(self.w.library.get_quick_scope(MIX),'Не определён')
  self.assertNotIn(MIX,self.popup('МРТ ГМ','Учебная специальная '))
  self.assertNotIn(MIX,self.popup('КТ ГМ','Учебная специальная '))
  self.select(MIX)
  with patch.object(QInputDialog,'getItem',return_value=('КТ',True)):self.w.edit_quick_scope()
  self.assertIn(MIX,self.popup('КТ ГМ','Учебная специальная '))
  self.assertNotIn(MIX,self.popup('МРТ ГМ','Учебная специальная '))
  # Editing keeps explicit type, removal removes metadata, old generic
  # lines remain unscoped after restarting.
  self.select(MIX);revised=MIX.replace('локальном','новом')
  with patch.object(QInputDialog,'getMultiLineText',return_value=(revised,True)):self.w.edit_quick_line()
  self.assertIsNone(self.w.library.get_quick_scope(MIX))
  self.assertEqual(self.w.library.get_quick_scope(revised),'КТ')
  self.w.editor.document().setModified(False);self.w.close();QT.processEvents();self.w=app.MainWindow()
  self.assertIn(revised,self.popup('КТ ГМ','Учебная специальная '))
  self.assertNotIn(revised,self.popup('МРТ ГМ','Учебная специальная '))
  self.assertIsNone(self.w.library.get_quick_scope(LEGACY))
  self.select(revised)
  with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):self.w.remove_quick_line()
  self.assertIsNone(self.w.library.get_quick_scope(revised))
  self.assertNotIn(revised,self.popup('КТ ГМ','Учебная специальная '))
 def test_unknown_save_requires_explicit_scope(self):
  self.add('Учебный фрагмент',MIX)
  self.assertEqual(self.w.library.get_quick_scope(MIX),'Не определён')
  for header in ('МРТ ГМ','КТ ГМ','Учебный фрагмент'):
   self.assertNotIn(MIX,self.popup(header,'Учебная специальная '))
   self.assertFalse(any(MIX in label for label in self.w.completion_model.stringList()))
  self.assertIn(MIX,self.w.library.quick_lines('Учебная специальная'))
  self.select(MIX)
  with patch.object(QInputDialog,'getItem',return_value=('Общая',True)):self.w.edit_quick_scope()
  for header in ('МРТ ГМ','КТ ГМ','Учебный фрагмент'):
   self.assertIn(MIX,self.popup(header,'Учебная специальная '))
  self.w.editor.document().setModified(False);self.w.close();QT.processEvents();self.w=app.MainWindow()
  self.assertEqual(self.w.library.get_quick_scope(MIX),'Общая')
  self.assertIn(MIX,self.popup('МРТ ГМ','Учебная специальная '))
  self.assertIn(MIX,self.popup('КТ ГМ','Учебная специальная '))
  self.w.show();QT.processEvents()
  self.w.editor.setFocus()
  self.popup('КТ ГМ','Учебная специальная ')
  label=next(label for label,option in self.w._library_options.items() if option['phrase']==MIX)
  popup=self.w.completer.popup()
  row=self.w.completion_model.stringList().index(label)
  popup.setCurrentIndex(popup.model().index(row,0))
  QTest.keyClick(self.w.editor,Qt.Key.Key_Tab);QT.processEvents()
  self.assertTrue(self.w.editor.toPlainText().rstrip().endswith(MIX),repr(self.w.editor.toPlainText()))
 def test_wrong_order_does_not_hide_shorter_popup_and_tab(self):
  target='Бета гамма запас.'
  self.add('МРТ ГМ','Гамма бета альфа метка используется для контроля.')
  self.add('МРТ ГМ',target)
  self.w.show();QT.processEvents();self.w.editor.setFocus()
  got=self.popup('МРТ ГМ','Альфа метка бета гамма ')
  self.assertIn(target,got)
  label=next(label for label,option in self.w._library_options.items() if option['phrase']==target)
  popup=self.w.completer.popup()
  row=self.w.completion_model.stringList().index(label)
  popup.setCurrentIndex(popup.model().index(row,0))
  QTest.keyClick(self.w.editor,Qt.Key.Key_Tab);QT.processEvents()
  self.assertTrue(self.w.editor.toPlainText().rstrip().endswith('Альфа метка бета гамма запас.'),repr(self.w.editor.toPlainText()))
if __name__=='__main__':unittest.main()

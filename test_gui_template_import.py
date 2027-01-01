"""Actual library menu flow, synthetic files only, no GUI data leakage."""
import os,tempfile,unittest,time
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QTimer,Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox,QDialogButtonBox
import app
from template_import_dialog import ImportPreviewDialog,DuplicatePreviewDialog

class FolderImportUI(unittest.TestCase):
 def test_folder_menu_import_and_confirmed_duplicate_cleanup(self):
  qt=QApplication.instance() or QApplication([])
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);profile=root/'profile';profile.mkdir();folder=root/'КТ'/'ГМ';folder.mkdir(parents=True)
   text='Методика: КТ.\nОписание: тестовая уникальная строка шаблона КТ головного мозга.';(folder/'Synthetic.txt').write_text(text,encoding='utf8')
   with patch.object(app,'app_data_dir',return_value=profile):
    w=app.MainWindow();w.show();qt.processEvents()
    def click_dialog(cls):
     for dialog in w.findChildren(cls):
      if dialog.isVisible():
       button=dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok);button.click();return
    timer=QTimer(w);timer.setInterval(50)
    try:
     self.assertEqual(w.library.db.execute('SELECT count(*) FROM templates').fetchone()[0],497)
     w.editor.setPlainText('Черновик не должен измениться.');original=w.editor.toPlainText()
     timer.timeout.connect(lambda:click_dialog(ImportPreviewDialog));timer.start()
     with patch.object(QFileDialog,'getExistingDirectory',return_value=str(root/'КТ')),patch.object(QMessageBox,'information'),patch.object(QMessageBox,'critical') as err:
      w.import_folder();err.assert_not_called()
     timer.stop();timer.timeout.disconnect();self.assertEqual(w.editor.toPlainText(),original)
     self.assertEqual(w.library.db.execute('SELECT count(*) FROM templates').fetchone()[0],498)
     record=w.library.db.execute("SELECT id,category,source FROM templates WHERE title='Synthetic'").fetchone();self.assertIsNotNone(record)
     id,area,source=record;self.assertEqual(w.library.db.execute('SELECT modality FROM template_import_meta WHERE template_id=?',(id,)).fetchone()[0],'КТ')
     self.assertTrue(any(w.template_list.topLevelItem(i).text(0)=='КТ' for i in range(w.template_list.topLevelItemCount())))
     with w.library.db:
      cur=w.library.db.execute('INSERT INTO templates(title,category,content,source) VALUES(?,?,?,?)',('Synthetic duplicate',area,text,'synthetic duplicate'));duplicate=cur.lastrowid
      w.library.db.execute('INSERT INTO template_folders(template_id,folder_path,fingerprint) VALUES(?,?,NULL)',(duplicate,'КТ/ГМ/Копии'))
      w.library.db.execute('INSERT INTO template_import_meta(template_id,modality,content_sha256) VALUES(?,?,?)',(duplicate,'КТ',''))
     timer.timeout.connect(lambda:click_dialog(DuplicatePreviewDialog));timer.start()
     with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.No),patch.object(QMessageBox,'critical') as err:w.remove_duplicate_templates();err.assert_not_called()
     self.assertIsNotNone(w.library.get_template(duplicate))
     with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes),patch.object(QMessageBox,'information'),patch.object(QMessageBox,'critical') as err:w.remove_duplicate_templates();err.assert_not_called()
     timer.stop();self.assertIsNone(w.library.get_template(duplicate));self.assertIsNotNone(w.library.get_template(id));self.assertEqual(w.editor.toPlainText(),original)
    finally:timer.stop();w.editor.document().setModified(False);w.close();qt.processEvents()

 def test_full_popup_and_tab_imported_modality(self):
  qt=QApplication.instance() or QApplication([])
  with tempfile.TemporaryDirectory() as tmp,patch.object(app,'app_data_dir',return_value=Path(tmp)/'profile'):
   root=Path(tmp);(root/'profile').mkdir();folder=root/'input';folder.mkdir()
   phrases={'КТ':'Проверочная строка для синтетического шаблона КТ.',
            'МРТ':'Проверочная строка для синтетического шаблона МРТ.',
            'unknown':'Проверочная строка неоднозначного синтетического шаблона.'}
   for key,method in [('КТ','КТ'),('МРТ','МРТ'),('unknown','МРТ. Сравнение с предыдущей КТ')]:
    (folder/(key+'.txt')).write_text('Методика: '+method+'.\n'+phrases[key],encoding='utf8')
   own='Проверочная строка личного стандарта.'
   for restart in (False,True):
    w=app.MainWindow();w.show();qt.processEvents()
    try:
     if not restart:
      w.library.import_files([str(folder)]);w.library.add(own,'Личный стандарт','Общее');w.library.db.commit();w.refresh_imported_library()
     for optin in (False,True):
      w.set_source_transition_enabled(optin)
      if optin:
       until=time.monotonic()+10
       while time.monotonic()<until and w.source_transition.ready(w.completion_index.generation) is None:QTest.qWait(50);qt.processEvents()
       self.assertIsNotNone(w.source_transition.ready(w.completion_index.generation))
      for kind,other in [('МРТ','КТ'),('КТ','МРТ')]:
       prefix='Провероч';original=kind+' ГМ\nОписание:\n'+'\n'*7+prefix
       w.editor.setPlainText(original);cursor=w.editor.textCursor();cursor.movePosition(QTextCursor.MoveOperation.End);w.editor.setTextCursor(cursor);w.editor.setFocus()
       w.completion_timer.stop();w.update_suggestions();qt.processEvents()
       self.assertEqual(w.protocol_context.at_qt(cursor.position())['modality'],kind)
       displayed=w.completion_model.stringList()
       self.assertIn(phrases[kind],displayed);self.assertIn(own,displayed)
       self.assertNotIn(phrases[other],displayed);self.assertNotIn(phrases['unknown'],displayed)
       popup=w.completer.popup();self.assertTrue(popup.isVisible())
       visible=[popup.model().index(i,0).data() for i in range(popup.model().rowCount())]
       self.assertIn(phrases[kind],visible);self.assertNotIn(phrases[other],visible);self.assertNotIn(phrases['unknown'],visible)
       idx=next(i for i in range(popup.model().rowCount()) if popup.model().index(i,0).data()==phrases[kind])
       popup.setCurrentIndex(popup.model().index(idx,0));QTest.keyClick(w.editor,Qt.Key.Key_Tab);qt.processEvents()
       self.assertTrue(w.editor.toPlainText().endswith(phrases[kind]+' '));self.assertNotIn(phrases[other],w.editor.toPlainText())
       w.editor.undo();self.assertEqual(w.editor.toPlainText(),original)
     w.set_source_transition_enabled(False)
     if not restart:
      # Emulate an existing profile from the previously delivered build.
      with w.library.db:
       w.library.db.execute('DELETE FROM template_import_phrase_refs')
       w.library.db.execute('DELETE FROM template_import_sources')
    finally:w.editor.document().setModified(False);w.close();qt.processEvents()

if __name__=='__main__':unittest.main()

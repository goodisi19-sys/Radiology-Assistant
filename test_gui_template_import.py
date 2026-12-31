"""Actual library menu flow, synthetic files only, no GUI data leakage."""
import os,tempfile,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QTimer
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

if __name__=='__main__':unittest.main()

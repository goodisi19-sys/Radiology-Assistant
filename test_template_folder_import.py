"""Synthetic local import/duplicate tests; no patient documents."""
import os,tempfile,unittest,sqlite3,zipfile
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QDialog,QDialogButtonBox
from PySide6.QtCore import Qt
from docx import Document
import app
from template_library_tools import scan,prepare,import_selected,group_duplicates,remove_duplicates,extract,ImportCancelled
from template_import_dialog import ImportPreviewDialog,DuplicatePreviewDialog
from context_retrieval import ContextIndex


def pdf_sample():
    content=b'BT /F1 12 Tf 72 700 Td (Synthetic CT template.) Tj ET'
    objs=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(content)).encode()+b' >>\nstream\n'+content+b'\nendstream']
    out=b'%PDF-1.4\n';offsets=[]
    for i,body in enumerate(objs,1):offsets.append(len(out));out+=str(i).encode()+b' 0 obj\n'+body+b'\nendobj\n'
    start=len(out);out+=b'xref\n0 6\n0000000000 65535 f \n'+b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets)+b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+str(start).encode()+b'\n%%EOF\n';return out

class FolderImportTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.qt=QApplication.instance() or QApplication([])
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.data=self.root/'profile';self.data.mkdir();self.patch=patch.object(app,'app_data_dir',return_value=self.data);self.patch.start();self.lib=app.PhraseLibrary()
 def tearDown(self):self.lib.db.close();self.patch.stop();self.tmp.cleanup()
 def count(self):return self.lib.db.execute('SELECT count(*) FROM templates').fetchone()[0]
 def test_format_and_folder_import_preview_repeat(self):
  folder=self.root/'КТ'/'Грудная клетка';folder.mkdir(parents=True)
  text='Методика: КТ по стандартной программе.\nОписание: Синтетический шаблон лёгких.'; (folder/'a.txt').write_bytes(text.encode('cp1251'));(folder/'copy.txt').write_bytes(text.encode('utf-8-sig'))
  d=Document();d.sections[0].header.paragraphs[0].text='Методика: исследование КТ.';d.add_paragraph('Описание: тестовый протокол лёгких, оригинальная строка.');d.save(folder/'b.docx')
  xml='<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:text><text:p>Методика: КТ без изменений.</text:p><text:p>Тестовая строка ODT.</text:p></office:text></office:body></office:document-content>'
  with zipfile.ZipFile(folder/'c.odt','w') as z:z.writestr('content.xml',xml)
  (folder/'d.rtf').write_bytes(b'{\\rtf1\\ansi Synthetic RTF report.\\par Second line.}')
  (folder/'e.pdf').write_bytes(pdf_sample());(folder/'old.doc').write_bytes(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 fake doc');(folder/'empty.txt').write_text('');(folder/'bad.docx').write_bytes(b'bad zip')
  with zipfile.ZipFile(folder/'nested.zip','w') as z:
   z.writestr('leg/valid.txt','Synthetic CT report in ZIP.');z.writestr('../escape.txt','should not extract')
  excluded=self.root/'КТ'/'ЛДЦ';excluded.mkdir();(excluded/'excluded.txt').write_text('Synthetic excluded template.')
  before=self.count();p=scan([self.root/'КТ']);plan=prepare(self.lib,p)
  self.assertEqual(self.count(),before);self.assertEqual(sum(r.status=='new' for r in plan),6);self.assertEqual(sum(r.status=='duplicate' for r in plan),1);self.assertEqual(sum(r.status=='excluded' for r in plan),1);self.assertEqual(sum(r.status=='error' for r in plan),4)
  preview=ImportPreviewDialog(None,self.lib,p);self.assertEqual(len(preview.selected()),6);self.assertEqual(preview.duplicates,1);preview.close()
  result=import_selected(self.lib,plan);self.assertEqual(result['templates'],6);self.assertTrue(result['backup'].is_file());self.assertEqual(self.count(),before+6)
  rows=self.lib.db.execute("SELECT title,content FROM templates WHERE source LIKE ?",(str(folder)+'%',)).fetchall();self.assertTrue(any('Методика: исследование КТ.' in x[1] for x in rows));self.assertTrue(any('Synthetic CT template.' in x[1] for x in rows))
  paths=self.lib.db.execute("SELECT f.folder_path,m.modality FROM template_folders f JOIN template_import_meta m ON m.template_id=f.template_id").fetchall();self.assertTrue(all(mode=='КТ' and path.startswith('КТ/Грудная клетка') for path,mode in paths))
  # The modality metadata reaches the original source index without an MR filter leak.
  idx=ContextIndex(self.lib);self.assertTrue(any(k=='КТ' for _,_,_,k,_,_ in idx.records()));idx.close()
  changes=self.lib.db.total_changes;again=prepare(self.lib,scan([self.root/'КТ']));self.assertFalse(any(x.status=='new' for x in again));self.assertEqual(import_selected(self.lib,again)['templates'],0);self.assertEqual(self.lib.db.total_changes,changes)
  self.assertFalse((folder/'escape.txt').exists());self.assertTrue((folder/'a.txt').exists())
 def test_explicit_mode_and_cancel_preview(self):
  folder=self.root/'new';folder.mkdir();(folder/'x.txt').write_text('Уникальный синтетический фрагмент нейтрального шаблона.',encoding='utf8')
  before=self.count();rows=scan([folder]);dlg=ImportPreviewDialog(None,self.lib,rows);dlg.modality.setCurrentText('КТ');dlg.category.setCurrentText('ГМ');selected=dlg.selected();self.assertEqual(selected[0].modality,'КТ');self.assertEqual(selected[0].category,'ГМ');dlg.reject();self.assertEqual(self.count(),before)
  with self.assertRaises(ImportCancelled):scan([folder],lambda n,p:False)
  self.assertEqual(self.count(),before)
 def test_selection_persists_and_preferred_copy_is_imported(self):
  folder=self.root/'selection';folder.mkdir()
  text='Методика: МРТ.\nОписание: Синтетическая запись для выбора копии.'
  (folder/'a.txt').write_text(text,encoding='utf8')
  (folder/'b.txt').write_text(text,encoding='utf8')
  (folder/'c.txt').write_text('Синтетический отдельный шаблон, который исключён.',encoding='utf8')
  dlg=ImportPreviewDialog(None,self.lib,scan([folder]))
  self.assertEqual([x.title for x in dlg.selected()],['a','c'])
  dlg.tree.topLevelItem(2).setCheckState(0,Qt.CheckState.Unchecked)
  dlg.tree.topLevelItem(1).setCheckState(0,Qt.CheckState.Checked)
  self.assertEqual([x.title for x in dlg.selected()],['b'])
  for widget,value in [(dlg.modality,'КТ'),(dlg.category,'ГМ'),(dlg.modality,'МРТ'),(dlg.category,'Автоматически')]:
   widget.setCurrentText(value);self.assertEqual([x.title for x in dlg.selected()],['b'])
  dlg.tree.topLevelItem(1).setCheckState(0,Qt.CheckState.Unchecked)
  self.assertFalse(dlg.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled())
  dlg.modality.setCurrentText('Автоматически');self.assertEqual(dlg.selected(),[])
  dlg.tree.topLevelItem(1).setCheckState(0,Qt.CheckState.Checked)
  result=import_selected(self.lib,dlg.selected());self.assertEqual(result['templates'],1)
  self.assertEqual(self.lib.db.execute('SELECT title FROM templates WHERE source LIKE ?',(str(folder)+'%',)).fetchall(),[('b',)])
  dlg.close()
  repeat=ImportPreviewDialog(None,self.lib,scan([folder]))
  # A duplicate already in the database cannot be reselected.
  self.assertFalse(repeat.tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsUserCheckable)
  self.assertFalse(repeat.tree.topLevelItem(1).flags() & Qt.ItemFlag.ItemIsUserCheckable)
  repeat.close()
 def test_unknown_import_modality_never_inferred_as_ct(self):
  folder=self.root/'mixed';folder.mkdir()
  text='Методика: МРТ. Сравнение с предыдущей КТ.\nОписание: Синтетическая уникальная проверочная строка для индекса.'
  (folder/'МРТ поясничного отдела.txt').write_text(text,encoding='utf8')
  (folder/'КТ поясничного отдела.txt').write_text('Методика: КТ. Сравнение с предыдущей МРТ.\nОписание: Синтетическая обратная проверочная строка для индекса.',encoding='utf8')
  parsed=scan([folder]);plan=prepare(self.lib,parsed);self.assertEqual([x.modality for x in plan],['',''])
  self.assertEqual(prepare(self.lib,parsed,'МРТ')[0].modality,'МРТ')
  self.assertEqual(prepare(self.lib,parsed,'КТ')[0].modality,'КТ')
  import_selected(self.lib,plan)
  row=self.lib.db.execute("SELECT id FROM templates WHERE title='МРТ поясничного отдела'").fetchone()[0]
  other=self.lib.db.execute("SELECT id FROM templates WHERE title='КТ поясничного отдела'").fetchone()[0]
  source='template:'+str(row);other_source='template:'+str(other)
  idx=ContextIndex(self.lib)
  try:
   self.assertEqual(next(r[3] for r in idx.records() if r[0]==source),'Не определён')
   self.assertEqual(idx.db.execute('SELECT DISTINCT modality FROM windows WHERE source_id=?',(source,)).fetchall(),[('Не определён',)])
   self.assertEqual(idx.db.execute('SELECT DISTINCT modality FROM windows WHERE source_id=?',(other_source,)).fetchall(),[('Не определён',)])
   for mode in ('КТ','МРТ'):
    self.assertFalse(any(x['source_id']==source for x in idx.retrieve('Синтетическая уникальная',kind=mode)))
    self.assertFalse(any(x['source_id']==other_source for x in idx.retrieve('Синтетическая обратная',kind=mode)))
   # A confirmed MRI label is honored and the existing index gets repaired.
   with self.lib.db:self.lib.db.execute("UPDATE template_import_meta SET modality='МРТ' WHERE template_id=?",(row,))
   idx.sync();self.assertEqual(idx.db.execute('SELECT DISTINCT modality FROM windows WHERE source_id=?',(source,)).fetchall(),[('МРТ',)])
   # Legacy sources without import metadata retain their previous inference.
   with self.lib.db:self.lib.db.execute('DELETE FROM template_import_meta WHERE template_id=?',(row,))
   idx.sync();self.assertEqual(next(r[3] for r in idx.records() if r[0]==source),'КТ')
  finally:idx.close()
 def test_named_collections_not_year_substrings(self):
  root=self.root/'Export-20061231';root.mkdir()
  (root/'КТ-2006.txt').write_text('Синтетический датированный шаблон КТ.',encoding='utf8')
  for name in ('ЛДЦ МИБС','Шаблоны МРТ-2006','ЛДЦ'):
   sub=root/name;sub.mkdir();(sub/'skip.txt').write_text('Синтетически исключённый шаблон.',encoding='utf8')
  with zipfile.ZipFile(root/'Export-2006.zip','w') as z:
   z.writestr('batch2006/КТ-2006.txt','Другой синтетический датированный шаблон КТ.')
   z.writestr('Шаблоны МРТ-2006/skip.txt','Исключённая коллекция.')
  with zipfile.ZipFile(root/'ЛДЦ МИБС.zip','w') as z:z.writestr('test.txt','Исключённый архив.')
  rows=scan([root]);self.assertEqual(sum(r.status=='new' for r in rows),2)
  self.assertEqual(sum(r.status=='excluded' for r in rows),5)
  plan=prepare(self.lib,rows);self.assertEqual(import_selected(self.lib,plan)['templates'],2)
 def test_exact_duplicates_and_preserved_variants(self):
  base='Методика: КТ.\nОписание: синтетический размер 4x5 мм, без отека.';ids=[]
  for i,(text,category,mode) in enumerate([(base,'ГМ','КТ'),(base,'ГМ','КТ'),(base.replace('без','с'),'ГМ','КТ'),(base.replace('4x5','5x5'),'ГМ','КТ'),(base.replace('\n',' '),'ГМ','КТ'),(base,'ГМ','МРТ'),(base,'ОМТ','КТ')]):
   with self.lib.db:
    cur=self.lib.db.execute('INSERT INTO templates(title,category,content,source) VALUES(?,?,?,?)',(f'Синтетический {i}',category,text,f'Google Drive: synthetic-{i}'));ids.append(cur.lastrowid)
    self.lib.db.execute('INSERT INTO template_folders(template_id,folder_path,fingerprint) VALUES(?,?,NULL)',(cur.lastrowid,f'{mode}/{category}/Папка {i}'))
    self.lib.db.execute('INSERT INTO template_import_meta(template_id,modality,content_sha256) VALUES(?,?,?)',(cur.lastrowid,mode,''))
  groups=[g for g in group_duplicates(self.lib) if any(r[0] in ids for r in g)];self.assertEqual([[r[0] for r in g] for g in groups],[[ids[0],ids[1]]]);dlg=DuplicatePreviewDialog(None,groups);self.assertEqual(len(dlg.selected()),1);dlg.reject()
  old=self.count();result=remove_duplicates(self.lib,groups);self.assertEqual(result['deleted'],1);self.assertEqual(self.count(),old-1);self.assertIsNotNone(self.lib.get_template(ids[0]));self.assertIsNone(self.lib.get_template(ids[1]));self.assertTrue(all(self.lib.get_template(i) for i in ids[2:]));self.assertTrue(result['backup'].is_file())
  with closing(sqlite3.connect(result['backup'])) as db:self.assertEqual(db.execute('SELECT count(*) FROM templates WHERE id IN (?,?)',(ids[0],ids[1])).fetchone()[0],2)
  self.assertFalse(self.lib.import_full_protocol('Синтетический 1','ГМ',base,'Google Drive: synthetic-1'))
  self.lib.db.close();self.lib=app.PhraseLibrary();self.assertIsNone(self.lib.get_template(ids[1]));self.assertEqual(self.lib.db.execute('SELECT count(*) FROM template_deleted_duplicates').fetchone()[0],1)

if __name__=='__main__':unittest.main()

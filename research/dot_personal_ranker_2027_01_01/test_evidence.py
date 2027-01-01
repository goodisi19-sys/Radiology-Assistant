"""Synthetic action semantics: no user files and no app/runtime modification."""
import sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
from evidence import Evidence,eligible
class EvidenceTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'synthetic.sqlite';self.e=Evidence(self.path)
 def tearDown(self):self.e.close();self.tmp.cleanup()
 def test_changed_save_favorite_dedup_reversal_and_restart(self):
  old='Выполнено плановое описание.';new='Выполнено последовательное описание.';third='Выполнено краткое описание.'
  a='Суставы';m='МРТ'
  self.assertTrue(all(eligible(x) for x in (old,new,third)))
  self.assertEqual(self.e.score(old,a,m),0);self.assertEqual(self.e.score(new,a,m),0)
  # No event for imported draft, auto-save, opening file, or unaccepted suggestion.
  self.assertFalse(self.e.record('import','draft',[old],a,m))
  self.assertFalse(self.e.record('autosave','draft',[new],a,m))
  self.assertFalse(self.e.corrected('cancel',old,new,a,m,False))
  self.assertTrue(self.e.saved('doc',new,a,m,old))
  score=self.e.score(new,a,m);self.assertEqual(score,2);self.assertEqual(self.e.score(old,a,m),0)
  for _ in range(10):self.e.saved('doc',new,a,m,old)
  self.e.saved('copy',new,a,m,old);self.e.favorited('fav',new,a,m)
  self.assertEqual(self.e.score(new,a,m),score)
  self.assertEqual(self.e.score(new,a,'КТ'),0)
  self.e.close();self.e=Evidence(self.path);self.assertEqual(self.e.score(new,a,m),score)
  self.e.remove('favorite','fav');self.e.remove('save','copy')
  self.e.saved('doc',third,a,m,new)
  self.assertEqual(self.e.score(new,a,m),0);self.assertEqual(self.e.score(third,a,m),2)
  self.e.favorited('favorite only',old,a,m);self.assertEqual(self.e.score(old,a,m),1.5)
  self.e.remove('favorite','favorite only');self.assertEqual(self.e.score(old,a,m),0)
 def test_critical_and_cancelled_evidence(self):
  a='ГМ';m='МРТ'
  for i,s in enumerate(['Очаг размером 4x5 мм.','Слева определяется выпот.','Отек костного мозга отсутствует.','Методика: МРТ.','Фамилия пациента: Синтетическая.']):
   self.assertEqual(self.e.score(s,a,m),0);self.assertFalse(self.e.favorited(str(i),s,a,m))
  replacement='Последовательно';self.assertFalse(self.e.corrected('word','Последователно',replacement,a,m,False))
  self.assertTrue(self.e.corrected('word','Последователно',replacement,a,m,True))
  self.assertEqual(self.e.score(replacement,a,m),3)
  self.e.remove('correction','word');self.assertEqual(self.e.score(replacement,a,m),0)
  rows=self.e.db.execute('SELECT digest FROM choices').fetchall();self.assertTrue(all(len(x[0])==64 for x in rows))
if __name__=='__main__':unittest.main()

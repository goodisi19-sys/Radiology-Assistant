import os,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
from style_memory import StyleMemory,StyleSession,eligible
OLD='Выполнено плановое описание.'
NEW='Выполнено последовательное описание.'
THIRD='Выполнено краткое описание.'
AREA='ГМ';MODE='МРТ'
def candidate(phrase,area=AREA,mode=MODE,score=10,source='Библиотека'):
    return {'phrase':phrase,'suffix':phrase.split(' ',1)[1],'area':area,'modality':mode,'lexical_score':score,'source':source,'personal':False}
# Two-word real prefix is used in evaluation.
A='Учебная контрольная формулировка применяется для отдельной проверки.'
B='Учебная контрольная формулировка подготовлена для отдельной проверки.'
def c(phrase,**kwargs):
    value=candidate(phrase,**kwargs);value['suffix']=phrase[len('Учебная контрольная '):];return value

class TestStyleMemory(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'style.db';self.m=StyleMemory(self.path);self.s=StyleSession(self.m)
        self.report=Path(self.tmp.name)/'private-report.txt'
    def tearDown(self):
        self.m.close();self.tmp.cleanup()
    def score(self,text,mode=MODE):return self.m.score(text,AREA,mode)
    def test_scaffold_not_learned_and_revision_updates(self):
        self.s.opened(OLD)
        self.assertFalse(self.s.saved(self.report,OLD,AREA,MODE))
        self.assertFalse(self.s.starred('1',OLD,AREA,MODE))
        self.assertEqual(self.score(OLD),0)
        self.assertTrue(self.s.saved(self.report,NEW,AREA,MODE))
        self.assertTrue(self.s.starred('1',NEW,AREA,MODE))
        self.assertEqual(self.score(NEW),2)
        self.assertEqual(self.score(NEW,'КТ'),0)
        self.s.opened(NEW)
        self.s.saved(self.report,NEW,AREA,MODE)
        self.assertEqual(self.score(NEW),2)
        self.s.saved(self.report,THIRD,AREA,MODE)
        self.assertEqual(self.score(NEW),1.5)
        self.s.removed('1')
        self.assertEqual(self.score(NEW),0)
        self.assertEqual(self.score(THIRD),2)
    def test_no_unknown_scope_or_clinical_facts(self):
        for phrase in ('Очаг размером 4x5 мм.','Слева определяется выпот.','Отек костного мозга отсутствует.','Методика: МРТ.'):
            self.assertFalse(eligible(phrase))
            self.s.opened('')
            self.assertFalse(self.s.saved(self.report,phrase,AREA,MODE))
        self.s.opened('')
        self.assertFalse(self.s.saved(self.report,NEW,AREA,''))
        self.assertFalse(self.s.saved(self.report,NEW,'Другие исследования',MODE))
        self.assertFalse(self.m.correction('c','Последователно','Последовательно',AREA,MODE,False))
        self.assertTrue(self.m.correction('c','Последователно','Последовательно',AREA,MODE,True))
        self.assertEqual(self.score('Последовательно'),3)
        self.m.close();self.m=StyleMemory(self.path)
        self.assertEqual(self.score('Последовательно'),3)
        raw=self.path.read_bytes()
        for value in ('Последовательно',str(self.report),NEW):
            self.assertNotIn(value.encode(),raw)
    def test_exact_scoped_existing_candidate_only(self):
        self.assertTrue(eligible(A));self.assertTrue(eligible(B))
        options=[c(A),c(B)]
        self.s.opened(A);self.s.saved(self.report,B,AREA,MODE)
        self.assertEqual(self.m.rank(options,'Учебная контрольная ',AREA,MODE),options)
        self.assertEqual(self.m.rank(options,'Учебная контрольная ',AREA,MODE,enabled=True),options[::-1])
        self.assertEqual(self.m.rank(options,'Учебная контрольная ',AREA,'КТ',enabled=True),options)
        self.assertEqual(self.m.rank([options[0]],'Учебная контрольная ',AREA,MODE,enabled=True),options[:1])
        unsafe=c('Учебная контрольная формулировка дополнена: очаг 5 мм.')
        mixed=[unsafe,options[1]]
        self.assertEqual(self.m.rank(mixed,'Учебная контрольная ',AREA,MODE,enabled=True),mixed)
        mismatch=[options[0],c(B,mode='КТ')]
        self.assertEqual(self.m.rank(mismatch,'Учебная контрольная ',AREA,MODE,enabled=True),mismatch)
        stronger=[c(A,score=15),c(B,score=10)]
        self.assertEqual(self.m.rank(stronger,'Учебная контрольная ',AREA,MODE,enabled=True),stronger)
if __name__=='__main__':unittest.main()

import os,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
from scoped_slots import ScopedCurated,propose,valid_suffix
PREFIX='На уровне ';AREA='Позвоночник';MODE='МРТ'
SOURCE='На уровне L4-L5 определяется грыжа справа размерами 12x14 мм.'
BASE='На уровне L4-L5 определяется протрузия слева размером 5 мм.'
def prepare(source=SOURCE,baseline=BASE,**kw):
    d=dict(prefix=PREFIX,area=AREA,mode=MODE,explicit_action=True,origin='save');d.update(kw)
    return propose(source,baseline,**d)
class ScopedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'synthetic.sqlite';self.db=ScopedCurated(self.path)
    def tearDown(self):self.db.close();self.tmp.cleanup()
    def suggest(self,mode=MODE,area=AREA,section='description',enabled=True,before=PREFIX,after=''):
        return self.db.suggest(before,after,area,mode,section,enabled=enabled)
    def test_explicit_revision_only_and_persistence(self):
        self.assertIsNone(prepare(baseline=SOURCE))
        self.assertIsNone(prepare(baseline=SOURCE.lower().rstrip('.')))
        self.assertIsNone(prepare(baseline=None))
        self.assertIsNone(prepare(explicit_action=False))
        self.assertIsNone(prepare(origin='autosave'))
        self.assertIsNone(prepare(mode=''))
        self.assertIsNone(prepare(area='Другие исследования'))
        p=prepare();self.assertIsNotNone(p)
        self.assertFalse(self.db.approve(p,approved=False));self.assertFalse(self.suggest())
        self.assertTrue(self.db.approve(p,approved=True));self.assertFalse(self.db.approve(p,approved=True))
        result=self.suggest();self.assertEqual(len(result),1)
        for marker in ('[уровень]','[находка]','[сторона]','[размер]'):self.assertIn(marker,result[0]['suffix'])
        for val in ('L4-L5','грыжа','справа','12x14'):self.assertNotIn(val,result[0]['suffix'])
        self.assertFalse(self.suggest(enabled=False));self.assertFalse(self.suggest(mode='КТ'))
        self.assertFalse(self.suggest(area='ГМ'));self.assertFalse(self.suggest(section='method'))
        self.assertFalse(self.suggest(section='conclusion'));self.assertFalse(self.suggest(after='имеются данные'))
        self.assertFalse(self.suggest(before='На уровн '))
        self.db.close();self.db=ScopedCurated(self.path)
        self.assertEqual(self.suggest(),result);self.db.remove(result[0]['id']);self.assertFalse(self.suggest())
        raw=self.path.read_bytes();self.assertNotIn(SOURCE.encode(),raw)
    def test_unsafe_patient_specific_unsupported_findings_fail_closed(self):
        for text in ('На уровне L4-L5 грыжа не определяется.','На уровне L4-L5 определяется отек справа.',
                     'На уровне L4-L5 сигнал гиперинтенсивный.','На уровне L4-L5 определяется образование с контрастированием.',
                     'На уровне L4-L5 контуры неровные.','На уровне L4-L5 определяется грыжа справа размерами 3 мм, вероятно.',
                     'На уровне L4-L5 определяется ФИО пациента.','На уровне L4-L5 Иванов Иван Иванович.'):
            self.assertIsNone(prepare(text),text)
        self.assertFalse(valid_suffix('не определяется [находка].'))
        self.assertFalse(valid_suffix('[размер] мм.'))
    def test_explicit_scoped_ct_variant(self):
        p=prepare(mode='КТ');self.assertTrue(self.db.approve(p,approved=True))
        self.assertEqual(len(self.suggest(mode='КТ')),1);self.assertFalse(self.suggest())
        self.assertTrue(self.db.approve(prepare(),approved=True))
        self.assertEqual(len(self.suggest()),1);self.assertEqual(len(self.suggest(mode='КТ')),1)
if __name__=='__main__':unittest.main()

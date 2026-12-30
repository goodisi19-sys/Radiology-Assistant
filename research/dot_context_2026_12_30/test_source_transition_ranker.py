import pathlib,sys,unittest
ROOT=pathlib.Path(__file__).parent;sys.path.insert(0,str(ROOT.parents[1]))
from source_transition_ranker import SourceTransitionRanker
A='Суставная щель прослеживается на всем протяжении.';B='Суставные поверхности имеют достаточно четкие контуры.'
def row(phrase,suffix,source='Библиотека',personal=False):return {'phrase':phrase,'suffix':suffix,'area':'Суставы','modality':'МРТ','source':source,'personal':personal}
BASE=row('Структура мягких тканей обычная.','обычная.');GOOD=row('Структура мягких тканей однородная.','однородная.');WRONG=row('Структура мягких тканей неоднородная слева.','неоднородная слева.')
class Test(unittest.TestCase):
 def model(self,*extra):return SourceTransitionRanker([('template:1',A+'\n'+B+'\n'+GOOD['phrase'],'Суставы','МРТ',False,'Библиотека'),*extra])
 def test_exact(self):self.assertEqual(self.model().bonus([A,B],'Структура мягких тканей ',[BASE,GOOD],'Суставы','МРТ'),{1:1.5})
 def test_no_context(self):self.assertEqual(self.model().bonus([A],'Структура мягких тканей ',[BASE,GOOD],'Суставы','МРТ'),{})
 def test_negated_context(self):self.assertEqual(self.model().bonus([A.replace('прослеживается','не прослеживается'),B],'Структура мягких тканей ',[BASE,GOOD],'Суставы','МРТ'),{})
 def test_do_not_change_medical_facts(self):self.assertEqual(self.model(('template:2',A+'\n'+B+'\n'+WRONG['phrase'],'Суставы','МРТ',False,'Библиотека')).bonus([A,B],'Структура мягких тканей ',[BASE,WRONG],'Суставы','МРТ'),{})
 def test_incomplete_prefix(self):self.assertEqual(self.model().bonus([A,B],'Структура мягких ткан',[BASE,GOOD],'Суставы','МРТ'),{})
 def test_prefix_mismatch(self):self.assertEqual(self.model().bonus([A,B],'Структура иных тканей ',[BASE,GOOD],'Суставы','МРТ'),{})
 def test_wrong_region(self):self.assertEqual(self.model().bonus([A,B],'Структура мягких тканей ',[BASE,GOOD],'ГМ','МРТ'),{})
 def test_exclude_source(self):self.assertEqual(self.model().bonus([A,B],'Структура мягких тканей ',[BASE,GOOD],'Суставы','МРТ',exclude_source='template:1'),{})
 def test_ambiguous_source(self):self.assertEqual(self.model(('template:2',A+'\n'+B+'\n'+BASE['phrase'],'Суставы','МРТ',False,'Библиотека')).bonus([A,B],'Структура мягких тканей ',[BASE,GOOD],'Суставы','МРТ'),{})
 def test_no_deprioritize_personal(self):self.assertEqual(self.model().bonus([A,B],'Структура мягких тканей ',[dict(BASE,personal=True,source='Личный стандарт'),GOOD],'Суставы','МРТ'),{})
if __name__=='__main__':unittest.main()

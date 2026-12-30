"""Exercise the actual Qt editor, settings toggle and fallback using synthetic templates."""
import os,tempfile,time,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QCheckBox
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QTimer
import app
from ai_settings import AISettings

class SourceTransitionUITest(unittest.TestCase):
 def test_optin_actual_editor_ranking_and_tab(self):
  qt=QApplication.instance() or QApplication([])
  with tempfile.TemporaryDirectory() as tmp,patch.object(app,'app_data_dir',return_value=Path(tmp)):
   w=app.MainWindow();w.show();qt.processEvents()
   A='Суставные поверхности имеют достаточно четкие контуры.'
   B='Суставная щель прослеживается на всем протяжении.'
   C='Суставные поверхности отчетливо видны на изображениях.'
   D='Контуры суставной поверхности прослеживаются на всем протяжении.'
   P='Суставная капсула в зоне осмотра '
   first=P+'отчетливо визуализируется.';second=P+'визуализируется отчетливо.'
   try:
    self.assertNotEqual(w.library.get_setting('source_transition_rank'),'1');self.assertIsNone(w.source_transition._executor)
    with w.library.db:
     for title,body in [('МРТ Суставы эксперимент 1',A+'\n'+B+'\n'+first),('МРТ Суставы эксперимент 2',C+'\n'+D+'\n'+second)]:
      w.library.db.execute('INSERT INTO templates(title,category,content,source) VALUES(?,?,?,?)',(title,'Суставы',body,'Тестовый шаблон'))
    w.completion_index.sync()
    def enter(lines):
     original='МРТ Суставы\nОписание:\n'+'\n'.join(lines)+'\n'+P
     w.editor.setPlainText(original);cursor=w.editor.textCursor();cursor.movePosition(QTextCursor.MoveOperation.End);w.editor.setTextCursor(cursor);w.update_suggestions();qt.processEvents();return original
    enter([A,B]);baseline=list(w._library_options.values());chosen=next((x for x in baseline if x['phrase'] in (first,second)),None);self.assertIsNotNone(chosen)
    goal,lines=(second,[C,D]) if chosen['phrase']==first else (first,[A,B]);original=enter(lines)
    baseline=[x['phrase'] for x in w._library_options.values()];self.assertIn(goal,baseline)
    dialog=AISettings(w);box=next(b for b in dialog.findChildren(QCheckBox) if 'последовательности проверенных шаблонов' in b.text());self.assertFalse(box.isChecked());ticks=[];pulse=QTimer(w);pulse.setInterval(10);pulse.timeout.connect(lambda:ticks.append(time.perf_counter()));pulse.start();box.setChecked(True)
    self.assertEqual(w.library.get_setting('source_transition_rank'),'1')
    # Immediately after activation no index is available; baseline remains visible.
    self.assertEqual([x['phrase'] for x in w._library_options.values()],baseline)
    until=time.monotonic()+5
    while time.monotonic()<until and w.source_transition.ready(w.completion_index.generation) is None:QTest.qWait(50);qt.processEvents()
    self.assertIsNotNone(w.source_transition.ready(w.completion_index.generation));pulse.stop();self.assertGreater(len(ticks),3);print('transition_gui_tick_max_ms',round(max((b-a)*1000 for a,b in zip(ticks,ticks[1:])),2));w.update_suggestions();qt.processEvents()
    after=[x['phrase'] for x in w._library_options.values()]
    self.assertEqual(after[0],goal,(baseline,after));self.assertEqual(w.editor.toPlainText(),original)
    box.setChecked(False);w.update_suggestions();qt.processEvents()
    self.assertEqual([x['phrase'] for x in w._library_options.values()],baseline)
    box.setChecked(True);until=time.monotonic()+5
    while time.monotonic()<until and w.source_transition.ready(w.completion_index.generation) is None:QTest.qWait(50);qt.processEvents()
    w.update_suggestions();qt.processEvents();self.assertEqual(list(w._library_options.values())[0]['phrase'],goal)
    label=next(k for k,v in w._library_options.items() if v['phrase']==goal)
    self.assertIn(label,w.completion_model.stringList());popup=w.completer.popup();popup.setCurrentIndex(popup.model().index(w.completion_model.stringList().index(label),0))
    QTest.keyClick(w.editor,Qt.Key.Key_Tab);qt.processEvents();self.assertIn(goal,w.editor.toPlainText());self.assertTrue(w.editor.toPlainText().startswith(original));box.setChecked(False);dialog.close()
   finally:
    w.editor.document().setModified(False);w.close();qt.processEvents()

if __name__=='__main__':unittest.main()

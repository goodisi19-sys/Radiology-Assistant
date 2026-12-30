import threading,time,unittest
from source_transition_runtime import SourceTransitionRuntime,rank_completion_candidates
from source_transition_ranker import SourceTransitionRanker

class RuntimeTests(unittest.TestCase):
 def test_no_wait_and_stale_generation(self):
  entered=threading.Event();release=threading.Event()
  def build(rows):entered.set();release.wait(2);return rows
  service=SourceTransitionRuntime(build)
  try:
   started=time.perf_counter();self.assertFalse(service.request(1,lambda:[1]));self.assertLess(time.perf_counter()-started,.2)
   self.assertTrue(entered.wait(1));self.assertIsNone(service.ready(1));self.assertIsNone(service.ready(2))
   self.assertFalse(service.request(2,lambda:[2]));release.set()
   until=time.monotonic()+2
   while time.monotonic()<until and not service.request(2,lambda:[2]):time.sleep(.01)
   self.assertEqual(service.ready(2),(2,));self.assertIsNone(service.ready(1))
  finally:release.set();service.close()
 def test_disable_discards_running_result(self):
  release=threading.Event()
  service=SourceTransitionRuntime(lambda rows:(release.wait(2),rows)[1])
  try:
   service.request(1,lambda:[1]);service.disable();release.set()
   until=time.monotonic()+2
   while time.monotonic()<until and not service.request(1,lambda:[2]):time.sleep(.01)
   self.assertEqual(service.ready(1),(2,))
  finally:release.set();service.close()
 def test_failure_fallback_no_repeated_work(self):
  calls=[]
  def build(rows):calls.append(rows);raise ValueError('test')
  service=SourceTransitionRuntime(build)
  try:
   service.request(1,lambda:[1]);until=time.monotonic()+2
   while time.monotonic()<until and not service.request(1,lambda:[1]):time.sleep(.01)
   self.assertIsNone(service.ready(1));self.assertTrue(service.request(1,lambda:[1]));self.assertEqual(calls,[(1,)])
  finally:service.close()
 def test_disabled_matches_production_and_personal_order(self):
  candidates=[{'id':i,'score':i%3} for i in range(10)]
  expected=sorted(candidates,key=lambda c:-c['score']);self.assertEqual(rank_completion_candidates(candidates,lambda c:c['score']),expected)
  class R:
   def bonus(self,*args):return {1:1.5}
  result=rank_completion_candidates(candidates,lambda c:c['score'],ranker=R(),memory_score=lambda c:1 if c is expected[0] else 0)
  self.assertEqual(result,expected)
 def test_unchanged_candidate_set(self):
  class R:
   def bonus(self,*args):return {1:1.5}
  rows=[{'id':i} for i in range(12)]
  result=rank_completion_candidates(rows,lambda _:0,ranker=R());self.assertEqual(result,[rows[1],rows[0]]+rows[2:]);self.assertEqual([id(x) for x in result[8:]],[id(x) for x in rows[8:]])

if __name__=='__main__':unittest.main()

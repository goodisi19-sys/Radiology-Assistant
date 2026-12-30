"""Frozen full-catalog fixture through the actual production score composition."""
import json,os,pathlib,statistics,sys,tempfile,time
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[2];os.chdir(ROOT);sys.path.insert(0,str(ROOT))
import app
from context_retrieval import ContextIndex,norm
from phrase_memory import PhraseMemory
from source_transition_ranker import SourceTransitionRanker,protected_signature
from source_transition_runtime import rank_completion_candidates
fixture=pathlib.Path(sys.argv[1]).resolve();out=pathlib.Path(sys.argv[2]).resolve();rows=json.loads(fixture.read_text())

def metric(r):return {'n':len(r),'top1':sum(x==1 for x in r),'top3':sum(0<x<=3 for x in r),'mrr':round(sum(1/x for x in r if x)/len(r),4)}
base=[];new=[];leave=[];lat=[];changes=0;bad=0;missing=0
with tempfile.TemporaryDirectory() as td,patch.object(app,'app_data_dir',return_value=pathlib.Path(td)):
 lib=app.PhraseLibrary();memory=PhraseMemory(lib);idx=ContextIndex(lib);start=time.perf_counter();snapshot=tuple(idx.records());snapshot_ms=(time.perf_counter()-start)*1000;start=time.perf_counter();ranker=SourceTransitionRanker(snapshot);build_ms=(time.perf_counter()-start)*1000
 for row in rows:
  before=row['typed_prefix'];a=row['area'];m=row['modality'];cs=idx.suggest(before,'',a,m,30)
  gold=row['candidates'][row['gold']]['suffix'] if row['gold'] is not None else None
  def rank(seq):return next((i+1 for i,c in enumerate(seq[:8]) if gold is not None and norm(c['suffix'])==norm(gold)),0)
  mem={c['id']:memory.boost(before,c['phrase'],a,m) for c in cs};score=lambda c:c['lexical_score']+mem[c['id']]
  old=rank_completion_candidates(cs,score);base.append(rank(old));missing+=not old
  st=time.perf_counter();current=rank_completion_candidates(cs,score,ranker=ranker,prior_lines=row['prior'],typed_prefix=before,area=a,modality=m,memory_score=lambda c:mem[c['id']]);lat.append((time.perf_counter()-st)*1000);new.append(rank(current))
  class HeldOut:
   def bonus(self,*args):return ranker.bonus(*args,exclude_source=row['source'])
  held=rank_completion_candidates(cs,score,ranker=HeldOut(),prior_lines=row['prior'],typed_prefix=before,area=a,modality=m,memory_score=lambda c:mem[c['id']]);leave.append(rank(held))
  if old and current and old[0]['id']!=current[0]['id']:
   changes+=1;bad+= protected_signature(old[0]['suffix'])!=protected_signature(current[0]['suffix'])
 idx.close();lib.db.close()
result={'scope':'Production ContextIndex.suggest(30), actual PhraseMemory boost, default empty neural and legacy context scores, actual production ranking helper, top8, same real-prefix 1200 source-backed observations; no clinical validity claim.','baseline':metric(base),'opt_in':metric(new),'leave_source':metric(leave),'snapshot_ms':round(snapshot_ms,3),'build_ms':round(build_ms,3),'rank_helper_median_ms':round(statistics.median(lat),3),'rank_helper_p95_ms':round(sorted(lat)[int(.95*(len(lat)-1))],3),'changed_top1':changes,'structural_signature_mismatches':bad,'missing_candidates':missing}
out.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2))

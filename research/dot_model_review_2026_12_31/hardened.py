import json, os, pathlib, sys, tempfile, time, statistics
from unittest.mock import patch
ROOT=pathlib.Path('repo/research/dot_context_2026_12_30').resolve();REPO=ROOT.parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(REPO));os.chdir(REPO)
import app
from context_retrieval import ContextIndex
from source_transition_ranker_hardened import SourceTransitionRanker,protected_signature
from hybrid_safety import facts
from slot_phrases import safe_slot_suffix
fixture=REPO.parent/'fixture.json';out=REPO.parent/'hardened-subset.json';items=json.loads(fixture.read_text())[:180]
with tempfile.TemporaryDirectory() as td,patch.object(app,'app_data_dir',return_value=pathlib.Path(td)):
 lib=app.PhraseLibrary();idx=ContextIndex(lib);t=time.perf_counter();model=SourceTransitionRanker(idx.records());build=(time.perf_counter()-t)*1000;idx.close();lib.db.close()
print('transition build ms',round(build,2), 'keys',len(model._transitions),flush=True)

def metric(ranks):return {'n':len(ranks),'top1':sum(x==1 for x in ranks),'top3':sum(0<x<=3 for x in ranks),'mrr':round(sum(1/x for x in ranks if x)/len(ranks),4)}
base=[];known=[];leave=[];known_time=[];leave_time=[];unsafe=0;changes={'known':0,'leave':0}
for r in items:
 cs=r['candidates'][:8];g=r['gold'];b=g+1 if g is not None and g<len(cs) else 0;base.append(b);lex=[c['lexical_score'] for c in cs]
 for mode,ranks,lat in [('known',known,known_time),('leave',leave,leave_time)]:
  t=time.perf_counter();bonus=model.bonus(r['prior'],r['typed_prefix'],cs,r['area'],r['modality'],exclude_source=r['source'] if mode=='leave' else None);order=sorted(range(len(cs)),key=lambda i:-(lex[i]+bonus.get(i,0)));ranks.append(order.index(g)+1 if b else 0);lat.append((time.perf_counter()-t)*1000)
  if order[0]!=0:
   changes[mode]+=1;unsafe+=int(protected_signature(cs[order[0]]['suffix'])!=protected_signature(cs[0]['suffix']) or not safe_slot_suffix(cs[order[0]]['suffix']))
result={'scope':'Production library 497 templates, real typed prefix to cursor, prior source lines without target. Exact matching two prior lines, unique candidate, exact active prefix, same trust/category, expanded protected suffix signature equality vs incumbent, no new text. Excluded source from transition evidence in leave mode. Not clinical validation; source already in candidate index.', 'build_ms':round(build,2),'transition_keys':len(model._transitions),'lexical':metric(base),'known_library':metric(known),'leave_source':metric(leave),'known_improved':sum(0<x<b for x,b in zip(known,base)),'known_worsened':sum(x>b>0 for x,b in zip(known,base)),'leave_improved':sum(0<x<b for x,b in zip(leave,base)),'leave_worsened':sum(x>b>0 for x,b in zip(leave,base)),'known_median_ms':round(statistics.median(known_time),3),'known_p95_ms':round(sorted(known_time)[int(.95*(len(known_time)-1))],3),'leave_median_ms':round(statistics.median(leave_time),3),'protected_suffix_violations_in_changed_top1':unsafe,'changed_top1':changes};out.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2))

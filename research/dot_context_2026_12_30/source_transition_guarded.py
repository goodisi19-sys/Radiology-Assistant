"""Source-transition retrieval benchmark on actual full library. No generation."""
import collections, json, os, pathlib, re, statistics, sys, tempfile, time
from unittest.mock import patch
from rapidfuzz import fuzz
ROOT=pathlib.Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO));os.chdir(REPO)
import app
from context_retrieval import ContextIndex,norm
from radiology_ai import safe_lines
from document_context_rank import document_context_score
from hybrid_safety import facts

fixture=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'full-probe-fixture.json';fixture=fixture.resolve();items=json.loads(fixture.read_text());out=ROOT/'source-transition-guarded.json'
STOP={'и','в','на','с','по','для','от','при','или','не','без','до','под','из'}
def words(s):return set(norm(s).split())-STOP

def build():
 data=collections.defaultdict(list)
 with tempfile.TemporaryDirectory() as td,patch.object(app,'app_data_dir',return_value=pathlib.Path(td)):
  lib=app.PhraseLibrary();idx=ContextIndex(lib)
  for source,text,area,mod,*other in idx.records():
   lines=list(safe_lines(text))
   for pos,line in enumerate(lines):
    prev=tuple(norm(x) for x in lines[max(0,pos-4):pos] if len(words(x))>=4)
    if not prev:continue
    for phrase in re.split(r';\s*|(?<=[.!?])\s+',line):
     n=norm(phrase)
     if n:data[n].append((source,area,mod,prev))
  idx.close();lib.db.close()
 return data

def match(q,p):
 # Ordered contiguous earlier context. One generic line is insufficient unless strong, rare evidence.
 best=0
 for i in range(len(q)):
  for j in range(len(p)):
   if len(words(q[i]))<4 or len(words(p[j]))<4:continue
   s=float(q[i]==p[j])
   if s<.92:continue
   value=s
   if i>0 and j>0 and len(words(q[i-1]))>=4 and len(words(p[j-1]))>=4:
    prev=float(q[i-1]==p[j-1])
    if prev>=.9:value+=prev
   best=max(best,value)
 return best

def metric(ranks):return {'n':len(ranks),'top1':sum(x==1 for x in ranks),'top3':sum(0<x<=3 for x in ranks),'mrr':round(sum(1/x for x in ranks if x)/len(ranks),4)}
index=build();print('index phrases',len(index),flush=True);base=[];known=[];leave=[];known_time=[];leave_time=[]
for i,r in enumerate(items):
 cs=r['candidates'][:8];g=r['gold'];b=g+1 if g is not None and g<len(cs) else 0;base.append(b);q=tuple(norm(x) for x in r['prior'] if len(words(x))>=4);lex=[c['lexical_score'] for c in cs];doc='\n'.join(r['prior'])+'\n'+r['context']+' '
 for mode,ranks,lat in [('known',known,known_time),('leave_source',leave,leave_time)]:
  t=time.perf_counter();scores=[]
  for c in cs:
   score=max((match(q,prior) for src,a,m,prior in index.get(norm(c['phrase']),[]) if (mode=='known' or src!=r['source']) and (not a or a==r['area']) and (not m or not r['modality'] or m==r['modality'])),default=0)
   # Extremely conservative: context bonus only for >= two strong consecutive previous lines.
   scores.append(min(1.5,score*.75) if score>=1.8 and facts(c["suffix"])==facts(cs[0]["suffix"]) else 0)
  order=sorted(range(len(cs)),key=lambda j:-(lex[j]+scores[j]));ranks.append(order.index(g)+1 if b else 0);lat.append((time.perf_counter()-t)*1000)
 if (i+1)%200==0:print(i+1,flush=True)
result={'scope':'Production bundled library; source-transition table from template prior lines; known-library mode allows actual source already in index, leave-source mode excludes that source from transition evidence only (same candidate list). Both source-backed not clinical validation; exact two consecutive prior lines; fact-counter equality vs incumbent suffix; fixed threshold, no fit on test. No production change.', 'lexical':metric(base),'known_library':metric(known),'leave_source':metric(leave),'known_improved':sum(0<x<b for x,b in zip(known,base)),'known_worsened':sum(x>b>0 for x,b in zip(known,base)),'leave_improved':sum(0<x<b for x,b in zip(leave,base)),'leave_worsened':sum(x>b>0 for x,b in zip(leave,base)),'known_median_ms':round(statistics.median(known_time),3),'known_p95_ms':round(sorted(known_time)[int(.95*(len(known_time)-1))],3),'leave_median_ms':round(statistics.median(leave_time),3)};out.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2))

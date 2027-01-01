"""Grouped out-of-fold screening: no runtime changes, no patient records.
Candidate retrieval still uses the fixed bundled library by design. Training
labels and transition evidence never see held-out source families.
"""
import os,sys,re,math,json,time,statistics,tempfile,hashlib,resource
from pathlib import Path
from collections import defaultdict, Counter
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];os.chdir(ROOT)
sys.path[:0]=[str(ROOT),str(ROOT/'research/dot_context_2026_12_30')]
import numpy as np
import app
from probe_context import build
from context_retrieval import ContextIndex,norm,safe_suffix
from source_transition_ranker import SourceTransitionRanker,protected_signature
from slot_phrases import safe_slot_suffix

def percent(v):return {'p50':round(statistics.median(v),3),'p95':round(sorted(v)[int(.95*(len(v)-1))],3)}
def metrics(r):return {'n':len(r),'top1':sum(x==1 for x in r),'top3':sum(0<x<=3 for x in r),'mrr':round(sum(1/x for x in r if x)/max(1,len(r)),4)}
def shingles(text):
 w=norm(text).split();return set(zip(w,w[1:],w[2:]))
def sim(a,b):
 return len(a&b)/max(1,len(a|b))
# A coarse area+modality grouping avoids learning different versions of
# substantially the same type of examination. Merge groups containing
# strong cross-area near duplicates before assigning folds.
def families(records):
 groups={k:(a,m) for k,b,a,m,*_ in records};parent={g:g for g in groups.values()}
 def find(a):
  while a!=parent[a]:a=parent[a]
  return a
 def merge(a,b):
  a,b=find(a),find(b)
  if a!=b:parent[max(a,b)]=min(a,b)
 reps=[(k,shingles(b)) for k,b,*_ in records if k.startswith('template:')]
 merged=0
 for i,(k,a) in enumerate(reps):
  for j,b in reps[:i]:
   if find(groups[k])==find(groups[j]) or min(len(a),len(b))<12:continue
   if min(len(a),len(b))<.70*max(len(a),len(b)):continue
   if sim(a,b)>=.70:merge(groups[k],groups[j]);merged+=1
 return {k:find(g) for k,g in groups.items()},merged

def allowed(x,c,inc):
 # Same source trust and protected signature as baseline, exact active
 # prefix, same area/modality when known, no new unsafe suffix. No generative text.
 p=norm(x['typed_prefix']);s=c['suffix']
 return (c.get('source')==inc.get('source') and c.get('personal')==inc.get('personal')
  and safe_suffix(s,x['typed_prefix']) and safe_slot_suffix(s)
  and protected_signature(s)==protected_signature(inc['suffix'])
  and norm(c['phrase']).startswith(p+' ')
  and (not x['area'] or not c.get('area') or x['area']==c['area'])
  and (not x['modality'] or not c.get('modality') or x['modality']==c['modality']))
def feature(x,c,i,inc):
 prior=set(norm(' '.join(x['prior'][-2:])).split());suffix=set(norm(c['suffix']).split())
 prefix=norm(x['typed_prefix'])
 return np.array([max(-10,min(10,c['lexical_score']-inc['lexical_score']))/10,1/(i+1),
  float(norm(c['phrase']).startswith(prefix+' ')),float(c.get('area')==x['area']),
  float(c.get('modality')==x['modality']),len(prior&suffix)/max(1,len(suffix)),
  min(1,len(suffix)/20),min(1,math.log1p(c.get('frequency',1))/5)],dtype=np.float64)
def pack(x):
 cs=x['candidates'][:8];inc=cs[0];ok=[0]+[i for i in range(1,len(cs)) if allowed(x,cs[i],inc)]
 return cs,ok,np.stack([feature(x,c,i,inc) for i,c in enumerate(cs)])
def fit(pairs):
 # Fixed regularization and step count; no tuning on held-out folds.
 if not pairs:return np.zeros(8)
 d=np.stack(pairs);w=np.zeros(d.shape[1])
 for _ in range(250):
  z=np.clip(d@w,-30,30);grad=-(d.T@(1/(1+np.exp(z))))/len(d)+.08*w;w-=.25*grad
 return w

def main():
 with tempfile.TemporaryDirectory() as td,patch.object(app,'app_data_dir',return_value=Path(td)):
  lib=app.PhraseLibrary();idx=ContextIndex(lib);records=list(idx.records());idx.close();lib.db.close()
 samples,info=build(1200,True,True)
 group,merges=families(records);counts=Counter(group[x['source']] for x in samples);fold_count=min(5,len(counts))
 if fold_count<2:raise RuntimeError('not enough independent families')
 # Deterministically balance fold size, no labels used.
 folds=[[] for _ in range(fold_count)];sizes=[0]*fold_count
 for g,n in sorted(counts.items(), key=lambda p:(-p[1],str(p[0]))):
  i=min(range(fold_count),key=lambda j:(sizes[j],j));folds[i].append(g);sizes[i]+=n
 prepared=[pack(x) for x in samples]
 results={k:[] for k in ('lexical','hardened_train_families','learned')};lat=[];hardened_lat=[]
 improvements=Counter();worsened=Counter();protected_violations=0;fold_details=[]
 for f,testgroups in enumerate(folds):
  testgroups=set(testgroups);train=[i for i,x in enumerate(samples) if group[x['source']] not in testgroups];test=[i for i,x in enumerate(samples) if group[x['source']] in testgroups]
  pairs=[]
  for i in train:
   x=samples[i];g=x['gold'];cs,ok,features=prepared[i]
   if g is None or g not in ok:continue
   for j in ok:
    if j!=g:pairs.append(features[g]-features[j])
  w=fit(pairs);ranker=SourceTransitionRanker([r for r in records if group[r[0]] not in testgroups])
  franks={k:[] for k in results}
  for i in test:
   x=samples[i];cs,ok,features=prepared[i];g=x['gold'];base=g+1 if g is not None and g<len(cs) else 0
   st=time.perf_counter();bonus=ranker.bonus(x['prior'],x['typed_prefix'],cs,x['area'],x['modality']);horder=sorted(range(len(cs)),key=lambda j:-(cs[j]['lexical_score']+bonus.get(j,0)));hardened_lat.append((time.perf_counter()-st)*1000)
   st=time.perf_counter();_,eligible,live=pack(x);scores=live@w
   # Only permute eligible ranks, leave others at their original positions.
   ordered=list(range(len(cs)))
   for at,j in zip(eligible,sorted(eligible,key=lambda j:(-scores[j],j))):ordered[at]=j
   lat.append((time.perf_counter()-st)*1000)
   for label,order in [('lexical',list(range(len(cs)))),('hardened_train_families',horder),('learned',ordered)]:
    rank=order.index(g)+1 if base else 0;franks[label].append(rank);results[label].append(rank)
    improvements[label]+=0<rank<base;worsened[label]+=rank>base>0
   if ordered[0]!=0:
    protected_violations+=not allowed(x,cs[ordered[0]],cs[0])
  fold_details.append({'fold':f,'train_cases':len(train),'test_cases':len(test),'train_pairs':len(pairs),'test_families':len(testgroups),'metrics':{k:metrics(v) for k,v in franks.items()}})
 report={'scope':'grouped out-of-fold ranking labels and source transition evidence; retrieval library indexed (not clinical validation); no test tuning, no patient records','cases':len(samples),'retrieval_misses':info['missing_gold'],'family_count':len(counts),'cross_family_merges':merges,'fold_sizes':sizes,'metrics':{k:metrics(v) for k,v in results.items()},'improved':dict(improvements),'worsened':dict(worsened),'protected_violations_changed_top1':int(protected_violations),'learned_ms':percent(lat),'hardened_ms':percent(hardened_lat),'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'folds':fold_details}
 (Path(__file__).parent/'grouped-results.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()

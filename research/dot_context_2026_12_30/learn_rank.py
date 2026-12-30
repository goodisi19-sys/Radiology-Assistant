"""Experimental pairwise learner. Source-held-out, context-held-out; no clinical deployment."""
import json,sys,hashlib,time,re,statistics,pathlib,math
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from tokenizers import Tokenizer
import onnxruntime as ort
ROOT=pathlib.Path(__file__).parent
REPO=ROOT.parents[1];sys.path.insert(0,str(REPO));from document_context_rank import document_context_score
from context_retrieval import norm

# Source-based split is deterministic and independent of outcome, no patient records used.
fixture=pathlib.Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'learning-probe-fixture.json'; output=pathlib.Path(sys.argv[2]) if len(sys.argv)>2 else ROOT/'learn-rank-summary.json'; rows=json.loads(fixture.read_text());split=lambda s:int(hashlib.sha256(('dot-rad-source-v1:'+s).encode()).hexdigest()[:8],16)%5
hold=[r for r in rows if split(r['source'])==0];valid=[r for r in rows if split(r['source'])==1];excluded_context={r['context'] for r in hold+valid};excluded_gold={norm(r['candidates'][r['gold']]['phrase']) for r in hold+valid if r['gold'] is not None};train=[r for r in rows if split(r['source'])>=2 and r['context'] not in excluded_context and r['gold'] is not None and norm(r['candidates'][r['gold']]['phrase']) not in excluded_gold]
print('split train/validation/test',len(train),len(valid),len(hold),'unique sources',*[len(set(r['source'] for r in ds)) for ds in [train,valid,hold]],flush=True)

def embedding_model():
 p=REPO/'models/rubert-tiny2';opt=ort.SessionOptions();opt.intra_op_num_threads=2;opt.inter_op_num_threads=1;opt.log_severity_level=3;s=ort.InferenceSession(str(p/'model.int8.onnx'),sess_options=opt,providers=['CPUExecutionProvider']);t=Tokenizer.from_file(str(p/'tokenizer.json'));t.enable_truncation(max_length=128);t.enable_padding();cache={}
 def encode(texts):
  miss=list(dict.fromkeys(x for x in texts if x not in cache));keys={i.name for i in s.get_inputs()}
  for start in range(0,len(miss),32):
   batch=miss[start:start+32];e=t.encode_batch(batch);io={'input_ids':np.array([a.ids for a in e],np.int64),'attention_mask':np.array([a.attention_mask for a in e],np.int64),'token_type_ids':np.array([a.type_ids for a in e],np.int64)}
   v=s.run(None,{k:x for k,x in io.items() if k in keys})[0];cache.update(zip(batch,v))
  return np.stack([cache[x] for x in texts])
 return encode

STOP=set('и в на с по для от при или что это без до не над под между после из'.split())
def terms(t):return {w for w in norm(t).split() if w not in STOP and len(w)>2}
def jac(a,b):return len(a&b)/max(1,len(a|b))
def prefix_pos(candidate,ctx):
 w=norm(candidate).split();q=norm(ctx).split()
 for i in range(len(w)-len(q)+1):
  if w[i:i+len(q)]==q:return i
 return -1

def features(r,encode):
 opts=r['candidates'][:8];ctx=r['context'];prior=r['prior'][-3:];doc='\n'.join(prior)+'\n'+ctx+' ';maxlex=max(c['lexical_score'] for c in opts);pterms=[terms(line) for line in prior];qterms=terms(ctx);vectors=encode([ctx,'\n'.join(prior)+'\n'+ctx]+[c['phrase'] for c in opts]);semantic=vectors[2:]@vectors[:2].T;out=[]
 for i,c in enumerate(opts):
  phrase=c['phrase'];suffix=c['suffix'];p=terms(phrase);u=terms(suffix);candidate_pos=prefix_pos(phrase,ctx)
  base=[1/(i+1),i/max(1,len(opts)-1),float(c['lexical_score']-maxlex),float(c['lexical_score']),float(c['personal']),len(norm(suffix).split()),len(norm(phrase).split()),len(norm(c['context']).split()),candidate_pos, candidate_pos/max(1,len(norm(phrase).split())),jac(qterms,p),jac(qterms,u),max([jac(p,z) for z in pterms] or [0]),max([jac(u,z) for z in pterms] or [0]),document_context_score(doc,len(doc),c),float(len(opts))]
  out.append(base+[float(semantic[i,0]),float(semantic[i,1])])
 return np.array(out,dtype=np.float64)

def pair_data(items,cols):
 x=[];y=[]
 for r,feat in items:
  g=r['gold']
  if g is None or g>=len(feat):continue
  for j in range(len(feat)):
   if j==g:continue
   d=feat[g,:cols]-feat[j,:cols];x.extend([d,-d]);y.extend([1,0])
 return np.array(x),np.array(y)

def metrics(items,model=None,cols=18,gate=0.0):
 ranks=[];baseline=[];lat=[]
 for r,feat in items:
  g=r['gold'];b=g+1 if g is not None and g<len(feat) else 0;baseline.append(b);st=time.perf_counter()
  if model is not None:
   # Model predicts comparative score. When margin vs incumbent is low, abstain.
   scores=model.decision_function(feat[:,:cols]-feat[0,:cols]);order=np.argsort(-scores,kind='stable')
   if scores[order[0]]<gate:order=np.arange(len(feat))
  else:order=np.arange(len(feat))
  lat.append((time.perf_counter()-st)*1000);ranks.append(int(np.where(order==g)[0][0])+1 if b else 0)
 return {'n':len(ranks),'top1':sum(r==1 for r in ranks),'top3':sum(0<r<=3 for r in ranks),'mrr':round(sum(1/r for r in ranks if r)/max(1,len(ranks)),4),'improved':sum(0<r<b for r,b in zip(ranks,baseline)),'worsened':sum(r>b>0 for r,b in zip(ranks,baseline)),'ranker_only_median_ms':round(statistics.median(lat),4)}

enc=embedding_model();st=time.perf_counter();sets=[]
for ds in (train,valid,hold):sets.append([(r,features(r,enc)) for r in ds]);print('features',len(ds),'elapsed',round(time.perf_counter()-st,2),flush=True)
a,b,c=sets;result={'scope':'proof of concept: existing library shortlist, train/validation/test separated by source ID and exact context/gold phrase overlap excluded from train. Same indexed library; not independent clinical validation. No changes to app. Top 8, missing gold counted as failure. Ranker latency excludes extraction and ONNX.','sizes':{'train':len(a),'validation':len(b),'test':len(c)},'validation_baseline':metrics(b),'test_baseline':metrics(c),'models':{}}
for name,cols in [('features_only',16),('features_plus_rubert',18)]:
 x,y=pair_data(a,cols);model=make_pipeline(StandardScaler(with_mean=False),LogisticRegression(C=0.5,max_iter=1000,random_state=0));model.fit(x,y)
 # Pick one abstention margin using validation only, then evaluate heldout once.
 trials=[(g,metrics(b,model,cols,g)) for g in [0,.15,.4,.8,1.2,2.0,100.0]];gate,vm=max(trials,key=lambda v:(v[1]['top1'],v[1]['mrr'],-v[1]['worsened'],v[0]));result['models'][name]={'validation_gate':gate,'validation':vm,'test':metrics(c,model,cols,gate),'training_pairs':len(y),'validation_trials':trials}
 print(name,'gate',gate,'validation',vm,'test',result['models'][name]['test'],flush=True)
output.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)

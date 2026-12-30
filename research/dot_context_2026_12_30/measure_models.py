import json, pathlib, sys, time, statistics, math, hashlib
import numpy as np, onnxruntime as ort
from tokenizers import Tokenizer
root=pathlib.Path(__file__).parent
samples=json.loads((root/'probe-fixture.json').read_text()); ort.disable_telemetry_events()

def pct(vals):return {'median':round(statistics.median(vals),3),'p95':round(sorted(vals)[int(.95*(len(vals)-1))],3)}
def metrics(ranks):return {'n':len(ranks),'top1':sum(r==1 for r in ranks),'top3':sum(0<r<=3 for r in ranks),'mrr':round(sum(1/r for r in ranks if r)/len(ranks),4)}
def sess(dir,filename):
 opt=ort.SessionOptions();opt.intra_op_num_threads=2;opt.inter_op_num_threads=1;opt.log_severity_level=3
 return ort.InferenceSession(str(dir/filename),sess_options=opt,providers=['CPUExecutionProvider'])

def run_cross(filename='model.int8.onnx'):
 d=root/'models/arga';t=Tokenizer.from_file(str(d/'tokenizer.json'));t.enable_truncation(max_length=128);t.enable_padding(length=128,pad_id=50283,pad_token='[PAD]')
 conf=json.loads((d/'config.json').read_text());t.enable_padding(length=128,pad_id=conf['pad_token_id'],pad_token='[PAD]')
 s=sess(d,filename)
 def predict(query,options):
  e=t.encode_batch([(query,o) for o in options]);io={'input_ids':np.array([a.ids for a in e],np.int64),'attention_mask':np.array([a.attention_mask for a in e],np.int64)}
  return s.run(None,io)[0].reshape(-1)
 return predict

def run_embed(model_dir,filename='model.int8.onnx',static128=False):
 d=pathlib.Path(model_dir);t=Tokenizer.from_file(str(d/'tokenizer.json'));t.enable_truncation(max_length=128);t.enable_padding(length=128 if static128 else None)
 s=sess(d,filename);ins={i.name for i in s.get_inputs()}; cache={}
 def encode(texts):
  missing=list(dict.fromkeys(x for x in texts if x not in cache))
  for start in range(0,len(missing),32):
   batch=missing[start:start+32];e=t.encode_batch(batch);io={'input_ids':np.array([a.ids for a in e],np.int64),'attention_mask':np.array([a.attention_mask for a in e],np.int64),'token_type_ids':np.array([a.type_ids for a in e],np.int64)}
   v=s.run(None,{k:x for k,x in io.items() if k in ins})[0];v=v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-8)
   cache.update(zip(batch,v))
  return np.stack([cache[x] for x in texts])
 # Cache library candidates as it would in the background. Query is encoded at request time.
 options=list(dict.fromkeys(c['phrase'] for x in samples for c in x['candidates'][:8]));st=time.perf_counter();encode(options);print('precompute_ms',round((time.perf_counter()-st)*1000,1),'unique_options',len(options),flush=True)
 def predict(query,options):
  v=encode([query]+options);return v[1:]@v[0]
 return predict

def evaluate(predict,name):
 methods={k:[] for k in ['lexical','model_only_context','model_only_prior','fusion_context','fusion_prior']};times={'context':[],'prior':[]};improvements={k:0 for k in methods}; worsened={k:0 for k in methods}
 for i,x in enumerate(samples):
  rows=x['candidates'][:8];options=[c['phrase'] for c in rows];gold=x['gold'];lex=np.array([c['lexical_score'] for c in rows]);baseline=gold+1 if gold is not None and gold<len(rows) else 0
  methods['lexical'].append(baseline)
  for qkind,query in [('context',x['context']),('prior','\n'.join(x['prior'][-2:])+'\n'+x['context'])]:
   st=time.perf_counter();scores=np.asarray(predict(query,options),dtype=float);times[qkind].append((time.perf_counter()-st)*1000)
   if len(scores)!=len(options) or not np.isfinite(scores).all():raise RuntimeError('invalid logits')
   orders={'model_only_'+qkind:np.argsort(-scores,kind='stable'),'fusion_'+qkind:np.argsort(-(lex+.5*(scores-np.min(scores))/max(np.ptp(scores),1e-8)),kind='stable')}
   for k,order in orders.items():
    rank=int(np.where(order==gold)[0][0])+1 if baseline else 0;methods[k].append(rank);improvements[k]+=0<rank<baseline;worsened[k]+=rank>baseline>0
  if (i+1)%30==0:print(name,i+1,'/',len(samples),flush=True)
 result={'name':name,'scope':'Same 180 source-backed queries, top-8 shortlist, not medical validation. No target phrase inserted into preceding lines. Scores never applied to prod. Fusion adds [0,.5] to original lexical score; not tuned.', 'metrics':{k:metrics(v) for k,v in methods.items()},'latency_ms':{k:pct(v) for k,v in times.items()},'improved':improvements,'worsened':worsened};(root/(name+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':
 kind=sys.argv[1]
 if kind=='arga':evaluate(run_cross(),'arga-int8')
 elif kind=='arga-fp32':evaluate(run_cross('model.fp32.onnx'),'arga-fp32')
 elif kind=='rubert-tiny2':evaluate(run_embed(root.parents[1]/'models/rubert-tiny2'),'rubert-tiny2')
 elif kind=='tiny-retriever':evaluate(run_embed(root/'models/tiny-retriever'),'tiny-retriever-int8')

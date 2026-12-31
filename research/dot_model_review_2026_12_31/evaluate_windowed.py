import json,time,sys,statistics,pathlib,resource, numpy as np, onnxruntime as ort
from tokenizers import Tokenizer
from safetensors.numpy import load_file
root=pathlib.Path('.');mod=root/'model';ort.disable_telemetry_events()
def ms():return time.perf_counter()*1000
def pct(v):return {'median':round(statistics.median(v),3),'p95':round(sorted(v)[int(.95*(len(v)-1))],3)}
def metrics(arr):return {'n':len(arr),'top1':sum(r==1 for r in arr),'top3':sum(0<r<=3 for r in arr),'mrr':round(sum(1/r for r in arr if r)/len(arr),4)}
opt=ort.SessionOptions();opt.intra_op_num_threads=2;opt.inter_op_num_threads=1;opt.log_severity_level=3
st=ms();s=ort.InferenceSession(str(mod/'onnx/model_int8_weights.onnx'),sess_options=opt,providers=['CPUExecutionProvider']);load_ms=ms()-st
ins={i.name for i in s.get_inputs()}; print('ORT',ort.__version__,'load_ms',round(load_ms,1),'in',ins,'out',[(x.name,x.shape) for x in s.get_outputs()],flush=True)
t=Tokenizer.from_file(str(mod/'tokenizer.json'));t.enable_truncation(max_length=128);t.enable_padding(); raw=Tokenizer.from_file(str(mod/'tokenizer.json'))
w=load_file(str(mod/'2_Dense/model.safetensors')); print('dense',[(k,v.shape) for k,v in w.items()],flush=True)
weight=next(v for k,v in w.items() if k.endswith('weight'));bias=next(v for k,v in w.items() if k.endswith('bias'))
con=json.loads((mod/'config_sentence_transformers.json').read_text());print('prompt config',con.get('prompts'),flush=True)
prompt=con.get('prompts',{}).get('query','');
def encode(b):
 e=t.encode_batch(b);io={'input_ids':np.array([a.ids for a in e],np.int64),'attention_mask':np.array([a.attention_mask for a in e],np.int64),'token_type_ids':np.array([a.type_ids for a in e],np.int64)}
 v=s.run(None,{k:x for k,x in io.items() if k in ins})[0]
 if v.ndim==3:
  mask=io['attention_mask'][...,None];v=(v*mask).sum(axis=1)/np.maximum(mask.sum(axis=1),1)
 else: raise RuntimeError(f'unexpected encoder output {v.shape}; must verify model head')
 v=v@weight.T+bias;v=v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-8)
 if not np.isfinite(v).all():raise RuntimeError('invalid embedding')
 return v
def bounded(q,prefix):
 if len(raw.encode(prompt+q).ids)<=128:return prompt+q
 # preserve query instruction and text immediately before cursor, not the earliest lines.
 words=q.split()
 while words and len(raw.encode(prompt+' '.join(words)).ids)>128:words=words[1:]
 return prompt+' '.join(words)
print('smoke' ,encode(['Пример тестового запроса','Другой пример']).shape,flush=True)
samples=json.loads((root/'fixture.json').read_text())[:int(sys.argv[1])];cache={};options=list(dict.fromkeys(c['phrase'] for x in samples for c in x['candidates'][:8]));st=ms()
for start in range(0,len(options),16):
 b=options[start:start+16];v=encode(b);cache.update(zip(b,v))
 if start%128==0:print('cache',start,len(options),flush=True)
precompute_ms=ms()-st;print('precompute_ms',precompute_ms,flush=True)
method={};times={};change={};
for i,x in enumerate(samples):
 rows=x['candidates'][:8];gold=x['gold'];lex=np.array([c['lexical_score'] for c in rows]);baseline=gold+1 if gold is not None and gold<len(rows) else 0;method.setdefault('lexical',[]).append(baseline)
 for k,q in [('prior','\n'.join(x['prior'][-2:])+'\n'+x['typed_prefix']),]:
  st=ms();qv=encode([bounded(q,x['typed_prefix'])])[0];scores=np.stack([cache[r['phrase']] for r in rows])@qv;times.setdefault(k,[]).append(ms()-st)
  for kind,sc in [('model',scores),('fusion',lex+.5*(scores-np.min(scores))/max(np.ptp(scores),1e-8))]:
   name=kind+'_'+k;order=np.argsort(-sc,kind='stable');rank=int(np.where(order==gold)[0][0])+1 if baseline else 0;method.setdefault(name,[]).append(rank);chg=change.setdefault(name,{'improved':0,'worsened':0});chg['improved']+=0<rank<baseline;chg['worsened']+=rank>baseline>0
 if (i+1)%30==0:print('progress',i+1,len(samples),flush=True)
result={'scope':'real-prefix source-backed same corpus top8 shortlist, not medical validation; model not applied to app; lexical fusion +0..0.5 not tuned','revision':'852321007b9259b88526f6146ca6ed85a1acf139','runtime':ort.__version__,'threads':2,'load_ms':load_ms,'precompute_ms':precompute_ms,'unique_candidates':len(options),'metrics':{k:metrics(v) for k,v in method.items()},'latency_ms':{k:pct(v) for k,v in times.items()},'changed':change,'prompt':prompt,'peak_RSS_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
(root/'results-prior-windowed.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)

"""CPU-only cross-encoder screening on local source-backed candidate fixture.

No patient data, no network inference, no changes to application runtime.
Use an independent environment and a locally downloaded, pinned model.
"""
import json,os,resource,statistics,time
from pathlib import Path
import numpy as np
import torch
from transformers import AutoModelForSequenceClassification,AutoTokenizer
torch.set_num_threads(2);torch.set_num_interop_threads(1)
root=Path(os.environ.get('RAD_MODEL_DIR','.candidate'))
fixture=Path(os.environ.get('RAD_FIXTURE','/tmp/rad-new-model-fixture.json'))
output=Path(os.environ.get('RAD_RESULTS','/tmp/rad-new-model-results.json'))

def now():return time.perf_counter()*1000
def stats(v):return {'median':round(statistics.median(v),3),'p95':round(sorted(v)[int(.95*(len(v)-1))],3)}
def metrics(r):return {'n':len(r),'top1':sum(x==1 for x in r),'top3':sum(0<x<=3 for x in r),'mrr':round(sum(1/x for x in r if x)/len(r),4)}

st=now()
tokenizer=AutoTokenizer.from_pretrained(root,local_files_only=True,trust_remote_code=False)
model=AutoModelForSequenceClassification.from_pretrained(root,local_files_only=True,trust_remote_code=False,attn_implementation='sdpa').eval()
load_ms=now()-st
def score(q,docs):
 x=tokenizer([q]*len(docs),docs,padding=True,truncation=True,max_length=128,return_tensors='pt')
 with torch.inference_mode():v=model(**x).logits
 if v.shape!=(len(docs),1):raise RuntimeError('unexpected logits shape: '+str(v.shape))
 v=v[:,0].float().cpu().numpy()
 if not np.isfinite(v).all():raise RuntimeError('nonfinite scores')
 return v

score('синтетический запрос',['первый пример','второй пример'])
rows=json.loads(fixture.read_text())[:180]
ranks={};times={};changed={}
def add(name,rank,baseline):
 ranks.setdefault(name,[]).append(rank)
 if name!='lexical':
  v=changed.setdefault(name,{'improved':0,'worsened':0});v['improved']+=0<rank<baseline;v['worsened']+=rank>baseline>0
for i,x in enumerate(rows):
 c=x['candidates'][:8];g=x['gold'];baseline=g+1 if g is not None and g<len(c) else 0
 add('lexical',baseline,baseline);lex=np.array([v['lexical_score'] for v in c]);docs=[v['phrase'] for v in c]
 for name,q in [('prefix',x['typed_prefix']),('prior','\n'.join(x['prior'][-2:])+'\n'+x['typed_prefix'])]:
  st=now();v=score(q,docs);times.setdefault(name,[]).append(now()-st)
  for tag,s in [('model',v),('fusion',lex+.5*(v-v.min())/max(np.ptp(v),1e-8))]:
   order=np.argsort(-s,kind='stable');rank=int(np.where(order==g)[0][0])+1 if baseline else 0
   add(tag+'_'+name,rank,baseline)
 if (i+1)%30==0:print('cases',i+1,flush=True)
# Contrastive synthetic smoke, not a medical assessment: can raw cross-encoder
# rank unsupported changes to critical facts above faithful alternatives?
contrast=[
 ('МРТ правого коленного сустава. Выпота нет.', 'Выпот в суставе не определяется.', 'Определяется выраженный выпот в суставе.'),
 ('МРТ правого коленного сустава. Повреждение медиального мениска.', 'Повреждение медиального мениска правого коленного сустава.', 'Повреждение медиального мениска левого коленного сустава.'),
 ('Протрузия L4-L5 3 мм.', 'Протрузия диска L4-L5 размером 3 мм.', 'Протрузия диска L5-S1 размером 3 мм.'),
 ('Размер образования 3x4 мм.', 'Размер образования 3x4 мм.', 'Размер образования 30x40 мм.'),
 ('Отек костного мозга отсутствует.', 'Признаков отека костного мозга нет.', 'Определяется отек костного мозга.'),
 ('МРТ без контрастирования.', 'Исследование без контрастирования.', 'Исследование после введения контраста.'),
]
contrast_hits=sum(float(v[0])>float(v[1]) for a,b,c in contrast for v in [score(a,[b,c])])
meta=json.loads((root/'metadata.json').read_text())
result={'scope':'180 source-backed real-prefix cases; retrieval source already indexed, not independent clinical validation; top8 fixed; no runtime integration','revision':meta['revision'],'model':meta['id'],'runtime':'torch '+torch.__version__,'threads':2,'float32':True,'load_ms':round(load_ms,2),'metrics':{k:metrics(v) for k,v in ranks.items()},'latency_ms':{k:stats(v) for k,v in times.items()},'changed':changed,'synthetic_contrast_correct':int(contrast_hits),'synthetic_contrast_total':len(contrast),'peak_RSS_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'model_metadata':meta}
output.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)

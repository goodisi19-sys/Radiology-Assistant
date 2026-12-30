"""Independent, source-backed rank probe. Never uses the target candidate as preceding text."""
import argparse, hashlib, json, os, re, statistics, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
os.chdir(ROOT); sys.path.insert(0,str(ROOT)); sys.path.insert(0,str(ROOT/'tools'))
from benchmark_context_rank import seeded_library
from context_retrieval import ContextIndex, norm, WORDS
from document_context_rank import document_context_score
from radiology_ai import safe_lines


def pct(vals):
 return {'median':round(statistics.median(vals),3), 'p95':round(sorted(vals)[int(.95*(len(vals)-1))],3)} if vals else {}

def metrics(ranks):
 n=len(ranks);return {'n':n,'top1':sum(r==1 for r in ranks),'top3':sum(0<r<=3 for r in ranks),'mrr':round(sum(1/r for r in ranks if r)/max(1,n),4)}

def build(limit=180, full=False, real_prefix=False):
 with tempfile.TemporaryDirectory() as temp:
  if full:
   from unittest.mock import patch
   import app
   with patch.object(app,"app_data_dir",return_value=Path(temp)):
    lib=app.PhraseLibrary()
  else:lib=seeded_library(temp)
  total_templates=lib.db.execute("SELECT count(*) FROM templates").fetchone()[0]
  idx=ContextIndex(lib)
  records={key:list(safe_lines(body)) for key,body,*_ in idx.records()}
  # Stable broad sample; find actual earlier lines of the source report, not any target/candidate text.
  raw=idx.db.execute('SELECT context,suffix,area,modality,source_id,phrase FROM windows WHERE length(context)>8 ORDER BY id').fetchall()
  samples=[]; seen=set(); misses=0; considered=0
  for ctx,suffix,area,mod,source,phrase in sorted(raw,key=lambda v:hashlib.sha256(str(v).encode()).hexdigest()):
   if len(ctx.split())!=3:continue
   key=(ctx,suffix,area,mod)
   if key in seen:continue
   seen.add(key)
   lines=records.get(source,[]); pn=norm(phrase)
   matches=[i for i,line in enumerate(lines) if pn and pn in norm(line)]
   if len(matches)!=1 or matches[0]<1:continue
   preceding=[line.strip() for line in lines[max(0,matches[0]-4):matches[0]] if line.strip()]
   if not preceding or any(pn in norm(line) for line in preceding):continue
   # Avoid identical whole candidate appearing earlier; no gold/target appended.
   before=ctx+' '
   if real_prefix:
    spans=list(WORDS.finditer(phrase)); cw=ctx.split(); fw=[norm(m.group()) for m in spans]
    locs=[j for j in range(len(fw)-len(cw)+1) if fw[j:j+len(cw)]==cw]
    if len(locs)!=1:continue
    end=locs[0]+len(cw)-1; before=phrase[:spans[end].end()].rstrip()+' '
   document='\n'.join(preceding)+'\n'+before
   rows=idx.suggest(before,area=area,kind=mod,limit=30)
   if len(rows)<2:continue
   expected=norm(suffix); rank=next((i+1 for i,c in enumerate(rows) if norm(c['suffix'])==expected),0)
   considered+=1
   if not rank:misses+=1
   # Baseline and two variants, including deployed additive weighting.
   t=time.perf_counter(); bonuses=[document_context_score(document,len(document),c) for c in rows]; ms=(time.perf_counter()-t)*1000
   score=[c['lexical_score'] for c in rows]
   order=sorted(range(len(rows)),key=lambda i:-(score[i]+bonuses[i])); prior_only=sorted(range(len(rows)),key=lambda i:-bonuses[i]); idxgold=rank-1
   def rerank_rank(order):return order.index(idxgold)+1 if rank else 0
   samples.append({'source':source,'area':area,'modality':mod,'context':ctx,'typed_prefix':before,'prior':preceding,'candidates':rows,'gold':idxgold if rank else None,'baseline_rank':rank,'doc_rank':rerank_rank(order),'doc_only_rank':rerank_rank(prior_only),'doc_ms':ms})
   if len(samples)>=limit:break
  stats=idx.stats();idx.close();lib.db.close()
 return samples,{'considered':considered,'missing_gold':misses,'total_templates':total_templates,'full_production_loader':full,'real_prefix':real_prefix,'index_stats':stats}

def main():
 p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=180);p.add_argument('--output',type=Path,required=True);p.add_argument('--fixture',type=Path);p.add_argument('--full',action='store_true');p.add_argument('--real-prefix',action='store_true');args=p.parse_args()
 samples,info=build(args.limit,args.full,args.real_prefix)
 result={'scope':'source-backed retrieval probe; no gold phrase inserted in prior lines; natural preceding report lines only; includes retrieval misses; not clinical validation; source already indexed','repo':'755b9e9ffcf23d81c8d2fb3d16b3946cb66ea006',**info,'lexical':metrics([x['baseline_rank'] for x in samples]),'document_additive':metrics([x['doc_rank'] for x in samples]),'document_only':metrics([x['doc_only_rank'] for x in samples]),'improved':sum(0<x['doc_rank']<x['baseline_rank'] for x in samples),'worsened':sum(x['doc_rank']>x['baseline_rank']>0 for x in samples),'document_score_ms':pct([x['doc_ms'] for x in samples]),'unique_sources':len(set(x['source'] for x in samples))}
 args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)); print(json.dumps(result,ensure_ascii=False,indent=2))
 if args.fixture:args.fixture.write_text(json.dumps(samples,ensure_ascii=False))
if __name__=='__main__':main()

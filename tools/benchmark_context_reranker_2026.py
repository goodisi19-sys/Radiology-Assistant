#!/usr/bin/env python
"""Evaluate frozen FTS5 shortlist vs a new CPU ONNX semantic reranker.

This checks recovery of a source continuation within an already indexed
library, not clinical correctness or next-line prediction with novel findings.
"""
import argparse, hashlib, json, statistics, tempfile, time
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
import app
from context_retrieval import ContextIndex, norm

def evaluate(model_dir, output, limit, threads):
    model_dir=Path(model_dir)
    tokenizer=Tokenizer.from_file(str(model_dir/"tokenizer.json"))
    tokenizer.enable_truncation(max_length=384)
    tokenizer.enable_padding()
    so=ort.SessionOptions()
    so.intra_op_num_threads=threads
    so.inter_op_num_threads=1
    so.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    init_start=time.perf_counter()
    session=ort.InferenceSession(str(model_dir/"onnx"/"model_quantized.onnx"),
        sess_options=so,providers=["CPUExecutionProvider"])
    init_s=time.perf_counter()-init_start
    inputs={i.name:i for i in session.get_inputs()}
    with tempfile.TemporaryDirectory() as tmp:
        app.app_data_dir=lambda:Path(tmp)
        lib=app.PhraseLibrary()
        idx=ContextIndex(lib)
        # Reproduce benchmark_context sampling while using larger candidate lists.
        samples=[]; seen=set()
        for context,suffix,area,mode,source in idx.db.execute(
            "SELECT context,suffix,area,modality,source_id FROM windows ORDER BY source_id,id"):
            key=(area,context,suffix)
            if key in seen or len(context.split())!=3:continue
            seen.add(key)
            if int(hashlib.sha256(str(key).encode()).hexdigest()[:6],16)%13==0:
                samples.append((context,suffix,area,mode,source))
        samples=sorted(samples,key=lambda r:hashlib.sha256(str(r).encode()).hexdigest())[:400]
        cases=[]; ts=[]
        for context,suffix,area,mode,source in samples:
            idx.shortlist=None
            start=time.perf_counter()
            rows=idx.suggest("Обзор исследования. "+context+" ",
                             area=area,kind=mode,limit=8)
            retrieval_s=time.perf_counter()-start
            if len(rows)<2:continue
            expected=norm(suffix)
            exact=[i for i,row in enumerate(rows) if norm(row["suffix"])==expected]
            if not exact:continue
            # Query carries modality and anatomical area; candidate includes context
            # plus suffix. This is completion *ranking*, not unconstrained generation.
            query="Медицинский протокол. Область: "+area+". Модальность: "+mode+". Начало фразы: "+context
            documents=[context+" "+row["suffix"] for row in rows]
            encode_started=time.perf_counter()
            batch=tokenizer.encode_batch([(query,doc) for doc in documents])
            feed={}
            for name in inputs:
                if name=="input_ids": feed[name]=np.asarray([b.ids for b in batch],dtype=np.int64)
                elif name=="attention_mask":feed[name]=np.asarray([b.attention_mask for b in batch],dtype=np.int64)
                elif name=="token_type_ids":feed[name]=np.asarray([b.type_ids for b in batch],dtype=np.int64)
                else: raise RuntimeError("Unexpected ONNX input: "+name)
            pred=session.run(None,feed)[0].reshape(-1).tolist()
            score_time=time.perf_counter()-encode_started
            order=sorted(range(len(rows)),key=lambda i:(-pred[i],i))
            old_rank=exact[0]+1
            new_rank=order.index(exact[0])+1
            cases.append({
                "context":context,"area":area,"modality":mode,"source_id":source,
                "reference_suffix":suffix,"original_top1":rows[0]["suffix"],
                "reranker_top1":rows[order[0]]["suffix"],
                "original_rank":old_rank,"reranker_rank":new_rank,
                "candidate_count":len(rows),"candidate_scores": [
                    {"suffix":rows[i]["suffix"],"score":round(pred[i],5)}
                    for i in order[:5]],
                "retrieval_ms":round(retrieval_s*1000,3),
                "rerank_ms":round(score_time*1000,3)
            })
            ts.append(score_time*1000)
            if len(cases)>=limit:break
        idx.close();lib.db.close()
    def metrics(which):
        ranks=[c[which] for c in cases]
        return {"top1":sum(v==1 for v in ranks),"top3":sum(v<=3 for v in ranks),
                "mrr":round(sum(1/v for v in ranks)/max(1,len(ranks)),4),
                "n":len(ranks)}
    result={
      "scope":"Retrospective source-backed ranking, not clinical accuracy; relevant source is included in indexed corpus",
      "environment":{"cpu":__import__("platform").processor(),"threads":threads,
          "onnx_inputs":list(inputs),"onnx_model_bytes":(model_dir/"onnx"/"model_quantized.onnx").stat().st_size},
      "model_load_seconds":round(init_s,3),"baseline":metrics("original_rank"),
      "reranker":metrics("reranker_rank"),
      "median_rerank_ms":round(statistics.median(ts),3) if ts else None,
      "p95_rerank_ms":round(sorted(ts)[int(.95*(len(ts)-1))],3) if ts else None,
      "improved":sum(c["reranker_rank"]<c["original_rank"] for c in cases),
      "worsened":sum(c["reranker_rank"]>c["original_rank"] for c in cases),
      "cases":cases
    }
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="cases"},ensure_ascii=False))
    if not cases:raise RuntimeError("No matching candidate lists found")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--model-dir",required=True)
    p.add_argument("--output",default="reports/reranker-autocomplete-2026.json")
    p.add_argument("--limit",type=int,default=80)
    p.add_argument("--threads",type=int,default=2)
    a=p.parse_args()
    evaluate(a.model_dir,a.output,a.limit,a.threads)

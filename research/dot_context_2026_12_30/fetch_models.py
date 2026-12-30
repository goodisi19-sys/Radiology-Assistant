"""Download only public, revision-pinned model data; never send protocol text."""
from pathlib import Path
import hashlib, urllib.request
ROOT=Path(__file__).resolve().parent/'models'
CONFIGS={
 'arga':('ARGA100/ru-reranker-modernbert-small','8d4ea05d7c793bc812879ca18e7e310ac4cb228f', {
  'config.json':'d310efda20db318842c5ebe83768368ee91068705abfccc5d7cd0d1e80c10cd0',
  'tokenizer.json':'aa2ff764ddaa8ca50f1e9f4f5b7c43a0ccf7b9d821d6339788856becf0d81026',
  'tokenizer_config.json':'067fd421ef318f02c030642f1d13c9357a0e337b05147fb746a0c088bde85cf2',
  'model.safetensors':'5e13407da1fdb11fc4b5ca660daea6edbecfa25825665b776eb115cffc402e4b',
  'README.md':'ed0e972ce8a249e8b16c16db50da319e134f4b2352a856ca4353f5ad1c1ecae7'}),
 'tiny-retriever':('sergeyzh/rubert-tiny-retriever','6dc0f7c2b9c938d8e86d7bd9a5077592ffecd72e', {
  'config.json':'068024fe01ea03b879f12aa57777fdbb9c0073a983569e826a0dae818acf3da3',
  'tokenizer.json':'139995a730139fb2158226e69c5879159c020a71c33c87d65124914663f618ad',
  'tokenizer_config.json':'8be2beef3290f4c3fa7ec1d259100162314a332ccbb80d0c7df425d1e6ae20c4',
  'special_tokens_map.json':'5aa43c2f985a25296d5a5ce621c2f77376ca8091a47993c492fd5460b895b140',
  '1_Pooling/config.json':'170d94c5493425d99fe17642c8969de0f689bb052a4f6eae4cb22726fb62ca00',
  'model.safetensors':'47279aa703403542fef001a249f96a7325365e0f27c7e9a9def77a28dcc91755',
  'README.md':'ca0c99c8a86a7f9f02f7f40bd704102fb8cc075ec652f418c94c39ac37a63365'})}

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
 return h.hexdigest()
for key,(repo,rev,files) in CONFIGS.items():
 for name,expected in files.items():
  p=ROOT/key/name;p.parent.mkdir(parents=True,exist_ok=True)
  if not p.exists() or sha(p)!=expected:
   part=p.with_suffix(p.suffix+'.part')
   with urllib.request.urlopen(f'https://huggingface.co/{repo}/resolve/{rev}/{name}',timeout=90) as f,part.open('wb') as out:
    for chunk in iter(lambda:f.read(1024*1024),b''):out.write(chunk)
   if sha(part)!=expected:raise RuntimeError('Model checksum mismatch: '+name)
   part.replace(p)
  print(p.name,p.stat().st_size,expected,flush=True)

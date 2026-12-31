import json,urllib.request,hashlib,pathlib
x=json.load(open('metadata.json')); root=pathlib.Path('model');root.mkdir(exist_ok=True)
for i in x['siblings']:
 f=i['rfilename']
 if f not in ('onnx/model_int8_weights.onnx','1_Pooling/config.json','2_Dense/config.json','2_Dense/model.safetensors','tokenizer.json','tokenizer_config.json','config.json','README.md','modules.json','config_sentence_transformers.json'):continue
 p=root/f;p.parent.mkdir(exist_ok=True,parents=True)
 with urllib.request.urlopen(f'https://huggingface.co/Quakeer444/Kasya-embed-150M/resolve/{x["sha"]}/{f}',timeout=90) as r,p.open('wb') as o:
  sha=hashlib.sha256()
  for b in iter(lambda:r.read(1024*1024),b''): o.write(b);sha.update(b)
 assert p.stat().st_size==i['size'],str(p)
 if i.get('lfs'): assert sha.hexdigest()==i['lfs']['sha256']
 print(f,p.stat().st_size,sha.hexdigest(),flush=True)

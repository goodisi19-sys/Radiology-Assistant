import json,urllib.request,hashlib,pathlib,concurrent.futures
name='onnx-community/multilingual-MiniLMv2-L6-mnli-xnli-ONNX';sha='ca5daf3d11b6c4b3143b1f4602a2edfb64c3ad7e';x=json.load(urllib.request.urlopen('https://huggingface.co/api/models/'+name+'?blobs=true'));assert x['sha']==sha
root=pathlib.Path('nli');root.mkdir(exist_ok=True)
def get(i):
 f=i['rfilename'];p=root/f;p.parent.mkdir(exist_ok=True,parents=True)
 with urllib.request.urlopen(f'https://huggingface.co/{name}/resolve/{sha}/{f}',timeout=90) as r,p.open('wb') as o:
  h=hashlib.sha256()
  for b in iter(lambda:r.read(1024*1024),b''): o.write(b);h.update(b)
 assert p.stat().st_size==i['size'],str(p)
 if i.get('lfs'): assert h.hexdigest()==i['lfs']['sha256']
 print(f,p.stat().st_size,h.hexdigest(),flush=True)
with concurrent.futures.ThreadPoolExecutor(4) as e:list(e.map(get,[i for i in x['siblings'] if i['rfilename'] in ('onnx/model_int8.onnx','tokenizer.json','config.json','README.md')]))

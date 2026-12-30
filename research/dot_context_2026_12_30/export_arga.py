import pathlib, torch, numpy as np, onnxruntime as ort, hashlib, json
from transformers import AutoModelForSequenceClassification
from tokenizers import Tokenizer
from onnxruntime.quantization import quantize_dynamic,QuantType
root=pathlib.Path(__file__).parent/'models/arga'
torch.set_num_threads(2);torch.set_num_interop_threads(1)
model=AutoModelForSequenceClassification.from_pretrained(root,local_files_only=True,trust_remote_code=False,attn_implementation='eager').eval()
if hasattr(model.config,'reference_compile'):model.config.reference_compile=False
print(type(model).__name__,sum(p.numel() for p in model.parameters()),flush=True)
tok=Tokenizer.from_file(str(root/'tokenizer.json'));tok.enable_truncation(max_length=128);tok.enable_padding(length=128,pad_id=model.config.pad_token_id,pad_token='[PAD]')
encoded=tok.encode_batch([('Тестовый пример','Проверка результата'),('Тестовый пример','Другой текст')]);ids=torch.tensor([e.ids for e in encoded]);mask=torch.tensor([e.attention_mask for e in encoded]);print('shape',ids.shape,'attention',mask.sum(1).tolist(),flush=True)
class Wrapper(torch.nn.Module):
 def __init__(self,m):super().__init__();self.model=m
 def forward(self,input_ids,attention_mask):return self.model(input_ids=input_ids,attention_mask=attention_mask,return_dict=True).logits
w=Wrapper(model).eval()
with torch.inference_mode(): ref=w(ids,mask).numpy(); print('eager',ref.tolist(),flush=True)
raw=root/'model.fp32.onnx';dest=root/'model.int8.onnx'
torch.onnx.export(w,(ids,mask),str(raw),opset_version=17,input_names=['input_ids','attention_mask'],output_names=['logits'],dynamic_axes={'input_ids':{0:'batch'},'attention_mask':{0:'batch'},'logits':{0:'batch'}},dynamo=False)
quantize_dynamic(str(raw),str(dest),weight_type=QuantType.QInt8)
opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
sess=ort.InferenceSession(str(dest),sess_options=opts,providers=['CPUExecutionProvider']);res=sess.run(None,{'input_ids':ids.numpy(),'attention_mask':mask.numpy()})[0]
print('int8',res.tolist(),'max_abs_delta',float(np.max(np.abs(res-ref))),'size',dest.stat().st_size,'sha256',hashlib.sha256(dest.read_bytes()).hexdigest(),flush=True)

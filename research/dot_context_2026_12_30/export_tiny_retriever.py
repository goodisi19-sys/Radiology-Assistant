import pathlib,torch, numpy as np, onnxruntime as ort, hashlib
from transformers import AutoModel
from tokenizers import Tokenizer
from onnxruntime.quantization import quantize_dynamic,QuantType
root=pathlib.Path(__file__).parent/'models/tiny-retriever'
torch.set_num_threads(2);torch.set_num_interop_threads(1)
model=AutoModel.from_pretrained(root,local_files_only=True,trust_remote_code=False,attn_implementation='eager').eval();print(type(model).__name__,sum(p.numel() for p in model.parameters()),flush=True)
class Wrapper(torch.nn.Module):
 def __init__(self,m):super().__init__();self.model=m
 def forward(self,input_ids,attention_mask,token_type_ids):return torch.nn.functional.normalize(self.model(input_ids=input_ids,attention_mask=attention_mask,token_type_ids=token_type_ids).last_hidden_state[:,0],p=2,dim=1)
w=Wrapper(model).eval();x=torch.ones((2,12),dtype=torch.int64);raw=root/'model.fp32.onnx';dest=root/'model.int8.onnx'
torch.onnx.export(w,(x,x,x*0),str(raw),opset_version=17,input_names=['input_ids','attention_mask','token_type_ids'],output_names=['embedding'],dynamic_axes={k:{0:'batch',1:'sequence'} for k in ['input_ids','attention_mask','token_type_ids']}|{'embedding':{0:'batch'}},dynamo=False)
quantize_dynamic(str(raw),str(dest),weight_type=QuantType.QInt8)
opt=ort.SessionOptions();opt.intra_op_num_threads=2;opt.inter_op_num_threads=1;s=ort.InferenceSession(str(dest),sess_options=opt,providers=['CPUExecutionProvider']);r=s.run(None,{'input_ids':x.numpy(),'attention_mask':x.numpy(),'token_type_ids':(x*0).numpy()})[0];print('shape',r.shape,'norm',np.linalg.norm(r,axis=1).tolist(),'size',dest.stat().st_size,'sha256',hashlib.sha256(dest.read_bytes()).hexdigest(),flush=True)

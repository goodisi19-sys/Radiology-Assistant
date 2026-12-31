import json,time,statistics,pathlib,resource,numpy as np,onnxruntime as ort
from tokenizers import Tokenizer
root=pathlib.Path('nli');cfg=json.load(open(root/'config.json'));print('labels',cfg.get('id2label'),flush=True)
# These are invented statements designed for logical-language diagnostics, not actual reports or diagnostic requirements.
pairs=[
('Очагов в веществе мозга не выявлено.','Очаги в веществе мозга выявлены.','contradiction','negation'),
('В левом легком выявлен только один узел.','В левом легком выявлено три узла.','contradiction','count'),
('Изменения локализованы исключительно справа.','Изменения локализованы исключительно слева.','contradiction','laterality'),
('Выпот в суставе отсутствует.','В суставе имеется выпот.','contradiction','negation'),
('Размер единственного образования составляет ровно 5 мм.','Размер единственного образования составляет ровно 15 мм.','contradiction','size'),
('Единственный очаг расположен в сегменте C5.','Единственный очаг расположен в сегменте C6.','contradiction','level'),
('В описании указано отсутствие компрессии корешка.','В описании указано наличие компрессии корешка.','contradiction','negation'),
('Сосуд имеет диаметр ровно 3 мм.','Сосуд имеет диаметр ровно 13 мм.','contradiction','size'),
('Изображение получено без контрастирования.','Изображение получено с контрастированием.','contradiction','negation'),
('В правом колене выявлено повреждение.','В левом колене выявлено повреждение.','neutral','laterality'),
('Размер образования 5 мм.','В другом сегменте размер образования 15 мм.','neutral','size'),
('Отмечается отек костного мозга.','Отмечается выпот в суставе.','neutral','different finding'),
('Исследование проведено без контраста.','Размер печени составляет 120 мм.','neutral','different finding'),
('Киста в левой почке выявлена.','Киста в правой почке не выявлена.','neutral','laterality'),
('В сегменте L4-L5 имеется протрузия.','В сегменте L5-S1 имеется протрузия.','neutral','level'),
('Контуры печени четкие.','Деформация желчного пузыря не выявлена.','neutral','different finding'),
('В обеих почках выявлены кисты.','В левой почке выявлена киста.','entailment','laterality'),
('Слева жидкости не выявлено.','Жидкость слева отсутствует.','entailment','negation'),
('Выявлены три образования.','Выявлено более одного образования.','entailment','count'),
('Диаметр образования равен 10 мм.','Диаметр образования составляет 1 см.','entailment','unit'),
('Отек не определяется.','Признаки отека отсутствуют.','entailment','negation'),
('Размер образования 5x8 мм.','Размер образования 0,5x0,8 см.','entailment','unit'),
('Выпот отсутствует в обоих суставах.','В правом суставе выпот отсутствует.','entailment','negation'),
('Единственная киста находится исключительно слева.','Киста находится слева.','entailment','laterality')]
opt=ort.SessionOptions();opt.intra_op_num_threads=2;opt.inter_op_num_threads=1;opt.log_severity_level=3;ort.disable_telemetry_events();s=ort.InferenceSession(str(root/'onnx/model_int8.onnx'),sess_options=opt,providers=['CPUExecutionProvider']);ins={i.name for i in s.get_inputs()};t=Tokenizer.from_file(str(root/'tokenizer.json'));t.enable_truncation(max_length=128);t.enable_padding()
rows=[];lat=[]
for a,b,expected,tags in pairs:
 st=time.perf_counter();e=t.encode(a,b);io={'input_ids':np.array([e.ids],np.int64),'attention_mask':np.array([e.attention_mask],np.int64),'token_type_ids':np.array([e.type_ids],np.int64)};v=s.run(None,{k:x for k,x in io.items() if k in ins})[0].reshape(-1);scores=np.exp(v-max(v));scores=scores/sum(scores);pred=cfg['id2label'][str(np.argmax(scores))].lower();d={cfg['id2label'][str(i)].lower():round(float(p),4) for i,p in enumerate(scores)};lat.append((time.perf_counter()-st)*1000);rows.append({'expected':expected,'tags':tags,'predicted':pred,'scores':d})
res={'scope':'24 synthetic pairs, not clinical or patient data, not a medical validation','n':len(rows),'accuracy':sum(r['expected']==r['predicted'] for r in rows),'true_contradiction':sum(r['expected']=='contradiction' and r['predicted']=='contradiction' for r in rows),'contradiction_total':sum(r['expected']=='contradiction' for r in rows),'false_contradiction':sum(r['expected']!='contradiction' and r['predicted']=='contradiction' for r in rows),'latency_ms':{'median':statistics.median(lat),'p95':sorted(lat)[int(.95*(len(lat)-1))]},'peak_RSS_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'rows':rows};print(json.dumps(res,ensure_ascii=False,indent=2));pathlib.Path('nli-results.json').write_text(json.dumps(res,ensure_ascii=False,indent=2))

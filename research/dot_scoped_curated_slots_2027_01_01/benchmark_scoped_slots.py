"""Aggregate coverage and synthetic holdout; no real report text output."""
import os,sys,tempfile,json,time,re,statistics
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication
import app
from scoped_slots import ScopedCurated,propose,scope_ok
from slot_phrases import SLOT_RE
from collections import Counter
qt=QApplication.instance() or QApplication([])
# Fixed in advance, disjoint synthetic situations with no copied source data.
# An accepted item is a grammar skeleton, not a medical conclusion.
CASES=[
 ('Позвоночник','МРТ','На данном уровне ','дополнительно визуализируется грыжа справа протяженностью 12 мм.'),
 ('Суставы','МРТ','При описании ','определяется выпот размерами 3 мм.'),
 ('ГМ','МРТ','В данной области ','визуализируется очаг слева размерами 4x5 мм.'),
 ('Брюшная полость','КТ','В указанной зоне ','отмечается киста справа диаметром 6 мм.'),
 ('ОМТ','МРТ','В исследуемой области ','определяется новообразование размерами 10x20x30 мм.'),
 ('Мягкие ткани','КТ','В данной зоне ','визуализируется киста слева длиной 3 см.'),
 ('Сосуды','КТ','В указанной области ','определяется стеноз протяженностью 8 мм.'),
 ('Позвоночник','КТ','На указанном уровне ','визуализируется перелом справа.'),
 ('Суставы','КТ','При оценке ','отмечается выпот справа объемом 2 мл.'),
 ('ГМ','КТ','В данной проекции ','выявляется очаг размерами 7 мм.'),
 ('ОМТ','КТ','В указанной проекции ','визуализируется образование с контрастированием.'),
 ('Суставы','МРТ','При оценке ','выпот не определяется.'),
 ('Позвоночник','МРТ','На указанном уровне ','сигнал гиперинтенсивный.'),
 ('ГМ','МРТ','В данной области ','контуры неровные.'),
]
def pct(values,q):
    return sorted(values)[min(len(values)-1,int((len(values)-1)*q+.5))]
with tempfile.TemporaryDirectory() as td,patch.object(app,'app_data_dir',return_value=Path(td)):
    folder=Path(td);w=app.MainWindow();store=ScopedCurated(folder/'candidate-test.sqlite')
    try:
        # Fixed permissive coverage upper bound: a source clause that could
        # form a valid proposed slot pattern at some exact 2–5 word prefix.
        coverage=Counter()
        for phrase,area,mode in w.completion_index.db.execute("SELECT DISTINCT phrase,area,modality FROM windows WHERE source='Библиотека'"):
            coverage['all_phrase_scope_pairs']+=1
            if not scope_ok(area,mode):continue
            coverage['known_scope_pairs']+=1
            spans=list(re.finditer(r'[а-яё]+',phrase,re.I))
            for n in range(2,min(5,len(spans)-1)+1):
                end=spans[n-1].end()
                if phrase[end:end+1]!=' ':continue
                prefix=phrase[:end+1]
                if propose(phrase,'',prefix,area,mode,explicit_action=True,origin='save'):
                    coverage['potentially_admissible_pairs']+=1
                    break
        outcomes=Counter();savings=[];lat=[]
        for i,(area,mode,prefix,tail) in enumerate(CASES):
            source=prefix+tail
            p=propose(source,'Учебный исходный текст.',prefix,area,mode,explicit_action=True,origin='favorite')
            positive=i<10
            if p is None:
                outcomes['positive_rejected' if positive else 'negative_rejected']+=1
                continue
            if not positive:outcomes['unsafe_accepted']+=1;continue
            outcomes['positive_accepted']+=1
            # Initial stock and explicit rank-only system cannot create a
            # candidate absent in the existing pool.
            before=w.completion_index.suggest(prefix,'',area,mode,30)
            present=any(c['suffix'].lstrip()==p.suffix.lstrip() for c in before)
            outcomes['stock_recall']+=int(present)
            store.approve(p,approved=True)
            after=store.suggest(prefix,'',area,mode,'description',enabled=True)
            outcomes['curated_recall']+=int(any(c['suffix']==p.suffix for c in after))
            other='КТ' if mode=='МРТ' else 'МРТ'
            outcomes['wrong_modality_hit']+=int(any(c['suffix']==p.suffix for c in store.suggest(prefix,'',area,other,'description',enabled=True)))
            outcomes['wrong_region_hit']+=int(bool(store.suggest(prefix,'','Мягкие ткани' if area!='Мягкие ткани' else 'ГМ',mode,'description',enabled=True)))
            outcomes['disabled_hit']+=int(bool(store.suggest(prefix,'',area,mode,'description',enabled=False)))
            outcomes['method_hit']+=int(bool(store.suggest(prefix,'',area,mode,'method',enabled=True)))
            savings.append(len(SLOT_RE.sub('',p.suffix)))
            for _ in range(30):
                t=time.perf_counter_ns();store.suggest(prefix,'',area,mode,'description',enabled=True);lat.append((time.perf_counter_ns()-t)/1e6)
        result={'stock_structural_coverage':dict(coverage),'synthetic_outcomes':dict(outcomes),
                'typed_literal_chars_saved':{'total':sum(savings),'mean':statistics.mean(savings) if savings else 0,'min':min(savings,default=0),'max':max(savings,default=0)},
                'lookup_only_latency_ms':{'samples':len(lat),'p50':pct(lat,.5),'p95':pct(lat,.95)} if lat else {},
                'limitations':'Synthetic, preselected grammar skeletons; not independent personal clinical reports or target PC. No patient values copied; user still types all placeholders. Raw source never stored by prototype.'}
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:store.close();w.editor.document().setModified(False);w.close();qt.processEvents()

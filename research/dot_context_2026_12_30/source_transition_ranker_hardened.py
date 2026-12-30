"""Conservative experiment: reuse actual source-template line transitions.

Never generates or modifies a candidate. Only returns an optional bonus for a
unique, compatible source-backed candidate. No persistent patient data.
"""
from collections import defaultdict
import re
from context_retrieval import norm, safe_suffix
from hybrid_safety import facts
from radiology_ai import safe_lines
from slot_phrases import safe_slot_suffix, SLOT_RE

STOP={'и','в','на','с','по','для','от','при','или','не','без','до','под','из'}
CLINICAL_ROOTS=re.compile(r'\b(?:норм|патолог|интакт|наруш|деформ|суж|расшир|уплощ|неоднород|однород|измен|пораж|сохран|смещ|усилен|снижен|повышен|нечетк|четк|обычн|нетипич|отсутств|обструк|дилатац|атроф|гипертроф|гипоплази)\w*',re.I)

def protected_signature(text):
 value=text.casefold().replace('ё','е')
 from collections import Counter
 return facts(text),Counter(m.group() for m in CLINICAL_ROOTS.finditer(value)),Counter(SLOT_RE.findall(value))

METHOD=re.compile(r'^\s*(?:на серии|методика|исследование выполнено)',re.I)

def _eligible(line):
 return not METHOD.search(line) and len(set(norm(line).split())-STOP)>=4

def _pairs(lines):
 vals=[norm(x) for x in lines if _eligible(x)]
 return tuple(zip(vals,vals[1:]))

class SourceTransitionRanker:
 def __init__(self,records):
  # Store only source-backed library transitions. No user draft persists.
  self._transitions=defaultdict(set)
  for source,text,area,mode,*_ in records:
   lines=list(safe_lines(text))
   for pos,line in enumerate(lines):
    pairs=_pairs(lines[max(0,pos-4):pos])
    if not pairs:continue
    for phrase in re.split(r';\s*|(?<=[.!?])\s+',line):
     n=norm(phrase)
     if n:
      for pair in pairs:self._transitions[(pair,n,area,mode)].add(source)
 def bonus(self,prior_lines,typed_prefix,candidates,area,modality,*,exclude_source=None,require_prefix=True,unique=True):
  if len(candidates)<2 or not isinstance(typed_prefix,str) or not typed_prefix.endswith((' ','\t')):return {}
  pairs=_pairs(list(safe_lines('\n'.join(prior_lines)))[-4:]);prefix=norm(typed_prefix)
  if not pairs or not prefix:return {}
  incumbent=candidates[0];protected=protected_signature(incumbent['suffix']);supported=[]
  for i,c in enumerate(candidates):
   if c.get('personal')!=incumbent.get('personal') or c.get('source')!=incumbent.get('source'):continue
   suffix=c.get('suffix','');phrase=norm(c.get('phrase',''))
   # Do not favor a new set of protected terms over the current ranker.
   if not safe_suffix(suffix,typed_prefix) or protected_signature(suffix)!=protected:continue
   if require_prefix and not (phrase==prefix or phrase.startswith(prefix+' ')):continue
   candidate_area=c.get('area','');candidate_mode=c.get('modality','')
   if area and candidate_area and candidate_area!=area:continue
   if modality and candidate_mode and candidate_mode!=modality:continue
   hit=False
   for pair in pairs:
    ids=self._transitions.get((pair,phrase,candidate_area,candidate_mode),set())
    if ids and (exclude_source is None or any(x!=exclude_source for x in ids)):
     hit=True;break
   if hit:supported.append(i)
  # Multiple plausible source-backed candidates: do not infer which is medically true.
  if unique and len(supported)!=1:return {}
  return {i:1.5 for i in supported}

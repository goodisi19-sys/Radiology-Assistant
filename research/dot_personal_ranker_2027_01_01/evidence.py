"""Research-only local preference ledger, not connected to production runtime.

Stores hashes of eligible language choices and no report text. A confirmed
save/favorite is style evidence, not a medical truth label. No implicit events.
"""
import hashlib, sqlite3, re, math
from difflib import SequenceMatcher
from hybrid_safety import language_example,safe_pair
from source_transition_ranker import protected_signature
from radiology_ai import safe_lines, SENSITIVE

WEIGHTS={'correction':3.0,'save':2.0,'favorite':1.5}
def norm(s):return ' '.join(s.casefold().replace('ё','е').split())
def key(s):return hashlib.sha256(s.encode()).hexdigest()
def eligible(s):
 if not language_example(s) or SENSITIVE.search(s):return False
 # Stricter than the generic example gate: avoid protected clinical roots,
 # numeric values, identifiers, findings, slots and method instructions.
 return not any(protected_signature(s)) and not re.match(r'(?i)\s*(методика|на серии|исследование выполнено)',s) and not re.fullmatch(r'(?i)\s*(описание|заключение)\s*[:：.]?',s)
def changed_lines(text,baseline):
 a,b=baseline.splitlines(),text.splitlines()
 selected=[]
 for op,_,_,start,end in SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
  if op in ('replace','insert'):selected.extend(b[start:end])
 return selected

class Evidence:
 def __init__(self,path):
  self.db=sqlite3.connect(path)
  self.db.executescript('''CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,kind TEXT NOT NULL,area TEXT NOT NULL,modality TEXT NOT NULL,batch TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS choices(event TEXT NOT NULL,digest TEXT NOT NULL,PRIMARY KEY(event,digest));
  CREATE INDEX IF NOT EXISTS choice_digest ON choices(digest);''')
 def record(self,kind,event_id,values,area,mode,identity_values=None):
  if kind not in WEIGHTS or mode not in ('МРТ','КТ'):return False
  event=key(kind+'\0'+event_id)
  digests=sorted({key(norm(v)) for line in values for v in safe_lines(line.strip()) if eligible(v)})
  identity=digests if identity_values is None else sorted({key(norm(v)) for line in identity_values for v in safe_lines(line.strip()) if eligible(v)})
  batch=key('\n'.join(identity))
  with self.db:
   if self.db.execute('SELECT kind,area,modality,batch FROM events WHERE id=?',(event,)).fetchone()==(kind,area,mode,batch):return False
   self.db.execute('DELETE FROM choices WHERE event=?',(event,))
   self.db.execute('DELETE FROM events WHERE id=?',(event,))
   if digests:
    self.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',(event,kind,area,mode,batch))
    self.db.executemany('INSERT INTO choices VALUES(?,?)',[(event,d) for d in digests])
  return bool(digests)
 def saved(self,event_id,text,area,mode,baseline=''):
  return self.record('save',event_id,changed_lines(text,baseline),area,mode,identity_values=text.splitlines())
 def favorited(self,event_id,text,area,mode):
  return self.record('favorite',event_id,text.splitlines(),area,mode)
 def corrected(self,event_id,original,replacement,area,mode,confirmed):
  if not confirmed or not safe_pair(original,replacement):return False
  return self.record('correction',event_id,[replacement],area,mode)
 def remove(self,kind,event_id):
  if kind not in WEIGHTS:return
  event=key(kind+'\0'+event_id)
  with self.db:
   self.db.execute('DELETE FROM choices WHERE event=?',(event,))
   self.db.execute('DELETE FROM events WHERE id=?',(event,))
 def score(self,phrase,area,mode):
  if mode not in ('МРТ','КТ') or not eligible(phrase):return 0.
  rows=self.db.execute('SELECT e.kind,e.batch FROM events e JOIN choices c ON c.event=e.id WHERE c.digest=? AND e.area=? AND e.modality=?',(key(norm(phrase)),area,mode))
  independent={}
  for kind,batch in rows:independent[batch]=max(independent.get(batch,0),WEIGHTS[kind])
  # Repeated identical documents/favorites don't increase weight, independently
  # confirmed distinct safe choices saturate instead of runaway counts.
  return min(4.,sum(independent.values()))
 def close(self):self.db.close()

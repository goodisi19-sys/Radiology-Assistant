"""Experimental, local-only style preference ledger; no patient phrase recall.

No application/runtime integration. Only reorders existing safe candidates
with identical protected signatures, exact study scope and exact prefix.
"""
from difflib import SequenceMatcher
from pathlib import Path
import hashlib,hmac,re,secrets,sqlite3
from radiology_ai import SENSITIVE, safe_lines, AREAS
from hybrid_safety import language_example,safe_pair
from source_transition_ranker import protected_signature
from report_format import format_report

WEIGHT={'save':2.,'favorite':1.5,'correction':3.}
METHOD=re.compile(r'^\s*(?:на серии|методика|исследование выполнено)\b',re.I)
HEADING=re.compile(r'^\s*(?:описание|заключение)\s*[:：.]?$',re.I)

def normalize(text):
    return ' '.join(text.casefold().replace('ё','е').split())

def eligible(text):
    return (language_example(text) and not SENSITIVE.search(text)
            and not METHOD.match(text) and not HEADING.fullmatch(text)
            and not any(protected_signature(text)))

def eligible_lines(text):
    return {normalize(line.strip()) for line in safe_lines(format_report(text))
            if eligible(line.strip())}

def changed(text, baseline):
    if baseline is None:return set()
    a=[normalize(x) for x in format_report(baseline).splitlines()]
    b=[normalize(x) for x in format_report(text).splitlines()]
    out=set()
    for op,_,_,start,end in SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if op in ('replace','insert'):out.update(b[start:end])
    return out & eligible_lines(text)

def valid_scope(area,mode):
    return area in AREAS and mode in ('КТ','МРТ')

class StyleMemory:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.executescript('''CREATE TABLE IF NOT EXISTS meta(secret BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,kind TEXT NOT NULL,area TEXT NOT NULL,mode TEXT NOT NULL,batch TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS choices(event TEXT NOT NULL,digest TEXT NOT NULL,PRIMARY KEY(event,digest));
        CREATE INDEX IF NOT EXISTS style_choice_digest ON choices(digest);''')
        row=self.db.execute('SELECT secret FROM meta').fetchone()
        if row is None:
            self.secret=secrets.token_bytes(32)
            with self.db:self.db.execute('INSERT INTO meta VALUES(?)',(self.secret,))
        else:self.secret=row[0]
    def digest(self,value):
        return hmac.new(self.secret,value.encode(),hashlib.sha256).hexdigest()
    def event(self,kind,event_id):return self.digest(kind+'\0'+str(event_id))
    def existing(self,kind,event_id,area,mode):
        event=self.event(kind,event_id)
        return {r[0] for r in self.db.execute('SELECT digest FROM choices JOIN events ON events.id=choices.event WHERE event=? AND area=? AND mode=?',(event,area,mode))}
    def _replace(self,kind,event_id,area,mode,values,batch):
        event=self.event(kind,event_id)
        with self.db:
            self.db.execute('DELETE FROM choices WHERE event=?',(event,))
            self.db.execute('DELETE FROM events WHERE id=?',(event,))
            if values:
                self.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',(event,kind,area,mode,batch))
                self.db.executemany('INSERT INTO choices VALUES(?,?)',[(event,v) for v in sorted(values)])
    def document(self,kind,event_id,text,baseline,area,mode):
        if kind not in ('save','favorite') or baseline is None or not valid_scope(area,mode):
            return False
        current={self.digest(v) for v in eligible_lines(text)}
        new={self.digest(v) for v in changed(text,baseline)}
        # Keep older, still-present confirmed edits when reopening and saving
        # unchanged; retract disappeared phrases instead of learning the whole file.
        evidence=(self.existing(kind,event_id,area,mode)&current)|new
        batch=self.digest('\n'.join(sorted(current)))
        self._replace(kind,event_id,area,mode,evidence,batch)
        return bool(evidence)
    def correction(self,event_id,original,replacement,area,mode,confirmed):
        if not confirmed or not valid_scope(area,mode) or not safe_pair(original,replacement) or not eligible(replacement):
            return False
        value=self.digest(normalize(replacement))
        self._replace('correction',event_id,area,mode,{value},value)
        return True
    def remove(self,kind,event_id):
        self._replace(kind,event_id,'','',set(),'')
    def score(self,text,area,mode):
        if not valid_scope(area,mode) or not eligible(text):return 0.
        rows=self.db.execute('SELECT kind,batch FROM choices JOIN events ON events.id=choices.event WHERE digest=? AND area=? AND mode=?',(self.digest(normalize(text)),area,mode))
        distinct={}
        for kind,batch in rows:distinct[batch]=max(distinct.get(batch,0.),WEIGHT[kind])
        return min(4.,sum(distinct.values()))
    def rank(self,candidates,prefix,area,mode,*,enabled=False):
        original=list(candidates)
        if not enabled or len(original)<2 or not valid_scope(area,mode) or not prefix.endswith(' '):return original
        # Only rerank existing language-safe phrases. Preserve the incumbent
        # when the candidates differ in any known clinical content or source tier.
        first=original[0];anchor=first.get('phrase','')
        if not eligible(anchor):return original
        eligible_positions=[];scores={}
        for i,c in enumerate(original[:8]):
            text=c.get('phrase','');suffix=c.get('suffix','')
            if c.get('area')!=area or c.get('modality')!=mode:continue
            if (c.get('source'),c.get('personal'))!=(first.get('source'),first.get('personal')):continue
            if not eligible(text) or not eligible(suffix):continue
            if not normalize(text).startswith(normalize(prefix)+' '):continue
            if protected_signature(suffix)!=protected_signature(first.get('suffix','')):continue
            if abs(float(c.get('lexical_score',0))-float(first.get('lexical_score',0)))>1.:continue
            eligible_positions.append(i);scores[i]=self.score(text,area,mode)
        if not eligible_positions or eligible_positions[0]!=0:return original
        if not any(scores[i]>scores[0] for i in eligible_positions):return original
        ranked=sorted(eligible_positions,key=lambda i:-scores[i])
        result=list(original)
        for pos,i in zip(eligible_positions,ranked):result[pos]=original[i]
        return result
    def close(self):self.db.close()

class StyleSession:
    """In-memory origin baseline, reset only when document source changes."""
    def __init__(self,memory):self.memory=memory;self.baseline=None
    def opened(self,text):self.baseline=text
    def saved(self,path,text,area,mode):
        return self.memory.document('save',str(Path(path).resolve()),text,self.baseline,area,mode)
    def starred(self,fid,text,area,mode):
        return self.memory.document('favorite',str(fid),text,self.baseline,area,mode)
    def removed(self,fid):self.memory.remove('favorite',str(fid))

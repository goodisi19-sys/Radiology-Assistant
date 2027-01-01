"""Research-only, explicitly approved personal slot patterns.

No automatic promotion of saved text or clinical facts. Only user-approved
slot patterns, matching a literal typed prefix in the exact study scope.
Does not read or write the working application profile.
"""
import re,sqlite3,time
from dataclasses import dataclass
from slot_phrases import slots_from_source,safe_slot_suffix,SLOT_RE
from radiology_ai import SENSITIVE,AREAS
from hybrid_safety import facts
from source_transition_ranker import protected_signature
from report_format import format_report

# Deliberately limited grammar, not a medical ontology. Absent words require
# the physician to replace that entire clause with an explicit finding slot.
GRAMMAR=frozenset('''в на по при с к от до для и или а затем также либо соответственно
    определяется определяются визуализируется визуализируются отмечается отмечаются
    выявляется выявляются описывается описываются представлен представлена представлено
    расположение локализация характеристика протяженностью размерами размером диаметром
    длиной шириной высотой толщиной величиной объемом объёмом наибольшим суммарно
    в проекции области зоне отделе сегменте уровне отношении данные сведения
    составляет составляют измеряется измеряются оценивается оцениваются
    дополнительных дополнительно особенностей форма контуры структура сигнал
    заключение результат'''.split())
WORD=re.compile(r'[а-яё]+',re.I)
PREFIX=re.compile(r'^[А-Яа-яЁё]+(?: [А-Яа-яЁё]+){1,7} $')
METHOD=re.compile(r'^\s*(?:на серии|методика|исследование выполнено)\b',re.I)
IDENTITY=re.compile(r'\b[А-ЯЁ][а-яё]+\s+[А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+)?\b')
ALLOWED_PUNCT=re.compile(r'^[а-яё\s,;:.()]+$',re.I)

def scope_ok(area,mode):
    return area in AREAS and mode in ('МРТ','КТ')

def norm(value):
    return ' '.join(value.casefold().replace('ё','е').split())

def valid_prefix(prefix):
    # No protected facts/identifiers stored as triggers. Anatomy-specific
    # context comes from the explicit study scope, not from inference.
    return (len(prefix)<=90 and PREFIX.fullmatch(prefix) is not None
            and not METHOD.match(prefix) and not SENSITIVE.search(prefix)
            and not IDENTITY.search(prefix) and not any(protected_signature(prefix)))

def valid_suffix(suffix):
    if not safe_slot_suffix(suffix) or not SLOT_RE.search(suffix):return False
    literal=SLOT_RE.sub(' ',suffix).strip()
    if not literal:return True
    if not ALLOWED_PUNCT.fullmatch(literal) or SENSITIVE.search(literal):return False
    if any(protected_signature(literal)):return False
    if not set(word.casefold() for word in WORD.findall(literal))<=GRAMMAR:return False
    # Standalone slot markers are mandatory; no values or auto-generated facts.
    return True

@dataclass(frozen=True)
class Proposal:
    prefix:str;suffix:str;area:str;mode:str;origin:str

def propose(source,baseline,prefix,area,mode,*,explicit_action,origin):
    # Only a genuinely changed line from a successful save, revised favorite
    # or explicit confirmed edit can propose. No candidate for untouched stock.
    if not explicit_action or origin not in ('save','favorite','correction') or baseline is None:return None
    if not scope_ok(area,mode) or not valid_prefix(prefix):return None
    if '\n' in source or '\r' in source or METHOD.match(source) or SENSITIVE.search(source) or IDENTITY.search(source):return None
    current=norm(format_report(source))
    old={norm(v) for v in format_report(baseline).splitlines()}
    if not current or current in old or not source.casefold().startswith(prefix.casefold()):return None
    suffix=slots_from_source(source[len(prefix):])
    # If existing slot extraction misses something (e.g. negative finding,
    # enhancement, unknown medical term), require manual re-authoring rather
    # than carrying it from an old report.
    if suffix is None or not valid_suffix(suffix):return None
    return Proposal(prefix,suffix,area,mode,origin)

class ScopedCurated:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.executescript('''CREATE TABLE IF NOT EXISTS curated(
            id INTEGER PRIMARY KEY,prefix TEXT NOT NULL,suffix TEXT NOT NULL,area TEXT NOT NULL,mode TEXT NOT NULL,
            origin TEXT NOT NULL,UNIQUE(prefix,suffix,area,mode));
            CREATE INDEX IF NOT EXISTS curated_scope ON curated(area,mode,prefix);''')
    def approve(self,proposal,*,approved):
        if not approved or not isinstance(proposal,Proposal):return False
        if not scope_ok(proposal.area,proposal.mode) or not valid_prefix(proposal.prefix) or not valid_suffix(proposal.suffix):return False
        if proposal.origin not in ('save','favorite','correction'):return False
        with self.db:
            row=self.db.execute('INSERT OR IGNORE INTO curated(prefix,suffix,area,mode,origin) VALUES(?,?,?,?,?)',
                (norm(proposal.prefix)+' ',proposal.suffix,proposal.area,proposal.mode,proposal.origin))
        return row.rowcount>0
    def suggest(self,before,after,area,mode,section,*,enabled=False,limit=5):
        if not enabled or section!='description' or after.strip() or not scope_ok(area,mode):return []
        if not valid_prefix(before):return []
        # Literal exact prefix; never fuzzy-match previous clinical facts or
        # overwrite any typed text, no guesses when scope is ambiguous.
        rows=self.db.execute('SELECT id,suffix FROM curated WHERE area=? AND mode=? AND prefix=? ORDER BY id DESC LIMIT ?',
            (area,mode,norm(before)+' ',min(max(int(limit),0),8)))
        result=[]
        for id,suffix in rows:
            if not valid_suffix(suffix):continue
            result.append({'id':id,'source_id':'curated:'+str(id),'source':'Моя проверенная формулировка',
                           'personal':True,'area':area,'modality':mode,'suffix':suffix,
                           'phrase':before+suffix,'display_phrase':before+suffix,'lexical_score':0.})
        return result
    def remove(self,id):
        with self.db:self.db.execute('DELETE FROM curated WHERE id=?',(id,))
    def close(self):self.db.close()

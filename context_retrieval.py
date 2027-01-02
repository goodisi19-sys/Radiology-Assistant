"""Versioned, source-backed FTS5 contexts and RAM prefetch. Drafts are never indexed."""
import hashlib,re,sqlite3,time
from collections import deque
from rapidfuzz.distance import DamerauLevenshtein
from adaptive_completion import META
from slot_phrases import slots_from_source,safe_slot_suffix,FINDING
from radiology_ai import safe_lines,classify,modality

WORDS=re.compile(r'[А-Яа-яЁёA-Za-z]+(?:-\w+)*|\d+(?:[.,]\d+)?')
def norm(text):return ' '.join(m.group().casefold().replace('ё','е') for m in WORDS.finditer(text))
from context_identity import context_key
def safe_suffix(suffix,before):
    return safe_slot_suffix(suffix) and not META.search(suffix) and not FINDING.search(suffix)


def ordered_tail(stored, previous, last):
    """Same necessary two-word condition as the Python ranking guard."""
    words=stored.rsplit(' ',2)
    if len(words)<2 or words[-2]!=previous:return False
    candidate=words[-1]
    return candidate.startswith(last) or (len(last)>=4 and DamerauLevenshtein.distance(last,candidate)<=1)


class ContextIndex:
    VERSION=3
    def __init__(self,library,fts=True):
        self.library=library;self.path=library.path.with_name('completion-index.sqlite3');self.db=sqlite3.connect(self.path)
        self.db.execute('PRAGMA busy_timeout=1500');self.db.executescript('''CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,digest TEXT);
        CREATE TABLE IF NOT EXISTS windows(id INTEGER PRIMARY KEY,source_id TEXT,context TEXT,suffix TEXT,phrase TEXT,area TEXT,modality TEXT,verified INTEGER,frequency INTEGER,source TEXT);
        CREATE INDEX IF NOT EXISTS context_prefix ON windows(context);CREATE INDEX IF NOT EXISTS window_source ON windows(source_id);''')
        # A transient table mirrors explicit tags without a variable-length IN
        # clause or changing persisted legacy windows. It enables scope checks
        # before the shortlist cap in both SQL paths.
        self.db.execute('CREATE TEMP TABLE eligible_quick_scope(source_id TEXT PRIMARY KEY,mode TEXT NOT NULL)')
        self.db.create_function('ordered_tail',3,ordered_tail,deterministic=True)
        self._closed=False;self.fts=False
        if fts:
            try:
                existed=self.db.execute("SELECT 1 FROM sqlite_master WHERE name='window_fts'").fetchone()
                self.db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS window_fts USING fts5(context,content=windows,content_rowid=id)');self.fts=True
                if not existed:self.db.execute("INSERT INTO window_fts(window_fts) VALUES('rebuild')")
            except sqlite3.OperationalError:pass
        self.generation=0;self.shortlist=None;self.query_count=0;self.lookup_times=deque(maxlen=128);self.sync()
    def quick_scopes(self):
        db=self.library.db
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='quick_line_scope'").fetchone():return {}
        return dict(db.execute("SELECT q.id,s.mode FROM quick_lines q JOIN quick_line_scope s ON s.text=q.text"))

    def records(self):
        db=self.library.db
        rows=db.execute("SELECT t.id,t.title,COALESCE(l.content,t.content),t.category FROM templates t LEFT JOIN template_layouts l ON l.template_id=t.id AND l.original_digest=raw_digest(t.content) WHERE COALESCE(l.kind,'')!='base-evidence'").fetchall()
        imported={}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='template_import_meta'").fetchone():
            imported=dict(db.execute('SELECT template_id,modality FROM template_import_meta'))
        for key,title,body,area in rows:
            # Unknown imported modality is explicit, never fall back to a
            # CT-first heuristic (e.g. MRI with comparison to previous CT).
            kind=(imported[key] or 'Не определён') if key in imported else modality(title+' '+body[:300])
            yield 'template:'+str(key),body,area,kind,False,'Библиотека'
        for key,body,area in db.execute("SELECT rowid,text,category FROM phrases WHERE source='Личный стандарт'"):yield 'phrase:'+str(key),body,area,modality(body),True,'Личный стандарт'
        for key,body,area in db.execute('SELECT id,content,category FROM verified_standards'):yield 'verified:'+str(key),body,area,modality(body[:300]),True,'Личный стандарт'
        quick_scope=self.quick_scopes()
        for key,body,area,builtin in db.execute("""SELECT q.id,q.text,COALESCE(d.category,''),COALESCE(d.builtin,1)
            FROM quick_lines q LEFT JOIN quick_line_details d ON d.text=q.text"""):
            label='Быстрая строка' if builtin else 'Моя быстрая строка'
            mode=quick_scope.get(key)
            kind=('' if mode=='Общая' else mode) if mode is not None else modality(body[:300])
            yield 'quick:'+str(key),body,area,kind,not bool(builtin),label
    def sync(self):
        started=time.perf_counter();seen=set();changed=False;phrases=0;word_count=0
        previous_scope=getattr(self,'explicit_quick_scope',{}).copy()
        self.explicit_quick_scope={'quick:'+str(key):value for key,value in self.quick_scopes().items()}
        with self.db:
            if previous_scope!=self.explicit_quick_scope:
                self.db.execute('DELETE FROM eligible_quick_scope')
                self.db.executemany('INSERT INTO eligible_quick_scope VALUES(?,?)',self.explicit_quick_scope.items())
            for key,body,area,kind,verified,source in self.records():
                seen.add(key);digest=hashlib.sha256((str(self.VERSION)+body+area+kind+str(verified)).encode()).hexdigest()
                if self.db.execute('SELECT digest FROM sources WHERE id=?',(key,)).fetchone()==(digest,):continue
                changed=True;self._delete(key)
                self.db.execute('INSERT INTO sources VALUES(?,?)',(key,digest))
                for line in safe_lines(body):
                    if META.search(line) or re.match(r'\s*(?:На серии|Методика|Исследование выполнено)',line,re.I):continue
                    for phrase in re.split(r';\s*|(?<=[.!?])\s+',line):
                        phrase=phrase.strip(' •—-\t');spans=list(WORDS.finditer(phrase))
                        if not 3<=len(spans)<=70 or len(phrase)>700:continue
                        phrases+=1;word_count+=len(spans)
                        for end in range(2,len(spans)):
                            source_prefix=phrase[:spans[end-1].end()]
                            suffix=slots_from_source(phrase[spans[end-1].end():],source_prefix)
                            if suffix is None or not safe_suffix(suffix,source_prefix):continue
                            for size in (2,3,4,5):
                                start=max(0,end-size)
                                if size>end:continue
                                context=norm(phrase[spans[start].start():spans[end-1].end()])
                                cur=self.db.execute('INSERT INTO windows(source_id,context,suffix,phrase,area,modality,verified,frequency,source) VALUES(?,?,?,?,?,?,?,?,?)',(key,context,suffix,phrase,area,kind,int(verified),1,source))
                                if self.fts:self.db.execute('INSERT INTO window_fts(rowid,context) VALUES(?,?)',(cur.lastrowid,context))
            for key, in self.db.execute('SELECT id FROM sources').fetchall():
                if key not in seen:self._delete(key);changed=True
        if changed or previous_scope!=self.explicit_quick_scope:self.generation+=1;self.shortlist=None
        self.source_versions=dict(self.db.execute('SELECT id,digest FROM sources'))
        self.library_changes=self.library.db.total_changes
        self.sync_ms=(time.perf_counter()-started)*1000
    def _delete(self,key):
        if self.fts:
            for rowid,context in self.db.execute('SELECT id,context FROM windows WHERE source_id=?',(key,)).fetchall():self.db.execute("INSERT INTO window_fts(window_fts,rowid,context) VALUES('delete',?,?)",(rowid,context))
        self.db.execute('DELETE FROM windows WHERE source_id=?',(key,));self.db.execute('DELETE FROM sources WHERE id=?',(key,))
    def retrieve(self,context,area='',kind='',limit=40,*,strict_kind=None):
        terms=norm(context).split()[-5:]
        if len(terms)<2:return []
        self.query_count+=1;lookup_started=time.perf_counter()
        # Filter modality and region before LIMIT; otherwise high-priority
        # but ineligible personal rows can starve every suitable library row.
        strict=kind if strict_kind is None else strict_kind
        eligibility="""( (q.mode IS NOT NULL AND
                            (q.mode='Общая' OR (q.mode IN ('МРТ','КТ') AND q.mode=?)))
                         OR (q.mode IS NULL AND (COALESCE(w.modality,'')='' OR ?='' OR w.modality=?)) )
                         AND (COALESCE(w.area,'')='' OR ?='' OR ?='Другие исследования'
                              OR w.area IN (?,'Другие исследования','Общее','Общие исследования'))
                         AND ordered_tail(w.context,?,?)"""
        eligibility_args=(strict,kind,kind,area,area,area,*terms[-2:])
        join=' LEFT JOIN eligible_quick_scope q ON q.source_id=w.source_id '
        def rank_rows(rows):
            ranked=[]
            for row in rows:
                key,source,stored,suffix,phrase,region,mode,verified,freq,label,bm=row
                st=stored.split()
                matched=False
                for length in range(min(len(terms),len(st)),1,-1):
                    a,b=terms[-length:],st[-length:]
                    if a[:-1]==b[:-1] and (b[-1].startswith(a[-1]) or (len(a[-1])>=4 and DamerauLevenshtein.distance(a[-1],b[-1])<=1)):
                        matched=True;break
                if not matched or not safe_suffix(suffix,context):continue
                if region and area and area!='Другие исследования' and region not in (area,'Другие исследования','Общее','Общие исследования'):continue
                scope=self.explicit_quick_scope.get(source)
                if scope is not None:
                    strict=kind if strict_kind is None else strict_kind
                    if scope!='Общая' and (scope not in ('МРТ','КТ') or scope!=strict):continue
                elif mode and kind and mode!=kind:continue
                bonus=25 if label=='Моя быстрая строка' else 6 if label=='Быстрая строка' else 0
                score=length*4+verified*8+bonus+(region==area)*3+(mode==kind)*2-float(bm)*.01
                ranked.append((score,{'suffix':suffix,'phrase':phrase,'display_phrase':slots_from_source(phrase) or phrase,
                    'source_id':source,'personal':bool(verified),'source':label,'context':stored,'id':key,'last':st[-1],
                    'area':region,'modality':mode,'frequency':freq,'source_version':self.source_versions.get(source,''),'lexical_score':score}))
            return ranked
        if self.fts:
            sql=("SELECT w.*,bm25(window_fts) FROM window_fts JOIN windows w ON w.id=window_fts.rowid"
                 +join+"WHERE window_fts MATCH ? AND "+eligibility+
                 " ORDER BY CASE w.source WHEN 'Моя быстрая строка' THEN 0 WHEN 'Личный стандарт' THEN 1 WHEN 'Быстрая строка' THEN 2 ELSE 3 END,bm25(window_fts) LIMIT 150")
            matches=(' AND '.join('"'+word.replace('"','""')+'"*' for word in terms[-4:]),
                     ' AND '.join('"'+word+'"*' for word in terms[-2:]),
                     '"'+terms[-2]+'"')
            ranked=[]
            for match in dict.fromkeys(matches):
                ranked=rank_rows(self.db.execute(sql,(match,*eligibility_args)).fetchall())
                if ranked:break
        else:
            rows=self.db.execute('SELECT w.*,0 FROM windows w'+join+'WHERE w.context LIKE ? AND '+eligibility+' ORDER BY w.id LIMIT 150',
                                 ('%'+terms[-2]+'%',*eligibility_args)).fetchall()
            ranked=rank_rows(rows)
        unique={}
        for score,value in sorted(ranked,key=lambda x:-x[0]):unique.setdefault((value['context'],value['suffix']),value)
        self.lookup_times.append((time.perf_counter()-lookup_started)*1000)
        return list(unique.values())[:limit]
    def suggest(self,before,after='',area='',kind='',limit=8,*,strict_kind=None):
        if self.library.db.total_changes!=self.library_changes:self.sync()
        clause=re.split(r';\s*|(?<=[.!?])\s+',before)[-1]
        matches=list(WORDS.finditer(clause))
        if len(matches)<2:return []
        boundary=bool(clause[-1:].isspace() or clause[-1:] in ',;:')
        tail='' if boundary else matches[-1].group()
        anchor=clause if boundary else clause[:matches[-1].start()]
        # Cache a broad shortlist on the previous complete context. Individual letters filter RAM.
        cachekey=(norm(anchor),area,kind,strict_kind,self.generation,norm(after))
        if self.shortlist is None or self.shortlist[0]!=cachekey:
            query=anchor if len(WORDS.findall(anchor))>=2 else clause
            self.shortlist=(cachekey,self.retrieve(query,area,kind,60,strict_kind=strict_kind),len(WORDS.findall(anchor))<2)
        pool=self.shortlist[1];out=[]
        for item in pool:
            suffix=item['suffix']
            if tail and self.shortlist[2]:
                target=item['last'];q=norm(tail)
                if not target.startswith(q):continue
                suffix=target[len(q):]+suffix
            elif tail:
                first=WORDS.search(suffix)
                if not first:continue
                word=first.group();q=tail.casefold().replace('ё','е');w=word.casefold().replace('ё','е')
                if not w.startswith(q):continue # Never rewrite an earlier typo or a protected token.
                suffix=suffix[first.start()+len(tail):]
            elif not clause.endswith((' ', '\t')) and not suffix.startswith((' ', ',', ';', '.', ':')):suffix=' '+suffix
            if boundary and clause.endswith((' ', '\t')):suffix=suffix.lstrip()
            if item['phrase'].casefold() in getattr(self.library.ai,'excluded',()):continue
            from completion_overlap import trim_right_overlap
            suffix=trim_right_overlap(suffix,after)
            if suffix is None or not suffix.strip():continue
            if any(norm(v['suffix'])==norm(suffix) for v in out):continue
            value=dict(item);value['suffix']=suffix;out.append(value)
            if len(out)>=limit:break
        return out
    def stats(self):
        return {'fts5':self.fts,'sources':self.db.execute('SELECT count(*) FROM sources').fetchone()[0],'windows':self.db.execute('SELECT count(*) FROM windows').fetchone()[0],'unique_phrases':self.db.execute('SELECT count(DISTINCT phrase) FROM windows').fetchone()[0],'sync_ms':self.sync_ms,'index_bytes':self.path.stat().st_size}
    def close(self):
        if not self._closed:self.db.close();self._closed=True

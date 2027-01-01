"""Local template import preview, exact duplicate analysis, no user-draft training."""
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from hashlib import sha256
from collections import defaultdict
from io import BytesIO
import codecs,re,zipfile,xml.etree.ElementTree as ET

EXTENSIONS={'.docx','.odt','.txt','.rtf','.pdf','.doc','.md'}
MAX_FILE=32*1024*1024
MAX_ARCHIVE_TOTAL=128*1024*1024
MAX_FILES=3000

class ImportCancelled(Exception):pass

@dataclass(frozen=True)
class ParsedTemplate:
    title:str; folder:str; source:str; content:str=''; category:str=''; modality:str=''; status:str='new'; detail:str=''; duplicate_kind:str=''


def canonical(text):
    # Full duplicates only. Keep paragraph boundaries, spelling, spacing,
    # capitalization, digits and every medical sign/qualifier.
    return text.removeprefix('\ufeff').replace('\r\n','\n').replace('\r','\n')

def digest(text):return sha256(canonical(text).encode('utf-8')).hexdigest()

def infer_modality(text):
    t=text.casefold().replace('ё','е')
    mr=bool(re.search(r'(?<!\w)(?:мрт|мр|mri)(?!\w)|магнитно[ -]резонанс',t))
    ct=bool(re.search(r'(?<!\w)(?:кт|мскт|скт|ct)(?!\w)|компьютерн\w* томограф',t))
    return 'МРТ' if mr and not ct else 'КТ' if ct and not mr else ''

def decode_text(data):
    if data.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):text=data.decode('utf-16')
    else:
        try:text=data.decode('utf-8-sig')
        except UnicodeDecodeError:text=data.decode('cp1251')
    if '\x00' in text or any(ord(c)<32 and c not in '\n\r\t\f' for c in text):raise ValueError('Файл не является обычным текстом')
    return text

def checked_zip(data):
    z=zipfile.ZipFile(BytesIO(data))
    infos=z.infolist()
    if len(infos)>MAX_FILES or any(i.file_size>MAX_FILE for i in infos) or sum(i.file_size for i in infos)>MAX_ARCHIVE_TOTAL:
        z.close();raise ValueError('Архив слишком большой для безопасного импорта')
    return z

def extract(data,extension):
    if len(data)>MAX_FILE:raise ValueError('Файл превышает 32 МБ')
    ext=extension.casefold()
    if ext=='.doc':
        if data.lstrip().startswith(b'{\\rtf'):ext='.rtf'
        elif data.startswith(b'PK'):ext='.docx'
        else:raise ValueError('Старый бинарный DOC: сохраните как DOCX или ODT, затем импортируйте')
    if ext in ('.txt','.md'):text=decode_text(data)
    elif ext=='.docx':
        from source_documents import read_word_source
        with checked_zip(data):pass
        text=read_word_source(BytesIO(data))['content']
    elif ext=='.odt':
        from template_layout import odt_paragraphs
        with checked_zip(data) as z:
            root=ET.fromstring(z.read('content.xml'))
            office='{urn:oasis:names:tc:opendocument:xmlns:office:1.0}'
            body=root.find('.//'+office+'text')
            if body is None:raise ValueError('В ODT нет текстового документа')
            text=odt_paragraphs(body)
            if 'styles.xml' in z.namelist():
                style='{urn:oasis:names:tc:opendocument:xmlns:style:1.0}'
                styles=ET.fromstring(z.read('styles.xml'));headers=[];footers=[]
                for node in styles.iter():
                    if node.tag in (style+'header',style+'header-left',style+'header-first',style+'footer',style+'footer-left',style+'footer-first'):
                        value=odt_paragraphs(node);bucket=headers if 'header' in node.tag else footers
                        if value and value not in bucket:bucket.append(value)
                text='\n\n'.join(headers+[text]+footers)
    elif ext=='.rtf':
        from striprtf.striprtf import rtf_to_text
        if not data.lstrip().startswith(b'{\\rtf'):raise ValueError('Некорректный RTF')
        text=rtf_to_text(data.decode('latin1'),errors='strict')
    elif ext=='.pdf':
        from pypdf import PdfReader
        reader=PdfReader(BytesIO(data),strict=False)
        if reader.is_encrypted:raise ValueError('PDF защищён паролем')
        if len(reader.pages)>100:raise ValueError('PDF содержит более 100 страниц')
        text='\n\n'.join(page.extract_text() or '' for page in reader.pages)
        if not text.strip():raise ValueError('PDF состоит из сканов: нужен OCR или текстовый оригинал')
    else:raise ValueError('Неподдерживаемый формат')
    text=canonical(text)
    if not text.strip():raise ValueError('Пустой шаблон')
    return text

def _excluded(value):
    # Exclude the named collections, not a year appearing in an ordinary
    # filename or export directory. ZIP archive names may themselves be collections.
    parts=re.split(r'[/\\!]+', value.casefold())
    for i,part in enumerate(parts):
        if i==len(parts)-1 and not part.endswith('.zip'):continue
        if part.endswith('.zip'):part=part[:-4]
        label=re.sub(r'[\s_–—-]+',' ',part).strip()
        if label in {'лдц','мибс','лдц мибс','шаблоны мрт 2006'}:return True
    return False

def phrase_text(line):
    return re.sub(r'\s+',' ',line).strip(' •-—\t\r\n')

def register_import_phrase_source(library,template_id,source,content):
    # Track all source identities, including ones whose templates are later
    # deduplicated. Shared/manual phrase records are never erased.
    db=library.db
    db.execute('INSERT OR IGNORE INTO template_import_sources(source) VALUES(?)',(source,))
    from radiology_ai import safe_lines
    phrases={phrase_text(line) for line in safe_lines(content)}
    db.executemany('INSERT OR IGNORE INTO template_import_phrase_refs(template_id,text) VALUES(?,?)',
                   [(template_id,text) for text in phrases if 18<=len(text)<=900])

def rebuild_import_phrase_refs(library):
    db=library.db
    # Backfill existing isolated profiles created before provenance was added.
    # A prior duplicate tombstone with an absolute local path is also evidence.
    for source, in db.execute('SELECT DISTINCT source FROM template_deleted_duplicates'):
        if source.startswith('/') or re.match(r'^[A-Za-z]:[/\\]',source) or source.startswith('\\\\'):
            db.execute('INSERT OR IGNORE INTO template_import_sources(source) VALUES(?)',(source,))
    db.execute('DELETE FROM template_import_phrase_refs')
    for template_id,source,content in db.execute('SELECT t.id,t.source,t.content FROM templates t JOIN template_import_meta m ON m.template_id=t.id').fetchall():
        register_import_phrase_source(library,template_id,source,content)

def scan(paths, progress=None):
    """Only reads selected local files. No database or external communication."""
    result=[];seen_paths=set();count=0
    def emit(source,folder,title,extension,data=None,error=None):
        nonlocal count
        count+=1
        if count>MAX_FILES:raise ValueError('Слишком много документов (более 3000 за один импорт)')
        if progress and progress(count,source) is False:raise ImportCancelled()
        if error:result.append(ParsedTemplate(title,folder,source,status='error',detail=str(error)));return
        if _excluded(source):result.append(ParsedTemplate(title,folder,source,status='excluded',detail='Исключённая ранее папка'));return
        try:text=extract(data,extension)
        except Exception as exc:result.append(ParsedTemplate(title,folder,source,status='error',detail=str(exc)[:240]));return
        result.append(ParsedTemplate(title,folder,source,text))
    def file(p,folder):
        if p.is_symlink():return
        resolved=p.resolve()
        if resolved in seen_paths:return
        seen_paths.add(resolved)
        if _excluded(str(p)):
            emit(str(p),folder,p.stem,p.suffix);return
        if p.suffix.lower()=='.zip':
            try:
                if p.stat().st_size>MAX_ARCHIVE_TOTAL:raise ValueError('ZIP превышает 128 МБ')
                with checked_zip(p.read_bytes()) as z:
                    for info in z.infolist():
                        n=PurePosixPath(info.filename.replace('\\','/'))
                        if info.is_dir():continue
                        if n.is_absolute() or '..' in n.parts or (n.parts and ':' in n.parts[0]):
                            emit(str(p)+'!'+info.filename,folder,n.stem,n.suffix,error='Некорректный путь элемента ZIP');continue
                        member_folder='/'.join(x for x in (folder,p.stem,str(n.parent) if str(n.parent)!='.' else '') if x)
                        if n.suffix.lower() not in EXTENSIONS:
                            continue
                        if _excluded(str(p)+'!'+info.filename):
                            emit(str(p)+'!'+info.filename,member_folder,n.stem,n.suffix);continue
                        try:data=z.read(info);emit(str(p)+'!'+info.filename,member_folder,n.stem,n.suffix,data)
                        except ImportCancelled:raise
                        except Exception as exc:emit(str(p)+'!'+info.filename,member_folder,n.stem,n.suffix,error=exc)
            except ImportCancelled:raise
            except Exception as exc:emit(str(p),folder,p.stem,'.zip',error=exc)
        elif p.suffix.lower() in EXTENSIONS:
            try:
                if p.stat().st_size>MAX_FILE:raise ValueError('Файл превышает 32 МБ')
                emit(str(p),folder,p.stem,p.suffix,p.read_bytes())
            except ImportCancelled:raise
            except Exception as exc:emit(str(p),folder,p.stem,p.suffix,error=exc)
        elif not p.name.startswith('~$'):
            emit(str(p),folder,p.stem,p.suffix,error='Неподдерживаемый формат')
    for raw in paths:
        p=Path(raw)
        if p.is_symlink():continue
        if p.is_dir():
            for item in sorted(p.rglob('*'),key=lambda x:str(x).casefold()):
                if item.is_file() and not item.is_symlink() and not item.name.startswith('~$'):
                    # No path outside the selected root, even through a directory junction.
                    if p.resolve() not in item.resolve().parents:continue
                    relative=item.parent.relative_to(p).as_posix()
                    file(item,'/'.join(x for x in (p.name,relative if relative!='.' else '') if x))
        elif p.is_file():file(p,p.parent.name)
        else:emit(str(p),'',p.stem,p.suffix,error='Файл не найден')
    return result

def existing_rows(library):
    return library.db.execute('''SELECT t.id,t.title,t.category,t.source,t.content,COALESCE(l.content,t.content),
        COALESCE(f.folder_path,t.category),COALESCE(l.kind,''),m.modality FROM templates t
        LEFT JOIN template_folders f ON f.template_id=t.id
        LEFT JOIN template_layouts l ON l.template_id=t.id AND l.original_digest=raw_digest(t.content)
        LEFT JOIN template_import_meta m ON m.template_id=t.id ORDER BY t.id''').fetchall()

def row_mode(row):return row[8] if row[8] is not None else infer_modality(row[6]+' '+row[1]+' '+row[4][:800])

def row_key(row):return (canonical(row[4]),canonical(row[5]),row[2],row_mode(row))

def group_duplicates(library):
    groups=defaultdict(list)
    for row in existing_rows(library):groups[row_key(row)].append(row)
    # Preserve complete-source row over incomplete older evidence if identical,
    # otherwise retain oldest ID. User-visible folders/titles listed in preview.
    return [sorted(rows,key=lambda r:(r[7]=='base-evidence',r[0])) for rows in groups.values() if len(rows)>1]

def infer_category(library,folder,title,content):
    for value in (folder+' '+title,content[:1200]):
        low=value.casefold().replace('ё','е')
        category=library.guess_category(value)
        if category!='Другие исследования':return category
        for label,terms in [('Грудная клетка',('грудной клетк','грудная клетк','легочн','легких','легкие','средостен','огк')),('Брюшная полость',('брюшн','печен','поджелудоч','брюшное','почек','почка','желчн','селезен')),('Мягкие ткани',('мягкие ткан','мягких ткан','подкожн')),('Сосуды',('ангиограф','артери','венограф'))]:
            if any(term in low for term in terms):return label
    return 'Другие исследования'

def planned_key(row):return (canonical(row.content),canonical(row.content),row.category,row.modality)

def prepare(library,parsed,mode_override='',category_override=''):
    current={row_key(r) for r in existing_rows(library)};planned=set();out=[]
    for row in parsed:
        if row.status not in ('new','duplicate'):out.append(row);continue
        mode=mode_override or infer_modality(row.folder+' '+row.title+' '+row.content[:800])
        category=category_override or infer_category(library,row.folder,row.title,row.content)
        # Preserve relative hierarchy, modality visible at top; no absolute paths.
        prefix=mode or 'Импорт';parts=[p for p in row.folder.split('/') if p and p!='.']
        if parts and parts[0].casefold()==prefix.casefold():parts=parts[1:]
        if parts and parts[0].casefold()==category.casefold():parts=parts[1:]
        folder='/'.join([prefix,category]+parts)
        key=(canonical(row.content),canonical(row.content),category,mode)
        if key in current or key in planned:
            kind='database' if key in current else 'batch'
            out.append(replace(row,folder=folder,category=category,modality=mode,status='duplicate',duplicate_kind=kind,detail='Полное совпадение с базой' if kind=='database' else 'Полное совпадение с другим выбранным файлом: можно выбрать предпочтительную копию'))
        else:out.append(replace(row,folder=folder,category=category,modality=mode,status='new',detail='',duplicate_kind=''));planned.add(key)
    return out

def import_selected(library,rows):
    current={row_key(r) for r in existing_rows(library)};added=0;fragments=0;duplicates=0
    rows=[r for r in rows if r.status=='new'];backup=library.backup() if rows else None
    with library.db:
        for row in rows:
            key=(canonical(row.content),canonical(row.content),row.category,row.modality)
            if key in current:duplicates+=1;continue
            # Legacy fingerprint remains compatible with original bundled import.
            legacy=sha256(re.sub(r'\s+',' ',row.content).strip().encode('utf8')).hexdigest()
            if library.db.execute('SELECT 1 FROM template_folders WHERE fingerprint=?',(legacy,)).fetchone():legacy=None
            nextid=library.db.execute('SELECT max(coalesce((SELECT max(id) FROM templates),0),coalesce((SELECT max(template_id) FROM template_deleted_duplicates),0))+1').fetchone()[0]
            library.db.execute('INSERT INTO templates(id,title,category,content,source) VALUES(?,?,?,?,?)',(nextid,row.title,row.category,row.content,row.source))
            library.db.execute('INSERT INTO template_folders(template_id,folder_path,fingerprint) VALUES(?,?,?)',(nextid,row.folder,legacy))
            library.db.execute('INSERT INTO template_import_meta(template_id,modality,content_sha256) VALUES(?,?,?)',(nextid,row.modality,digest(row.content)))
            register_import_phrase_source(library,nextid,row.source,row.content)
            from radiology_ai import safe_lines
            for line in safe_lines(row.content):
                if library.add(line,row.source,row.category):fragments+=1
            added+=1;current.add(key)
    return {'templates':added,'fragments':fragments,'duplicates':duplicates,'backup':backup}

def remove_duplicates(library,groups):
    fresh={tuple(row[0] for row in g):g for g in group_duplicates(library)}
    requested=[tuple(row[0] for row in g) for g in groups]
    if any(key not in fresh or fresh[key]!=group for key,group in zip(requested,groups)):raise RuntimeError('База изменилась: повторите поиск дублей')
    if not requested:return {'deleted':0,'backup':None}
    backup=library.backup();deleted=0
    with library.db:
        for key in requested:
            keep,*drops=fresh[key]
            for row in drops:
                id,title,category,source,raw,*_=row
                library.db.execute('INSERT INTO template_deleted_duplicates(template_id,source,title,raw_sha256,kept_id) VALUES(?,?,?,?,?)',(id,source or '',title,sha256(raw.encode('utf8')).hexdigest(),keep[0]))
                for table in ('template_folders','template_layouts','template_import_meta','template_import_phrase_refs'):library.db.execute(f'DELETE FROM {table} WHERE template_id=?',(id,))
                library.db.execute('DELETE FROM templates WHERE id=?',(id,));deleted+=1
    return {'deleted':deleted,'backup':backup}

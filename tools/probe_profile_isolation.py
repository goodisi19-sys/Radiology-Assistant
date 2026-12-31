"""Disposable Windows CI runner only: normal EXE startup and real-path smoke.

Never run on a clinician's computer. Refuse to seed an existing profile.
"""
import hashlib,json,os,sqlite3,subprocess,sys,time
from contextlib import closing
from pathlib import Path
from PySide6.QtCore import QCoreApplication,QStandardPaths

if sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true':
    raise SystemExit('This test is restricted to the disposable GitHub Windows runner.')
root=Path(sys.argv[1]).resolve();exe=root/'RadiologyAssistant.exe';assert exe.is_file()
app=QCoreApplication([]);app.setApplicationName('Radiology Assistant')
production=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)).resolve()/'RadiologyAssistant'
experimental=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)).resolve()/'RadiologyAssistantExperimentalOptIn'
assert production!=experimental and production not in experimental.parents and experimental not in production.parents
install_glossary=root/'med_glossary.json'
for path in (production,experimental,install_glossary):
    if path.exists() or path.is_symlink():raise RuntimeError('Refusing to touch preexisting profile or installation glossary')
production.mkdir(parents=True,exist_ok=False)
with closing(sqlite3.connect(production/'radiology_library.sqlite3')) as db:
    db.execute('CREATE TABLE production_sentinel(value TEXT)');db.execute('INSERT INTO production_sentinel VALUES(?)',('synthetic production sentinel',));db.commit()
(production/'autosave-draft.txt').write_text('Synthetic existing draft',encoding='utf8')
(production/'med_glossary.json').write_text('{"synthetic existing glossary":{}}',encoding='utf8')
install_glossary.write_text('{"synthetic installation glossary":{}}',encoding='utf8')
def snapshot():
    files={str(p.relative_to(production)):hashlib.sha256(p.read_bytes()).hexdigest() for p in production.rglob('*') if p.is_file()}
    files['installation-glossary']=hashlib.sha256(install_glossary.read_bytes()).hexdigest()
    return files
expected=snapshot()
def readonly_count(path,table):
    if not path.is_file():return 0
    try:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.1)) as db:return db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
    except sqlite3.Error:return 0
# Actual normal entrypoint, no flags, no app_data_dir override.
process=subprocess.Popen([str(exe)],cwd=root)
try:
    deadline=time.monotonic()+150
    while time.monotonic()<deadline:
        if process.poll() is not None:raise RuntimeError('Normal EXE exited before initializing the isolated profile')
        if readonly_count(experimental/'radiology_library.sqlite3','templates')==497 and readonly_count(experimental/'completion-index.sqlite3','windows')>0:
            time.sleep(2);break
        time.sleep(.5)
    else:raise RuntimeError('Isolated normal startup timed out')
finally:
    if process.poll() is None:
        subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],capture_output=True,timeout=20,check=False)
        process.wait(timeout=20)
assert snapshot()==expected, 'Normal launch changed the synthetic production profile'
result=Path('profile-isolation-smoke.json').resolve()
smoke=subprocess.run([str(exe),'--profile-isolation-smoke-test',str(result)],cwd=root,timeout=180)
if smoke.returncode or not result.is_file():
    error=Path(str(result)+'.error.txt')
    if error.is_file():print(error.read_text(encoding='utf8'))
    raise RuntimeError('EXE profile smoke failed')
obj=json.loads(result.read_text(encoding='utf8'));assert obj['profile_isolation_smoke']=='ok'
assert snapshot()==expected, 'Editing or setting change touched synthetic production profile'
assert readonly_count(experimental/'radiology_library.sqlite3','templates')==497
obj.update({'normal_exe_launch':'ok','production_database_draft_glossary_unchanged':True,'installation_glossary_unchanged':True,'production_file_hashes_exact':True})
result.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(obj,ensure_ascii=False))

"""Count strict style-safe existing catalogue phrases (no report text output)."""
import os,sys,tempfile,json,time
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(Path(__file__).parent)]
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication
import app
from style_memory import eligible,valid_scope
from collections import Counter
import re
qt=QApplication.instance() or QApplication([])
with tempfile.TemporaryDirectory() as tmp,patch.object(app,'app_data_dir',return_value=Path(tmp)):
    w=app.MainWindow()
    try:
        # Count original source candidates and indexed phrase types, without
        # serializing text or constructing any artificial medical example.
        row=w.completion_index.db.execute("SELECT count(DISTINCT source_id) FROM windows WHERE source='Библиотека'").fetchone()
        stats=Counter(sources=row[0])
        scope_counts=Counter()
        for phrase,scope,mode in w.completion_index.db.execute("SELECT DISTINCT phrase,area,modality FROM windows WHERE source='Библиотека'"):
            stats['unique_phrase_scope_pairs']+=1
            if not valid_scope(scope,mode):continue
            stats['known_scope_pairs']+=1
            scope_counts[mode]+=1
            if eligible(phrase):
                stats['strictly_language_safe_pairs']+=1
                scope_counts[mode+'_eligible']+=1
        print(json.dumps({'counts':dict(stats),'by_modality':dict(scope_counts),'fraction_of_known_scope':stats['strictly_language_safe_pairs']/max(1,stats['known_scope_pairs'])},ensure_ascii=False,indent=2))
    finally:w.editor.document().setModified(False);w.close();qt.processEvents()

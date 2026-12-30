#!/usr/bin/env python
"""Measure the opt-in document-context rerank on a frozen library sample.

This is a source-backed ranking probe, not a clinical validation: the
reference continuation is already present in the local library and the
preceding line is drawn from the same source record. The report explicitly
keeps that limitation visible.
"""

import argparse
import base64
import brotli
import hashlib
import json
import statistics
import sqlite3
import tempfile
import time
from types import SimpleNamespace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from context_retrieval import ContextIndex, norm
from document_context_rank import document_context_score


def seeded_library(temp):
    """Build the benchmark corpus from the committed, de-identified catalog."""
    db = sqlite3.connect(Path(temp) / "library.sqlite3")
    db.create_function("raw_digest", 1, lambda value: hashlib.sha256(value.encode()).hexdigest())
    db.executescript(
        """
        CREATE TABLE templates(id INTEGER PRIMARY KEY, title TEXT, category TEXT, content TEXT, source TEXT);
        CREATE TABLE phrases(id INTEGER PRIMARY KEY, text TEXT, category TEXT, source TEXT, count INTEGER DEFAULT 1);
        CREATE TABLE verified_standards(id INTEGER PRIMARY KEY, title TEXT, category TEXT, content TEXT);
        CREATE TABLE quick_lines(id INTEGER PRIMARY KEY, text TEXT);
        CREATE TABLE quick_line_details(text TEXT, category TEXT, builtin INTEGER);
        CREATE TABLE template_layouts(template_id INTEGER, content TEXT, original_digest TEXT, kind TEXT);
        """
    )
    packed = base64.b64decode(Path("protocols.json.br.b64").read_text(encoding="ascii"))
    for title, category, content in json.loads(brotli.decompress(packed).decode("utf-8")):
        db.execute("INSERT INTO templates(title,category,content,source) VALUES(?,?,?,?)",
                   (title, category, content, "Встроенная библиотека МРТ"))
        for line in content.splitlines():
            if len(line.strip()) >= 18:
                db.execute("INSERT INTO phrases(text,category,source) VALUES(?,?,?)",
                           (line.strip(), category, "Встроенный протокол"))
    db.commit()
    return SimpleNamespace(db=db, path=Path(temp) / "library.sqlite3", ai=SimpleNamespace(excluded=()))


def metrics(ranks):
    ranks = [rank for rank in ranks if rank]
    return {
        "n": len(ranks),
        "top1": sum(rank == 1 for rank in ranks) / max(1, len(ranks)),
        "top3": sum(rank <= 3 for rank in ranks) / max(1, len(ranks)),
        "mrr": sum(1 / rank for rank in ranks) / max(1, len(ranks)),
    }


def run(limit=300):
    with tempfile.TemporaryDirectory() as temp:
        library = seeded_library(temp)
        index = ContextIndex(library)
        samples = []
        seen = set()
        for context, suffix, area, modality, source_id in index.db.execute(
            "SELECT context,suffix,area,modality,source_id FROM windows ORDER BY source_id,id"
        ):
            key = (area, context, suffix)
            if key in seen or len(context.split()) != 3:
                continue
            seen.add(key)
            if int(hashlib.sha256(str(key).encode()).hexdigest()[:6], 16) % 13 == 0:
                samples.append((context, suffix, area, modality, source_id))
        samples = sorted(samples, key=lambda row: hashlib.sha256(str(row).encode()).hexdigest())[:limit]

        baseline_ranks, reranked_ranks, score_times = [], [], []
        improved = worsened = 0
        for context, suffix, area, modality, source_id in samples:
            rows = index.suggest(
                "Обзор исследования. " + context + " ",
                area=area,
                kind=modality,
                limit=8,
            )
            expected = norm(suffix)
            original = next((i + 1 for i, row in enumerate(rows) if norm(row["suffix"]) == expected), 0)
            if not original:
                continue
            # The prior line is evidence only for this ranking probe. Production
            # uses the actual complete lines before the active line.
            document = "Описание:\n" + rows[original - 1]["phrase"] + "\n" + context + " "
            cursor = len(document)
            started = time.perf_counter()
            scored = sorted(
                rows,
                key=lambda row: -document_context_score(document, cursor, row),
            )
            score_times.append((time.perf_counter() - started) * 1000)
            new_rank = next((i + 1 for i, row in enumerate(scored) if row is rows[original - 1]), 0)
            baseline_ranks.append(original)
            reranked_ranks.append(new_rank)
            improved += new_rank < original
            worsened += new_rank > original

        result = {
            "scope": "Source-backed retrospective ranking probe; not unseen-source or clinical validation",
            "sample": len(baseline_ranks),
            "baseline": metrics(baseline_ranks),
            "document_context": metrics(reranked_ranks),
            "improved": improved,
            "worsened": worsened,
            "unchanged": len(reranked_ranks) - improved - worsened,
            "score_latency_ms": {
                "median": round(statistics.median(score_times), 4) if score_times else None,
                "p95": round(sorted(score_times)[int(.95 * (len(score_times) - 1))], 4) if score_times else None,
            },
            "index_stats": index.stats(),
            "clinical_safety_note": "A higher source match is not evidence of clinical correctness; conflicting details must abstain.",
        }
        index.close()
        library.db.close()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=300)
    parser.add_argument("--output", default="reports/document-context-rank.json")
    args = parser.parse_args()
    result = run(args.limit)
    output = Path(args.output)
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))

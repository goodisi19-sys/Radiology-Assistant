"""Conservative document-context signal for source-backed autocomplete.

This module never generates text. It only adds a small score to an existing
library candidate when earlier report lines provide compatible evidence.
Ambiguous or contradictory clinical details deliberately abstain.
"""

import re


LEVEL = re.compile(r"\b(?:Th|[CTLS])\s*\d{1,2}\s*[-–]\s*(?:Th|[CTLS])?\s*\d{1,2}\b", re.I)
SIDE = re.compile(r"\b(?:прав\w*|лев\w*|справа|слева)\b", re.I)
NEG = re.compile(r"\b(?:без|отсутств\w*|не\s+выявл\w*|не\s+определ\w*)\b", re.I)
TOKEN = re.compile(r"[а-яёa-z]{3,}", re.I)
STOP = frozenset(
    "при для или что это его она они после также между которые имеется "
    "определяется выявляется визуализируется отмечается области уровне".split()
)


def _terms(text):
    return {
        word.casefold().replace("ё", "е")
        for word in TOKEN.findall(text)
        if word.casefold().replace("ё", "е") not in STOP
    }


def _levels(text):
    return {
        re.sub(r"\s+", "", match.group()).upper().replace("TH", "T").replace("–", "-")
        for match in LEVEL.finditer(text)
    }


def _sides(text):
    return {
        "right" if match.group().casefold().startswith(("прав", "справа")) else "left"
        for match in SIDE.finditer(text)
    }


def document_context_score(document, cursor, candidate, *, max_chars=1800):
    """Return a bounded additive score for an existing candidate.

    Only complete lines before the active line are evidence. A maximum score
    of 1.25 keeps this signal below source trust and personal acceptance
    history in the production ranker.
    """
    if not document or not isinstance(candidate, dict) or cursor < 0:
        return 0.0
    before = document[:min(cursor, len(document))]
    earlier = before.rsplit("\n", 1)[0] if "\n" in before else ""
    earlier = earlier[-max_chars:]
    phrase = str(candidate.get("phrase") or "")
    if not earlier.strip() or not phrase:
        return 0.0

    current = before.rsplit("\n", 1)[-1]
    current_levels, phrase_levels = _levels(current), _levels(phrase)
    if current_levels and phrase_levels and current_levels.isdisjoint(phrase_levels):
        return 0.0
    current_sides, phrase_sides = _sides(current), _sides(phrase)
    if len(current_sides) == len(phrase_sides) == 1 and current_sides != phrase_sides:
        return 0.0

    candidate_terms = _terms(phrase)
    if not candidate_terms:
        return 0.0
    best = 0.0
    for line in (line.strip() for line in earlier.splitlines()[-12:]):
        if not line:
            continue
        line_terms = _terms(line)
        overlap_count = len(candidate_terms & line_terms)
        if overlap_count < 2:
            continue
        line_levels = _levels(line)
        if line_levels and phrase_levels and line_levels.isdisjoint(phrase_levels):
            continue
        line_sides = _sides(line)
        if len(line_sides) == len(phrase_sides) == 1 and line_sides != phrase_sides:
            continue
        if bool(NEG.search(line)) != bool(NEG.search(phrase)):
            continue
        best = max(best, overlap_count / max(1, min(len(candidate_terms), len(line_terms))))
    return round(min(1.25, best * 1.25), 5)

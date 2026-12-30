"""Conservative document-context signal for source-backed autocomplete.

No generated medical facts. Only reranks existing verified/library suggestions.
The current line is excluded from evidence to prevent self-reinforcement.
"""
import re
from collections import Counter

LEVEL = re.compile(r'\b(?:Th|[CTLS])\s*\d{1,2}\s*[-–]\s*(?:Th|[CTLS])?\s*\d{1,2}\b', re.I)
SIDE = re.compile(r'\b(?:прав\w*|лев\w*|справа|слева)\b', re.I)
NEG = re.compile(r'\b(?:без|отсутств\w*|не\s+выявл\w*|не\s+определ\w*)\b', re.I)
NUM = re.compile(r'(?<!\w)\d+(?:[.,]\d+)?\s*(?:мм|см)\b', re.I)
TOKEN = re.compile(r'[а-яёa-z]{3,}', re.I)
STOP = frozenset('при для или что это его она они после также между которые имеется определяется выявляется визуализируется отмечается области уровне'.split())

def _terms(text):
    return set(t for t in (w.casefold().replace('ё','е') for w in TOKEN.findall(text)) if t not in STOP)

def _levels(text):
    return {re.sub(r'\s+', '', m.group()).upper().replace('TH','T').replace('–','-') for m in LEVEL.finditer(text)}

def _sides(text):
    return {'right' if m.group().casefold().startswith(('прав','справа')) else 'left' for m in SIDE.finditer(text)}

def document_context_score(document, cursor, candidate, *, max_chars=1800):
    """Bounded, intentionally weak additive score for an existing candidate.

    Returns 0 if no unambiguous prior-line evidence. Never creates text or
    overwrites source, lexical and user acceptance preferences.
    """
    if not document or not isinstance(candidate, dict) or cursor < 0:
        return 0.0
    before = document[:min(cursor, len(document))]
    # Previous lines only; never use active line or following report as evidence.
    earlier = before.rsplit('\n', 1)[0] if '\n' in before else ''
    earlier = earlier[-max_chars:]
    if not earlier.strip():
        return 0.0
    phrase = str(candidate.get('phrase') or '')
    if not phrase:
        return 0.0
    current = before.rsplit('\n', 1)[-1]
    # Avoid boosting a candidate that contradicts explicit level/side/negation
    # already typed in the active line. Do not penalize ambiguous cases.
    cl, pl = _levels(current), _levels(phrase)
    if cl and pl and cl.isdisjoint(pl):
        return 0.0
    cs, ps = _sides(current), _sides(phrase)
    if len(cs) == len(ps) == 1 and cs != ps:
        return 0.0
    # Prefer matches in previous lines without treating sizes as a prediction.
    lines = [line.strip() for line in earlier.splitlines()[-12:] if line.strip()]
    if not lines:
        return 0.0
    candidate_terms = _terms(phrase)
    if not candidate_terms:
        return 0.0
    best = 0.0
    for line in lines:
        lt = _terms(line)
        if not lt:
            continue
        overlap = len(candidate_terms & lt) / max(1, min(len(candidate_terms), len(lt)))
        # Require at least two meaningful words; generic single-word similarity
        # otherwise floods candidates from a different organ.
        if len(candidate_terms & lt) < 2:
            continue
        ll, pl = _levels(line), _levels(phrase)
        if ll and pl and ll.isdisjoint(pl):
            continue
        ls, ps = _sides(line), _sides(phrase)
        if len(ls) == len(ps) == 1 and ls != ps:
            continue
        # Never use a negated finding as evidence for a positive one, or vice versa.
        if bool(NEG.search(line)) != bool(NEG.search(phrase)):
            continue
        best = max(best, overlap)
    # Lexical scores are tens of points; a maximum +1.25 must not dominate
    # source trust, personal standards, or previously accepted phrases.
    return round(min(1.25, best * 1.25), 5)

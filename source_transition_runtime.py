"""Local, opt-in transition index. Never wait for the worker in the editor."""
from concurrent.futures import ThreadPoolExecutor
from source_transition_ranker import SourceTransitionRanker

class SourceTransitionRuntime:
    def __init__(self, build=SourceTransitionRanker):
        self._build=build
        self._executor=None
        self._future=None
        self._pending=None
        self._model=None
        self._version=None
        self._wanted=None
        self._failed=None
        self._closed=False

    def disable(self):
        self._wanted=self._model=self._version=self._failed=None
        # A running task cannot be interrupted. Its result must not be used.
        if self._future is not None:
            self._future.cancel()
        self._pending=None

    def ready(self, version):
        if self._closed:return None
        self._wanted=version
        f=self._future
        if f is not None and f.done():
            pending=self._pending
            self._future=self._pending=None
            try:model=f.result()
            except Exception:
                if pending==version:self._failed=version
            else:
                if pending==version:
                    self._model=model;self._version=version
        if self._version!=version:return None
        return self._model

    def request(self, version, snapshot):
        """Called by a queued GUI timer; only the snapshot touches SQLite."""
        if self._closed:return False
        if self.ready(version) is not None or self._failed==version:return True
        if self._future is not None:return False
        try:
            records=tuple(snapshot())
            if self._executor is None:
                self._executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='source-transition')
            self._future=self._executor.submit(self._build,records)
            self._pending=version
        except Exception:
            self._failed=version
            return True
        return False

    def close(self):
        self.disable();self._closed=True
        if self._executor is not None:self._executor.shutdown(wait=False,cancel_futures=True)


def rank_completion_candidates(candidates, score, *, ranker=None, prior_lines=(), typed_prefix='', area='', modality='', memory_score=None):
    """Preserve the complete production order unless a ready ranker adds safe evidence."""
    original=sorted(candidates,key=lambda c:-score(c))
    if ranker is None or len(original)<2:return original
    shortlist=original[:8]
    try:
        bonuses=ranker.bonus(prior_lines,typed_prefix,shortlist,area,modality)
        if not bonuses:return original
        # Do not undo a learned explicit preference for the incumbent.
        if memory_score is not None:
            incumbent=memory_score(shortlist[0])
            bonuses={i:b for i,b in bonuses.items() if memory_score(shortlist[i])>=incumbent}
        ordered=sorted(enumerate(shortlist),key=lambda p:-(score(p[1])+bonuses.get(p[0],0)))
        return [c for _,c in ordered]+original[8:]
    except Exception:
        return original

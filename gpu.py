"""
English first on the GPU.

Whisper and the Spanish LLM share the Mac's GPU. When both run at once each
slows the other, so a slow translation could delay the English captions.
live.py wraps each Whisper run in speech(); the translator calls wait_turn()
before every token it generates, so it pauses while Whisper works and resumes
as soon as Whisper is done.
"""
import threading
from contextlib import contextmanager

_cv = threading.Condition()
enabled = True   # the "English first" setting
_busy = 0


@contextmanager
def speech():
    global _busy
    with _cv:
        _busy += 1
    try:
        yield
    finally:
        with _cv:
            _busy -= 1
            _cv.notify_all()


def wait_turn(timeout=5.0):
    """Wait while Whisper is running (at most `timeout` seconds, so nothing can hang)."""
    if not enabled:
        return True
    with _cv:
        return _cv.wait_for(lambda: _busy == 0, timeout)

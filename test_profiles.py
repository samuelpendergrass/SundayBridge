#!/usr/bin/env python3
"""Settings profiles: apply, save, delete, and what they leave alone. Run: python test_profiles.py"""
import json
import tempfile
from pathlib import Path

import server


def rejects(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return True
    return False


def main():
    # every profile key is a real, validated setting that applies without a restart
    for k, v in server.RECOMMENDED.items():
        assert server.clean(k, v) == v and k not in server.RESTART_KEYS, k
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "settings.json"
        s = server.Settings(path)
        s.update({"hangover": 1.2, "band_gap_db": 4, "title": "My church", "prompt": "Pastor Sam."})
        assert s.active_profile() == ""
        s.profile_action("save", "Slow speaker")
        assert s.active_profile() == "Slow speaker"
        changed = s.profile_action("apply", "Recommended")
        assert s.active_profile() == "Recommended" and "hangover" in changed, changed
        assert s.d["hangover"] == 0.7 and s.d["band_filter"] is False and s.d["band_max_utt"] == 4
        assert s.d["title"] == "My church" and s.d["prompt"] == "Pastor Sam."   # not part of a profile
        s = server.Settings(path)                                              # survives a restart
        s.profile_action("apply", "Slow speaker")
        assert s.d["hangover"] == 1.2 and s.d["band_gap_db"] == 4 and s.d["band_auto"] is False
        assert rejects(s.profile_action, "save", "recommended")
        assert rejects(s.profile_action, "delete", "Recommended")
        assert rejects(s.profile_action, "apply", "nope")
        assert rejects(s.profile_action, "save", "  ")
        s.profile_action("delete", "Slow speaker")
        assert list(s.profiles()) == ["Recommended"]
        # "Context words" from before "Lines of context": 0 stays off, any other number is the one line it covered
        for words, lines in ((0, 0), (30, 1), (60, 1)):
            path.write_text(json.dumps({"context_words": words, "profiles": {"Old": {"context_words": 30 - words}}}))
            s = server.Settings(path)
            assert s.d["context_lines"] == lines, words
            assert s.profiles()["Old"]["context_lines"] == (0 if words == 30 else 1), words
    print("profiles ok")


if __name__ == "__main__":
    main()

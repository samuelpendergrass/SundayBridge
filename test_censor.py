"""Masked and strong swear words are left out of captions. Run: python test_censor.py"""
import live
import server
import transfer

m = lambda t: live.mute_censored(t)[0]
assert m("or not you f***,") == "or not you"
assert m("you f***.") == "you."
assert m("f***") == "" and m("f***,") == ""
assert m("That is s**t and [bleep] here") == "That is and here"
assert m("What the fuck, man") == "What the man"
for fine in ("The damn broke and hell froze.", "Balaam's ass spoke.", "They camped at Shittim.",
             "2 * 3 is six", "We  keep   spacing"):
    assert m(fine) == fine, fine

seg = [{"text": " feel like it, f*** whether", "no_speech_prob": 0.0, "avg_logprob": -0.1}]
dropped = []
assert live.filter_segments(seg, {}, lambda t, why: dropped.append((t, why))) == "feel like it, whether"
assert dropped == [("f***", "censored word")]
assert "f***" in live.filter_segments(seg, {"mute_censored": False})
assert server.DEFAULTS["mute_censored"] is True and "mute_censored" in transfer.SHARED
print("censor ok")

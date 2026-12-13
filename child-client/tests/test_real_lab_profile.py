"""D10c-Laufzeitvertrag und striktes Kontrollframing."""

import pytest

from babycam.media.real_lab_profile import PROFILES, RealLabProfile
from babycam.media.webrtc_lab import LabError, decode_message, encode_message


@pytest.mark.parametrize("seconds", PROFILES)
def test_profile(seconds):
    profile = RealLabProfile(seconds)
    assert profile.media_limit == seconds + 30
    assert profile.outer_limit == seconds + 145
    assert decode_message(encode_message(profile.ready), profile.ready) is None


@pytest.mark.parametrize("seconds", [0, 16, 3601, True, "60"])
def test_profile_rejects_other_durations(seconds):
    with pytest.raises(ValueError):
        RealLabProfile(seconds)


def test_control_is_strict_and_ready_must_match():
    for kind in ("alive", "stop"):
        assert decode_message(encode_message(kind), ("alive", "stop")) == kind
    for raw in (b'{"type":"alive","x":1}', encode_message("ready60"), encode_message("done")):
        with pytest.raises(LabError):
            decode_message(raw, ("alive", "stop"))
    with pytest.raises(LabError):
        decode_message(encode_message("ready60"), "ready15")

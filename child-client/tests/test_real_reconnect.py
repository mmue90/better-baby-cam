"""Wiederverbindung nur nach Cleanup, mit gebundener Identität und fester Frist."""

import ssl

from babycam.media.real_reconnect import (
    TRANSIENT_CODES,
    ReconnectBudget,
    after_cleanup,
    transient_transport,
)


def test_same_identity_and_reconnect_limit():
    clock = [0.0]
    budget = ReconnectBudget(clock=lambda: clock[0])
    assert not budget.retry()
    assert budget.bind_peer(("id", "pin"))
    assert not budget.bind_peer(("different", "pin"))
    assert not budget.bind_peer(("id", "different"))
    assert budget.bind_peer(("id", "pin"))
    for _ in range(3):
        assert budget.retry()
        assert budget.remaining() == 60
        budget.media_ready()
    assert not budget.retry()


def test_repeated_failed_handshakes_do_not_extend_window():
    clock = [10.0]
    budget = ReconnectBudget(clock=lambda: clock[0])
    budget.bind_peer(("id", "pin"))
    assert budget.retry()
    clock[0] = 50
    assert budget.retry()
    assert budget.remaining() == 20
    clock[0] = 70
    assert not budget.retry()
    assert budget.remaining() == 0


def test_transport_errors_and_cleanup_are_fail_closed():
    assert "SIGNALING_EOF" in TRANSIENT_CODES
    assert "REAL_SOURCE_FAILED" not in TRANSIENT_CODES
    assert "REAL_RTP_GATE_OLD_PTS" not in TRANSIENT_CODES
    assert "REAL_PEER_TICK_FAILED" not in TRANSIENT_CODES
    assert transient_transport(ConnectionResetError())
    assert transient_transport(TimeoutError())
    assert transient_transport(ssl.SSLEOFError())
    assert not transient_transport(ssl.SSLCertVerificationError())
    assert not transient_transport(ssl.SSLError())
    assert not transient_transport(ValueError("unauthorized"))
    assert after_cleanup(True, True, True, True)
    for args in (
        (False, True, True, True),
        (True, False, True, True),
        (True, True, False, True),
        (True, True, True, False),
    ):
        assert not after_cleanup(*args)

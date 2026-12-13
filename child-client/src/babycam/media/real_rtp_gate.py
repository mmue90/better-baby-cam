"""D10c: RTP-Vorlauf verwerfen, Zeitgrenze für neue Livequellen erzwingen."""

from threading import Lock

from babycam.media.webrtc_lab import LabError

PAYLOAD = {"video": 96, "audio": 97}
MAX_GROUP = 4096
PRIME_PTS_NS = 0


class RealRtpGate:
    """Einmaliger Gate vor webrtcbin; keine Freigabe durch den CAPS-Vorlauf."""

    def __init__(self):
        self._lock = Lock()
        self._closed = False
        self._fault = None
        self._floor = None
        self._primed = dict.fromkeys(PAYLOAD, False)
        self._discarded = dict.fromkeys(PAYLOAD, 0)
        self._admitted = dict.fromkeys(PAYLOAD, 0)

    def _fail_locked(self, code):
        self._fault = self._fault or code
        self._closed = True

    def fail(self):
        with self._lock:
            self._fail_locked("REAL_RTP_GATE_CALLBACK")

    def check(self):
        with self._lock:
            if self._fault:
                raise LabError(self._fault)

    def primed(self):
        self.check()
        with self._lock:
            return not self._closed and all(self._primed.values())

    def open(self, floor_ns):
        with self._lock:
            if (
                self._closed
                or self._floor is not None
                or not all(self._primed.values())
                or type(floor_ns) is not int
                or not PRIME_PTS_NS < floor_ns < 2**63
            ):
                raise LabError("REAL_RTP_GATE_OPEN")
            self._floor = floor_ns

    def is_set(self):
        with self._lock:
            return not self._closed and self._floor is not None

    def clear(self):
        # Widerruf ist endgültig; bereits zugelassene native Daten nicht rückholbar.
        with self._lock:
            self._closed = True

    def admit(self, kind, packets):
        # Ein Buffer-List-Ereignis vollständig prüfen, bevor es freigegeben wird.
        # Nur PTS und die ersten 12 RTP-Headerbytes, keine Payload behalten.
        with self._lock:
            if self._closed:
                return False
            if kind not in PAYLOAD or not 1 <= len(packets) <= MAX_GROUP:
                self._fail_locked("REAL_RTP_GATE_GROUP")
                return False
            for pts, header in packets:
                if (
                    type(pts) is not int
                    or not 0 <= pts < 2**63
                    or type(header) is not bytes
                    or len(header) != 12
                    or header[0] >> 6 != 2
                    or header[1] & 127 != PAYLOAD[kind]
                ):
                    self._fail_locked("REAL_RTP_GATE_METADATA")
                    return False
            if self._floor is None:
                if any(pts != PRIME_PTS_NS for pts, _ in packets):
                    self._fail_locked("REAL_RTP_GATE_PRIME_PTS")
                    return False
                self._discarded[kind] += len(packets)
                # H.264-Marker kennzeichnet das Ende der einen Vorlauf-AU.
                if kind == "audio" or any(header[1] & 128 for _, header in packets):
                    self._primed[kind] = True
                return False
            if any(pts < self._floor for pts, _ in packets):
                # Auch nach READY niemals Vorlauf- oder gemischte alte Listen zulassen.
                self._fail_locked("REAL_RTP_GATE_OLD_PTS")
                return False
            self._admitted[kind] += 1
            return True

    def report(self):
        with self._lock:
            return {
                "prime_packets_discarded": dict(self._discarded),
                "prime_complete": dict(self._primed),
                "admitted_buffer_events": dict(self._admitted),
                "fault": self._fault,
                "closed": self._closed,
            }

"""D10c-Runtime: vorhandene Encoder-AUs in die echte WebRTC-Pipeline einspeisen."""

import logging
from collections import OrderedDict
from threading import Event, Lock, Thread
from time import monotonic, monotonic_ns

from babycam.media.lab_affinity import bind_worker
from babycam.media.native.bindings import RegistrationClosed
from babycam.media.real_backpressure import MAX_RETRY_AGE_NS, WAIT_NS
from babycam.media.real_media_profile import sps_profile
from babycam.media.real_media_sources import pipeline_running_time
from babycam.media.runtime_encoded import LIMITS
from babycam.media.runtime_transport_profile import span, timed_lock
from babycam.media.webrtc_lab import LabError

# Nur Metadaten; selbst bei blockiertem RTP-Pfad keine unbegrenzte Historie.
LEDGER_LIMIT = 128
WORKER_POLL_SECONDS = 0.005
WORKER_IDLE_SECONDS = 0.1
WORKER_JOIN_SECONDS = 2.0


class RtpAuthorization:
    """Bindet jede native RTP-PTS an Sitzung, IPC-Generation und Aufnahmezeit."""

    def __init__(
        self, output, *, clock=monotonic_ns, expected_tokens=None, profile=None, staged=False
    ):
        self.output = output
        self.clock = clock
        self.profile = profile
        if staged and expected_tokens is not None:
            raise ValueError("Gestufter Start ohne Vorab-Grants erforderlich")
        self.native_gate = None
        self.staged = staged
        self.startup_epoch = None
        self.expected_tokens = (
            {} if staged else (None if expected_tokens is None else dict(expected_tokens))
        )
        self.session = None
        self.lock = Lock()
        self.entries = {kind: OrderedDict() for kind in LIMITS}
        self.first_rejection = dict.fromkeys(LIMITS)
        self.rejection_token = dict.fromkeys(LIMITS)
        self.sampled_pts = dict.fromkeys(LIMITS)
        self.latency = {
            kind: {"first_rtp_samples": 0, "capture_to_rtp_max_ns": 0, "submit_to_rtp_max_ns": 0}
            for kind in LIMITS
        }

    def bind(self, session):
        with self.lock:
            if self.session is not None or session is None:
                raise LabError("RUNTIME_RTP_BIND")
            self.session = session

    def _pin(self, kind, token):
        # Unter Ledger-Lock: genau eine Generation je Track und gemeinsamer Epoch.
        if self.startup_epoch is None:
            self.startup_epoch = token[0]
        if self.startup_epoch != token[0] or self.expected_tokens.setdefault(kind, token) != token:
            raise LabError("RUNTIME_RTP_GRANT_CHANGED")

    def observe_startup_grants(self, *, complete=False):
        if not self.staged:
            raise LabError("RUNTIME_RTP_STARTUP_MODE")
        with self.lock:
            epoch, video, audio, link = self.output.bridge.desired()
            if link != "CONNECTED":
                if self.startup_epoch is not None or complete or link == "EXPIRED":
                    raise LabError("RUNTIME_ANDROID_IPC_GRANT_CHANGED")
                return
            if self.startup_epoch is None:
                self.startup_epoch = epoch
            if self.startup_epoch != epoch:
                raise LabError("RUNTIME_ANDROID_IPC_GRANT_CHANGED")
            for kind, grant in (("video", video), ("audio", audio)):
                if grant is None:
                    if complete or kind in self.expected_tokens:
                        raise LabError("RUNTIME_ANDROID_IPC_GRANT_CHANGED")
                else:
                    self._pin(kind, (epoch, grant))

    def register(self, kind, pts, token, earliest):
        with self.lock:
            entries = self.entries[kind]
            if self.session is None or (entries and pts <= next(reversed(entries))):
                raise LabError("RUNTIME_RTP_PTS")
            if self.staged:
                self._pin(kind, token)
            if self.native_gate is not None:
                self.native_gate.register(kind, pts, token, earliest)
                if not self.native_gate.shadow:
                    return
            entries[pts] = (token, earliest, self.clock())
            if len(entries) > LEDGER_LIMIT:
                entries.popitem(last=False)

    def allowed(self, kind, pts_group):
        # Aufruf vom RTP-Pad; keine Gst-Operation und keine Nutzdaten.
        with timed_lock(self.lock, "rtp_authorization_lock"):
            session = self.session
            entries = self.entries[kind]
            points = set(pts_group)
            records = [entries.get(pts) for pts in points]
            last_sample = self.sampled_pts[kind]
        if session is None or any(record is None for record in records):
            raise LabError("RUNTIME_RTP_UNKNOWN_PTS")
        if self.expected_tokens is not None and any(
            token != self.expected_tokens[kind] for token, _, _ in records
        ):
            raise LabError("RUNTIME_RTP_GRANT_CHANGED")
        with span("encoded_current_group"):
            allowed = self.output.current_group(
                session, kind, [(token, age) for token, age, _ in records]
            )
        if allowed:
            # Genau die erste zugelassene RTP-Gruppe je neuer PTS messen; weitere
            # Fragmente derselben AU benötigen keinen zusätzlichen Diagnose-Lock.
            newest = max(points)
            if last_sample is None or newest > last_sample:
                fresh = [
                    record
                    for pts, record in zip(points, records, strict=True)
                    if last_sample is None or pts > last_sample
                ]
                now = self.clock()
                with timed_lock(self.lock, "rtp_authorization_lock"):
                    self.sampled_pts[kind] = newest
                    metrics = self.latency[kind]
                    metrics["first_rtp_samples"] += len(fresh)
                    metrics["capture_to_rtp_max_ns"] = max(
                        metrics["capture_to_rtp_max_ns"], max(now - age for _, age, _ in fresh)
                    )
                    metrics["submit_to_rtp_max_ns"] = max(
                        metrics["submit_to_rtp_max_ns"], max(now - sent for _, _, sent in fresh)
                    )
            return True
        # Ein nicht mehr frischer Buffer darf keine abhängigen Frames hinterlassen.
        # Bei normalem Generationswiderruf ist producer_session bereits gesperrt.
        # Diagnose je zuletzt abgewiesener Generation; keine Medien oder absoluten PTS.
        now = self.clock()
        token, earliest, _ = min(records, key=lambda record: record[1])
        with timed_lock(self.lock, "rtp_authorization_lock"):
            if self.rejection_token[kind] != token:
                self.rejection_token[kind] = token
                self.first_rejection[kind] = {
                    "age_ns": now - earliest,
                    "group_size": len(pts_group),
                }
        for token, _, _ in records:
            self.output.fail(session, kind, *token, "runtime_rtp_discard")
        return False

    def report(self):
        with self.lock:
            return self.first_rejection.copy()

    def latency_report(self):
        with self.lock:
            return {kind: metrics.copy() for kind, metrics in self.latency.items()}


class RuntimeWebRtcOutput:
    """Sitzungsbesitzer und optional zwei unabhängige appsrc-Worker, keine Hardware.

    Peer-/Bus-/Signaling-Operationen bleiben beim Sitzungsbesitzer. Jeder Worker
    besitzt ausschließlich die Ausgabe seines Tracks. Der alte Pump bleibt nur
    für das isolierte Loopback-Labor und deterministische Tests erhalten.

    activate() erst durch vertrauenswürdigen Sitzungsbesitzer nach erfolgreicher
    Authentifizierung/READY bzw. im expliziten isolierten Loopback-Labor.
    """

    def __init__(self, output, peer, gate, authorization, profile):
        self.output = output
        self.peer = peer
        self.gate = gate
        self.authorization = authorization
        self.profile = profile
        self.session = None
        self.origin_ns = None
        self.floor_ns = None
        self.last = dict.fromkeys(LIMITS)
        self.counts = dict.fromkeys(LIMITS, 0)
        self.generations = dict.fromkeys(LIMITS, 0)
        # Genau eine bereits entnommene AU pro Pfad während Kapazitätsretry.
        self.pending = dict.fromkeys(LIMITS)
        self.wait_started = dict.fromkeys(LIMITS)
        self.sources = {}
        self.metrics = {
            kind: {
                "appsrc_peak_items": 0,
                "appsrc_peak_bytes": 0,
                "capacity_waits": 0,
                "capacity_wait_max_ns": 0,
                "capture_to_push_max_ns": 0,
                "push_max_ns": 0,
                "last_capacity_failure": None,
                "idle_wait_calls": 0,
                "idle_data_ready": 0,
                "idle_wait_max_ns": 0,
                "capacity_retry_sleeps": 0,
            }
            for kind in LIMITS
        }
        self.last_pump_ns = None
        self.pump_gap_max_ns = 0
        self.first_push = {kind: Event() for kind in LIMITS}
        self.worker_stop = Event()
        self.stop_requested_ns = None
        self.stop_gate_closed_ns = None
        self.stop_joined_ns = None
        self.worker_exit_ns = dict.fromkeys(LIMITS)
        self.workers = {}
        self.worker_lock = Lock()
        self.worker_errors = dict.fromkeys(LIMITS)
        self.worker_gaps = dict.fromkeys(LIMITS, 0)
        self.worker_snapshots = {}
        self.threaded = False
        self.workers_joined = False
        self.av_trace = None

    def activate(self):
        if self.worker_stop.is_set() or self.session is not None or not self.peer.connected():
            raise LabError("RUNTIME_WEBRTC_NOT_READY")
        # Eine gemeinsame Zeitachse auch bei späteren Encoder-Neustarts.
        for kind in LIMITS:
            src = self.peer.pipeline.get_by_name(kind + "_encoded")
            if src is None:
                raise LabError("RUNTIME_APPSRC_MISSING")
            self.sources[kind] = src
        self.origin_ns = monotonic_ns()
        self.floor_ns = pipeline_running_time(self.peer)
        self.session = self.output.begin()
        try:
            self.authorization.bind(self.session)
            self.gate.open(self.floor_ns)
        except BaseException:
            self.close()
            raise

    def renew(self):
        self.check_worker_errors()
        if (
            self.session is None
            or not self.gate.is_set()
            or not self.peer.connected()
            or not self.output.renew(self.session)
        ):
            self.close()
            raise LabError("RUNTIME_WEBRTC_LEASE")

    def request_stop(self):
        """Nur der Sitzungsbesitzer meldet den geprüften Android-STOP."""
        if self.stop_requested_ns is not None:
            return
        self.stop_requested_ns = monotonic_ns()
        self.worker_stop.set()
        self.gate.clear()
        self.stop_gate_closed_ns = monotonic_ns()
        self.output.wake_waiters()

    def _active(self, kind, token, unit):
        if self.stop_requested_ns is not None:
            return False
        active = (
            not self.worker_stop.is_set()
            and self.gate.is_set()
            and self.output.current(self.session, kind, token, unit)
        )
        # STOP kann während der Prüfung das Gate oder die Sitzung schließen.
        if self.stop_requested_ns is not None:
            return False
        if not active:
            self._discard(kind, token, "runtime_appsrc_stale")
        return active

    def _discard(self, kind, token, reason):
        self.output.fail(self.session, kind, *token, reason)
        if self.gate.fragments is not None:
            self.gate.fragments.fail(kind, reason)

    def _push(self, kind, token, unit):
        if not self._active(kind, token, unit):
            return
        previous = self.last[kind]
        if kind == "video" and (previous is None or previous[0] != token or unit.keyframe):
            try:
                valid = unit.keyframe and sps_profile(unit) == self.profile
            except (ValueError, RuntimeError):
                valid = False
            if not valid:
                self._discard(kind, token, "runtime_video_profile_changed")
                return
        pts = self.floor_ns + unit.capture_ns - self.origin_ns
        if not self.floor_ns <= pts < 2**63 or (previous and pts <= previous[1]):
            self._discard(kind, token, "runtime_appsrc_pts")
            return
        src = self.sources[kind]
        earliest = unit.clock_low_ns if unit.clock_low_ns is not None else unit.capture_ns
        items = src.get_property("current-level-buffers")
        size = src.get_property("current-level-bytes")
        now = monotonic_ns()
        metrics = self.metrics[kind]
        metrics["appsrc_peak_items"] = max(metrics["appsrc_peak_items"], items)
        metrics["appsrc_peak_bytes"] = max(metrics["appsrc_peak_bytes"], size)
        max_items, max_bytes = LIMITS[kind]
        if self.stop_requested_ns is not None:
            return
        # Beim IDR-Anlauf den Produzenten schon vor der harten Grenze bremsen.
        # Ein Platz bleibt für die laufende Paketierung reserviert.
        startup = kind == "video" and not getattr(self.gate, "shadow", True)
        if (
            startup
            and self.counts[kind] < 6
            and items == max_items - 1
            and now - earliest < MAX_RETRY_AGE_NS // 2
        ):
            if self.wait_started[kind] is None:
                self.wait_started[kind] = now
            if now - self.wait_started[kind] < WAIT_NS[kind] // 4:
                return False
            self.wait_started[kind] = None
        full = items >= max_items or size + len(unit.data) > max_bytes
        started = self.wait_started[kind]
        if full and started is None:
            started = self.wait_started[kind] = now
            metrics.setdefault("first_capacity_block_ns", now)
            metrics["capacity_waits"] += 1
            if self.gate.fragments is not None:
                self.gate.fragments.capacity(
                    kind,
                    unit,
                    pts,
                    items=items,
                    size=size,
                    started=started,
                    attempt_index=self.counts[kind] + 1,
                    now=now,
                )
        if started is not None:
            waited = now - started
            metrics["capacity_wait_max_ns"] = max(metrics["capacity_wait_max_ns"], waited)
            deadline = min(started + WAIT_NS[kind], earliest + MAX_RETRY_AGE_NS)
            if len(unit.data) > max_bytes or now >= deadline:
                metrics["capacity_failure_ns"] = monotonic_ns()
                metrics["capacity_block_ns"] = started
                metrics["last_capacity_failure"] = {
                    "items": items,
                    "bytes": size,
                    "incoming_bytes": len(unit.data),
                    "age_ns": now - earliest,
                    "waited_ns": waited,
                }
                self._discard(kind, token, "runtime_appsrc_full")
                if self.gate.fragments is not None:
                    self.gate.fragments.capacity(
                        kind,
                        unit,
                        pts,
                        items=items,
                        size=size,
                        started=started,
                        attempt_index=self.counts[kind] + 1,
                        failed=True,
                        now=now,
                    )
                return
            if full:
                # Kein sleep und kein Warten auf die andere Medienart.
                return False
        if not self._active(kind, token, unit):
            return
        audio = getattr(self.output, "native_audio", None) if kind == "audio" else None
        native = getattr(self.output, "native_audio", None)
        video = getattr(native, "video", None) if kind == "video" else None
        if audio is None and video is None:
            gst = self.peer.gst
            buffer = gst.Buffer.new_allocate(None, len(unit.data), None)
            if buffer.fill(0, unit.data) != len(unit.data):
                raise LabError("RUNTIME_APPSRC_COPY")
            buffer.pts = buffer.dts = pts
            buffer.duration = unit.duration_ns
            if kind == "video" and not unit.keyframe:
                buffer.set_flags(gst.BufferFlags.DELTA_UNIT)
        if not self._active(kind, token, unit):
            return
        # Registrierung vor push-buffer, da die RTP-Probe asynchron laufen kann.
        try:
            self.authorization.register(kind, pts, token, earliest)
        except RegistrationClosed:
            if self.stop_requested_ns is None:
                raise
            return
        if self.authorization.profile is not None:
            self.authorization.profile.submit(kind, pts)
        if self.gate.fragments is not None:
            if kind == "video":
                self.gate.fragments.submit(
                    pts, unit.data, keyframe=unit.keyframe, capture_ns=earliest
                )
            else:
                self.gate.fragments.mark("first_audio_submit")
        if self.worker_stop.is_set():
            return
        before = monotonic_ns()
        if audio is not None:
            if not audio.submit(src, unit.data, pts):
                if self.stop_requested_ns is None:
                    raise LabError("RUNTIME_NATIVE_CLOSED")
                return
        elif video is not None:
            video(src, unit, pts)
        elif src.emit("push-buffer", buffer) != gst.FlowReturn.OK:
            raise LabError("RUNTIME_APPSRC_PUSH")
        metrics["push_max_ns"] = max(metrics["push_max_ns"], monotonic_ns() - before)
        if self.gate.fragments is not None:
            if kind == "video":
                self.gate.fragments.pushed(pts)
            else:
                self.gate.fragments.mark("first_audio_push")
        metrics["capture_to_push_max_ns"] = max(
            metrics["capture_to_push_max_ns"], before - earliest
        )
        self.last[kind] = (token, pts)
        self.counts[kind] += 1
        if self.av_trace is not None:
            self.av_trace.push(kind, unit, pts, before, previous is None or previous[0] != token)
        if not self.first_push[kind].is_set():
            self.first_push[kind].set()
        if previous is None or previous[0] != token:
            self.generations[kind] += 1

    def _step_track(self, kind):
        if self.pending[kind] is None:
            self.pending[kind] = self.output.take(self.session, kind)
        item = self.pending[kind]
        if item is None:
            return False
        if self._push(kind, *item) is False:
            return False
        self.pending[kind] = self.wait_started[kind] = None
        return True

    def _snapshot_track(self, kind):
        # Nur der jeweilige Worker schreibt seine Statistik. Kein Lock über
        # Gst-Aufrufe; der Sitzungsbesitzer liest die letzte fertige Momentaufnahme.
        with self.worker_lock:
            self.worker_snapshots[kind] = (
                self.counts[kind],
                self.generations[kind],
                self.metrics[kind].copy(),
                self.worker_gaps[kind],
            )

    def _run_track(self, kind):
        last = None
        try:
            bind_worker(kind)
            while not self.worker_stop.is_set() and self.gate.is_set():
                now = monotonic_ns()
                if last is not None:
                    self.worker_gaps[kind] = max(self.worker_gaps[kind], now - last)
                last = now
                progress = self._step_track(kind)
                if progress:
                    self._snapshot_track(kind)
                if not progress:
                    metrics = self.metrics[kind]
                    if self.pending[kind] is not None:
                        # Eine AU wartet auf native Kapazität, nicht auf den Producer.
                        metrics["capacity_retry_sleeps"] += 1
                        self.worker_stop.wait(WORKER_POLL_SECONDS)
                    else:
                        # Queue leer: gezielt durch den Producer wecken. Das
                        # begrenzte Timeout dient nur als zusätzliche Rückfallebene.
                        metrics["idle_wait_calls"] += 1
                        before = monotonic_ns()
                        ready = self.output.wait_for_data(
                            self.session, kind, self.worker_stop, timeout=WORKER_IDLE_SECONDS
                        )
                        metrics["idle_wait_max_ns"] = max(
                            metrics["idle_wait_max_ns"], monotonic_ns() - before
                        )
                        if ready:
                            metrics["idle_data_ready"] += 1
                        elif not self.worker_stop.is_set() and not self.output.session_active(
                            self.session
                        ):
                            if self.stop_requested_ns is None:
                                raise LabError("RUNTIME_TRANSPORT_LEASE")
                    self._snapshot_track(kind)
        except BaseException as exc:
            # Keine fremden nativen Fehlertexte/Medien ins Log übernehmen.
            with self.worker_lock:
                self.worker_errors[kind] = "RUNTIME_TRANSPORT_WORKER_" + kind.upper()
            self.worker_stop.set()
            self.gate.clear()
            self.output.wake_waiters()
            from babycam.media.event_diagnostics import error_code

            logging.getLogger(__name__).error("worker=%s cause=%s", kind, error_code(exc))
        finally:
            self.worker_exit_ns[kind] = monotonic_ns()
            self.pending[kind] = self.wait_started[kind] = None
            self._snapshot_track(kind)

    def start_workers(self):
        """Nur einmal nach READY/activate, aus dem Sitzungsbesitzer aufrufen."""
        if (
            self.threaded
            or self.last_pump_ns is not None
            or self.session is None
            or self.worker_stop.is_set()
            or not self.gate.is_set()
        ):
            raise LabError("RUNTIME_TRANSPORT_START")
        self.threaded = True
        try:
            for kind in LIMITS:
                self._snapshot_track(kind)
            for kind in LIMITS:
                worker = Thread(
                    target=self._run_track,
                    args=(kind,),
                    name=f"babycam-{kind}-transport",
                    daemon=True,
                )
                self.workers[kind] = worker
                worker.start()
        except BaseException:
            self.close()
            raise

    def check_worker_errors(self):
        with self.worker_lock:
            error = next((error for error in self.worker_errors.values() if error), None)
        if error is not None:
            raise LabError(error)

    def check_workers(self):
        """Peer-/Bus-Prüfung bleibt im Sitzungsbesitzer, kein Medienpump."""
        self.check_worker_errors()
        self.peer.tick()
        self.gate.check()
        if (
            not self.threaded
            or self.worker_stop.is_set()
            or not self.gate.is_set()
            or not self.peer.connected()
            or any(not worker.is_alive() for worker in self.workers.values())
        ):
            self.check_worker_errors()
            raise LabError("RUNTIME_TRANSPORT_DISCONNECTED")

    def pump(self):
        if self.threaded:
            raise LabError("RUNTIME_TRANSPORT_MIXED_MODE")
        try:
            self.peer.tick()
            self.gate.check()
            if not self.gate.is_set() or not self.peer.connected():
                raise LabError("RUNTIME_WEBRTC_DISCONNECTED")
            now = monotonic_ns()
            if self.last_pump_ns is not None:
                self.pump_gap_max_ns = max(self.pump_gap_max_ns, now - self.last_pump_ns)
            self.last_pump_ns = now
            # Pro Pump höchstens vier AUs pro Track; blockierte Tracks erst beim
            # nächsten Pump prüfen. Die andere Medienart bleibt bedienbar.
            blocked = set()
            for _ in range(4):
                progress = False
                for kind in LIMITS:
                    if kind in blocked:
                        continue
                    if self.pending[kind] is None:
                        self.pending[kind] = self.output.take(self.session, kind)
                    item = self.pending[kind]
                    if item is None:
                        continue
                    if self._push(kind, *item) is False:
                        blocked.add(kind)
                        continue
                    self.pending[kind] = self.wait_started[kind] = None
                    progress = True
                if not progress:
                    break
        except BaseException:
            self.close()
            raise

    def close(self):
        # Gate endgültig schließen, lokale Ausgabe widerrufen, Worker joinen.
        # Der Besitzer darf die Pipeline erst nach erfolgreichem Join abbauen.
        self.worker_stop.set()
        self.gate.clear()
        if self.session is not None:
            self.output.end(self.session)
        self.output.wake_waiters()
        deadline = monotonic() + WORKER_JOIN_SECONDS
        for worker in self.workers.values():
            if worker.ident is not None:
                worker.join(timeout=max(0, deadline - monotonic()))
        if any(worker.is_alive() for worker in self.workers.values()):
            raise LabError("RUNTIME_TRANSPORT_JOIN_TIMEOUT")
        if self.stop_requested_ns is not None and self.stop_joined_ns is None:
            self.stop_joined_ns = monotonic_ns()
        self.workers_joined = len(self.workers) == len(LIMITS) and all(
            worker.ident is not None for worker in self.workers.values()
        )
        self.pending = dict.fromkeys(LIMITS)
        self.wait_started = dict.fromkeys(LIMITS)

    @property
    def shutdown_state(self):
        if self.stop_joined_ns is not None:
            return "STOPPED"
        if self.stop_requested_ns is not None:
            return "STOPPING"
        return "ABORTED" if self.worker_stop.is_set() else "RUNNING"

    def report(self):
        if self.threaded:
            with self.worker_lock:
                snapshots = self.worker_snapshots.copy()
                errors = self.worker_errors.copy()
            submitted = {kind: item[0] for kind, item in snapshots.items()}
            generations = {kind: item[1] for kind, item in snapshots.items()}
            metrics = {kind: item[2].copy() for kind, item in snapshots.items()}
            gaps = {kind: item[3] for kind, item in snapshots.items()}
        else:
            submitted = self.counts.copy()
            generations = self.generations.copy()
            metrics = {kind: item.copy() for kind, item in self.metrics.items()}
            gaps = dict.fromkeys(LIMITS, 0)
            errors = dict.fromkeys(LIMITS)
        return {
            "submitted": submitted,
            "generations": generations,
            "transport": metrics,
            "native_audio": getattr(self.output, "native_audio", None) is not None,
            "transport_mode": "workers" if self.threaded else "pump",
            "worker_wait_mode": "event" if self.threaded else None,
            "worker_errors": errors,
            "worker_gap_max_ns": gaps,
            "workers_joined": self.workers_joined,
            "shutdown": {
                "state": self.shutdown_state,
                "requested_ns": self.stop_requested_ns,
                "gate_closed_ns": self.stop_gate_closed_ns,
                "worker_exit_ns": self.worker_exit_ns.copy(),
                "joined_ns": self.stop_joined_ns,
            },
            "pump_gap_max_ns": self.pump_gap_max_ns,
            "python_rtp_metrics_available": getattr(self.gate, "shadow", True),
            "rtp_first_rejection": self.authorization.report(),
            "rtp_latency": self.authorization.latency_report(),
            "rtp": self.gate.report(),
            "output": self.output.report(),
        }

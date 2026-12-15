"""Optionale D10c-Netzwerkdiagnose, keine Adressen oder Medien im Protokoll."""

import json
import math
import os
import re
import select
import socket
import struct
import subprocess
from collections import deque
from threading import Event, Lock, Thread
from time import monotonic

WINDOW_S = 30
MAX_ROWS = 256
MAC = r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}"
WIFI_FIELDS = {
    "freq": "frequency_mhz",
    "signal": "rssi_dbm",
    "signal avg": "rssi_avg_dbm",
    "tx bitrate": "tx_mbit_s",
    "rx bitrate": "rx_mbit_s",
    "tx retries": "tx_retries",
    "tx failed": "tx_failed",
    "tx packets": "tx_packets",
    "rx packets": "rx_packets",
    "beacon loss": "beacon_loss",
    "connected time": "connected_seconds",
}
RTP_FIELDS = (
    "packets-sent",
    "bytes-sent",
    "packets-received",
    "bytes-received",
    "packets-lost",
    "jitter",
    "round-trip-time",
    "fraction-lost",
    "nack-count",
    "pli-count",
    "fir-count",
    "retransmitted-packets-sent",
    "retransmitted-bytes-sent",
    "packets-discarded-on-send",
    "current-round-trip-time",
    "requests-sent",
    "responses-received",
)


def numeric(value):
    if type(value) is int and abs(value) <= 2**64 - 1:
        return value
    if type(value) is float and math.isfinite(value) and abs(value) <= 2**64 - 1:
        return value
    return None


def parse_wifi(link, station):
    """AP nur intern vergleichen, niemals exportieren."""
    match = re.search(r"^Connected to (" + MAC + r")\b", link, re.M)
    if not match:
        return None, {"status": "disconnected" if "Not connected." in link else "unavailable"}
    ap = match.group(1).lower()
    values = {"status": "connected"}
    sections = re.split(r"^Station (" + MAC + r")\b[^\n]*\n", station, flags=re.M)
    matching = next(
        (sections[i + 1] for i in range(1, len(sections) - 1, 2) if sections[i].lower() == ap),
        "",
    )
    for line in (link + "\n" + matching).splitlines():
        key, sep, raw = line.strip().partition(":")
        if sep and key in WIFI_FIELDS:
            n = re.match(r"\s*(-?\d+(?:\.\d+)?)\b", raw)
            if n:
                value = float(n.group(1)) if "." in n.group(1) else int(n.group(1))
                if numeric(value) is not None:
                    values[WIFI_FIELDS[key]] = value
    return ap, values


def wifi_event(line, interface):
    prefix = re.match(r"^" + re.escape(interface) + r"(?: \(phy #\d+\))?:\s*", line)
    if prefix is None:
        return None
    message = line[prefix.end() :].lower()
    for pattern, code in (
        (r"disconnected\b", "disconnected"),
        (r"connected\b", "connected"),
        (r"roam(?:ed|ing)?\b", "roam"),
        (r"channel switch\b", "channel_switch"),
        (r"deauth(?:enticated|entication)?\b", "deauth"),
        (r"disassoc(?:iated|iation)?\b", "disassoc"),
    ):
        if re.match(pattern, message):
            return code
    return None


def tcp_info(conn):
    """Linux tcp_info: nur stabile u32-Felder des ABI-Präfixes."""
    try:
        raw = conn.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 104)
        fields = {
            "unacked": 24,
            "lost": 32,
            "retrans": 36,
            "rtt_us": 68,
            "rttvar_us": 72,
            "total_retrans": 100,
        }
        return {
            key: struct.unpack_from("=I", raw, offset)[0] if len(raw) >= offset + 4 else None
            for key, offset in fields.items()
        }
    except (OSError, AttributeError, ValueError):
        return None


def gst_stats(reply):
    """Nur bekannte RTCStats-Typen und numerische Felder, keine Stats-IDs."""
    records = {}
    if reply is None:
        return None
    for i in range(min(reply.n_fields(), 64)):
        key = reply.nth_field_name(i)
        item = reply.get_value(key)
        if hasattr(item, "get_value"):
            records[key] = item

    def get(item, field):
        try:
            return item.get_value(field)
        except Exception:
            return None

    def kind(item):
        direct = get(item, "kind")
        if direct in ("audio", "video"):
            return direct
        codec_id = get(item, "codec-id")
        codec = records.get(codec_id) if isinstance(codec_id, str) else None
        mime = get(codec, "mime-type")
        payload = get(codec, "payload-type")
        if mime == "video/H264" or payload == 96:
            return "video"
        if mime in ("audio/OPUS", "audio/opus") or payload == 97:
            return "audio"
        return "unknown"

    selected = {
        get(item, "selected-candidate-pair-id")
        for item in records.values()
        if getattr(get(item, "type"), "value_nick", None) == "transport"
        and isinstance(get(item, "selected-candidate-pair-id"), str)
    }
    result = {}
    for record_id, item in records.items():
        typ = getattr(get(item, "type"), "value_nick", None)
        if typ not in ("outbound-rtp", "remote-inbound-rtp", "transport", "candidate-pair"):
            continue
        if typ == "remote-inbound-rtp":
            local = get(item, "local-id")
            media = kind(records.get(local)) if isinstance(local, str) else "unknown"
        else:
            media = kind(item) if typ == "outbound-rtp" else "all"
        group = result.setdefault(typ + "/" + media, [])
        if len(group) < 4:
            row = {key: numeric(get(item, key)) for key in RTP_FIELDS}
            if typ == "candidate-pair":
                row["selected"] = record_id in selected if selected else None
                state = get(item, "state")
                row["state"] = (
                    state
                    if state in ("frozen", "waiting", "in-progress", "failed", "succeeded")
                    else None
                )
            group.append(row)
    return result


class NetworkDiagnostics:
    def __init__(self, interface, *, clock=monotonic, output=print, runner=subprocess.run):
        self.interface = interface
        self.clock = clock
        self.output = output
        self.runner = runner
        self.origin = clock()
        self.lock = Lock()
        self.rows = deque(maxlen=MAX_ROWS)
        self.stop = Event()
        self.frozen = False
        self.last_sample = float("-inf")
        self.last_ap = None
        self.ap_changes = 0
        self.last_wifi_status = None
        self.wifi_transitions = 0
        self.pending = None
        self.pending_since = None
        self.stats_started = float("-inf")
        self.worker = None
        self.event_worker = None
        self.final_report = None

    def _append_locked(self, now, kind, values):
        if self.frozen:
            return
        while self.rows and now - self.rows[0]["t_s"] - self.origin > WINDOW_S:
            self.rows.popleft()
        self.rows.append({"t_s": round(now - self.origin, 3), "kind": kind, **values})

    def record(self, kind, values):
        with self.lock:
            self._append_locked(self.clock(), kind, values)

    def start(self):
        # Kein Shell-Aufruf und keine Netzabfrage im Sicherheits-/Heartbeat-Thread.
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", self.interface) or self.interface.startswith(
            "-"
        ):
            return
        self.worker = Thread(target=self._wifi_loop, name="babycam-wifi-diag", daemon=True)
        self.worker.start()
        self.event_worker = Thread(
            target=self._event_loop, name="babycam-wifi-events", daemon=True
        )
        self.event_worker.start()

    def _event_loop(self):
        # Passives nl80211-Monitoring via iw; kein Scan, keine Adressen im Export.
        process = None
        try:
            process = subprocess.Popen(
                ["stdbuf", "-oL", "iw", "event"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"},
            )
            if process.stdout is None:
                return
            self.record("wifi_event_monitor", {"status": "started"})
            fd = process.stdout.fileno()
            pending = b""
            while not self.stop.is_set():
                ready, _, _ = select.select([fd], [], [], 0.2)
                if not ready:
                    continue
                chunk = os.read(fd, 4096)
                if not chunk:
                    self.record("wifi_event_monitor", {"status": "ended"})
                    break
                pending += chunk
                lines = pending.split(b"\n")
                pending = lines.pop()
                if len(pending) > 4096:
                    pending = b""
                for line in lines:
                    code = wifi_event(line.decode("utf-8", errors="replace"), self.interface)
                    if code is not None:
                        self.record("wifi_event", {"event": code})
        except (OSError, ValueError):
            self.record("wifi_event_monitor", {"status": "unavailable"})
        finally:
            if process is not None:
                try:
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=0.3)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=0.3)
                except (OSError, subprocess.SubprocessError):
                    pass
                finally:
                    if process.stdout is not None:
                        process.stdout.close()

    def _iw(self, *args):
        try:
            result = self.runner(
                ["iw", "dev", self.interface, *args],
                capture_output=True,
                text=True,
                timeout=0.4,
                check=False,
                env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"},
            )
            return result.stdout[:32768] if result.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    def _wifi_loop(self):
        while not self.stop.is_set():
            try:
                link = self._iw("link")
                if self.stop.is_set():
                    break
                ap, row = parse_wifi(link, self._iw("station", "dump"))
                with self.lock:
                    if self.frozen:
                        break
                    if ap is not None:
                        if self.last_ap is not None and ap != self.last_ap:
                            self.ap_changes += 1
                        self.last_ap = ap
                    status = row["status"]
                    if self.last_wifi_status is not None and status != self.last_wifi_status:
                        self.wifi_transitions += 1
                    self.last_wifi_status = status
                    self._append_locked(
                        self.clock(),
                        "wifi",
                        {
                            **row,
                            "ap_changes": self.ap_changes,
                            "transitions": self.wifi_transitions,
                        },
                    )
            except Exception:
                self.record("wifi", {"status": "unavailable"})
            self.stop.wait(1)

    def poll(self, peer, conn, gate, last_heartbeat):
        # Nur eine ausstehende native Abfrage; niemals auf eine Antwort warten.
        try:
            now = self.clock()
            if now - self.last_sample < 1:
                return
            self.last_sample = now
            self.record(
                "transport",
                {
                    "tcp": tcp_info(conn),
                    "gate": gate.report()["admitted_buffer_events"],
                    "last_alive_age_ms": round((now - last_heartbeat) * 1000),
                },
            )
            with self.lock:
                if self.frozen or self.pending is not None or now - self.stats_started < 1:
                    return
                self.stats_started = now
                self.pending_since = now

            replied = peer.gst.PromiseResult.REPLIED

            def received(promise, *_args):
                try:
                    with self.lock:
                        if self.frozen:
                            return
                    stats = gst_stats(promise.get_reply()) if promise.wait() == replied else None
                    self.record(
                        "webrtc",
                        {"stats": stats, "request_ms": round((self.clock() - now) * 1000)},
                    )
                except Exception:
                    self.record("webrtc", {"stats": None})
                finally:
                    with self.lock:
                        self.pending = None
                        self.pending_since = None

            promise = peer.gst.Promise.new_with_change_func(received, None, None)
            with self.lock:
                self.pending = promise
            try:
                peer.peer.emit("get-stats", None, promise)
            except Exception:
                with self.lock:
                    self.pending = None
                    self.pending_since = None
                self.record("webrtc", {"stats": None})
        except Exception:
            pass

    def finish(self):
        # Nach Medienwiderruf einfrieren; Ausgabe erst nach dem nativen Cleanup.
        self.stop.set()
        try:
            with self.lock:
                now = self.clock()
                if self.frozen:
                    return
                self.frozen = True
                rows = [r for r in self.rows if now - self.origin - r["t_s"] <= WINDOW_S]
                pending = self.pending_since
                promise = self.pending
                self.pending = None
                self.last_ap = None
            # Ein noch ausstehender Promise wird nicht abgewartet.
            if promise is not None:
                try:
                    promise.interrupt()
                except Exception:
                    pass
            self.final_report = {
                "window_s": WINDOW_S,
                "end_s": round(now - self.origin, 3),
                "stats_pending_age_ms": (
                    round((now - pending) * 1000) if pending is not None else None
                ),
                "rows": rows,
            }
        except Exception:
            pass

    def emit(self):
        try:
            # Erst nach dem nativen Medien-Cleanup auf optionale Hilfsprozesse warten.
            for worker in (self.worker, self.event_worker):
                if worker is not None:
                    worker.join(timeout=1)
            if self.final_report is not None:
                self.final_report["wifi_workers_stopped"] = not any(
                    worker is not None and worker.is_alive()
                    for worker in (self.worker, self.event_worker)
                )
                self.output(
                    "D10c NETWORK_TAIL "
                    + json.dumps(self.final_report, separators=(",", ":")),
                    flush=True,
                )
        except Exception:
            pass

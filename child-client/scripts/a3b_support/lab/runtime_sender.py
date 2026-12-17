"""Expliziter einmaliger D10c-Android-Test mit der IPC-v5-Runtime."""

import argparse
import ctypes
import logging
import os
import signal
from contextlib import contextmanager
from time import monotonic

from babycam.common.config import load_config
from babycam.media.lab_affinity import parse_affinity, worker_affinity
from babycam.media.native.bindings import LabStop, enable_gate
from babycam.media.real_lab_profile import RealLabProfile
from babycam.media.real_media_profile import REAL_ALPN
from babycam.media.runtime_android_host import run_authenticated_runtime
from babycam.media.runtime_webrtc_lab import diagnostic_code
from babycam.media.thread_cpu_trace import thread_cpu_monitor
from babycam.media.webrtc_lab import LabError

from .real_sender import check_direct_route, failure_reason
from .security import authorize, read_config, tls_context
from .webrtc_sender import TlsChannel, listening_socket, local_sdp


@contextmanager
def native_push_trace(path):
    if path is None:
        yield
        return
    gst = ctypes.CDLL("libgstreamer-1.0.so.0")
    gst.gst_init.restype = None
    gst.gst_init(None, None)
    trace = ctypes.CDLL(path)
    trace.d10c_report.restype = None
    if not trace.d10c_start():
        raise LabError("RUNTIME_NATIVE_PUSH_INIT")
    print("v5_push_start stage tid operation monotonic_ns wall_ns cpu_ns flow", flush=True)
    try:
        yield
    finally:
        trace.d10c_report()


def error_code(exc):
    if isinstance(exc, LabError) and str(exc).startswith("RUNTIME_"):
        return diagnostic_code(exc)
    return failure_reason(exc)


def serve(config, media_config, args, stop):
    bind, client = config["bind_address"], args.client_address

    def route_check():
        check_direct_route(bind, client, args.interface)

    route_check()
    context = tls_context(config)
    context.set_alpn_protocols([REAL_ALPN])
    print("D10c Runtime: warte auf einen provisionierten Android-Laborempfänger", flush=True)
    with listening_socket(bind, config["port"]) as listener:
        listener.settimeout(0.25)
        deadline = monotonic() + 60
        while not stop.is_set() and monotonic() < deadline:
            try:
                raw, remote = listener.accept()
                break
            except TimeoutError:
                continue
        else:
            raise LabError("RUNTIME_ANDROID_ACCEPT_TIMEOUT_OR_STOP")
    # Nur eine Verbindung; Listener ist bereits geschlossen.
    with raw:
        if remote[0] != client or stop.is_set():
            raise LabError("REAL_CLIENT_ADDRESS")
        raw.settimeout(5)
        with context.wrap_socket(raw, server_side=True) as conn:
            if conn.selected_alpn_protocol() != REAL_ALPN:
                raise LabError("REAL_ALPN")
            authorize(conn.getpeercert(binary_form=True), config["allowed_clients"])
            route_check()
            if stop.is_set():
                raise LabError("RUNTIME_ANDROID_CANCELLED")
            print("D10c Runtime: mTLS, ALPN, Client-Pin bestätigt; IPC-v5-Start", flush=True)
            if args.rtp_gate != "python":
                enable_gate(stop, args.gate_library, args.rtp_gate)
            if args.native_audio:
                from babycam.media.native.audio import NativeAudio

                stop.native_audio = NativeAudio(stop.native)
                stop.trace_av = args.trace_av
            with (
                native_push_trace(args.native_push_library),
                worker_affinity(args.worker_affinity),
                thread_cpu_monitor(args.trace_cpu_threads, args.cpu_interval_ms or 100),
            ):
                return run_authenticated_runtime(
                    media_config, args.media_config, TlsChannel(conn),
                    RealLabProfile(args.seconds), stop,
                    bind=bind, client=client, route_check=route_check,
                    sdp_check=local_sdp, error_code=error_code,
                    profile_transport=args.profile_transport,
                    trace_fragments=args.trace_fragments,
                    trace_cpu_threads=args.trace_cpu_threads,
                    lab_no_motion=args.lab_no_motion,
                    lab_no_vox=args.lab_no_vox,
                    lab_reference_start=args.lab_reference_start,
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--client-address", required=True)
    parser.add_argument("--media-config", default="/etc/babycam/config.yaml")
    parser.add_argument("--interface", default="wlan0")
    parser.add_argument("--seconds", type=int, choices=(15, 60), default=15)
    parser.add_argument("--confirm-real-media", required=True, action="store_true")
    parser.add_argument("--profile-transport", action="store_true")
    parser.add_argument("--trace-fragments", action="store_true")
    parser.add_argument("--trace-cpu-threads", action="store_true")
    parser.add_argument("--lab-no-motion", action="store_true")
    parser.add_argument("--lab-no-vox", action="store_true")
    parser.add_argument("--lab-reference-start", action="store_true")
    parser.add_argument("--native-push-library", help=argparse.SUPPRESS)
    parser.add_argument("--cpu-interval-ms", type=int)
    parser.add_argument("--worker-affinity", type=parse_affinity, default={})
    parser.add_argument("--native-audio", action="store_true")
    parser.add_argument("--trace-av", action="store_true")
    parser.add_argument("--rtp-gate", choices=("python", "shadow", "native"), default="python")
    parser.add_argument("--gate-library", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.trace_av and not args.native_audio:
        parser.error("--trace-av benötigt --native-audio")
    if args.native_audio and args.rtp_gate != "native":
        parser.error("--native-audio benötigt --rtp-gate native")
    if args.rtp_gate != "python" and (
        not args.gate_library or not args.lab_reference_start or args.trace_fragments
        or args.profile_transport or args.worker_affinity
    ):
        parser.error("Natives Gate nur mit Referenzstart ohne Profil, Fragmente und Affinität")
    if args.cpu_interval_ms is not None:
        if not args.trace_cpu_threads or not 40 <= args.cpu_interval_ms <= 1000:
            parser.error("--cpu-interval-ms benötigt --trace-cpu-threads und 40 bis 1000 ms")
    if os.geteuid() == 0:
        parser.error("Ausführung nur als normaler Laborbenutzer")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = LabStop()
    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, lambda *_: stop.set())
        return serve(read_config(args.config), load_config(args.media_config), args, stop)
    except Exception as exc:
        print("D10c Runtime fehlgeschlagen: " + error_code(exc), flush=True)
        return 1
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


if __name__ == "__main__":
    raise SystemExit(main())

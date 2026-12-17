"""Begrenzter Android-Labortest: Runtime-Besitzer und separater IPC-v5-Core."""

import json
import logging
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic

from babycam.media.component_runtime import ComponentRuntime
from babycam.media.ipc_server import IpcServer
from babycam.media.real_media_sources import probe_audio_prime, probe_video_prime
from babycam.media.rtp_fragment_trace import FragmentTrace
from babycam.media.runtime_android import RuntimeAndroidSession
from babycam.media.thread_cpu_trace import PythonThreadNames
from babycam.media.webrtc_lab import LabError

LOG = logging.getLogger(__name__)


def start_core(
    path, config_path, duration, *, lab_no_motion=False, lab_no_vox=False, lab_reference_start=False
):
    # Kein Shell-Aufruf; identische lokale Konfiguration, eigener Prozess und IPC.
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "babycam.core.main",
            "--lab-ipc-v5",
            "--lab-continuous",
            "--ipc-socket",
            str(path),
            "--config",
            str(config_path),
            "--duration",
            str(duration),
            *(["--lab-no-motion"] if lab_no_motion else []),
            *(["--lab-no-vox"] if lab_no_vox else []),
            *(["--lab-reference-start"] if lab_reference_start else []),
        ]
    )


def stop_core(core):
    if core.poll() is not None:
        raise LabError("RUNTIME_ANDROID_CORE_EXITED")
    core.terminate()
    try:
        return core.wait(timeout=5)
    except subprocess.TimeoutExpired:
        core.kill()
        core.wait(timeout=2)
        raise LabError("RUNTIME_ANDROID_CORE_CLEANUP_TIMEOUT") from None


def run_authenticated_runtime(
    config,
    config_path,
    channel,
    lab,
    stop,
    *,
    bind,
    client,
    route_check,
    sdp_check,
    error_code,
    profile_transport=False,
    trace_fragments=False,
    trace_cpu_threads=False,
    lab_no_motion=False,
    lab_no_vox=False,
    lab_reference_start=False,
):
    """Aufruf ausschließlich nach verifizierter D10c-Laboridentität.

    Der Hauptthread besitzt Kamera/Supervisor. Der Transportthread besitzt
    TLS-Kanal und Peer bis zum Join. DONE folgt erst nach vollständigem Cleanup.
    """
    if lab.seconds not in (15, 60) or stop.is_set():
        raise LabError("RUNTIME_ANDROID_PROFILE_OR_STOP")
    with TemporaryDirectory(prefix="babycam-runtime-") as directory:
        path = Path(directory) / "media.sock"
        deadline = monotonic() + lab.outer_limit
        reference_ready = first_video_push = reference_prime = None
        runtime_options = {}
        core_options = {}
        thread_names = PythonThreadNames(trace_cpu_threads)
        thread_names.observe()
        fragment_trace = FragmentTrace() if trace_fragments else None
        if fragment_trace is not None:
            runtime_options["fragment_trace"] = fragment_trace
        if lab_reference_start:
            # Gleiche begrenzte Vorlaufproben wie im Referenzsender. Kamera
            # sicher schließen, bevor irgendeine Runtime-Hardware gestartet wird.
            profile, video = probe_video_prime()
            if stop.is_set() or monotonic() >= deadline:
                raise LabError("RUNTIME_ANDROID_HOST_STOP")
            reference_prime = (profile, video, probe_audio_prime())
            del video
            reference_ready, first_video_push = Event(), Event()
            runtime_options["audio_start_event"] = first_video_push
            core_options["lab_reference_start"] = True
            LOG.info("v5_android_reference_start prime_sources_closed=true")
        audio = getattr(stop, "native_audio", None)
        if audio is not None:
            from babycam.media.real_audio_diagnostics import DEFAULT_BUFFER_MS

            runtime_options.update(audio.options(DEFAULT_BUFFER_MS))
            LOG.info("v5_native_audio enabled=true")
        runtime = ComponentRuntime(
            config,
            encoded_output=True,
            lab_no_motion=lab_no_motion,
            lab_no_vox=lab_no_vox,
            **runtime_options,
        )
        if audio is not None:
            runtime.output.native_audio = audio
        server = IpcServer(path, runtime.bridge)
        session = RuntimeAndroidSession(
            runtime.output,
            channel,
            lab,
            stop,
            bind=bind,
            client=client,
            route_check=route_check,
            sdp_check=sdp_check,
            profile_transport=profile_transport,
            trace_fragments=trace_fragments,
            fragment_trace=fragment_trace,
            reference_prime=reference_prime,
            reference_ready=reference_ready,
            first_video_push=first_video_push,
        )
        del reference_prime
        finished = Event()
        errors = []
        core = worker = None
        core_exit = None
        hardware_cleanup = ipc_cleanup = False

        def failed(stage, exc):
            code = error_code(exc)
            errors.append(code)
            LOG.error("v5_android_failure stage=%s error=%s", stage, code)

        def transport():
            try:
                session.run()
            except Exception as exc:
                failed(session.stage, exc)
            finally:
                finished.set()

        try:
            worker = Thread(target=transport, name="babycam-runtime-android", daemon=True)
            if lab_reference_start:
                worker.start()
                while not reference_ready.wait(0.05):
                    thread_names.observe()
                    if finished.is_set() or stop.is_set() or monotonic() >= deadline:
                        raise LabError("RUNTIME_ANDROID_REFERENCE_READY")
                if finished.is_set() or stop.is_set() or monotonic() >= deadline:
                    raise LabError("RUNTIME_ANDROID_REFERENCE_READY")
                LOG.info("v5_android_reference_start runtime_start_after_ready=true")
            runtime.start()
            runtime.poll()
            thread_names.observe()
            server.start()
            core = start_core(
                path,
                config_path,
                lab.outer_limit,
                lab_no_motion=lab_no_motion,
                lab_no_vox=lab_no_vox,
                **core_options,
            )
            if not lab_reference_start:
                worker.start()
            while not finished.is_set():
                thread_names.observe()
                if stop.is_set() or monotonic() >= deadline:
                    raise LabError("RUNTIME_ANDROID_HOST_STOP")
                if server.failed.is_set() or core.poll() is not None:
                    raise LabError("RUNTIME_ANDROID_IPC_LOST")
                runtime.poll()
                if runtime.failure_seen:
                    # Der bestehende kontinuierliche Android-Test verlangt beide Pfade.
                    raise LabError("RUNTIME_ANDROID_COMPONENT_FAILURE")
                stop.wait(0.05)
            if stop.is_set() or runtime.failure_seen or server.failed.is_set():
                raise LabError("RUNTIME_ANDROID_HOST_FAILURE")
        except Exception as exc:
            failed("host", exc)
        finally:
            # Sofortiger Widerruf, auch wenn native Operationen noch laufen.
            session.cancel()
            thread_names.observe()
            if worker is not None and worker.ident is not None:
                worker.join(timeout=50)
                if worker.is_alive():
                    failed("transport_cleanup", LabError("RUNTIME_ANDROID_THREAD_TIMEOUT"))
            # Core regulär beenden, solange der IPC-Server noch erreichbar ist.
            if core is not None:
                try:
                    core_exit = stop_core(core)
                    if core_exit != 0:
                        raise LabError("RUNTIME_ANDROID_CORE_EXIT")
                except Exception as exc:
                    failed("core_cleanup", exc)
            try:
                server.revoke()
                runtime.close()
                hardware_cleanup = True
            except Exception as exc:
                failed("hardware_cleanup", exc)
            finally:
                try:
                    server.close()
                    if server.failed.is_set():
                        raise LabError("RUNTIME_ANDROID_IPC_CLEANUP")
                    ipc_cleanup = True
                except Exception as exc:
                    failed("ipc_cleanup", exc)

        # Keine parallelen Zugriffe auf Kanal oder Diagnosedaten eines laufenden Threads.
        joined = worker is not None and worker.ident is not None and not worker.is_alive()
        report = session.report() if joined else {}
        done = False
        if (
            not errors
            and joined
            and session.stopped
            and session.cleanup_safe
            and hardware_cleanup
            and ipc_cleanup
            and core_exit == 0
        ):
            try:
                channel.send("done")
                done = True
            except Exception as exc:
                failed("done", exc)
        LOG.info(
            "v5_android_result %s",
            json.dumps(
                {
                    **report,
                    "lab_no_motion": lab_no_motion,
                    "lab_no_vox": lab_no_vox,
                    "lab_reference_start": lab_reference_start,
                    "core_exit": core_exit,
                    "hardware_cleanup_safe": hardware_cleanup,
                    "ipc_cleanup_safe": ipc_cleanup,
                    "done": done,
                    "errors": errors,
                }
            ),
        )
        return 0 if done else 1

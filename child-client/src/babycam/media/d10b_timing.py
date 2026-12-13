"""D10b.2: parallele lokale Zeitdiagnose realer Kamera-/Audioquellen."""

import argparse
import json
import os
import resource
from queue import Empty
from threading import Barrier, Event, Thread
from time import monotonic_ns, process_time_ns

from babycam.common.video_format import VIDEO_FPS
from babycam.media.d10b_clock import SECOND, Range, TimingError, sample_clocks, sample_time_ns
from babycam.media.d10b_sources import SourceProbeError, SourceStats, validate_video_au
from babycam.media.gst_opus import FRAME_NS
from babycam.media.pcm_handoff import BLOCK_SAMPLES


def probe_video(seconds, barrier, stop, handoff=None):
    from babycam.media.camera import Camera
    from babycam.media.encoded_handoff import VIDEO_CLOCK, EncodedUnit
    from babycam.media.video_encoder import VideoEncoder

    stats = SourceStats(max_pts_gap_ns=120_000_000)
    offsets, widths, ages, origins = Range(), Range(), Range(), Range()
    idrs = 0
    first_capture = last_capture = None
    with Camera() as camera:
        encoder = VideoEncoder(camera, trace_sensor_timestamps=True)
        barrier.wait()
        try:
            encoder.start()
            deadline = monotonic_ns() + seconds * SECOND
            while not stop.is_set() and monotonic_ns() < deadline:
                try:
                    frame = encoder.read(timeout=0.2)
                except Empty:
                    if stats.last_received_ns is not None:
                        if monotonic_ns() - stats.last_received_ns > SECOND:
                            raise TimingError("video_frame_timeout") from None
                    continue
                clock = sample_clocks()
                if frame.sensor_timestamp_ns is None:
                    raise TimingError("video_timestamp_missing")
                low, high = clock.map_sensor(frame.sensor_timestamp_ns)
                midpoint = (low + high) // 2
                if last_capture is not None and midpoint <= last_capture:
                    raise TimingError("video_capture_regression")
                if first_capture is None:
                    first_capture = midpoint
                last_capture = midpoint
                offsets.add(clock.offset_low_ns)
                offsets.add(clock.offset_high_ns)
                widths.add(high - low)
                ages.add(clock.after_ns - midpoint)
                origins.add(frame.sensor_timestamp_ns - frame.timestamp_us * 1000)
                idrs += int(validate_video_au(frame, first=stats.count == 0))
                stats.observe(frame.timestamp_us * 1000, clock.after_ns, len(frame.data))
                if handoff is not None:
                    unit = EncodedUnit(
                        stats.count,
                        frame.timestamp_us * 1000,
                        40_000_000,
                        midpoint,
                        clock.after_ns,
                        VIDEO_CLOCK,
                        frame.data,
                        frame.keyframe,
                        low,
                        high,
                    )
                    handoff.offer("video", unit, clock.after_ns)
                    del unit
                del frame
            if encoder.failed.is_set():
                raise TimingError("video_encoder_failed")
        finally:
            encoder.stop()
    if not camera.cleanup_safe:
        raise TimingError("camera_cleanup_unverified")
    result = stats.summary(seconds, VIDEO_FPS)
    result.update(
        first_capture_estimate_ns=first_capture,
        last_capture_estimate_ns=last_capture,
        boot_minus_monotonic_ns=offsets.report(),
        clock_bracket_width_ns=widths.report(),
        sensor_to_consumer_ns=ages.report(),
        sensor_minus_encoder_pts_ns=origins.report(),
        idr_count=idrs,
        cleanup_confirmed=True,
        timing_basis="libcamera_sensor_boottime_matched_by_encoder_pts",
    )
    return result


def probe_audio(seconds, device, channel, buffer_ms, barrier, stop, handoff=None):
    from babycam.media.audio_health import AudioHealth
    from babycam.media.d10b_alsa_clock import AlsaClockCapture
    from babycam.media.encoded_handoff import AUDIO_CLOCK, EncodedUnit
    from babycam.media.gst_opus import GstOpusPipeline
    from babycam.media.pcm_handoff import PcmBlock

    stats = SourceStats(max_pts_gap_ns=2 * FRAME_NS)
    avail, ages, residuals = Range(), Range(), Range()
    first_capture = last_capture = last_status = None
    sample_index = packet_duration = 0
    first_packets = []
    pipeline = GstOpusPipeline()
    try:
        pipeline.start()
        barrier.wait()
        with AlsaClockCapture(device, channel, buffer_ms=buffer_ms) as source:
            health = AudioHealth()
            deadline = monotonic_ns() + seconds * SECOND
            while not stop.is_set() and monotonic_ns() < deadline:
                samples, timing = source.read()
                health.observe(samples)
                health.check()
                if last_status is not None and timing.status_ns < last_status:
                    raise TimingError("audio_status_regression")
                last_status = timing.status_ns
                if first_capture is None:
                    first_capture = timing.estimated_start_ns
                last_capture = timing.estimated_start_ns
                residuals.add(last_capture - first_capture - sample_time_ns(sample_index))
                avail.add(timing.avail_frames)
                ages.add(timing.received_ns - timing.status_ns)
                block = PcmBlock(1, sample_index, samples.tobytes())
                pipeline.push(block)
                sample_index += BLOCK_SAMPLES
                del block, samples
                for _ in range(4):
                    packet = pipeline.pull_encoded()
                    if packet is None:
                        break
                    received_ns = monotonic_ns()
                    stats.observe(packet.info.pts, received_ns, len(packet.data))
                    if handoff is not None:
                        # Nur Kandidat für lokale Übergabe, keine kalibrierte Opus-/ADC-Zeit.
                        unit = EncodedUnit(
                            stats.count,
                            packet.info.pts,
                            packet.info.duration,
                            first_capture + packet.pcm_origin_ns + packet.info.pts,
                            received_ns,
                            AUDIO_CLOCK,
                            packet.data,
                        )
                        handoff.offer("audio", unit, timing.received_ns)
                        del unit
                    packet_duration += packet.info.duration
                    if len(first_packets) < 6:
                        first_packets.append(
                            {"pts_ns": packet.info.pts, "duration_ns": packet.info.duration}
                        )
                    del packet
            health.check()
    finally:
        pipeline.close()
    result = stats.summary(seconds, 50)
    result.update(
        first_capture_estimate_ns=first_capture,
        last_capture_estimate_ns=last_capture,
        alsa_avail_frames=avail.report(),
        status_to_read_ns=ages.report(),
        sample_clock_residual_ns=residuals.report(),
        pcm_blocks=sample_index // BLOCK_SAMPLES,
        pcm_origin_ns=pipeline.origin,
        nominal_pcm_duration_ns=sample_time_ns(sample_index),
        opus_duration_sum_ns=packet_duration,
        first_opus_packets=first_packets,
        clipped_samples=health.clipped_samples,
        cleanup_confirmed=True,
        timing_basis="alsa_monotonic_ring_position_estimate_not_adc_timestamp",
    )
    return result


def run_parallel(
    seconds,
    device,
    channel,
    buffer_ms,
    *,
    local_handoff=False,
    local_rtp=False,
    video_decoder="openh264dec",
):
    from babycam.media.d10b_handoff_probe import HandoffProbe

    handoff = (
        HandoffProbe(seconds, local_rtp=local_rtp, video_decoder=video_decoder)
        if local_handoff or local_rtp
        else None
    )
    barrier = Barrier(2, timeout=10)
    stop = Event()
    results, errors = {}, {}

    def run(name, action):
        try:
            results[name] = action()
        except Exception as exc:
            errors[name] = (
                str(exc) if isinstance(exc, (TimingError, SourceProbeError)) else type(exc).__name__
            )
            stop.set()
            if handoff is not None:
                handoff.gate.revoke()
            barrier.abort()

    workers = [
        Thread(
            target=run,
            args=("video", lambda: probe_video(seconds, barrier, stop, handoff)),
            name="d10b-video-clock",
            daemon=True,
        ),
        Thread(
            target=run,
            args=(
                "audio",
                lambda: probe_audio(seconds, device, channel, buffer_ms, barrier, stop, handoff),
            ),
            name="d10b-audio-clock",
            daemon=True,
        ),
    ]
    run_started = monotonic_ns()
    cpu_started = process_time_ns()
    deadline = run_started + (seconds + 20) * SECOND
    success = False
    handoff_report = None
    run_failure = cleanup_failure = None
    try:
        if handoff is not None:
            handoff.start()
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(max(0, (deadline - monotonic_ns()) / SECOND))
        if any(worker.is_alive() for worker in workers):
            stop.set()
            barrier.abort()
            raise TimingError("parallel_cleanup_unverified")
        success = not errors
    except Exception as exc:
        run_failure = str(exc) if isinstance(exc, TimingError) else type(exc).__name__
    finally:
        if not success:
            stop.set()
            barrier.abort()
        if handoff is not None:
            try:
                handoff_report = handoff.close(success=success)
            except Exception as exc:
                cleanup_failure = str(exc) if isinstance(exc, TimingError) else type(exc).__name__
    diagnostics = handoff.diagnostics() if handoff is not None else {}
    consumer_failed = diagnostics.get("consumers") or diagnostics.get("consumer_cleanup")
    if errors or run_failure or cleanup_failure or consumer_failed:
        # Folgefehler der Produzenten dürfen die ursprüngliche Consumer-Ursache
        # und einen unabhängigen Cleanup-Fehler nicht überschreiben.
        raise TimingError(
            json.dumps(
                {
                    "producers": errors,
                    "run_failure": run_failure,
                    "close_failure": cleanup_failure,
                    **diagnostics,
                },
                sort_keys=True,
            )
        )
    video, audio = results["video"], results["audio"]
    if handoff_report is not None:
        for kind in ("video", "audio"):
            path = handoff_report[kind]
            if path["consumed"] != results[kind]["count"]:
                raise TimingError("handoff_source_count_mismatch")
            if path["consumed_bytes"] != results[kind]["bytes"]:
                raise TimingError("handoff_source_bytes_mismatch")
    decoder_report = handoff.decoder_reports if local_rtp else None
    if local_rtp:
        for kind in ("video", "audio"):
            decoded = decoder_report[kind]
            if (
                decoded["submitted"] != results[kind]["count"]
                or decoded["submitted_bytes"] != results[kind]["bytes"]
                or not decoded["eos_confirmed"]
                or not decoded["cleanup_confirmed"]
            ):
                raise TimingError("local_rtp_source_mismatch")
    overlap = min(video["last_capture_estimate_ns"], audio["last_capture_estimate_ns"]) - max(
        video["first_capture_estimate_ns"], audio["first_capture_estimate_ns"]
    )
    if overlap < (seconds - 2) * SECOND:
        raise TimingError("parallel_overlap_low")
    elapsed_ns = monotonic_ns() - run_started
    cpu_ns = process_time_ns() - cpu_started
    return {
        "process_wall_ns": elapsed_ns,
        "process_cpu_ns": cpu_ns,
        "process_cpu_percent_one_core": round(100 * cpu_ns / elapsed_ns, 1),
        "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "video": video,
        "audio": audio,
        "estimated_overlap_ns": overlap,
        "av_sync_validated": False,
        "network_media_authorized": False,
        "local_handoff": handoff_report,
        "local_rtp": decoder_report,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-device", required=True)
    parser.add_argument("--channel", type=int, choices=(0, 1), default=0)
    parser.add_argument("--buffer-ms", type=int, choices=(80, 160, 240), default=80)
    parser.add_argument("--seconds", type=int, choices=(10, 20, 30, 60), default=30)
    parser.add_argument("--confirm-local-capture", action="store_true", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--local-handoff", action="store_true")
    mode.add_argument("--local-rtp", action="store_true")
    parser.add_argument("--video-decoder", choices=("openh264dec", "v4l2h264dec"))
    args = parser.parse_args()
    if args.video_decoder is not None and not args.local_rtp:
        parser.error("--video-decoder erfordert --local-rtp")
    if os.geteuid() == 0:
        parser.error("Nicht als root ausführen")
    stage = "D10b.4a" if args.local_rtp else "D10b.3" if args.local_handoff else "D10b.2"
    print(f"{stage}: paralleler lokaler Test, keine Aufzeichnung oder Netzmedien", flush=True)
    if args.local_rtp:
        print("D10b.4a video_decoder=" + (args.video_decoder or "openh264dec"), flush=True)
    try:
        result = run_parallel(
            args.seconds,
            args.audio_device,
            args.channel,
            args.buffer_ms,
            local_handoff=args.local_handoff,
            local_rtp=args.local_rtp,
            video_decoder=args.video_decoder or "openh264dec",
        )
    except Exception as exc:
        reason = str(exc) if isinstance(exc, TimingError) else type(exc).__name__
        print(f"{stage} fehlgeschlagen: " + reason, flush=True)
        return 1
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)
    print(f"{stage}: lokaler Test abgeschlossen; AV-Synchronität nicht abgenommen", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

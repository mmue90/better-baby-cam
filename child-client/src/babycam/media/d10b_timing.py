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


def probe_video(seconds, barrier, stop):
    from babycam.media.camera import Camera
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


def probe_audio(seconds, device, channel, buffer_ms, barrier, stop):
    from babycam.media.audio_health import AudioHealth
    from babycam.media.d10b_alsa_clock import AlsaClockCapture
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
                    stats.observe(packet.info.pts, monotonic_ns(), len(packet.data))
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


def run_parallel(seconds, device, channel, buffer_ms):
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
            barrier.abort()

    workers = [
        Thread(
            target=run,
            args=("video", lambda: probe_video(seconds, barrier, stop)),
            name="d10b-video-clock",
            daemon=True,
        ),
        Thread(
            target=run,
            args=("audio", lambda: probe_audio(seconds, device, channel, buffer_ms, barrier, stop)),
            name="d10b-audio-clock",
            daemon=True,
        ),
    ]
    run_started = monotonic_ns()
    cpu_started = process_time_ns()
    deadline = run_started + (seconds + 20) * SECOND
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(max(0, (deadline - monotonic_ns()) / SECOND))
    if any(worker.is_alive() for worker in workers):
        stop.set()
        barrier.abort()
        raise TimingError("parallel_cleanup_unverified")
    if errors:
        raise TimingError(json.dumps(errors, sort_keys=True))
    video, audio = results["video"], results["audio"]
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
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-device", required=True)
    parser.add_argument("--channel", type=int, choices=(0, 1), default=0)
    parser.add_argument("--buffer-ms", type=int, choices=(80, 160, 240), default=80)
    parser.add_argument("--seconds", type=int, choices=(10, 20, 30, 60), default=30)
    parser.add_argument("--confirm-local-capture", action="store_true", required=True)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Nicht als root ausführen")
    print("D10b.2: parallele lokale Zeitdiagnose, keine Aufzeichnung oder Netzmedien", flush=True)
    try:
        result = run_parallel(args.seconds, args.audio_device, args.channel, args.buffer_ms)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, TimingError) else type(exc).__name__
        print("D10b.2 fehlgeschlagen: " + reason, flush=True)
        return 1
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)
    print("D10b.2: Zeitdiagnose abgeschlossen; AV-Synchronität nicht abgenommen", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

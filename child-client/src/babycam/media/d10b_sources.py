"""D10b.1: beaufsichtigter lokaler Test realer kodierter Quellen ohne Netzwerk."""

import argparse
import json
import os
import re
from dataclasses import dataclass
from queue import Empty
from time import monotonic_ns

from babycam.common.video_format import VIDEO_FPS, VIDEO_SIZE
from babycam.media.gst_opus import FRAME_NS
from babycam.media.pcm_handoff import BLOCK_SAMPLES

MAX_AU_BYTES = 2 * 1024 * 1024
START_CODE = re.compile(rb"\x00\x00(?:\x00)?\x01")
SECOND = 1_000_000_000


class SourceProbeError(RuntimeError):
    """Fester lokaler Diagnosecode ohne Medieninhalt."""


def h264_nal_types(data):
    # Begrenzte Annex-B-Strukturprüfung, kein vollständiger H.264-Decoder.
    if type(data) is not bytes or not 0 < len(data) <= MAX_AU_BYTES:
        raise SourceProbeError("h264_au_size")
    types = []
    previous_end = None
    for start in START_CODE.finditer(data):
        if previous_end is None:
            if any(data[: start.start()]):
                raise SourceProbeError("h264_annex_b")
        elif start.start() <= previous_end:
            raise SourceProbeError("h264_empty_nal")
        if start.end() >= len(data) or len(types) >= 128:
            raise SourceProbeError("h264_nal_limit")
        header = data[start.end()]
        kind = header & 31
        if header & 128 or not 1 <= kind <= 23:
            raise SourceProbeError("h264_nal_header")
        types.append(kind)
        previous_end = start.end()
    if not types:
        raise SourceProbeError("h264_annex_b")
    return tuple(types)


def validate_video_au(frame, *, first):
    types = h264_nal_types(frame.data)
    if not any(kind in (1, 5) for kind in types):
        raise SourceProbeError("h264_no_picture")
    idr = 5 in types
    if frame.keyframe != idr:
        raise SourceProbeError("h264_keyframe_flag")
    if first and not idr:
        raise SourceProbeError("h264_first_idr")
    if idr:
        before = types[: types.index(5)]
        if 7 not in before or 8 not in before or before.index(7) > before.index(8):
            raise SourceProbeError("h264_missing_parameter_sets")
    return idr


@dataclass
class SourceStats:
    max_pts_gap_ns: int
    count: int = 0
    byte_count: int = 0
    max_size: int = 0
    first_pts_ns: int | None = None
    last_pts_ns: int | None = None
    first_received_ns: int | None = None
    last_received_ns: int | None = None
    max_received_gap_ns: int = 0
    observed_pts_gap_ns: int = 0

    def observe(self, pts_ns, received_ns, size):
        if (
            type(pts_ns) is not int
            or not 0 <= pts_ns < 2**63
            or type(received_ns) is not int
            or received_ns < 0
            or type(size) is not int
            or size <= 0
        ):
            raise SourceProbeError("encoded_metadata_invalid")
        if self.last_pts_ns is not None:
            gap = pts_ns - self.last_pts_ns
            received_gap = received_ns - self.last_received_ns
            if not 0 < gap <= self.max_pts_gap_ns:
                raise SourceProbeError("encoded_pts_gap")
            if not 0 <= received_gap <= SECOND:
                raise SourceProbeError("encoded_receipt_gap")
            self.observed_pts_gap_ns = max(self.observed_pts_gap_ns, gap)
            self.max_received_gap_ns = max(self.max_received_gap_ns, received_gap)
        else:
            self.first_pts_ns = pts_ns
            self.first_received_ns = received_ns
        self.last_pts_ns = pts_ns
        self.last_received_ns = received_ns
        self.count += 1
        self.byte_count += size
        self.max_size = max(self.max_size, size)

    def summary(self, seconds, expected_rate):
        if self.count < max(2, int(seconds * expected_rate * 0.8)):
            raise SourceProbeError("encoded_count_low")
        pts_span = self.last_pts_ns - self.first_pts_ns
        received_span = self.last_received_ns - self.first_received_ns
        rate = (self.count - 1) * SECOND / pts_span
        if not 0.9 * expected_rate <= rate <= 1.1 * expected_rate:
            raise SourceProbeError("encoded_rate_invalid")
        return {
            "count": self.count,
            "bytes": self.byte_count,
            "max_size": self.max_size,
            "rate_from_pts": round(rate, 3),
            "first_pts_ns": self.first_pts_ns,
            "last_pts_ns": self.last_pts_ns,
            "first_received_monotonic_ns": self.first_received_ns,
            "last_received_monotonic_ns": self.last_received_ns,
            "pts_span_ns": pts_span,
            "received_span_ns": received_span,
            "max_pts_gap_ns": self.observed_pts_gap_ns,
            "max_received_gap_ns": self.max_received_gap_ns,
        }


def probe_video(seconds):
    from babycam.media.camera import Camera
    from babycam.media.video_encoder import VideoEncoder

    stats = SourceStats(max_pts_gap_ns=120_000_000)
    idrs = 0
    with Camera() as camera:
        encoder = VideoEncoder(camera)
        try:
            encoder.start()
            deadline = monotonic_ns() + seconds * SECOND
            while monotonic_ns() < deadline:
                try:
                    frame = encoder.read(timeout=0.2)
                except Empty:
                    if stats.last_received_ns is None:
                        if monotonic_ns() >= deadline - (seconds - 2) * SECOND:
                            raise SourceProbeError("h264_first_frame_timeout") from None
                    elif monotonic_ns() - stats.last_received_ns > SECOND:
                        raise SourceProbeError("h264_frame_timeout") from None
                    continue
                received = monotonic_ns()
                idrs += int(validate_video_au(frame, first=stats.count == 0))
                stats.observe(frame.timestamp_us * 1000, received, len(frame.data))
                del frame
            if encoder.failed.is_set():
                raise SourceProbeError("h264_encoder_failed")
        finally:
            encoder.stop()
    if not camera.cleanup_safe:
        raise SourceProbeError("camera_cleanup_unverified")
    result = stats.summary(seconds, VIDEO_FPS)
    result.update(
        source="h264",
        configured_width=VIDEO_SIZE[0],
        configured_height=VIDEO_SIZE[1],
        idr_count=idrs,
        timestamp_basis="encoder_us_converted_to_ns_unmapped",
        cleanup_confirmed=True,
    )
    return result


def probe_audio(seconds, device, channel, buffer_ms):
    from babycam.media.audio import AlsaCapture
    from babycam.media.audio_health import AudioHealth
    from babycam.media.gst_opus import GstOpusPipeline
    from babycam.media.pcm_handoff import PcmBlock

    stats = SourceStats(max_pts_gap_ns=2 * FRAME_NS)
    pipeline = GstOpusPipeline()
    sample_index = 0
    try:
        pipeline.start()
        with AlsaCapture(device, channel, buffer_ms=buffer_ms) as source:
            health = AudioHealth()
            deadline = monotonic_ns() + seconds * SECOND
            while monotonic_ns() < deadline:
                samples = source.read()
                health.observe(samples)
                health.check()
                block = PcmBlock(1, sample_index, samples.tobytes())
                pipeline.push(block)
                sample_index += BLOCK_SAMPLES
                del block, samples
                for _ in range(4):
                    packet = pipeline.pull_encoded()
                    if packet is None:
                        break
                    stats.observe(packet.info.pts, monotonic_ns(), len(packet.data))
                    del packet
            health.check()
    finally:
        pipeline.close()
    result = stats.summary(seconds, 50)
    result.update(
        source="opus",
        pcm_blocks=sample_index // BLOCK_SAMPLES,
        clipped_samples=health.clipped_samples,
        pcm_origin_ns=pipeline.origin,
        timestamp_basis="opus_pts_relative_to_pcm_origin_unmapped",
        cleanup_confirmed=True,
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--video", action="store_true")
    source.add_argument("--audio-device")
    parser.add_argument("--channel", type=int, choices=(0, 1), default=0)
    parser.add_argument("--buffer-ms", type=int, choices=(80, 160, 240), default=80)
    parser.add_argument("--seconds", type=int, choices=range(5, 31), default=10)
    parser.add_argument("--confirm-local-capture", action="store_true", required=True)
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Nicht als root ausführen")
    print("D10b.1: lokale reale Quelle, keine Netzwerkübertragung oder Aufzeichnung", flush=True)
    try:
        if args.video:
            result = probe_video(args.seconds)
        else:
            result = probe_audio(args.seconds, args.audio_device, args.channel, args.buffer_ms)
    except Exception as exc:
        # Keine Fremdfehlertexte, Rohdaten oder Nutzdaten ausgeben.
        reason = str(exc) if isinstance(exc, SourceProbeError) else type(exc).__name__
        print("D10b.1 fehlgeschlagen: " + reason, flush=True)
        return 1
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)
    print("D10b.1: lokale Quellenprüfung bestanden; keine Produktfreigabe", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

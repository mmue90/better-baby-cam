"""Expliziter INMP441-Labortest: nur Pegel, keine Audiodateien."""

import argparse
from math import isfinite
from time import monotonic

from babycam.media.audio import AlsaCapture
from babycam.media.audio_health import AudioHealth
from babycam.media.sound_detector import SoundDetector


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", required=True)
    parser.add_argument("--channel", type=int, choices=(0, 1), default=0)
    parser.add_argument("--duration", type=float, default=60)
    parser.add_argument("--threshold", type=float, default=-35.0)
    args = parser.parse_args()
    if not isfinite(args.duration) or not 5 <= args.duration <= 600:
        parser.error("Dauer muss zwischen 5 und 600 Sekunden liegen")
    if not isfinite(args.threshold) or not -90 <= args.threshold <= -10:
        parser.error("Schwelle muss zwischen -90 und -10 dBFS liegen")
    detector = SoundDetector(absolute_dbfs=args.threshold)
    with AlsaCapture(args.device, args.channel) as source:
        health = AudioHealth()
        end = monotonic() + args.duration
        last = None
        report = 0.0
        valid = active = 0
        while monotonic() < end:
            samples = source.read()
            health.observe(samples)
            health.check()
            result = detector.update(samples)
            valid += int(result.initialized)
            active += int(result.active)
            state = (result.initialized, result.active)
            now = monotonic()
            if state != last or now >= report:
                print(
                    f"t={now - health.started:.3f}s initialized={state[0]} active={state[1]} "
                    f"rms_dbfs={result.rms_dbfs:.2f} noise_dbfs={result.noise_dbfs:.2f} "
                    f"threshold_dbfs={result.threshold_dbfs:.2f} blocks={health.blocks} "
                    f"max_gap_ms={health.max_gap * 1000:.1f} clipped={health.clipped_samples}",
                    flush=True,
                )
                last = state
                report = now + 1
        health.check()
        if not valid:
            raise RuntimeError("Keine gültige Geräuscherkennung")
        print(
            f"blocks={health.blocks} valid={valid} active={active} "
            f"max_gap_ms={health.max_gap * 1000:.1f} clipped={health.clipped_samples}",
            flush=True,
        )
    print("Audio-Labortest abgeschlossen; keine Betriebsfreigabe.")


if __name__ == "__main__":
    main()

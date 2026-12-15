"""P09/T19: Offline-Auswertung physisch markierter Audio-/Video-Ereignisse."""

import argparse
import csv
import json
import math
from dataclasses import dataclass
from statistics import median

PHASES = ("early", "late")
SIGNALS = ("ref_v", "phone_v", "ref_a", "phone_a")
TIME_FIELDS = tuple(f"{signal}_{bound}_ms" for signal in SIGNALS for bound in ("lo", "hi"))
FIELDS = ("event_id", "phase", "status", *TIME_FIELDS, "note")
MIN_EVENTS = 10
VIDEO_TARGET_MS = 500
AV_TARGET_MS = 100


def finite_nonnegative(value):
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError("Zeit, Entfernung und Zusatzunsicherheit müssen endlich und >= 0 sein")
    return number


@dataclass(frozen=True)
class Interval:
    lo: float
    hi: float

    def __post_init__(self):
        if not math.isfinite(self.lo) or not math.isfinite(self.hi) or self.lo > self.hi:
            raise ValueError("Ungültiges Messintervall")

    def __sub__(self, other):
        return Interval(self.lo - other.hi, self.hi - other.lo)

    def __add__(self, other):
        return Interval(self.lo + other.lo, self.hi + other.hi)

    def expand(self, extra):
        return Interval(self.lo - extra, self.hi + extra)

    @property
    def midpoint(self):
        return self.lo / 2 + self.hi / 2

    def report(self):
        return {"lo_ms": self.lo, "hi_ms": self.hi, "mid_ms": self.midpoint}


def acoustic_correction(ref_m, phone_m, error_m):
    """Schalllaufzeit zum externen Mikrofon, nicht zum Kinderclient korrigieren."""
    ref_m, phone_m, error_m = map(finite_nonnegative, (ref_m, phone_m, error_m))
    difference = Interval(max(0, ref_m - error_m), ref_m + error_m) - Interval(
        max(0, phone_m - error_m), phone_m + error_m
    )
    corners = [
        1000 * distance / speed
        for distance in (difference.lo, difference.hi)
        for speed in (330, 350)
    ]
    return Interval(min(corners), max(corners))


def target_status(video, av):
    # Strikte Ziele; an der Grenze ist kein sicheres Bestehen möglich.
    if video.lo >= VIDEO_TARGET_MS or av.lo >= AV_TARGET_MS or av.hi <= -AV_TARGET_MS:
        return "fail"
    if video.hi < VIDEO_TARGET_MS and av.lo > -AV_TARGET_MS and av.hi < AV_TARGET_MS:
        return "pass"
    return "inconclusive"


def aggregate(intervals):
    if not intervals:
        return None
    mids = [item.midpoint for item in intervals]
    median_interval = Interval(
        median(item.lo for item in intervals), median(item.hi for item in intervals)
    )
    return {
        "min_mid_ms": min(mids),
        "median_mid_ms": median(mids),
        "max_mid_ms": max(mids),
        "median_interval": median_interval.report(),
    }


def analyze(source, *, ref_m, phone_m, distance_error_m, video_extra_ms, audio_extra_ms):
    correction = acoustic_correction(ref_m, phone_m, distance_error_m)
    video_extra_ms = finite_nonnegative(video_extra_ms)
    audio_extra_ms = finite_nonnegative(audio_extra_ms)
    reader = csv.DictReader(source)
    if reader.fieldnames != list(FIELDS):
        raise ValueError("CSV-Kopf entspricht nicht der P09-Vorlage")
    seen = set()
    events = []
    intervals = {phase: {kind: [] for kind in ("video", "audio", "av")} for phase in PHASES}
    results = []
    for row in reader:
        if len(events) >= 10000:
            raise ValueError("Zu viele P09-Ereignisse")
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"CSV-Zeile {reader.line_num}: falsche Spaltenzahl")
        event_id, phase, status = (row[key].strip() for key in FIELDS[:3])
        if not event_id or event_id in seen or phase not in PHASES:
            raise ValueError(f"CSV-Zeile {reader.line_num}: ID oder Messfenster ungültig")
        seen.add(event_id)
        event = {"event_id": event_id, "phase": phase, "status": status, "note": row["note"]}
        events.append(event)
        if status != "ok":
            if status not in ("pending", "missing", "ambiguous"):
                raise ValueError(f"CSV-Zeile {reader.line_num}: unbekannter Status")
            if status != "pending" and not row["note"].strip():
                raise ValueError(f"CSV-Zeile {reader.line_num}: fehlender Ausschlussgrund")
            if any(row[key].strip() for key in TIME_FIELDS):
                raise ValueError(f"CSV-Zeile {reader.line_num}: Zeitwerte bei fehlendem Ereignis")
            continue

        def read_interval(signal, row=row):
            return Interval(
                finite_nonnegative(row[f"{signal}_lo_ms"]),
                finite_nonnegative(row[f"{signal}_hi_ms"]),
            )

        video = (read_interval("phone_v") - read_interval("ref_v")).expand(video_extra_ms)
        audio = (read_interval("phone_a") - read_interval("ref_a") + correction).expand(
            audio_extra_ms
        )
        if video.hi < 0 or audio.hi < 0:
            raise ValueError(f"CSV-Zeile {reader.line_num}: Empfänger vor Referenz; prüfen")
        av = audio - video
        status = target_status(video, av)
        results.append(status)
        event["target_status"] = status
        for kind, interval in (("video", video), ("audio", audio), ("av", av)):
            intervals[phase][kind].append(interval)
            event[kind] = interval.report()

    summaries = {
        phase: {kind: aggregate(values) for kind, values in paths.items()}
        for phase, paths in intervals.items()
    }
    summaries["all"] = {
        kind: aggregate(intervals["early"][kind] + intervals["late"][kind])
        for kind in ("video", "audio", "av")
    }
    counts = {
        phase: {
            "planned": sum(event["phase"] == phase for event in events),
            "valid": len(intervals[phase]["video"]),
        }
        for phase in PHASES
    }
    complete = all(
        count["planned"] == count["valid"] and count["valid"] >= MIN_EVENTS
        for count in counts.values()
    )
    drift = {}
    for kind in ("video", "audio", "av"):
        early, late = summaries["early"][kind], summaries["late"][kind]
        if early is not None and late is not None:
            first = early["median_interval"]
            last = late["median_interval"]
            first_interval = Interval(first["lo_ms"], first["hi_ms"])
            delta = Interval(last["lo_ms"], last["hi_ms"]) - first_interval
            drift[kind] = {
                "median_mid_change_ms": late["median_mid_ms"] - early["median_mid_ms"],
                "conservative_interval": delta.report(),
            }
    overall = (
        "fail"
        if "fail" in results
        else "pass"
        if complete and all(status == "pass" for status in results)
        else "inconclusive"
    )
    return {
        "schema": 1,
        "test": "P09/T19",
        "target_status": overall,
        "complete": complete,
        "targets_ms": {"video_strict_below": VIDEO_TARGET_MS, "abs_av_strict_below": AV_TARGET_MS},
        "uncertainty": {
            "ref_m": ref_m,
            "phone_m": phone_m,
            "distance_error_m": distance_error_m,
            "sound_speed_range_m_s": [330, 350],
            "acoustic_correction": correction.report(),
            "video_extra_ms": video_extra_ms,
            "audio_extra_ms": audio_extra_ms,
        },
        "counts": counts,
        "summaries": summaries,
        "late_minus_early": drift,
        "events": events,
        "physical_calibration_and_lab_completion_require_separate_review": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file")
    for option in (
        "ref-m",
        "phone-m",
        "distance-error-m",
        "video-extra-ms",
        "audio-extra-ms",
    ):
        parser.add_argument("--" + option, type=float, required=True)
    args = parser.parse_args()
    try:
        with open(args.csv_file, encoding="utf-8-sig", newline="") as source:
            result = analyze(
                source,
                ref_m=args.ref_m,
                phone_m=args.phone_m,
                distance_error_m=args.distance_error_m,
                video_extra_ms=args.video_extra_ms,
                audio_extra_ms=args.audio_extra_ms,
            )
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

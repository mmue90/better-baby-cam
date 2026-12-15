"""Offline-Auswertung derselben D10c-Messzeilen auf Pi oder PC (nur Standardbibliothek)."""

import argparse
import json
import re
from pathlib import Path


def summarize(lines):
    rows = []
    exit_code = None
    for line in lines:
        if line.startswith("D10c METRICS "):
            row = json.loads(line.removeprefix("D10c METRICS "))
            if row["schema"] != 1:
                raise ValueError("Unbekanntes Messschema")
            if rows and (
                row["profile_s"] != rows[0]["profile_s"] or row["elapsed_s"] < rows[-1]["elapsed_s"]
            ):
                raise ValueError("Gemischte Sitzungen oder regressive Messzeit")
            rows.append(row)
        elif line.startswith("D10c runner exit="):
            exit_code = int(line.split()[2].split("=")[1])
    if not rows:
        raise ValueError("Keine D10c-Messwerte im Log")
    first, last = rows[0], rows[-1]

    def range_of(key):
        values = [row[key] for row in rows if row[key] is not None]
        return [min(values), max(values)] if values else None

    paths = {}
    for kind in ("video", "audio"):
        source = last["sources"][kind]
        start, end = source["first_capture_ns"], source["last_capture_ns"]
        rate = None
        if start is not None and end is not None and end > start and source["pushes"] > 1:
            rate = round((source["pushes"] - 1) * 1e9 / (end - start), 4)
        paths[kind] = {
            "pushes": source["pushes"],
            "encoded_bytes": source["bytes"],
            "source_units_per_s": rate,
            "max_capture_gap_ms": round(source["max_capture_gap_ns"] / 1e6, 3),
            "max_capture_to_submit_ms": round(source["max_capture_to_submit_ns"] / 1e6, 3),
            "appsrc_peak_items_upper_bound": source["appsrc_peak_items_upper_bound"],
            "appsrc_peak_bytes_upper_bound": source["appsrc_peak_bytes_upper_bound"],
            "handoff_fault": source["handoff"]["fault"],
        }
        # Optionale Alpha-25-Messwerte; ältere Protokolle bleiben lesbar.
        if kind == "audio" and "capture_diagnostics" in source:
            paths[kind]["capture_diagnostics"] = source["capture_diagnostics"]
        if kind == "audio" and "opus_diagnostics" in source:
            paths[kind]["opus_diagnostics"] = source["opus_diagnostics"]
    rss_delta = None
    if last["rss_kib"] is not None and first["rss_kib"] is not None:
        rss_delta = last["rss_kib"] - first["rss_kib"]
    return {
        "profile_s": first["profile_s"],
        "samples": len(rows),
        "sample_span_s": round(last["elapsed_s"] - first["elapsed_s"], 3),
        "last_reason": last["reason"],
        "runner_exit": exit_code,
        "cpu_percent_one_core_interval_range": range_of("cpu_percent_one_core_interval"),
        "rss_kib_range": range_of("rss_kib"),
        "rss_kib_end_minus_start": rss_delta,
        "max_rss_kib": last["max_rss_kib"],
        "temperature_zone0_c_range": range_of("temperature_zone0_c"),
        "paths": paths,
        "rtp_gate_final": last["rtp_gate"],
        "physical_av_sync_or_latency_validated": False,
    }


ANDROID_ROW = re.compile(
    r"^t=([0-9.]+)s frames=(\d+) sink=(\d+) audio_samples=(\d+) "
    r"audio_packets=(\d+) cpu_ms=(\d+) pss_kib=(\d+|\?) java_heap_bytes=(\d+)"
)


def summarize_android(lines):
    rows = []
    profile = None
    for line in lines:
        if line.startswith("Babycam "):
            match = re.search(r"Profil (\d+)s", line)
            if match:
                if profile is not None:
                    raise ValueError("Mehrere Android-Sitzungen im selben Protokoll")
                profile = int(match.group(1))
        match = ANDROID_ROW.match(line)
        if match:
            values = match.groups()
            row = (float(values[0]),) + tuple(
                None if value == "?" else int(value) for value in values[1:]
            )
            if rows and (row[0] < rows[-1][0] or any(row[i] < rows[-1][i] for i in range(1, 6))):
                raise ValueError("Regressive Android-Messwerte")
            rows.append(row)
    if not rows:
        raise ValueError("Keine Android-Zeitreihe im Protokoll")
    first, last = rows[0], rows[-1]
    elapsed = last[0] - first[0]

    def rate(index, scale=1):
        return round((last[index] - first[index]) * scale / elapsed, 3) if elapsed > 0 else None

    pss = [row[6] for row in rows if row[6] is not None]
    return {
        "profile_s": profile,
        "samples": len(rows),
        "sample_span_s": round(elapsed, 3),
        "decoded_frames_per_s": rate(1),
        "video_sink_per_s": rate(2),
        "audio_samples_per_s": rate(3),
        "audio_packets_per_s": rate(4),
        "cpu_percent_one_core": rate(5, 0.1),
        "pss_kib_range": [min(pss), max(pss)] if pss else None,
        "java_heap_bytes_range": [min(row[7] for row in rows), max(row[7] for row in rows)],
        "physical_av_sync_or_latency_validated": False,
    }


def summarize_run(lines, *, android=False):
    """Sitzungen getrennt auswerten, niemals kumulative Zähler zusammenfügen."""
    lines = list(lines)
    marker = re.compile(r"^D10c SESSION attempt=(\d+)\s*$")
    sessions = []
    current = None
    for line in lines:
        match = marker.match(line)
        if match:
            current = (int(match[1]), [])
            sessions.append(current)
        elif current is not None:
            current[1].append(line)
    analyze = summarize_android if android else summarize
    if len(sessions) <= 1:
        return analyze(lines)
    result = []
    for attempt, session in sessions:
        if not any(
            ANDROID_ROW.match(line) if android else line.startswith("D10c METRICS ")
            for line in session
        ):
            result.append({"attempt": attempt, "metrics": None})
            continue
        result.append({"attempt": attempt, "metrics": analyze(session)})
    profiles = {
        row["metrics"]["profile_s"] for row in result if row["metrics"] is not None
    }
    if len(profiles) != 1:
        raise ValueError("Keine eindeutigen D10c-Profile im Wiederverbindungsprotokoll")
    return {
        "profile_s": profiles.pop(),
        "uninterrupted": False,
        "sessions": result,
        "physical_av_sync_or_latency_validated": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--android-log", type=Path)
    args = parser.parse_args()
    with args.log.open(encoding="utf-8") as source:
        report = {"sender": summarize_run(source)}
    if args.android_log:
        with args.android_log.open(encoding="utf-8") as source:
            receiver = summarize_run(source, android=True)
        if receiver["profile_s"] != report["sender"]["profile_s"]:
            raise ValueError("Sender- und Empfängerprofil unterscheiden sich")
        report["receiver"] = receiver
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

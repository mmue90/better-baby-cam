"""Offline-Auswertung derselben D10c-Messzeilen auf Pi oder PC (nur Standardbibliothek)."""

import argparse
import json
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
                row["profile_s"] != rows[0]["profile_s"]
                or row["elapsed_s"] < rows[-1]["elapsed_s"]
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
    return {
        "profile_s": first["profile_s"],
        "samples": len(rows),
        "sample_span_s": round(last["elapsed_s"] - first["elapsed_s"], 3),
        "last_reason": last["reason"],
        "runner_exit": exit_code,
        "cpu_percent_one_core_interval_range": range_of("cpu_percent_one_core_interval"),
        "rss_kib_range": range_of("rss_kib"),
        "rss_kib_end_minus_start": last["rss_kib"] - first["rss_kib"]
        if last["rss_kib"] is not None and first["rss_kib"] is not None
        else None,
        "max_rss_kib": last["max_rss_kib"],
        "temperature_zone0_c_range": range_of("temperature_zone0_c"),
        "paths": paths,
        "rtp_gate_final": last["rtp_gate"],
        "physical_av_sync_or_latency_validated": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    with args.log.open(encoding="utf-8") as source:
        report = summarize(source)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

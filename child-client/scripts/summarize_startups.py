"""Numerische Startlast-Zusammenfassung aus Diagnose-Logs, keine Medieninhalte."""

import argparse
import csv
import json
from pathlib import Path


def summarize(path):
    records = []
    for line in path.read_text(errors="replace").splitlines():
        if " diagnostics " not in line:
            continue
        try:
            records.append(json.loads(line.split(" diagnostics ", 1)[1]))
        except json.JSONDecodeError:
            continue
    settings = next((r for r in records if r["kind"] == "settings"), {})
    startup = next((r for r in records if r["kind"] == "startup"), {})
    resources = [r for r in records if r["kind"] == "resources"]
    paths = [r for r in records if r["kind"] == "path"]
    finals = [r for r in paths if r["stage"] in ("restart", "final")]

    def extreme(rows, key, fn=max):
        values = [r[key] for r in rows if r.get(key) is not None]
        return fn(values) if values else None

    text = path.read_text(errors="replace")
    audio = [r for r in paths if r["path"] == "audio"]
    video = [r for r in paths if r["path"] == "video"]
    return {
        "run": path.name,
        "order": settings.get("start_order"),
        "buffer_ms": settings.get("audio_buffer_ms"),
        "audio_start_reason": startup.get("audio_start_reason"),
        "video_wait_ms": startup.get("video_wait_ms"),
        "audio_start_timeout_s": settings.get("audio_start_timeout_s"),
        "audio_generations": extreme(audio, "generation"),
        "video_generations": extreme(video, "generation"),
        "xrun_messages": text.count("overrun!!!"),
        "failure_seen": (
            True if "failure_seen=True" in text else False if "failure_seen=False" in text else None
        ),
        "audio_max_gap_ms": extreme(audio, "receive_max_gap_ms"),
        "audio_completion_gap_ms": extreme(audio, "completion_max_gap_ms"),
        "audio_first_receive_ms": extreme(audio, "first_receive_ms"),
        "clipped_samples": sum(r["clipped_samples"] for r in finals if r["path"] == "audio")
        if any(r["path"] == "audio" for r in finals)
        else None,
        "camera_max_gap_ms": extreme(video, "camera_receive_max_gap_ms"),
        "analysis_max_gap_ms": extreme(video, "analysis_max_gap_ms"),
        "encoder_pts_max_gap_ms": extreme(video, "encoder_pts_max_gap_ms"),
        "system_cpu_max_pct": extreme(resources, "system_cpu_pct"),
        "media_cpu_max_one_core_pct": extreme(resources, "media_cpu_one_core_pct"),
        "media_rss_max_kib": extreme(resources, "media_rss_kib"),
        "mem_available_min_kib": extreme(resources, "mem_available_kib", min),
        "swap_max_kib": extreme(resources, "swap_used_kib"),
        "temperature_max_c": extreme(resources, "thermal_zone0_c"),
        "resources_samples": len(resources),
        "final_cleanup_confirmed": all(
            any(
                r["path"] == name
                and r["stage"] == "final"
                and r["worker_finished"]
                and r["cleanup_safe"]
                for r in finals
            )
            for name in ("audio", "video")
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    rows = [summarize(path) for path in sorted(args.directory.glob("run-*-media.log"))]
    if not rows:
        parser.error("Keine run-*-media.log gefunden")
    target = args.directory / "summary.csv"
    with target.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(target)


if __name__ == "__main__":
    main()

"""Maschinenlesbare Messwerte und kompakte Markdown-Auswertung."""
import csv
import json
import math
from pathlib import Path

RATE = 3_032_000
PACKET = 1200


def summarize(traffic, duration, count):
    rows = traffic.get("streams",[])
    if not rows:
        return {}
    sent=sum(r["sent"] for r in rows)
    received=sum(r["received"] for r in rows)
    rtts=sorted(v for r in rows for v in r["rtt_ms"])
    return {"target_mbps":round(count*RATE/1e6,3),
            "offered_mbps":round(sent*PACKET*8/duration/1e6,3),
            "received_mbps":round(received*PACKET*8/duration/1e6,3),
            "loss_pct":round((sent-received)*100/sent,4) if sent else None,
            "rtt_p50_ms":round(rtts[math.ceil(.5*len(rtts))-1],3) if rtts else None,
            "rtt_p95_ms":round(rtts[math.ceil(.95*len(rtts))-1],3) if rtts else None,
            "jitter_ms":round(sum(r["jitter_ms"] for r in rows)/len(rows),3),
            "duplicates":sum(r["duplicates"] for r in rows),
            "reordered":sum(r["reordered"] for r in rows),
            "invalid":sum(r["invalid"] for r in rows),
            "sent":sent,"received":received,"rtt_samples":len(rtts)}


def write(output, meta, rows, details):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    (output/"results.json").write_text(json.dumps({"metadata":meta,"profiles":rows,"details":details},indent=2)+"\n")
    keys=list(dict.fromkeys(k for row in rows for k in row))
    with (output/"results.csv").open("w",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)
    columns=["mode","route","streams","status","target_mbps","offered_mbps","received_mbps","loss_pct",
             "cpu_pct_one_core","ram_avg_mib","ram_sample_peak_mib","rtt_p95_ms","jitter_ms","oom_kills"]
    labels=["Transport","Route","Streams","Status","Soll Mbit/s","Gesendet Mbit/s","Empfangen Mbit/s","Verlust %",
            "CPU % (1 Kern)","RAM Ø MiB","RAM max MiB","RTT p95 ms","Jitter ms","OOM"]
    lines=["# Relay-Benchmark","","Image: "+str(meta["image_id"]),
           "Image-Größe (Docker, unkomprimiert): "+str(meta["image_bytes"])+" Bytes",
           "Host: "+meta["machine"]+" / "+meta["cpu"],"",
           "| "+" | ".join(labels)+" |","| "+" | ".join("---" for _ in columns)+" |"]
    for row in rows:
        lines.append("| "+" | ".join(str(row.get(k)) if row.get(k) is not None else "–" for k in columns)+" |")
    lines+=["","CPU und RAM ausschließlich Relay-cgroup; RAM inkl. Cache, RTT im lokalen Testnetz.",
            "capacity_rejected = TURN-486 beim Setup, keine Lastmessung; underload = Generator erreicht Sollrate nicht.",
            "Keine Produktabnahme; Messwerte hardware- und lastabhängig."]
    (output/"report.md").write_text("\n".join(lines)+"\n")
    print("\n".join(lines),flush=True)

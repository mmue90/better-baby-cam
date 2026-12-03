"""Hostseitige cgroup-v2-Messung, ohne Prozesse im Relay zu starten."""
import json
import subprocess
import time
from pathlib import Path


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def fields(path):
    return {key:int(value) for key,value in (line.split() for line in path.read_text().splitlines())}


class Monitor:
    def __init__(self, container):
        state = json.loads(docker("inspect",container))[0]["State"]
        self.pid = state["Pid"]
        cg = next(line.split(":",2)[2] for line in Path(f"/proc/{self.pid}/cgroup").read_text().splitlines()
                  if line.startswith("0::"))
        self.root = Path("/sys/fs/cgroup") / cg.lstrip("/")
        if not (self.root/"cpu.stat").is_file() or not (self.root/"memory.current").is_file():
            raise RuntimeError("cgroup v2 on local Linux Docker host required")
        self.samples = []

    def sample(self):
        root = self.root
        cpu = fields(root/"cpu.stat")
        net = None
        try:
            lines = Path(f"/proc/{self.pid}/net/dev").read_text().splitlines()[2:]
            counters = [line.split(":")[1].split() for line in lines if line.split(":")[0].strip()!="lo"]
            net = [sum(int(c[0]) for c in counters),sum(int(c[8]) for c in counters)]
        except (OSError,ValueError):
            pass
        row = {"t":time.monotonic(),"cpu_usec":cpu["usage_usec"],
               "throttled_usec":cpu.get("throttled_usec",0),
               "memory_bytes":int((root/"memory.current").read_text()),
               "memory_peak_bytes":int((root/"memory.peak").read_text()) if (root/"memory.peak").exists() else None,
               "tasks":int((root/"pids.current").read_text()),
               "oom_kill":fields(root/"memory.events").get("oom_kill",0),
               "net_rx_bytes":net[0] if net is not None else None,
               "net_tx_bytes":net[1] if net is not None else None}
        self.samples.append(row)
        return row

    def result(self):
        first,last = self.samples[0],self.samples[-1]
        seconds = last["t"]-first["t"]
        mib=1024**2
        weighted = sum(a["memory_bytes"]*(b["t"]-a["t"]) for a,b in zip(self.samples,self.samples[1:]))
        return {"measured_seconds":round(seconds,3),
                "cpu_pct_one_core":round((last["cpu_usec"]-first["cpu_usec"])/seconds/10000,3),
                "cpu_throttled_ms":round((last["throttled_usec"]-first["throttled_usec"])/1000,3),
                "ram_avg_mib":round(weighted/seconds/mib,3),
                "ram_sample_peak_mib":round(max(s["memory_bytes"] for s in self.samples)/mib,3),
                "ram_container_peak_mib":round(last["memory_peak_bytes"]/mib,3) if last["memory_peak_bytes"] is not None else None,
                "tasks_peak":max(s["tasks"] for s in self.samples),
                "oom_kills":last["oom_kill"]-first["oom_kill"],
                "net_rx_mbps":round((last["net_rx_bytes"]-first["net_rx_bytes"])*8/seconds/1e6,3) if first["net_rx_bytes"] is not None and last["net_rx_bytes"] is not None else None,
                "net_tx_mbps":round((last["net_tx_bytes"]-first["net_tx_bytes"])*8/seconds/1e6,3) if first["net_tx_bytes"] is not None and last["net_tx_bytes"] is not None else None,
                "samples":len(self.samples)}

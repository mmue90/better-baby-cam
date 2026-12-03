"""Reproduzierbarer Benchmark auf einem lokalen Linux-Docker-Host."""
import argparse
import hashlib
import json
import os
import platform
import secrets
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from resource_monitor import Monitor,docker
from report import summarize,write

ROOT=Path(__file__).resolve().parents[2]


def wait_file(path, process, timeout):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if path.exists():
            return True
        if process.poll() is not None:
            return path.exists()
        time.sleep(.05)
    return False


def profile(args, network, mode, route, count):
    uid=uuid.uuid4().hex[:12]
    server="babycam-bench-relay-"+uid
    client="babycam-bench-client-"+uid
    process=None
    row={"mode":mode,"route":route,"streams":count,"status":"error",
         "target_mbps":round(count*3.032,3)}
    detail={}
    with tempfile.TemporaryDirectory(prefix="babycam-bench-") as directory:
        root=Path(directory)
        root.chmod(0o700)  # Hostseitig nur der aufrufende Benutzer; Bind-Mounts bleiben lesbar.
        cfg,work=root/"config",root/"work"
        cfg.mkdir(mode=0o755)
        work.mkdir(mode=0o777)
        work.chmod(0o777)
        try:
            # Frische Testidentitäten, keine Zugangsdaten des laufenden Servers.
            devices,tokens={},{}
            pairs=max(1,count)
            for i in range(pairs):
                child,parent=f"child{i}",f"parent{i}"
                for device,peer in ((child,parent),(parent,child)):
                    token=secrets.token_hex(32)
                    tokens[device]=token
                    devices[device]={"token_sha256":hashlib.sha256(token.encode()).hexdigest(),"peers":[peer]}
            if route=="idle-empty":
                tokens={}
            (cfg/"config.json").write_text(json.dumps({"bind_ip":"192.0.2.10","public_ip":"192.0.2.10",
                                                        "hostname":"relay.test","devices":devices}))
            (cfg/"turn.secret").write_text(secrets.token_hex(32))
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                            "-subj","/CN=relay.test","-addext","subjectAltName=DNS:relay.test,IP:192.0.2.10",
                            "-keyout",str(cfg/"tls.key"),"-out",str(cfg/"tls.crt")],
                           check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            for p in cfg.iterdir():
                p.chmod(0o644)
            (work/"input.json").write_text(json.dumps({"mode":mode,"route":route,"streams":count,
                                                      "seconds":args.seconds,"tokens":tokens}))
            (work/"input.json").chmod(0o644)
            common=["--read-only","--cap-drop","ALL","--security-opt","no-new-privileges"]
            docker("run","-d","--name",server,"--network",network,"--ip","192.0.2.10","--init",*common,
                   "--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777","--memory",args.memory,
                   "--cpus",str(args.cpus),"--pids-limit","64","--mount",f"type=bind,src={cfg},dst=/config,readonly",args.image)
            for _ in range(40):
                check=subprocess.run(["docker","exec",server,"python3","/app/relay.py","health"],
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                if check.returncode==0:
                    break
                time.sleep(.5)
            else:
                raise RuntimeError("relay not ready")
            process=subprocess.Popen(["docker","run","--rm","--name",client,"--network",network,"--ip","192.0.2.20",
                                      *common,"--mount",f"type=bind,src={ROOT/'server/benchmarks'},dst=/tools,readonly",
                                      "--mount",f"type=bind,src={ROOT/'server/tests'},dst=/tests,readonly",
                                      "--mount",f"type=bind,src={cfg/'tls.crt'},dst=/config/tls.crt,readonly",
                                      "--mount",f"type=bind,src={work},dst=/bench",
                                      "-e","PYTHONPATH=/tests","--entrypoint","python3",args.image,"/tools/traffic_generator.py"])
            if not wait_file(work/"ready.json",process,60):
                if (work/"result.json").exists():
                    traffic=json.loads((work/"result.json").read_text())
                    row.update(status=traffic["status"],allocated_streams=traffic.get("allocated_streams"))
                    detail["traffic"]=traffic
                    return row,detail
                raise RuntimeError("traffic setup failed")
            row["allocations"]=json.loads((work/"ready.json").read_text())["allocations"]
            monitor=Monitor(server)
            time.sleep(.5)
            monitor.sample()
            (work/"go").touch()
            deadline=time.monotonic()+args.seconds+10
            while not (work/"active_done.json").exists():
                if time.monotonic()>deadline or process.poll() is not None:
                    raise RuntimeError("traffic stopped during measurement")
                time.sleep(.25)
                monitor.sample()
            monitor.sample()
            if not wait_file(work/"result.json",process,20):
                raise RuntimeError("traffic report missing")
            traffic=json.loads((work/"result.json").read_text())
            row.update(monitor.result())
            row.update(summarize(traffic,args.seconds,count))
            row["status"]=traffic["status"]
            if row["status"]=="ok" and count and row.get("offered_mbps",0)<row["target_mbps"]*.95:
                row["status"]="underload"
            if row["status"]=="ok" and count and (row.get("loss_pct",0)>1 or row.get("received_mbps",0)<row["target_mbps"]*.94):
                row["status"]="loss_or_low_throughput"
            state=json.loads(docker("inspect",server))[0]
            row["restarts"]=state["RestartCount"]
            if row["oom_kills"] or state["State"]["OOMKilled"] or not state["State"]["Running"] or row["restarts"]:
                row["status"]="relay_failure"
            detail={"traffic":traffic,"samples":monitor.samples}
        except Exception as exc:
            row["status"]="error"
            detail={"error":type(exc).__name__,"detail":str(exc)[:300]}
        finally:
            # Ausschließlich die zufällig benannten Benchmark-Container entfernen.
            for name in (client,server):
                subprocess.run(["docker","rm","-f",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if process is not None:
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    return row,detail


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image",default="babycam-relay-benchmark")
    parser.add_argument("--seconds",type=int,default=30)
    parser.add_argument("--modes",nargs="+",choices=["udp","tcp","tls"],default=["udp","tcp","tls"])
    parser.add_argument("--routes",nargs="+",choices=["single","dual"],default=["single","dual"])
    parser.add_argument("--streams",nargs="+",type=int,choices=[1,2,4,8],default=[1,2,4,8])
    parser.add_argument("--cpus",type=float,default=1)
    parser.add_argument("--memory",default="256m")
    parser.add_argument("--output",default="benchmark-results")
    args=parser.parse_args()
    if not 3<=args.seconds<=120 or not 0<args.cpus<=8:
        parser.error("seconds: 3–120, cpus: >0–8 (Permission-Lifetime beachten)")
    if platform.system()!="Linux" or not Path("/sys/fs/cgroup/cgroup.controllers").exists():
        parser.error("lokaler Linux-Docker-Host mit cgroup v2 erforderlich")
    image=json.loads(docker("image","inspect",args.image))[0]
    # Das einmal aufgelöste Image verwenden, auch wenn ein Tag parallel geändert wird.
    args.image=image["Id"]
    version=docker("run","--rm","--network","none","--entrypoint","turnserver",args.image,"--version")
    cpu=next((l.split(":",1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
              if l.startswith("model name")),platform.processor() or "unknown")
    meta={"image_id":image["Id"],"image_bytes":image["Size"],"machine":platform.machine(),
          "kernel":platform.release(),"cpu":cpu,"host_cpus":os.cpu_count(),
          "docker":docker("version","--format","{{.Server.Version}}"),"coturn":version,"seconds":args.seconds,
          "cpus":args.cpus,"memory":args.memory,"revision":os.environ.get("GITHUB_SHA") or subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()}
    rows,details=[],[]
    network="babycam-bench-"+uuid.uuid4().hex[:12]
    docker("network","create","--internal","--subnet","192.0.2.0/24",network)
    try:
        for mode in args.modes:
            profiles=[("idle-empty",0),("idle-connected",0)]+[(r,n) for r in args.routes for n in args.streams]
            for route,count in profiles:
                row,detail=profile(args,network,mode,route,count)
                rows.append(row)
                details.append(detail)
                print("BENCHMARK "+json.dumps(row,sort_keys=True),flush=True)
                write(args.output,meta,rows,details)
    finally:
        docker("network","rm",network)
    print((Path(args.output)/"report.md").read_text(),flush=True)
    # Quotenablehnung ist ein dokumentiertes Messergebnis; andere Fehler sichtbar machen.
    return int(any(r["status"] not in ("ok","capacity_rejected") for r in rows))


if __name__=="__main__":
    raise SystemExit(main())

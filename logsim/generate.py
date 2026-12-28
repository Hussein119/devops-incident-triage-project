"""Simulate one backend cluster and write every service into data/logs/app.log.

This process is independent of the triage app. Start it first, leave it
running, then start the agent. The agent only reads the file.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = Path(__file__).with_name("templates.json")
OUT = ROOT / "data" / "logs"
LOG_PATH = OUT / "app.log"
STATE_PATH = OUT / ".sim_state.json"
TRUTH_PATH = OUT / "truth.json"
CAIRO = timezone(timedelta(hours=2))
SERVICES = ("api", "payments", "worker")

BANNER = r"""  .   ____          _            __ _ _
 /\\ / ___'_ __ _ _(_)_ __  __ _ \ \ \ \
( ( )\___ | '_ | '_| | '_ \/ _` | \ \ \ \
 \\/  ___)| |_)| | | | | || (_| |  ) ) ) )
  '  |____| .__|_| |_|_| |_\__, | / / / /
 =========|_|==============|___/=/_/_/_/
 :: Spring Boot ::                (v{version})
"""


def _spec() -> dict:
    return json.loads(TEMPLATES.read_text(encoding="utf-8"))


def _pad_thread(thread: str) -> str:
    return f"[{thread:>15}]"


def format_line(
    ts: datetime,
    level: str,
    pid: int,
    app: str,
    thread: str,
    logger: str,
    message: str,
) -> str:
    stamp = ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}" + ts.strftime("%z")
    stamp = stamp[:-2] + ":" + stamp[-2:]
    return (
        f"{stamp}  {level:<5} {pid} --- [{app}] {_pad_thread(thread)} "
        f"{logger:<40} : {message}"
    )


def _stack(item: dict, logger: str) -> str:
    method = logger.rsplit(".", 1)[-1]
    exception = item.get("exception") or "java.lang.RuntimeException"
    message = item.get("exception_message") or item.get("message") or "failed"
    return "\n".join(
        [
            f"{exception}: {message}",
            "\tat java.base/sun.nio.ch.NioSocketImpl.timedRead(NioSocketImpl.java:278)",
            f"\tat com.example.{method}.handle({method}.java:64)",
            "\tat org.springframework.web.servlet.mvc.method.annotation.ServletInvocableHandlerMethod.invokeAndHandle(ServletInvocableHandlerMethod.java:118)",
            "\tat org.springframework.web.servlet.DispatcherServlet.doDispatch(DispatcherServlet.java:1089)",
            "\tat org.springframework.web.servlet.FrameworkServlet.service(FrameworkServlet.java:97)",
            "\tat org.apache.catalina.core.ApplicationFilterChain.internalDoFilter(ApplicationFilterChain.java:195)",
        ]
    )


def _compact(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _load_state() -> dict:
    if not STATE_PATH.exists():
        return {"counters": {name: 0 for name in SERVICES}, "tick": 0, "booted": False}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def _save_state(state: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _append(block: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(block.rstrip() + "\n")


def _startup_block(service: str, meta: dict, spec: dict, start: datetime) -> str:
    app = meta["app"]
    pid = meta["pid"]
    logger = f"{meta['package']}.{meta['application']}"
    tomcat = "o.s.b.w.embedded.tomcat.TomcatWebServer"
    hikari = "com.zaxxer.hikari.HikariDataSource"
    lines = [BANNER.format(version=spec["spring_boot"]).rstrip(), ""]
    steps = [
        ("INFO", "main", logger, f"Starting {meta['application']} using Java {spec['java']} with PID {pid}"),
        ("INFO", "main", logger, 'No active profile set, falling back to 1 default profile: "default"'),
        ("INFO", "main", hikari, f"{app}-pool - Starting..."),
        ("INFO", "main", hikari, f"{app}-pool - Start completed."),
        ("INFO", "main", tomcat, f"Tomcat initialized with port {meta['port']} (http)"),
        ("INFO", "main", "o.s.b.a.e.web.EndpointLinksResolver", "Exposing 3 endpoint(s) beneath base path '/actuator'"),
        ("INFO", "main", logger, f"Started {meta['application']} in 2.145 seconds (process running for 2.612)"),
        ("INFO", "main", meta["controller"], f"Mapped endpoints for {service}: " + ", ".join(
            f"{item['method']} {item['path']}" for item in spec["endpoints"][service]
        )),
    ]
    for index, (level, thread, log_name, message) in enumerate(steps):
        stamp = start + timedelta(milliseconds=400 + index * 280)
        lines.append(format_line(stamp, level, pid, app, thread, log_name, message))
    return "\n".join(lines)


def boot_cluster(reset: bool = False) -> None:
    spec = _spec()
    OUT.mkdir(parents=True, exist_ok=True)
    if reset:
        for path in OUT.glob("*"):
            if path.is_file():
                path.unlink()
    state = {"counters": {name: 0 for name in SERVICES}, "tick": 0, "booted": False} if reset else _load_state()
    if LOG_PATH.exists() and state.get("booted") and not reset:
        return
    start = datetime(2026, 12, 28, 1, 5, 12, 410000, tzinfo=CAIRO)
    blocks = [_startup_block(service, spec["services"][service], spec, start) for service in SERVICES]
    LOG_PATH.write_text("\n".join(blocks) + "\n", encoding="utf-8")
    state["booted"] = True
    _save_state(state)


def _person_payload(person: dict, user_id: int, order_id: int, path: str) -> dict:
    body = {
        "userId": user_id,
        "orderId": order_id,
        "name": person["name"],
        "email": person["email"],
        "phone": person["phone"],
        "nationalId": person["national_id"],
    }
    if path.startswith("/pay") or path.startswith("/refund"):
        body["cardNumber"] = person["card_number"]
        body["cvv"] = "123"
        body["amount"] = 149.5
    if path.startswith("/orders"):
        body["sku"] = "A-19"
        body["qty"] = 2
        body["amount"] = 149.5
    if path.startswith("/jobs"):
        body["jobId"] = 881
        body["diskPath"] = "/var/lib/worker"
    return body


def _headers(person: dict, corr: str) -> dict:
    return {
        "authorization": "Bearer fake-token-123",
        "x-request-id": corr,
        "x-user-email": person["email"],
        "content-type": "application/json",
    }


def _request_cycle(
    *,
    ts: datetime,
    service: str,
    meta: dict,
    method: str,
    path: str,
    corr: str,
    person: dict,
    user_id: int,
    order_id: int,
    status: int,
    duration_ms: int,
    ok_message: str,
    error: dict | None = None,
) -> str:
    thread = f"nio-{meta['port']}-exec-{(order_id % 3) + 1}"
    request_body = _person_payload(person, user_id, order_id, path)
    headers = _headers(person, corr)
    incoming = (
        f"Incoming request method={method} path={path} correlationId={corr} "
        f"userId={user_id} orderId={order_id} status=000 "
        f"headers={_compact(headers)} requestBody={_compact(request_body)} "
        f"name={person['name']} card={person['card_number']} token=Bearer fake-token-123"
    )
    lines = [
        format_line(ts, "INFO", meta["pid"], meta["app"], thread, meta["controller"], incoming),
        format_line(
            ts + timedelta(milliseconds=8),
            "DEBUG",
            meta["pid"],
            meta["app"],
            thread,
            meta["service_logger"],
            f"Handling {method} {path} correlationId={corr} userId={user_id} orderId={order_id}",
        ),
    ]
    if error:
        fail = (
            f"{error['message']} correlationId={corr} orderId={order_id} userId={user_id} "
            f"status={status} path={path} method={method} "
            f"name={person['name']} email={person['email']} phone={person['phone']} "
            f"card={person['card_number']} token=Bearer fake-token-123"
        )
        logger = meta["pool_logger"] if error.get("stack") else meta["service_logger"]
        lines.append(
            format_line(
                ts + timedelta(milliseconds=21),
                error.get("level", "ERROR"),
                meta["pid"],
                meta["app"],
                thread,
                logger,
                fail,
            )
        )
        if error.get("stack"):
            lines.append(_stack(error, logger))
        response_body = {"error": "request_failed", "status": status, "correlationId": corr}
    else:
        lines.append(
            format_line(
                ts + timedelta(milliseconds=18),
                "INFO",
                meta["pid"],
                meta["app"],
                thread,
                meta["service_logger"],
                f"{ok_message} correlationId={corr} userId={user_id} orderId={order_id} status=200 path={path} method={method}",
            )
        )
        response_body = {"ok": True, "message": ok_message, "correlationId": corr, "orderId": order_id}
    completed = (
        f"Completed request method={method} path={path} correlationId={corr} "
        f"userId={user_id} orderId={order_id} status={status} durationMs={duration_ms} "
        f"responseBody={_compact(response_body)}"
    )
    lines.append(
        format_line(
            ts + timedelta(milliseconds=duration_ms),
            "INFO" if status < 400 else "WARN",
            meta["pid"],
            meta["app"],
            thread,
            meta["controller"],
            completed,
        )
    )
    return "\n".join(lines)


def _system_lines(spec: dict, ts: datetime, tick: int) -> list[str]:
    lines = []
    for service, meta in spec["services"].items():
        thread = "scheduling-1"
        disk = 61 + (tick % 7)
        if service == "worker":
            disk = 94
        lines.append(
            format_line(
                ts,
                "INFO",
                meta["pid"],
                meta["app"],
                thread,
                "c.e.platform.HealthIndicator",
                f"Health check method=GET path=/actuator/health correlationId=sys-{service}-{tick:04d} status=200 durationMs=4",
            )
        )
        lines.append(
            format_line(
                ts + timedelta(milliseconds=5),
                "INFO",
                meta["pid"],
                meta["app"],
                "hikari-housekeeper",
                "com.zaxxer.hikari.pool.HikariPool",
                f"{meta['app']}-pool stats (total=50, active={12 + tick % 5}, idle=30, waiting=0)",
            )
        )
        level = "WARN" if disk >= 90 else "INFO"
        lines.append(
            format_line(
                ts + timedelta(milliseconds=9),
                level,
                meta["pid"],
                meta["app"],
                thread,
                "c.e.platform.DiskSpaceHealthIndicator",
                f"Disk usage path=/ service={service} diskUsedPct={disk} status=200",
            )
        )
        lines.append(
            format_line(
                ts + timedelta(milliseconds=12),
                "INFO",
                meta["pid"],
                meta["app"],
                "scheduling-1",
                "c.e.platform.JvmMetrics",
                f"JVM heap usedMb={180 + tick % 20} maxMb=512 gcPauseMs={4 + tick % 3} cpuLoadPct={18 + tick % 9} service={service}",
            )
        )
        lines.append(
            format_line(
                ts + timedelta(milliseconds=15),
                "INFO",
                meta["pid"],
                meta["app"],
                "Catalina-utility-1",
                "o.s.b.w.embedded.tomcat.TomcatWebServer",
                f"Tomcat threads busy={2 + tick % 3} current={10 + tick % 2} max=200 port={meta['port']}",
            )
        )
    return lines


def _next_ids(state: dict, service: str) -> tuple[int, str, int, int]:
    state["counters"][service] = int(state["counters"].get(service, 0)) + 1
    n = state["counters"][service]
    prefix = {"api": "api", "payments": "pay", "worker": "wrk"}[service]
    return n, f"corr-{prefix}-{n:04d}", 98000 + n, 4000 + (n % 50)


def append_tick(rng: random.Random | None = None, snapshot: bool = False) -> dict:
    spec = _spec()
    boot_cluster(reset=False)
    state = _load_state()
    rng = rng or random.Random()
    people = spec["people"]
    now = datetime.now(CAIRO)
    truth: list[dict] = []
    if TRUTH_PATH.exists() and not snapshot:
        truth = json.loads(TRUTH_PATH.read_text(encoding="utf-8"))

    written = {service: 0 for service in SERVICES}
    stamp = datetime(2026, 12, 28, 1, 5, 22, 114000, tzinfo=CAIRO) if snapshot else now

    if snapshot:
        for service, endpoints in spec["endpoints"].items():
            for endpoint in endpoints:
                n, corr, order_id, user_id = _next_ids(state, service)
                person = people[n % len(people)]
                ts = stamp + timedelta(seconds=n, milliseconds=rng.randrange(200))
                _append(
                    _request_cycle(
                        ts=ts,
                        service=service,
                        meta=spec["services"][service],
                        method=endpoint["method"],
                        path=endpoint["path"],
                        corr=corr,
                        person=person,
                        user_id=user_id,
                        order_id=order_id,
                        status=200,
                        duration_ms=40 + (n % 17),
                        ok_message=endpoint["ok"],
                    )
                )
                written[service] += 1

    errors = spec["errors"] if snapshot else _live_errors(spec, rng, state["tick"])
    for item in errors:
        repeats = item["count"] if snapshot else 1
        for _ in range(repeats):
            service = item["service"]
            n, corr, order_id, user_id = _next_ids(state, service)
            person = people[rng.randrange(len(people))]
            ts = stamp + timedelta(seconds=n, milliseconds=rng.randrange(300))
            if not snapshot:
                ts = now + timedelta(milliseconds=n * 13)
            _append(
                _request_cycle(
                    ts=ts,
                    service=service,
                    meta=spec["services"][service],
                    method=item.get("method", "POST"),
                    path=item.get("path", "/health"),
                    corr=corr,
                    person=person,
                    user_id=user_id,
                    order_id=order_id,
                    status=int(item.get("status", 500)),
                    duration_ms=180 + (n % 40),
                    ok_message=item["message"],
                    error=item,
                )
            )
            truth.append(
                {
                    "service": service,
                    "correlation_id": corr,
                    "error_type": item["error_type"],
                    "kind": item["kind"],
                }
            )
            written[service] += 1

    if not snapshot:
        for service, endpoints in spec["endpoints"].items():
            endpoint = endpoints[rng.randrange(len(endpoints))]
            n, corr, order_id, user_id = _next_ids(state, service)
            person = people[rng.randrange(len(people))]
            _append(
                _request_cycle(
                    ts=now + timedelta(milliseconds=n * 11),
                    service=service,
                    meta=spec["services"][service],
                    method=endpoint["method"],
                    path=endpoint["path"],
                    corr=corr,
                    person=person,
                    user_id=user_id,
                    order_id=order_id,
                    status=200,
                    duration_ms=35 + rng.randrange(80),
                    ok_message=endpoint["ok"],
                )
            )
            written[service] += 1

    for line in _system_lines(spec, now if not snapshot else stamp + timedelta(seconds=40), int(state.get("tick", 0)) + 1):
        _append(line)

    if snapshot:
        _append("{not-a-spring-line")

    state["tick"] = int(state.get("tick", 0)) + 1
    _save_state(state)
    TRUTH_PATH.write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return {"errors": len(truth), "written": written, "tick": state["tick"], "file": str(LOG_PATH)}


def _live_errors(spec: dict, rng: random.Random, tick: int) -> list[dict]:
    chosen = []
    for item in spec["errors"]:
        if rng.random() < 0.45 or (tick % 3 == 0 and item["kind"] == "exception"):
            chosen.append(item)
    if not chosen:
        chosen.append(spec["errors"][tick % len(spec["errors"])])
    return chosen


def generate(reset: bool = True) -> dict:
    spec = _spec()
    rng = random.Random(spec["seed"])
    boot_cluster(reset=reset)
    result = append_tick(rng=rng, snapshot=True)
    truth = json.loads(TRUTH_PATH.read_text(encoding="utf-8"))
    result["errors"] = len(truth)
    result["files"] = ["app.log"]
    return result


def watch(interval: int = 30, reset: bool = True) -> None:
    generate(reset=reset)
    print(f"Wrote the first backend snapshot to {LOG_PATH}", flush=True)
    print("Leave this process running. Start the triage app in another terminal.", flush=True)
    while True:
        time.sleep(interval)
        result = append_tick()
        print(f"tick {result['tick']}: appended {result['written']} to {LOG_PATH.name}", flush=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Standalone backend log simulator")
    parser.add_argument("--watch", action="store_true", help="Keep appending logs every --interval seconds")
    parser.add_argument("--once", action="store_true", help="Write one snapshot and exit")
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--tick", action="store_true", help="Append one live tick")
    parser.add_argument("--reset", action="store_true", help="Rewrite the log file from a clean boot")
    args = parser.parse_args(argv)
    if args.tick:
        boot_cluster(reset=args.reset)
        result = append_tick()
        print(f"Appended tick {result['tick']} to {LOG_PATH}", flush=True)
    elif args.once:
        result = generate(reset=True)
        print(f"Wrote {result['errors']} labelled errors to {LOG_PATH}", flush=True)
    else:
        watch(args.interval, reset=True)


if __name__ == "__main__":
    main()

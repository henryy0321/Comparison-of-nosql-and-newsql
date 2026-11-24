"""Run the official YCSB benchmark against MongoDB, PostgreSQL and CockroachDB.

Windows-first runner for the SEG2102 database comparison assignment.
The benchmark workload itself is executed by YCSB 0.17.0; this Python file
prepares the environment, runs each configuration, records metrics and invokes
an analysis script.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import socket
import statistics
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
THIRD_PARTY = ROOT / ".third_party"
YCSB_VERSION = "0.17.0"
YCSB_ARCHIVE_URL = (
    "https://github.com/brianfrankcooper/YCSB/releases/download/"
    f"{YCSB_VERSION}/ycsb-{YCSB_VERSION}.tar.gz"
)
PG_JDBC_VERSION = "42.7.14"
PG_JDBC_URL = (
    "https://repo1.maven.org/maven2/org/postgresql/postgresql/"
    f"{PG_JDBC_VERSION}/postgresql-{PG_JDBC_VERSION}.jar"
)
RESULTS = ROOT / "results"
RAW_CSV = RESULTS / "benchmark_results.csv"
PROJECT_NAME = "seg2102-ycsb-comparison"
CONTAINER_NAMES = {
    "mongodb": "ycsb-mongodb",
    "postgresql": "ycsb-postgresql",
    "cockroachdb": "ycsb-cockroachdb",
}
PORTS = {"mongodb": 27017, "postgresql": 5432, "cockroachdb": 26257}
WORKLOAD_DETAILS = {
    "read_heavy": {"read_percent": 95, "update_percent": 5},
    "mixed": {"read_percent": 50, "update_percent": 50},
    "write_heavy": {"read_percent": 5, "update_percent": 95},
}
CSV_FIELDS = [
    "timestamp_utc",
    "mode",
    "database",
    "dataset_records",
    "workload",
    "read_percent",
    "update_percent",
    "client_threads",
    "repetition",
    "operation_count",
    "runtime_ms",
    "throughput_ops_sec",
    "read_p95_latency_ms",
    "update_p95_latency_ms",
    "read_operations",
    "update_operations",
    "read_failed_operations",
    "update_failed_operations",
    "failure_rate_percent",
    "average_cpu_percent",
    "average_memory_mib",
    "raw_log",
]


class BenchmarkError(RuntimeError):
    pass


def print_step(message: str) -> None:
    print(f"\n[INFO] {message}", flush=True)


def run_command(
    command: list[str], *, capture: bool = True, timeout: int | None = 120
) -> subprocess.CompletedProcess[str]:
    """Run a normal executable and return its output."""
    try:
        return subprocess.run(
            command,
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=capture,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise BenchmarkError(f"Required command not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise BenchmarkError(f"Command timed out: {' '.join(command)}") from exc


def check_prerequisites() -> None:
    """Check Python, Java and Docker before downloading or running anything."""
    if sys.version_info < (3, 10):
        raise BenchmarkError("Python 3.10 or newer is required.")

    java = run_command(["java", "-version"], timeout=20)
    if java.returncode != 0:
        raise BenchmarkError(
            "Java was not found. Install a Java JDK (JDK 11 is recommended), "
            "restart Command Prompt, then try again."
        )
    java_text = (java.stderr or "") + (java.stdout or "")
    print("[INFO] Java detected:", java_text.splitlines()[0] if java_text else "OK")

    docker = run_command(["docker", "info"], timeout=30)
    if docker.returncode != 0:
        raise BenchmarkError(
            "Docker is not available. Install and open Docker Desktop, wait until "
            "it says it is running, then run this script again."
        )

    compose = run_command(["docker", "compose", "version"], timeout=20)
    if compose.returncode != 0:
        raise BenchmarkError("Docker Compose is unavailable. Update Docker Desktop.")


def download_file(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 100_000:
        return
    print_step(f"Downloading {destination.name} (first run only)")
    temporary = destination.with_suffix(destination.suffix + ".download")
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": "SEG2102-YCSB-Comparison/1.0"}
        )
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as out:
            shutil.copyfileobj(response, out)
        if temporary.stat().st_size < 100_000:
            raise BenchmarkError(f"Download appears incomplete: {url}")
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def safe_extract_tar(archive: Path, destination: Path) -> None:
    """Extract a tar archive while rejecting paths that escape the destination."""
    destination.mkdir(parents=True, exist_ok=True)
    base = destination.resolve()
    with tarfile.open(archive, "r:gz") as tar:
        members = []
        for member in tar.getmembers():
            target = (destination / member.name).resolve()
            if target != base and base not in target.parents:
                raise BenchmarkError(f"Unsafe path in YCSB archive: {member.name}")
            members.append(member)
        tar.extractall(destination, members=members)


def prepare_ycsb() -> Path:
    """Download YCSB 0.17.0 and the PostgreSQL JDBC driver if missing."""
    archive = THIRD_PARTY / f"ycsb-{YCSB_VERSION}.tar.gz"
    ycsb_home = THIRD_PARTY / f"ycsb-{YCSB_VERSION}"
    ycsb_bat = ycsb_home / "bin" / ("ycsb.bat" if os.name == "nt" else "ycsb.sh")

    if not ycsb_bat.exists():
        download_file(YCSB_ARCHIVE_URL, archive)
        print_step("Extracting YCSB")
        safe_extract_tar(archive, THIRD_PARTY)

    if not ycsb_bat.exists():
        raise BenchmarkError(
            "YCSB did not extract correctly. Delete the .third_party folder and retry."
        )

    jdbc_lib = ycsb_home / "jdbc-binding" / "lib"
    if not jdbc_lib.exists():
        raise BenchmarkError(
            "The downloaded YCSB package does not contain jdbc-binding. "
            "Please check the YCSB archive."
        )
    driver_jar = jdbc_lib / f"postgresql-{PG_JDBC_VERSION}.jar"
    download_file(PG_JDBC_URL, driver_jar)
    return ycsb_home


def compose(*args: str, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    cmd = [
        "docker", "compose", "-p", PROJECT_NAME,
        "-f", str(ROOT / "docker-compose.yml"), *args,
    ]
    result = run_command(cmd, timeout=timeout)
    if result.returncode != 0:
        combined = (result.stdout or "") + (result.stderr or "")
        raise BenchmarkError(f"Docker Compose command failed:\n{combined[-3000:]}")
    return result


def wait_for_port(port: int, service: str, timeout_seconds: int = 120) -> None:
    print_step(f"Waiting for {service} to accept connections on port {port}")
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                return
        except OSError:
            time.sleep(2)
    raise BenchmarkError(
        f"{service} did not open port {port}. Check Docker Desktop and container logs."
    )


def docker_exec(container: str, arguments: list[str], timeout: int = 120) -> str:
    result = run_command(["docker", "exec", container, *arguments], timeout=timeout)
    if result.returncode != 0:
        output = (result.stdout or "") + (result.stderr or "")
        raise BenchmarkError(f"Container setup failed ({container}):\n{output[-2000:]}")
    return result.stdout or ""


def wait_for_mongodb_ready(timeout_seconds: int = 180) -> None:
    """Wait until mongod accepts an actual ping, not just a TCP connection."""
    print_step("Waiting for MongoDB to complete startup")
    deadline = time.time() + timeout_seconds
    last_output = "MongoDB has not responded yet."

    while time.time() < deadline:
        # Stop waiting immediately if Docker says the container has exited.
        state = run_command(
            ["docker", "inspect", "--format", "{{.State.Status}}", CONTAINER_NAMES["mongodb"]],
            timeout=10,
        )
        status = (state.stdout or "").strip().lower()
        if state.returncode == 0 and status not in {"running", "restarting"}:
            logs = run_command(["docker", "logs", CONTAINER_NAMES["mongodb"]], timeout=20)
            log_output = ((logs.stdout or "") + (logs.stderr or "")).strip()
            raise BenchmarkError(
                f"MongoDB container is not running (status: {status or 'unknown'}). "
                f"Recent container logs:\n{log_output[-2000:]}"
            )

        # A successful `mongo` shell ping means mongod is ready for YCSB.
        result = run_command(
            [
                "docker", "exec", CONTAINER_NAMES["mongodb"],
                "mongo", "--quiet", "--host", "127.0.0.1", "--eval",
                "db.adminCommand('ping').ok",
            ],
            timeout=15,
        )
        output = ((result.stdout or "") + (result.stderr or "")).strip()
        if result.returncode == 0 and output.splitlines() and output.splitlines()[-1].strip() == "1":
            print_step("MongoDB is ready")
            return
        if output:
            last_output = output[-1000:]
        time.sleep(2)

    logs = run_command(["docker", "logs", CONTAINER_NAMES["mongodb"]], timeout=20)
    log_output = ((logs.stdout or "") + (logs.stderr or "")).strip()
    detail = log_output[-2000:] if log_output else last_output
    raise BenchmarkError(
        "MongoDB container started, but its ping command did not become ready "
        f"within {timeout_seconds} seconds. Last details:\n{detail}"
    )


def sql_table_ddl() -> str:
    fields = ", ".join(f"FIELD{i} TEXT" for i in range(10))
    return f"CREATE TABLE IF NOT EXISTS usertable (YCSB_KEY VARCHAR(255) PRIMARY KEY, {fields})"


def prepare_database(database: str) -> None:
    """Create the YCSB table/database needed by the JDBC bindings."""
    if database == "mongodb":
        return  # YCSB creates the collection when records are loaded.

    ddl = sql_table_ddl()
    if database == "postgresql":
        docker_exec(
            CONTAINER_NAMES[database],
            ["psql", "-U", "ycsb", "-d", "ycsb", "-v", "ON_ERROR_STOP=1", "-c", ddl],
        )
    elif database == "cockroachdb":
        docker_exec(
            CONTAINER_NAMES[database],
            ["cockroach", "sql", "--insecure", "--host=localhost:26257",
             "--execute=CREATE DATABASE IF NOT EXISTS ycsb"],
        )
        docker_exec(
            CONTAINER_NAMES[database],
            ["cockroach", "sql", "--insecure", "--host=localhost:26257",
             "--database=ycsb", f"--execute={ddl}"],
        )


def clear_dataset(database: str) -> None:
    """Remove the previous YCSB dataset before loading the next size."""
    if database == "mongodb":
        docker_exec(
            CONTAINER_NAMES[database],
            ["mongo", "--quiet", "--eval",
             "db.getSiblingDB('ycsb').usertable.drop()"],
        )
    elif database == "postgresql":
        docker_exec(
            CONTAINER_NAMES[database],
            ["psql", "-U", "ycsb", "-d", "ycsb", "-v", "ON_ERROR_STOP=1",
             "-c", "TRUNCATE TABLE usertable"],
        )
    elif database == "cockroachdb":
        docker_exec(
            CONTAINER_NAMES[database],
            ["cockroach", "sql", "--insecure", "--host=localhost:26257",
             "--database=ycsb", "--execute=TRUNCATE TABLE usertable"],
        )


def ycsb_command(ycsb_home: Path, arguments: list[str]) -> list[str] | str:
    executable = ycsb_home / "bin" / ("ycsb.bat" if os.name == "nt" else "ycsb.sh")
    if os.name == "nt":
        # cmd.exe is required to execute a Windows .bat file.
        return subprocess.list2cmdline([str(executable), *arguments])
    return [str(executable), *arguments]


def run_ycsb(
    ycsb_home: Path,
    database: str,
    phase: str,
    workload: str,
    record_count: int,
    operation_count: int,
    threads: int,
    log_path: Path,
    monitor: "DockerStatsMonitor | None" = None,
    field_count: int = 10,
    field_length: int = 100,
    request_distribution: str = "zipfian",
) -> tuple[str, int]:
    workload_path = ROOT / "workloads" / f"{workload}.properties"
    args = [
        phase,
        "mongodb" if database == "mongodb" else "jdbc",
        "-s",
        "-P", str(workload_path),
        "-p", f"recordcount={record_count}",
        "-p", f"fieldcount={field_count}",
        "-p", f"fieldlength={field_length}",
        "-p", "table=usertable",
        "-p", f"requestdistribution={request_distribution}",
        "-threads", str(threads),
    ]

    if phase == "run":
        args.extend(["-p", f"operationcount={operation_count}"])

    if database == "mongodb":
        args.extend(["-p", "mongodb.url=mongodb://localhost:27017/ycsb?w=1"])
    else:
        db_properties = ROOT / "config" / f"{database}.properties"
        args.extend(["-P", str(db_properties)])

    command = ycsb_command(ycsb_home, args)
    if monitor:
        monitor.start()
    try:
        if os.name == "nt":
            completed = subprocess.run(
                command,
                cwd=ycsb_home,
                shell=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=None,
                check=False,
            )
        else:
            completed = subprocess.run(
                command,
                cwd=ycsb_home,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=None,
                check=False,
            )
    finally:
        if monitor:
            monitor.stop()

    output = (completed.stdout or "") + (completed.stderr or "")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(output, encoding="utf-8", errors="replace")
    if completed.returncode != 0:
        raise BenchmarkError(
            f"YCSB {phase} failed for {database}. See log: {log_path}\n"
            f"Last output:\n{output[-2500:]}"
        )
    return output, completed.returncode


def parse_ycsb_metrics(output: str) -> dict[str, float]:
    """Parse overall metrics and operation-specific YCSB latency/counts.

    YCSB 0.17.0 reports p95 latency under [READ] and [UPDATE], not under
    [OVERALL]. Keep those percentiles separate; percentiles must not be
    averaged together to manufacture a combined p95 value.
    """
    overall: dict[str, float] = {}
    operations: dict[str, dict[str, float]] = {}

    for line in output.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) < 3:
            continue
        category = parts[0]
        key = parts[1]
        try:
            value = float(parts[2])
        except ValueError:
            continue

        if category == "[OVERALL]":
            overall[key] = value
        elif category.startswith("[") and category.endswith("]"):
            operation_name = category[1:-1]
            operations.setdefault(operation_name, {})[key] = value

    required_overall = ["RunTime(ms)", "Throughput(ops/sec)"]
    missing_overall = [key for key in required_overall if key not in overall]
    if missing_overall:
        raise BenchmarkError(
            "Could not find these overall metrics in YCSB output: "
            + ", ".join(missing_overall)
            + ". Check the raw YCSB log."
        )

    parsed: dict[str, float] = {
        "runtime_ms": overall["RunTime(ms)"],
        "throughput_ops_sec": overall["Throughput(ops/sec)"],
    }
    for operation_name in ("READ", "UPDATE"):
        values = operations.get(operation_name, {})
        count = values.get("Operations", 0.0)
        p95_us = values.get("95thPercentileLatency(us)")
        if count <= 0:
            raise BenchmarkError(
                f"YCSB reported no successful {operation_name} operations. "
                "Do not treat a zero or missing latency as a valid measurement. "
                "Check the raw YCSB log for NOT_FOUND or operation errors."
            )
        if p95_us is None or p95_us <= 0:
            raise BenchmarkError(
                f"YCSB did not report a valid {operation_name} 95th-percentile "
                "latency. Check the raw YCSB log."
            )
        parsed[f"{operation_name.lower()}_operations"] = count
        parsed[f"{operation_name.lower()}_p95_latency_ms"] = p95_us / 1000.0

    read_failed = operations.get("READ-FAILED", {}).get("Operations", 0.0)
    update_failed = operations.get("UPDATE-FAILED", {}).get("Operations", 0.0)
    total_successful = parsed["read_operations"] + parsed["update_operations"]
    total_failed = read_failed + update_failed
    total_attempted = total_successful + total_failed
    failure_rate = (total_failed / total_attempted * 100.0) if total_attempted else 0.0

    parsed["read_failed_operations"] = read_failed
    parsed["update_failed_operations"] = update_failed
    parsed["failure_rate_percent"] = failure_rate
    return parsed


def parse_memory_mib(value: str) -> float | None:
    """Convert a Docker memory value such as 1.23GiB or 512MiB to MiB."""
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*(B|KB|KiB|MB|MiB|GB|GiB)", value, re.I)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).lower()
    factor = {
        "b": 1 / (1024 * 1024),
        "kb": 1000 / (1024 * 1024),
        "kib": 1 / 1024,
        "mb": 1000 * 1000 / (1024 * 1024),
        "mib": 1.0,
        "gb": 1000 * 1000 * 1000 / (1024 * 1024),
        "gib": 1024.0,
    }[unit]
    return amount * factor


class DockerStatsMonitor:
    """Sample CPU and memory use for one database container during a YCSB run."""

    def __init__(self, container: str, interval_seconds: float = 1.5) -> None:
        self.container = container
        self.interval = interval_seconds
        self.samples: list[tuple[float, float]] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _sample(self) -> None:
        result = run_command(
            ["docker", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", self.container],
            timeout=10,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return
        line = result.stdout.strip().splitlines()[0]
        if "|" not in line:
            return
        cpu_text, memory_text = line.split("|", 1)
        cpu_match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%", cpu_text)
        memory_part = memory_text.split("/", 1)[0].strip()
        memory_mib = parse_memory_mib(memory_part)
        if cpu_match and memory_mib is not None:
            self.samples.append((float(cpu_match.group(1)), memory_mib))

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._sample()
            except Exception:
                pass
            self._stop.wait(self.interval)

    def start(self) -> None:
        self.samples.clear()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> tuple[float | None, float | None]:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        if not self.samples:
            try:
                self._sample()
            except Exception:
                pass
        if not self.samples:
            return None, None
        cpu_average = statistics.mean(item[0] for item in self.samples)
        memory_average = statistics.mean(item[1] for item in self.samples)
        return cpu_average, memory_average


def append_result(row: dict[str, Any]) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    write_header = not RAW_CSV.exists()
    with RAW_CSV.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def run_database(
    database: str,
    mode: str,
    datasets: list[int],
    clients: list[int],
    repetitions: int,
    operation_count: int,
    load_threads: int,
    field_count: int,
    field_length: int,
    request_distribution: str,
    ycsb_home: Path,
) -> None:
    service = database
    print_step(f"Starting {database} only (other database containers remain stopped)")
    compose("up", "-d", service, timeout=600)
    try:
        wait_for_port(PORTS[database], database)
        # A MongoDB TCP port can open before mongod accepts shell commands.
        # Wait for a successful ping before clearing/loading its dataset.
        if database == "mongodb":
            wait_for_mongodb_ready()
        # Some services open their port before SQL is ready. Retry table setup.
        deadline = time.time() + 120
        while True:
            try:
                prepare_database(database)
                break
            except BenchmarkError:
                if time.time() >= deadline:
                    raise
                time.sleep(2)

        for record_count in datasets:
            print_step(f"Preparing {database} dataset: {record_count:,} records")
            clear_dataset(database)
            load_log = RESULTS / "logs" / f"load_{database}_{record_count}.txt"
            print(f"[LOAD] {database}: loading {record_count:,} records ...", flush=True)
            run_ycsb(
                ycsb_home,
                database,
                "load",
                "read_heavy",
                record_count,
                operation_count,
                load_threads,
                load_log,
                field_count=field_count,
                field_length=field_length,
                request_distribution=request_distribution,
            )

            for workload in WORKLOAD_DETAILS:
                for thread_count in clients:
                    for repetition in range(1, repetitions + 1):
                        label = (
                            f"{database} | {record_count:,} records | {workload} | "
                            f"{thread_count} clients | run {repetition}/{repetitions}"
                        )
                        print(f"\n[RUN] {label}", flush=True)
                        monitor = DockerStatsMonitor(CONTAINER_NAMES[database])
                        raw_log = (
                            RESULTS / "logs" /
                            f"{database}_{record_count}_{workload}_{thread_count}_r{repetition}.txt"
                        )
                        output, _ = run_ycsb(
                            ycsb_home,
                            database,
                            "run",
                            workload,
                            record_count,
                            operation_count,
                            thread_count,
                            raw_log,
                            monitor,
                            field_count=field_count,
                            field_length=field_length,
                            request_distribution=request_distribution,
                        )
                        measured = parse_ycsb_metrics(output)
                        cpu_average, memory_average = monitor.stop()
                        mix = WORKLOAD_DETAILS[workload]
                        row = {
                            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            "mode": mode,
                            "database": database,
                            "dataset_records": record_count,
                            "workload": workload,
                            "read_percent": mix["read_percent"],
                            "update_percent": mix["update_percent"],
                            "client_threads": thread_count,
                            "repetition": repetition,
                            "operation_count": operation_count,
                            "runtime_ms": round(measured["runtime_ms"], 3),
                            "throughput_ops_sec": round(measured["throughput_ops_sec"], 3),
                            "read_p95_latency_ms": round(measured["read_p95_latency_ms"], 6),
                            "update_p95_latency_ms": round(measured["update_p95_latency_ms"], 6),
                            "read_operations": int(measured["read_operations"]),
                            "update_operations": int(measured["update_operations"]),
                            "read_failed_operations": int(measured["read_failed_operations"]),
                            "update_failed_operations": int(measured["update_failed_operations"]),
                            "failure_rate_percent": round(measured["failure_rate_percent"], 6),
                            "average_cpu_percent": "" if cpu_average is None else round(cpu_average, 3),
                            "average_memory_mib": "" if memory_average is None else round(memory_average, 3),
                            "raw_log": str(raw_log.relative_to(ROOT)).replace("\\", "/"),
                        }
                        append_result(row)
                        print(
                            f"[RESULT] READ p95={row['read_p95_latency_ms']} ms | "
                            f"UPDATE p95={row['update_p95_latency_ms']} ms | "
                            f"throughput={row['throughput_ops_sec']} ops/s | "
                            f"failed READ/UPDATE={row['read_failed_operations']}/{row['update_failed_operations']} | "
                            f"CPU={row['average_cpu_percent']}% | "
                            f"RAM={row['average_memory_mib']} MiB",
                            flush=True,
                        )
                        if row["failure_rate_percent"] > 0:
                            print(
                                f"[WARNING] {row['failure_rate_percent']}% of READ/UPDATE operations failed. "
                                "Review the raw log before using this run in the assignment.",
                                flush=True,
                            )
    finally:
        print_step(f"Stopping {database} and removing its temporary database volume")
        # Each database is run on its own to avoid CPU/RAM competition. Its
        # temporary volume is deleted after results have been saved to CSV.
        try:
            compose("down", "--volumes", "--remove-orphans", timeout=300)
        except BenchmarkError as exc:
            print(f"[WARNING] Cleanup issue: {exc}")


def load_config() -> dict[str, Any]:
    path = ROOT / "config" / "experiment.json"
    return json.loads(path.read_text(encoding="utf-8"))


def run_analysis() -> None:
    script = ROOT / "analyze_results.py"
    result = subprocess.run([sys.executable, str(script)], cwd=ROOT, check=False)
    if result.returncode != 0:
        print("[WARNING] Benchmark finished, but chart generation failed. Run analyze_results.py manually.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the official YCSB benchmark for the SEG2102 database comparison."
    )
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--quick", action="store_true", help="Small connection check: 10K records, 1/10 clients, one run.")
    modes.add_argument("--full", action="store_true", help="Assignment experiment: 100K/1M/10M, 1/10/50/100/500 clients, three runs.")
    parser.add_argument(
        "--databases",
        default="all",
        help="all (default) or a comma-separated subset: mongodb,postgresql,cockroachdb",
    )
    parser.add_argument(
        "--keep-results",
        action="store_true",
        help="Keep existing CSV rows and append this run instead of starting a fresh result file.",
    )
    args = parser.parse_args()

    try:
        check_prerequisites()
        config = load_config()
        if args.quick:
            mode = "quick"
            datasets = [10000]
            clients = [1, 10]
            repetitions = 1
            operation_count = 10000
        else:
            mode = "full"
            datasets = [int(x) for x in config["dataset_sizes"]]
            clients = [int(x) for x in config["client_threads"]]
            repetitions = int(config["repetitions"])
            operation_count = int(config["operation_count"])

        all_databases = ["mongodb", "postgresql", "cockroachdb"]
        if args.databases.strip().lower() == "all":
            databases = all_databases
        else:
            databases = [item.strip().lower() for item in args.databases.split(",") if item.strip()]
            unknown = sorted(set(databases) - set(all_databases))
            if unknown or not databases:
                raise BenchmarkError(f"Unknown database selection: {unknown or args.databases}")

        RESULTS.mkdir(parents=True, exist_ok=True)
        (RESULTS / "logs").mkdir(parents=True, exist_ok=True)
        if not args.keep_results:
            RAW_CSV.unlink(missing_ok=True)
            shutil.rmtree(RESULTS / "logs", ignore_errors=True)
            (RESULTS / "logs").mkdir(parents=True, exist_ok=True)
            shutil.rmtree(RESULTS / "charts", ignore_errors=True)

        print_step("Preparing official YCSB 0.17.0 and PostgreSQL JDBC driver")
        ycsb_home = prepare_ycsb()
        print("[INFO] YCSB home:", ycsb_home)
        print("[INFO] Databases:", ", ".join(databases))
        print("[INFO] Dataset sizes:", ", ".join(f"{n:,}" for n in datasets))
        print("[INFO] Client threads:", ", ".join(str(n) for n in clients))
        print("[INFO] Workloads:", ", ".join(WORKLOAD_DETAILS))
        print("[INFO] Repetitions per configuration:", repetitions)
        print("[INFO] Operations per measured run:", f"{operation_count:,}")

        for database in databases:
            run_database(
                database,
                mode,
                datasets,
                clients,
                repetitions,
                operation_count,
                int(config["load_threads"]),
                int(config["field_count"]),
                int(config["field_length"]),
                str(config["request_distribution"]),
                ycsb_home,
            )

        print_step("Generating summary CSV and comparison charts")
        run_analysis()
        print("\n[DONE] Benchmark process completed.")
        print(f"[DONE] Results folder: {RESULTS}")
        print("[DONE] Upload benchmark_results.csv, summary.csv and charts/ to GitHub after checking the values.")
        return 0
    except KeyboardInterrupt:
        print("\n[STOPPED] Run interrupted. Completed rows remain in results/benchmark_results.csv.")
        return 130
    except BenchmarkError as exc:
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Summarise YCSB benchmark runs and create comparison charts."""
from __future__ import annotations

import csv
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
INPUT_CSV = RESULTS / "benchmark_results.csv"
SUMMARY_CSV = RESULTS / "summary.csv"
CHARTS = RESULTS / "charts"

GROUP_FIELDS = ["database", "dataset_records", "workload", "client_threads"]
SUMMARY_FIELDS = [
    "database",
    "dataset_records",
    "workload",
    "client_threads",
    "runs",
    "median_run_read_p95_latency_ms",
    "median_run_update_p95_latency_ms",
    "mean_throughput_ops_sec",
    "mean_failure_rate_percent",
    "mean_read_failed_operations",
    "mean_update_failed_operations",
    "mean_cpu_percent",
    "mean_memory_mib",
]


def number(value: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def mean_or_blank(values: list[float]) -> float | str:
    return round(statistics.mean(values), 3) if values else ""


def build_summary(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        key = tuple(row[field] for field in GROUP_FIELDS)
        grouped[key].append(row)

    summary: list[dict[str, Any]] = []
    for key, group in sorted(
        grouped.items(),
        key=lambda item: (item[0][0], int(item[0][1]), item[0][2], int(item[0][3])),
    ):
        read_p95_values = [
            v for row in group
            if (v := number(row.get("read_p95_latency_ms", ""))) is not None
        ]
        update_p95_values = [
            v for row in group
            if (v := number(row.get("update_p95_latency_ms", ""))) is not None
        ]
        throughput_values = [v for row in group if (v := number(row.get("throughput_ops_sec", ""))) is not None]
        failure_rate_values = [v for row in group if (v := number(row.get("failure_rate_percent", ""))) is not None]
        read_failed_values = [v for row in group if (v := number(row.get("read_failed_operations", ""))) is not None]
        update_failed_values = [v for row in group if (v := number(row.get("update_failed_operations", ""))) is not None]
        cpu_values = [v for row in group if (v := number(row.get("average_cpu_percent", ""))) is not None]
        memory_values = [v for row in group if (v := number(row.get("average_memory_mib", ""))) is not None]

        # Keep READ and UPDATE p95 separate. A percentile of a combined
        # workload cannot be calculated by averaging the operation percentiles.
        summary.append({
            "database": key[0],
            "dataset_records": int(key[1]),
            "workload": key[2],
            "client_threads": int(key[3]),
            "runs": len(group),
            "median_run_read_p95_latency_ms": round(statistics.median(read_p95_values), 6) if read_p95_values else "",
            "median_run_update_p95_latency_ms": round(statistics.median(update_p95_values), 6) if update_p95_values else "",
            "mean_throughput_ops_sec": mean_or_blank(throughput_values),
            "mean_failure_rate_percent": mean_or_blank(failure_rate_values),
            "mean_read_failed_operations": mean_or_blank(read_failed_values),
            "mean_update_failed_operations": mean_or_blank(update_failed_values),
            "mean_cpu_percent": mean_or_blank(cpu_values),
            "mean_memory_mib": mean_or_blank(memory_values),
        })
    return summary


def write_summary(summary: list[dict[str, Any]]) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    with SUMMARY_CSV.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        writer.writerows(summary)


def metric_value(row: dict[str, Any], metric: str) -> float | None:
    value = row.get(metric, "")
    return number(str(value)) if value != "" else None


def create_charts(summary: list[dict[str, Any]]) -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    datasets = sorted({int(row["dataset_records"]) for row in summary})
    databases = ["mongodb", "postgresql", "cockroachdb"]
    workloads = ["read_heavy", "mixed", "write_heavy"]
    metrics = [
        ("median_run_read_p95_latency_ms", "READ p95 latency (ms)", "read_p95_latency"),
        ("median_run_update_p95_latency_ms", "UPDATE p95 latency (ms)", "update_p95_latency"),
        ("mean_throughput_ops_sec", "throughput (operations/second)", "throughput"),
        ("mean_failure_rate_percent", "failed READ/UPDATE operations (%)", "failure_rate"),
        ("mean_cpu_percent", "average database CPU usage (%)", "cpu"),
        ("mean_memory_mib", "average database memory usage (MiB)", "memory"),
    ]

    for dataset in datasets:
        for field, y_label, file_prefix in metrics:
            fig, axes = plt.subplots(1, 3, figsize=(15, 4.7), sharex=True)
            fig.suptitle(f"{y_label.title()} comparison — {dataset:,} records", fontsize=13)
            any_data = False
            for axis, workload in zip(axes, workloads):
                for database in databases:
                    points = [
                        row for row in summary
                        if int(row["dataset_records"]) == dataset
                        and row["workload"] == workload
                        and row["database"] == database
                        and metric_value(row, field) is not None
                    ]
                    points.sort(key=lambda row: int(row["client_threads"]))
                    if points:
                        any_data = True
                        axis.plot(
                            [int(row["client_threads"]) for row in points],
                            [metric_value(row, field) for row in points],
                            marker="o",
                            linewidth=1.8,
                            label=database.capitalize(),
                        )
                axis.set_title(workload.replace("_", " ").title())
                axis.set_xlabel("Concurrent client threads")
                axis.set_ylabel(y_label)
                axis.grid(True, alpha=0.25)
                axis.set_xticks(sorted({int(row["client_threads"]) for row in summary if int(row["dataset_records"]) == dataset}))
            if any_data:
                handles, labels = axes[0].get_legend_handles_labels()
                if handles:
                    fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False)
                fig.tight_layout(rect=(0, 0.10, 1, 0.92))
                fig.savefig(CHARTS / f"{file_prefix}_{dataset}.png", dpi=180, bbox_inches="tight")
            plt.close(fig)


def main() -> int:
    if not INPUT_CSV.exists():
        print("No benchmark_results.csv found. Run run_quick.bat or run_full.bat first.")
        return 1
    with INPUT_CSV.open("r", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        print("benchmark_results.csv is empty. Run a benchmark first.")
        return 1

    summary = build_summary(rows)
    write_summary(summary)
    create_charts(summary)
    print(f"Created: {SUMMARY_CSV}")
    print(f"Created charts in: {CHARTS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# DBMS Performance Comparison Using YCSB

## 1. Project Overview

This project compares the performance of three database management systems (DBMS):

- MongoDB 4.2
- PostgreSQL 16
- CockroachDB v26.2.12

The Yahoo! Cloud Serving Benchmark (YCSB) is used to evaluate database performance under different workloads, dataset sizes and client thread settings.

The project also investigates whether changing database configurations can improve performance by comparing the original (baseline) results with the tuned results.

## 2. Project Objectives

The main objectives are:

1. Compare the performance of MongoDB, PostgreSQL and CockroachDB.
2. Evaluate database performance under different workloads.
3. Investigate the effects of different dataset sizes and client thread counts.
4. Compare baseline and tuned database configurations.
5. Analyse throughput, latency, CPU usage and memory consumption.

## 3. Technologies Used

| Technology | Purpose |
|---|---|
| Python | Benchmark automation and data analysis |
| YCSB 0.17.0 | Database performance testing |
| Docker Desktop | Running database containers |
| MongoDB 4.2 | Database system |
| PostgreSQL 16 | Database system |
| CockroachDB v26.2.12 | Database system |

## 4. Experimental Configuration

### 4.1 Dataset Sizes

Three dataset sizes were used:

- 100,000 records
- 1,000,000 records
- 10,000,000 records

### 4.2 Client Threads

The following client thread settings were tested:

- 1 thread
- 10 threads
- 50 threads
- 100 threads
- 500 threads

### 4.3 YCSB Workloads

Three workloads were used to simulate different database operations.

| Workload | READ | UPDATE |
|---|---:|---:|
| Read Heavy | 95% | 5% |
| Mixed | 50% | 50% |
| Write Heavy | 5% | 95% |

Each measured benchmark run performed 100,000 operations.

Each configuration was tested twice.

## 5. Database Tuning

Database tuning was conducted to investigate whether changing database settings could improve performance.

The following configurations were modified:

| Database | Original Configuration | Tuned Configuration |
|---|---|---|
| MongoDB | Default YCSB client connection pool | 200 connections |
| PostgreSQL | shared_buffers = 128MB | shared_buffers = 1GB |
| CockroachDB | plan_cache_mode = auto | plan_cache_mode = force_generic_plan |

The baseline and tuned experiments used the same benchmark settings to allow performance comparisons.

## 6. Performance Metrics

The following metrics were collected and analysed:

- **Throughput (ops/sec):** Number of database operations completed per second.
- **READ p95 Latency:** Time taken for 95% of READ operations to complete within this value.
- **UPDATE p95 Latency:** Time taken for 95% of UPDATE operations to complete within this value.
- **CPU Usage (%):** CPU resources used during the benchmark.
- **Memory Usage (MiB):** Memory consumed during the benchmark.

## 7. Project Structure

```text
ycsb_database_comparison/
│
├── config/
│   └── Database and YCSB configurations
│
├── docker/
│   └── docker-compose.yml
│
├── workloads/
│   ├── read_heavy
│   ├── mixed
│   └── write_heavy
│
├── scripts/
│   ├── benchmark.py
│   ├── analyze_results.py
│   └── compare_baseline_tuned.py
│
├── results/
│   ├── benchmark_results.csv
│   ├── benchmark_results_run2.csv
│   ├── benchmark_results_tuning.csv
│   │
│   └── analysis_results/
│       ├── paired_baseline_vs_tuned.csv
│       ├── configuration_level_comparison.csv
│       ├── overall_database_workload_summary.csv
│       └── charts/
│
├── report/
│   └── Final project report
│
├── requirements.txt
├── .gitignore
└── README.md
```

*Note: This structure describes the intended repository layout. Adjust the paths to match your actual project folders.*

## 8. How to Run the Project

### Step 1: Start Docker Desktop

Make sure Docker Desktop is installed and running.

### Step 2: Start the Database Containers

Open a terminal in the project directory and run:

```bash
docker compose up -d
```

### Step 3: Install Python Dependencies

```bash
py -m pip install -r requirements.txt
```

### Step 4: Run the Benchmark

Run the benchmark script:

```bash
py benchmark.py
```

### Step 5: Analyse the Results

Run the analysis scripts:

```bash
py analyze_results.py
```

```bash
py compare_baseline_tuned.py
```

*Note: Run these commands from the directory containing the corresponding Python scripts. The database containers must be running before benchmarking.*

## 9. Experimental Results

The experiment produces CSV files and charts for analysing database performance.

The results include:

- Baseline benchmark results.
- Tuned benchmark results.
- Paired baseline and tuned comparisons.
- Configuration-level performance comparisons.
- Overall database and workload summaries.
- Performance charts.

These results are used to evaluate the performance differences between the three database systems.

## 10. Limitations

- Only three database systems were evaluated.
- Each benchmark configuration was repeated twice.
- Each database used one selected tuning modification.
- Performance results may vary depending on system resources and experimental conditions.

## 11. Author

DBMS Performance Comparison Project

**Tools:** Python, YCSB, Docker, MongoDB, PostgreSQL and CockroachDB

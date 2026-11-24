# SEG2102 Database Benchmark: PostgreSQL, MongoDB and CockroachDB

This project runs the **official Yahoo! Cloud Serving Benchmark (YCSB) 0.17.0** against the three database systems named in the original assignment:

- PostgreSQL — relational database
- MongoDB — document NoSQL database
- CockroachDB — NewSQL database

The Python file `benchmark.py` is an **orchestrator**. It prepares the local database containers, downloads YCSB and its PostgreSQL JDBC driver, runs the actual YCSB load/run commands, records the results, and calls `analyze_results.py` to produce comparison tables and charts. The database workloads are executed by YCSB, not by a custom Python workload generator.

## 1. What is compared?

| Assignment setting | Full experiment |
|---|---|
| Database systems | PostgreSQL, MongoDB, CockroachDB |
| Dataset sizes | 100,000; 1,000,000; 10,000,000 records |
| Workloads | Read-heavy; mixed read/write; write-heavy |
| Client threads | 1; 10; 50; 100; 500 |
| Measurements | p95 latency; throughput; database CPU; database RAM |
| Benchmark | Official YCSB 0.17.0 |
| Deployment | One database container at a time on the same Windows host |

### Workload proportions used in this project

The assignment names the workload categories but does not specify exact percentages. This project operationalises them as:

| Workload | Reads | Updates (writes) |
|---|---:|---:|
| Read-heavy | 95% | 5% |
| Mixed | 50% | 50% |
| Write-heavy | 5% | 95% |

The write-heavy workload uses YCSB **UPDATE** operations. It does not use INSERT operations during the measured phase because the dataset is loaded first and then tested. The same workload property files are used for every database.

### Other benchmark settings

The assignment does not set a record format, operation count, or repeat count. For this reproducible implementation, the project uses:

- 10 fields per record (`fieldcount=10`)
- 100 characters per field (`fieldlength=100`)
- Zipfian request distribution
- 100,000 measured operations per configuration in the full run
- 3 repetitions per configuration
- 10 YCSB threads for the data-loading phase; the assignment's 1/10/50/100/500 client levels are used for measured runs

These are implementation choices, not requirements stated in the assignment brief. Confirm them with your group/lecturer and make sure the final methodology describes the settings you actually use.

## 2. What is needed?

Use a Windows 10/11 computer with:

1. **Python 3.10 or newer** — Python 3.13 is suitable.
2. **Java JDK 11** — required to run YCSB. [Download Eclipse Temurin JDK 11](https://adoptium.net/temurin/releases/?version=11). Make sure the `java` command works in Command Prompt.
3. **Docker Desktop** — use the WSL 2 backend and make sure Docker Desktop is running.
4. **At least 40 GB of free disk space** is recommended for the full 10-million-record tests and temporary database files.
5. **At least 8 GB of RAM allocated to Docker Desktop** is recommended. The full experiment can be heavy. Start with the quick test before attempting it.

The benchmark containers publish their ports on `127.0.0.1` only. CockroachDB uses insecure mode and the local PostgreSQL/MongoDB test instances do not use production security settings. This setup is for coursework testing only. MongoDB is pinned to 4.2.25 because YCSB 0.17.0 lists MongoDB 4.2 among its verified versions; MongoDB 4.2 is end-of-life and is used here only as an isolated local test service, not for production or internet-facing use.

## 3. First-time setup (Windows - easiest method)

1. Download and extract this project ZIP.
2. Install **Java JDK 11** and **Docker Desktop** once. Docker Desktop should use its WSL 2 backend. If Windows asks to enable WSL or restart, follow the installer instructions.
3. Open Docker Desktop and wait until it says it is running.
4. Double-click **`START_HERE.bat`**. Do not type these commands into Python IDLE.
5. Choose `1` to prepare the private Python environment and install the chart package.
6. Choose `2` to check Java and Docker.
7. Choose `3` to run a small test first. Choose `4` only after the quick test succeeds.

`START_HERE.bat` is a simple menu. It can create the project's `.venv`, install Python requirements, try to open Docker Desktop if it is installed but closed, run the quick/full benchmark, regenerate charts, and open the results folder. It cannot install Docker Desktop or Java automatically; use menu options 8 and 9 to open their official download pages.

Required software:
- Python 3.10 or newer (Python 3.13 is suitable).
- Java JDK 11. YCSB 0.17.0's release notes specify JDK 8 or 11 as the tested versions.
- Docker Desktop for Windows with Docker Compose.
- At least 8 GB RAM allocated to Docker Desktop is recommended; 40 GB free storage is recommended for the full experiment.

## 4. Run a small test first

Double-click `run_quick.bat` or select option 3 in `START_HERE.bat`.

```bat
.venv\Scripts\python.exe benchmark.py --quick
```

The quick test uses 10,000 records, 1 and 10 client threads, one run per setting, and all three databases. It checks whether the database containers and YCSB connections work. **Do not use quick-test values as the final assignment results.**

## 5. Run the full assignment experiment

After the quick test succeeds, double-click `run_full.bat` or select option 4 in `START_HERE.bat`.

```bat
.venv\Scripts\python.exe benchmark.py --full
```

The full experiment tests all three databases, all three dataset sizes, all three workloads, all five client levels, and three repetitions. It can take a long time, especially when loading 10 million records.

To run only a subset while troubleshooting, use for example:

```bat
.venv\Scripts\python.exe benchmark.py --quick --databases mongodb,cockroachdb
```

The default `--full` run includes PostgreSQL because the original assignment scope names PostgreSQL, MongoDB and CockroachDB. Do not remove PostgreSQL from the submitted experiment unless the lecturer/group has approved a scope change.

## 6. Where are the results?

After a successful run, open the `results` folder:

```text
results/
  benchmark_results.csv
  summary.csv
  charts/
    p95_latency_100000.png
    throughput_100000.png
    cpu_100000.png
    memory_100000.png
    ... charts for the other dataset sizes
  logs/
    ... raw YCSB output logs
```

- `benchmark_results.csv` contains one row for each individual run.
- `summary.csv` groups the runs by database, dataset size, workload and client count.
- `charts/` contains comparison charts. Each chart has three panels: read-heavy, mixed and write-heavy.
- `logs/` contains the original YCSB output for checking individual runs.

`p95_latency` in `summary.csv` is the **median of the separate run-level p95 measurements**, not an arithmetic average of percentiles. Throughput, CPU and memory are shown as averages across repetitions. Keep the run-level CSV and raw logs as supporting evidence.

## 7. Upload to GitHub

Upload the project source files and folders to your public GitHub repository. After the experiment finishes, also upload:

- `results/benchmark_results.csv`
- `results/summary.csv`
- the PNG files inside `results/charts/`

You may also upload selected raw log files from `results/logs/`, but do not upload database data directories or the downloaded YCSB archive. The `README.md` on GitHub should explain how to run the benchmark and show links to the final CSV files and charts.

Example Markdown to add to your repository README after the files exist:

```markdown
## Benchmark results

[Download detailed results](results/benchmark_results.csv)

[Download summary](results/summary.csv)

### p95 latency
![p95 latency](results/charts/p95_latency_100000.png)

### Throughput
![Throughput](results/charts/throughput_100000.png)

### CPU usage
![CPU usage](results/charts/cpu_100000.png)

### Memory usage
![Memory usage](results/charts/memory_100000.png)
```

Do not add example or invented numbers. GitHub should show the measurements generated on your own computer.

## 8. Important scope note: consistency propagation

The original report describes a **single-node** test environment but also lists inter-node consistency propagation time as a metric. A single-node test cannot measure propagation between nodes. This project therefore measures the quantitative performance metrics p95 latency, throughput, CPU and RAM. Discuss consistency, data integrity and access control from database architecture/literature unless your group changes the setup to a multi-node experiment and actually measures propagation.

## 9. Stop / remove the test containers

The benchmark runner tests one database at a time and removes its temporary database volume after its results have been saved. To manually stop any containers left behind after an interrupted run, double-click `stop_databases.bat` or run:

```bat
docker compose -p seg2102-ycsb-comparison -f docker-compose.yml down --volumes --remove-orphans
```

**Warning:** `--volumes` deletes the local benchmark database data. It does not delete the CSV results or charts in `results/`.

## 10. Troubleshooting

- **`java` is not recognised:** install JDK 11, restart Command Prompt, and run `java -version`.
- **Docker is not running:** open Docker Desktop and wait for it to finish starting.
- **Port already in use:** close any other local MongoDB/PostgreSQL/CockroachDB service using ports 27017, 5432 or 26257.
- **YCSB fails:** open the matching text file in `results/logs/` and inspect the end of the output.
- **Full run is too heavy:** use `run_quick.bat` first, then run a subset with `--databases`. Do not claim that a subset is the complete experiment.
- **No charts appear:** run `py -m pip install -r requirements.txt` and then `py analyze_results.py`.

## References and technical documentation

- [Official YCSB repository and Windows usage](https://github.com/brianfrankcooper/YCSB)
- [YCSB MongoDB binding](https://github.com/brianfrankcooper/YCSB/blob/master/mongodb/README.md)
- [YCSB JDBC binding](https://github.com/brianfrankcooper/YCSB/blob/master/jdbc/README.md)
- [CockroachDB PostgreSQL wire protocol compatibility](https://www.cockroachlabs.com/docs/stable/architecture/sql-layer.html)
- [PostgreSQL JDBC driver](https://jdbc.postgresql.org/)
- [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/)

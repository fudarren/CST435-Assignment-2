# Distributed WordCount with Docker and Apache Hadoop

This project runs a WordCount application on a local Apache Hadoop cluster using Docker Compose. It supports single-worker and multi-worker configurations.

## Installation

### 1. Install Git

Download and install [Git](https://git-scm.com/downloads/), then verify it:

```powershell
git --version
```

### 2. Install Docker

On Windows, install [Docker Desktop](https://www.docker.com/products/docker-desktop/) with Linux containers and the WSL 2 backend. Check WSL 2 with:

```powershell
wsl --version
wsl --status
```

If WSL is not installed, run PowerShell as Administrator and use:

```powershell
wsl --install
```

On macOS, follow the [Docker Desktop installation guide](https://docs.docker.com/desktop/setup/install/mac-install/). On Ubuntu, follow the [Docker Engine installation guide](https://docs.docker.com/engine/install/ubuntu/) and install the Compose plugin.

Start Docker Desktop and verify Docker and Compose:

```powershell
docker --version
docker compose version
docker info
docker run --rm hello-world
```

Docker Compose is included with Docker Desktop. Hadoop and Java run inside the Docker containers, so they do not need to be installed directly on the host computer.

### 3. Clone the repository

Clone the repository and enter its directory:

```powershell
git clone https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
cd YOUR_REPOSITORY
```

### 4. Build the Hadoop image

Run these commands from the folder containing `docker-compose.yaml`:

```powershell
docker compose config
docker compose build
```

## Run a single-worker cluster

Start the services:

```powershell
docker compose up -d --scale datanode=1 --scale nodemanager=1
docker compose ps
```

Verify that Hadoop has one active DataNode and one active NodeManager:

```powershell
docker compose exec namenode hdfs dfsadmin -report
docker compose exec resourcemanager yarn node -list
```

Dashboards:

- NameNode: http://localhost:9870
- ResourceManager: http://localhost:8088

## Test WordCount

Create and populate an HDFS input directory:

```powershell
docker compose exec namenode hdfs dfs -mkdir -p /cst435/input
"apple banana apple" | docker compose exec -T namenode hdfs dfs -put - /cst435/input/sample.txt
```

Run Hadoop's built-in WordCount example:

```powershell
docker compose exec namenode hadoop jar /opt/hadoop/share/hadoop/mapreduce/hadoop-mapreduce-examples-3.5.0.jar wordcount /cst435/input /cst435/output-test
docker compose exec namenode hdfs dfs -cat /cst435/output-test/part-r-00000
```

Expected output:

```text
apple   2
banana  1
```

Use a new output directory for each run because Hadoop will not overwrite an existing output directory.

## Run with three workers

After the single-worker test succeeds:

```powershell
docker compose up -d --scale datanode=3 --scale nodemanager=3
docker compose ps
```

Verify that three DataNodes and three NodeManagers are active:

```powershell
docker compose exec namenode hdfs dfsadmin -report
docker compose exec resourcemanager yarn node -list
```

The sample file is small and may use only one Map task. Performance tests should use a larger dataset.

## Stop and resume

Stop the containers while preserving their current state:

```powershell
docker compose stop
```

Resume them later with:

```powershell
docker compose start
docker compose ps
```

## Contribution workflow

| Member | Main responsibility |
| --- | --- |
| 1 | Docker, Hadoop configuration, and local cluster infrastructure |
| 2 | Python mapper/reducer and input datasets |
| 3 | Benchmarks, runtime comparisons, and graphs |
| 4 | Integration, documentation, and report |

The current smoke test uses Java WordCount. Python mapper and reducer scripts can be integrated later using [Hadoop Streaming](https://hadoop.apache.org/docs/r3.5.0/hadoop-streaming/HadoopStreaming.html).

## Documentation

- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Docker Compose](https://docs.docker.com/reference/cli/docker/compose/)
- [Apache Hadoop 3.5.0](https://hadoop.apache.org/docs/r3.5.0/)
- [Apache Hadoop Docker example](https://github.com/apache/hadoop/tree/docker-hadoop-3.5.0)

Infrastructure files are adapted from the Apache Software Foundation's Hadoop Docker example. Retain the applicable Apache License 2.0 headers and notices in copied files.

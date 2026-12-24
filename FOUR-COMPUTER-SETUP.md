# CST435 — Four physical computers / four Hadoop workers

**Status:** Example deployment configuration derived from the Apache Hadoop 3.5.0 Docker example. YAML parsed successfully, but has **not** been run on your four computers. Prove connectivity first.

## Intended topology

- Computer 1 (coordinator + worker 1): Docker containers `namenode`, `resourcemanager`, `datanode-1`, `nodemanager-1`.
- Computer 2 (worker 2): `datanode-2`, `nodemanager-2`.
- Computer 3 (worker 3): `datanode-3`, `nodemanager-3`.
- Computer 4 (worker 4): `datanode-4`, `nodemanager-4`.
- Four physical machines, ten Hadoop service containers, one HDFS/YARN cluster.

All four must be on the same trusted local LAN, or on an already secured network that allows direct host-to-host communications. Do not do this on an isolated guest Wi-Fi.

## Prerequisites (all computers)

- Docker Engine with Linux containers and Docker Compose. On Windows, Docker Desktop provides both: https://docs.docker.com/desktop/setup/install/windows-install/
- Git: https://git-scm.com/downloads
- The same GitHub team repository containing the original Apache-derived `Dockerfile` and `log4j.properties`, plus the files in this ZIP.
- Networking note: multi-node Swarm is documented for *directly reachable Linux Docker hosts*, and Docker Desktop on Windows uses a VM/WSL 2 network. Before committing to this path, **test Swarm join AND cross-host overlay ping**. If either fails, the supported fallback is a bridged Linux VM on each physical Windows laptop, running Docker Engine inside it. It is still four physical computers, not one.
- Suggested machine allocation: at least 8 GB RAM per physical computer; 16 GB preferred for Computer 1. Leave enough RAM for Windows. This is a capacity planning starting point, not an Apache minimum.

## 0. Prepare GitHub (Computer 1)

Keep the *original* working local Compose file. Copy these new files into the **root** of the group repository:

- `compose-master.yaml`
- `compose-worker.yaml`
- `config` (back up the previous `config` first; this file adds consistent persistent HDFS paths and explicit `/opt/hadoop` MapReduce environment values)
- `worker.env.example`
- `FOUR-COMPUTER-SETUP.md`

Do **not** remove your original `Dockerfile` or `log4j.properties`. Copy the rules in `.gitignore.additions` into `.gitignore`. Never commit `.env` or Swarm join tokens.

From PowerShell in the repository:

```powershell
git status
git add .
git commit -m "Add four-machine Hadoop deployment"
git push origin main
```

On all four computers, clone the project to any writable folder:

```powershell
git clone https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
cd YOUR_REPOSITORY
```

Only run the next commands from each person's local repository directory.

## 1. Check LAN and Docker (all four)

On Windows PowerShell:

```powershell
ipconfig
docker version
docker compose version
docker info --format '{{.OSType}} / {{.Swarm.LocalNodeState}}'
```

Confirm `linux` operating-system type. Record each Windows LAN IPv4 address; e.g., Computer 1 `192.168.1.10`, Computer 2 `.11`, Computer 3 `.12`, Computer 4 `.13` **are examples, not real addresses**.

Test LAN reachability using the actual addresses:

```powershell
ping <OTHER_COMPUTER_LAN_IP>
```

Note that Windows firewalls can block ICMP pings; check local firewall/network policy if the machines cannot connect. Obtain stable addresses through router DHCP reservations, if possible.

Docker Swarm requires these open on your trusted LAN **between the Docker Engine hosts**: TCP 2377; TCP/UDP 7946; UDP 4789. Do not expose them to the internet.

Official: https://docs.docker.com/engine/swarm/swarm-tutorial/

## 2. Establish Swarm membership (Computer 1 manager; others workers)

Only on Computer 1:

```powershell
docker swarm init --advertise-addr <REACHABLE_ENGINE_IP>
docker swarm join-token worker
```

`<REACHABLE_ENGINE_IP>` must be assigned to a network interface of the actual Docker Engine and reachable from other Engines. **On Windows Docker Desktop, the Windows LAN IP may NOT be bound inside its Linux VM.** If `swarm init` fails with address-not-assigned, or other nodes cannot reach 2377, stop and use a bridged Linux VM per physical laptop; do not assume adding a Windows firewall exception fixes VM NAT.

On each friend computer, run the exact `docker swarm join ...` command printed by the manager, replacing nothing except the address if the manager's output requests it. Never upload the token to GitHub.

On Computer 1:

```powershell
docker node ls
```

Success: **four Ready Docker Engines**. Next prove the multi-host data network, which is a separate checkpoint.

## 3. Create shared overlay network and test actual cross-host packets

Computer 1:

```powershell
docker network create --driver overlay --attachable cst435-mesh
```

Computers 2, 3, and 4, one command per host with its own number:

```powershell
# Computer 2
docker run -d --name cst435-probe-2 --network cst435-mesh alpine:3.20 sleep 1800
# Computer 3
docker run -d --name cst435-probe-3 --network cst435-mesh alpine:3.20 sleep 1800
# Computer 4
docker run -d --name cst435-probe-4 --network cst435-mesh alpine:3.20 sleep 1800
```

Computer 1:

```powershell
docker run --rm --network cst435-mesh alpine:3.20 ping -c 3 cst435-probe-2
docker run --rm --network cst435-mesh alpine:3.20 ping -c 3 cst435-probe-3
docker run --rm --network cst435-mesh alpine:3.20 ping -c 3 cst435-probe-4
```

Do not start Hadoop until all three pings succeed. On each friend computer, remove its own probe container:

```powershell
docker rm -f cst435-probe-2  # change 2 to that computer's number
```

Official: https://docs.docker.com/engine/network/drivers/overlay/

## 4. Build Docker image (all four, once)

In the root of the same GitHub repository:

```powershell
docker compose -f compose-master.yaml config  # Computer 1 only
docker compose -f compose-master.yaml build   # Computer 1 only
```

Computers 2, 3, 4 each create a **local-only** `.env` file in the repo root, with their own ID:

```powershell
# Computer 2 only
Set-Content .env 'WORKER_ID=2'
# Computer 3 only
Set-Content .env 'WORKER_ID=3'
# Computer 4 only
Set-Content .env 'WORKER_ID=4'
```

On each friend computer:

```powershell
docker compose -f compose-worker.yaml config
docker compose -f compose-worker.yaml build
```

Your repository must include the original `Dockerfile` and `log4j.properties`. Build Hadoop 3.5.0 image locally on EACH computer (the package does not require a registry).

## 5. Bring up Computer 1 (master + worker 1)

Only Computer 1:

```powershell
docker compose -f compose-master.yaml up -d
docker compose -f compose-master.yaml ps
docker compose -f compose-master.yaml exec namenode hdfs dfsadmin -report
docker compose -f compose-master.yaml exec resourcemanager yarn node -list
```

Expected at this stage: `Live datanodes (1)` and one registered NodeManager. The first boot needs time to format NameNode metadata, then register workers. Check logs if still zero:

```powershell
docker compose -f compose-master.yaml logs --tail=100 namenode
docker compose -f compose-master.yaml logs --tail=100 datanode1
```

Because this config uses named volumes mounted at `/data`, Hadoop metadata and data are preserved across `docker compose stop` / `start` and ordinary container recreation, provided you preserve both volumes. **Do not run `docker compose down -v`**.

## 6. Bring up worker computers 2, 3 and 4

Each friend, in their own repository with their own `WORKER_ID`:

```powershell
docker compose -f compose-worker.yaml up -d
docker compose -f compose-worker.yaml ps
docker compose -f compose-worker.yaml logs --tail=50 datanode
docker compose -f compose-worker.yaml logs --tail=50 nodemanager
```

They should see their uniquely named two containers running. If names do not match their assignment, check `.env` and stop before proceeding.

Computer 1 verifies the **one shared Hadoop cluster**:

```powershell
docker compose -f compose-master.yaml exec namenode hdfs dfsadmin -report
docker compose -f compose-master.yaml exec resourcemanager yarn node -list
```

Target: `Live datanodes (4)`, `Total Nodes:4`. Cross-check Docker: Computer 1 `docker ps` has four Hadoop service containers; Computers 2/3/4 `docker ps` have two each.

## 7. Test HDFS and built-in Java WordCount (Computer 1)

```powershell
docker compose -f compose-master.yaml exec namenode hdfs dfs -mkdir -p /cst435/input
"apple banana apple" | docker compose -f compose-master.yaml exec -T namenode hdfs dfs -put - /cst435/input/sample.txt
docker compose -f compose-master.yaml exec namenode hdfs dfs -cat /cst435/input/sample.txt
```

Run Java WordCount as a **service test** (your teammate's Python implementation comes later):

```powershell
docker compose -f compose-master.yaml exec namenode hadoop jar /opt/hadoop/share/hadoop/mapreduce/hadoop-mapreduce-examples-3.5.0.jar wordcount /cst435/input /cst435/output-smoke-01
docker compose -f compose-master.yaml exec namenode hdfs dfs -cat /cst435/output-smoke-01/part-r-00000
```

Expected results `apple 2`, `banana 1`. Use a fresh output directory for every subsequent run.

Note that a tiny file creates only one map split and **does not prove all four machines processed anything**. Your benchmark dataset must be large enough to create many map tasks.

## 8. Prove actual four-machine processing

- Member 2 contributes Python Mapper and Reducer, run through Hadoop Streaming after verifying Python exists on the worker image (`docker exec nodemanager-2 python3 --version`). If missing, update the shared Dockerfile to install Python and rebuild the image on ALL hosts before restarting services.
- Member 3 prepares a 512 MB–1 GB dataset or another appropriately sized input and checks `Launched map tasks` in job counters.
- From Computer 1 watch the ResourceManager web UI at `http://localhost:8088`, and inspect which NodeManagers were assigned tasks. Collect logs on Computers 2–4 to prove work executed remotely.
- Having four registered NodeManagers is not itself proof that all four ran map tasks.

## 9. Compare one vs four physical machines

Recommended first comparison:
1. Start only Computer 1 and upload the real benchmark dataset while only `datanode-1` is registered. This ensures your initial input blocks are on the computer you will use for the 1-worker baseline (replication factor 1). Do the baseline runs first, with different output paths.
2. Join/start Computers 2–4. Run the same input and application with four registered NodeManagers; repeat with different output paths.
3. Be transparent that with replication factor 1 the blocks may remain on Computer 1 and the multi-worker case may incur remote HDFS reads. That is part of this deployment's network overhead, not purely a CPU speedup comparison.
4. Record job elapsed time from YARN as the primary metric, and total PowerShell duration as a secondary metric. Repeat at least three times in each configuration; document dataset size, splits, hardware/RAM/CPU, workers used, and any caching effects.
5. To make more extensive repeatable comparisons later, develop a controlled input-staging and HDFS replication protocol; avoid stopping DataNodes that hold the only copy of a block.

**Never remove and recreate a NameNode without preserving its original persistent storage**; otherwise DataNodes may have incompatible cluster IDs (as you experienced before).

## 10. Stop / resume

On Computer 1:

```powershell
docker compose -f compose-master.yaml stop
docker compose -f compose-master.yaml start
```

On Computers 2–4:

```powershell
docker compose -f compose-worker.yaml stop
docker compose -f compose-worker.yaml start
```

For a normal shutdown, stop Workers 2–4 before stopping Computer 1; when resuming, start Computer 1 first then the other workers. Avoid `down -v`, `docker volume prune`, NameNode formatting, and deleting volumes.

## 11. Troubleshooting

**`docker swarm init` fails with a non-local advertised IP or other hosts can't join:** Windows Docker Desktop virtual network likely not directly reachable. Do not skip over this. Use a Linux Docker Engine on each physical laptop, such as Ubuntu VM with a bridged NIC (see https://docs.docker.com/engine/swarm/swarm-tutorial/).

**`docker node ls` has 4 Ready nodes but overlay ping fails:** Confirm 7946 TCP/UDP and 4789 UDP across the actual Engine host interfaces, trusted LAN, firewall rules, Docker Desktop VM routing and network isolation. Don't start Hadoop until ping succeeds.

**`Incompatible clusterIDs`:** NameNode and DataNode storage metadata are from different HDFS clusters. Stop; do not delete or format volumes with needed data. For an entirely disposable lab cluster only, recreate the complete cluster's HDFS storage in a controlled way.

**`ClassNotFoundException: MRAppMaster`:** Check `HADOOP_MAPRED_HOME=/opt/hadoop` in all three MAPRED-SITE.XML environment settings and restart/recreate only as needed without deleting volumes.

**`Live datanodes (4)` but fewer than 4 NodeManagers:** Inspect YARN NodeManager logs, confirm overlay DNS `resourcemanager` resolves and `yarn.nodemanager.hostname` is unique on each machine.

**Python 3 not found:** Extend the Dockerfile to install Python 3 consistently across all four hosts before running Hadoop Streaming. The bundled Java example doesn't require Python.

## Official references

- Apache Hadoop 3.5.0 Docker branch: https://github.com/apache/hadoop/tree/docker-hadoop-3.5.0
- Apache Hadoop cluster setup: https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-common/ClusterSetup.html
- Apache Hadoop Streaming: https://hadoop.apache.org/docs/r3.5.0/hadoop-streaming/HadoopStreaming.html
- Docker Swarm tutorial: https://docs.docker.com/engine/swarm/swarm-tutorial/
- Docker overlay networking: https://docs.docker.com/engine/network/drivers/overlay/
- Docker Compose networking: https://docs.docker.com/compose/how-tos/networking/
- Docker Desktop Windows: https://docs.docker.com/desktop/setup/install/windows-install/

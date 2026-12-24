# CST435 Assignment 2 — Four GCP VMs / three Hadoop workers

This is a lab setup, not a production/security-hardened Hadoop cluster. It has **not yet been tested on your GCP account**. The Docker Compose YAML has been parsed successfully. Keep Hadoop ports private to the GCP VPC.

## Architecture

- `cst435-master` (`10.42.0.10`) runs only the HDFS NameNode and YARN ResourceManager.
- `cst435-worker2` (`10.42.0.11`), `cst435-worker3` (`10.42.0.12`) and
  `cst435-worker4` (`10.42.0.13`) each run a DataNode and NodeManager.
  The VM names are unchanged from the earlier deployment.
- Private custom VPC: cst435-vpc; subnet: cst435-subnet 10.42.0.0/24
- OS: Ubuntu 24.04 LTS; Docker Engine + Compose; Apache Hadoop 3.5.0
- Linux Docker `network_mode: host`: no Swarm or overlay network required.

## Prerequisites

Check GCP billing/trial credit and cost estimate first; four e2-standard-2 VMs incur charges. Set budget alerts (these are NOT spending caps). Use Cloud Shell (top-right terminal icon in Google Cloud Console) for `gcloud` commands. Choose a zone with capacity/quota for four VMs (example uses `asia-southeast1-b`).

## 1. Cloud Shell: set project, network and firewall

```bash
export PROJECT_ID="REPLACE_WITH_YOUR_PROJECT_ID"
export REGION="asia-southeast1"
export ZONE="asia-southeast1-b"
gcloud config set project "$PROJECT_ID"
gcloud services enable compute.googleapis.com iap.googleapis.com

gcloud compute networks create cst435-vpc --subnet-mode=custom
gcloud compute networks subnets create cst435-subnet \
  --network=cst435-vpc --region="$REGION" --range=10.42.0.0/24

# Only VMs tagged cst435-node can initiate internal traffic to other tagged VMs.
gcloud compute firewall-rules create cst435-internal \
  --network=cst435-vpc --direction=INGRESS --action=ALLOW \
  --rules=tcp,udp,icmp --source-tags=cst435-node --target-tags=cst435-node

# SSH via Google IAP, not open SSH from the public internet.
gcloud compute firewall-rules create cst435-iap-ssh \
  --network=cst435-vpc --direction=INGRESS --action=ALLOW \
  --rules=tcp:22 --source-ranges=35.235.240.0/20 --target-tags=cst435-node
```

You need permissions to create VMs/firewall rules and to use IAP TCP forwarding. If SSH fails with a permission error, ask the project owner to grant the appropriate IAP-secured Tunnel User role. Do **not** create public firewall rules for Hadoop ports.

## 2. Cloud Shell: create four VMs

```bash
gcloud compute instances create cst435-master \
  --zone="$ZONE" --machine-type=e2-standard-2 \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
  --subnet=cst435-subnet --private-network-ip=10.42.0.10 \
  --boot-disk-size=35GB --boot-disk-type=pd-balanced --tags=cst435-node

for i in 2 3 4; do
  gcloud compute instances create "cst435-worker${i}" \
    --zone="$ZONE" --machine-type=e2-standard-2 \
    --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
    --subnet=cst435-subnet --private-network-ip="10.42.0.$((9+i))" \
    --boot-disk-size=30GB --boot-disk-type=pd-balanced --tags=cst435-node
done

gcloud compute instances list --filter='name~cst435-'
```

These VMs may receive ephemeral external IPs by default to download packages; only IAP SSH ingress and internal tagged-host ingress were explicitly allowed in the new VPC. Public IPv4 and disks can incur charges. Use the pricing calculator.

If VM creation fails with `QUOTA_EXCEEDED` or `ZONE_RESOURCE_POOL_EXHAUSTED`, check quotas/zone or use a different suitable zone consistently; do not silently assume the VMs were created.

## 3. Install Docker on all four Ubuntu VMs

Connect to each using **Cloud Shell**, changing the VM name:

```bash
gcloud compute ssh cst435-master --zone="$ZONE" --tunnel-through-iap
# or cst435-worker2, cst435-worker3, cst435-worker4
```

Now inside the Ubuntu VM terminal (not Cloud Shell):

```bash
sudo apt update
sudo apt install -y ca-certificates curl git python3
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF2
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF2
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo docker run --rm hello-world
sudo docker compose version
```

Docker official source: https://docs.docker.com/engine/install/ubuntu/

## 4. Update the team repository on each Ubuntu VM

Use the existing checkout if the VMs are already provisioned; do not recreate them. If needed, clone the team repository using your normal GitHub authentication:

```bash
git clone https://github.com/fudarren/CST435-Assignment-2.git
cd CST435-Assignment-2
```

On all four VMs, update to the same merged commit:

```bash
git status --short
git switch main
git pull --ff-only origin main
git rev-parse --short HEAD
```

Preserve any VM-specific edits before pulling. The example uses master IP `10.42.0.10`; if your existing VPC uses a different address, make sure the NameNode and ResourceManager addresses in `config.gcp` match on all four VMs before deployment. Keep Hadoop ports private to the VPC.

On each **worker** VM, make sure its persistent directory exists and is writable by the Hadoop container user. Verify the UID/GID with `id` inside your image if it differs from the example:

```bash
sudo mkdir -p /srv/cst435/data-store
sudo chown 1000:100 /srv/cst435/data-store
```

On the **master VM only**:

```bash
sudo mkdir -p /srv/cst435/name-store
sudo chown 1000:100 /srv/cst435/name-store
mkdir -p datasets results/gcp
sudo chown 1000:100 results/gcp
```

## 5. Update the dedicated master

**Before removing the previous master-side worker**, back up any HDFS data you need while that DataNode is reachable. With replication set to 1, some blocks may exist only on that DataNode. Do not delete the old `/srv/cst435/data-store` or the NameNode store. For an existing cluster, use the same Compose project name and checkout as before; inspect the containers before removing orphans.

On `cst435-master`:

```bash
sudo docker compose -f compose-master.gcp.yaml config
sudo docker compose -f compose-master.gcp.yaml build
sudo docker compose -f compose-master.gcp.yaml up -d --remove-orphans
sudo docker compose -f compose-master.gcp.yaml ps
sudo docker compose -f compose-master.gcp.yaml exec -T namenode hdfs getconf -confKey fs.defaultFS
```

Expect only `namenode` and `resourcemanager` in this project, and the correct private HDFS URL. The runner is configured to initialize a new NameNode using `/data/name`. Do not reformat an existing NameNode; it changes the cluster identity. If the NameNode is stuck in safe mode after migrating and reports missing blocks, resolve the old HDFS data first; do not force safe mode off to hide the problem.

## 6. Prepare the worker VMs and start the baseline worker

Set `WORKER_IP` in each worker's own `.env` before running Compose (for the
example network: `10.42.0.11` on worker2, `10.42.0.12` on worker3, and
`10.42.0.13` on worker4). Preserve any existing `.env` settings.
On each worker VM, from its team repository directory:

```bash
sudo docker compose -f compose-worker.gcp.yaml config
sudo docker compose -f compose-worker.gcp.yaml build
```

For the one-worker baseline, run the following **only on worker2**. Stop the
worker Compose services on worker3 and worker4 if they were already running.

```bash
sudo docker compose -f compose-worker.gcp.yaml up -d
sudo docker compose -f compose-worker.gcp.yaml ps
sudo docker compose -f compose-worker.gcp.yaml logs --tail=120 datanode
sudo docker compose -f compose-worker.gcp.yaml logs --tail=120 nodemanager
```

## 7. Run a Python Streaming smoke test from the master

```bash
sudo docker compose -f compose-master.gcp.yaml exec -T namenode yarn node -list -states RUNNING
sudo docker compose -f compose-master.gcp.yaml exec -T namenode hdfs dfsadmin -report -live
sudo docker compose -f compose-master.gcp.yaml exec -T namenode hdfs dfsadmin -safemode get
python3 wordcount/prepare_dataset.py --source synthetic --sizes 1MB --names gcp-smoke --parts 2 --out datasets
sudo python3 benchmarks/benchmark.py --gcp --workers 1 --dataset-path datasets/gcp-smoke \
  --warmups 0 --repetitions 1 --readiness-timeout 900 \
  --output-dir results/gcp/raw --experiment-id gcp-smoke-01
```

Expect 1 running NodeManager, 1 live DataNode on worker2 and safe mode off. After a stop, HDFS may count a departed node as live until its heartbeat expires; wait for both reports to agree. If a node fails to register, check its Compose logs, `.env`, private network and any VM-specific config changes. The smoke trial must finish with validated output before taking measurements.

## 8. Benchmark 1, 2 and 3 workers

On the master, generate the dataset once. Keep the master services, Hadoop configuration, dataset, reducer count and image unchanged during the series. Do not run other jobs at the same time.

```bash
python3 wordcount/prepare_dataset.py --source synthetic --sizes 100MB --names medium --parts 8 --out datasets
series=gcp-medium-01
# With only worker2 active:
sudo python3 benchmarks/benchmark.py --gcp --workers 1 --warmups 1 --repetitions 5 \
  --readiness-timeout 900 --output-dir results/gcp/raw --experiment-id "$series-1w"
# On worker3, start its worker Compose project, then on the master:
sudo python3 benchmarks/benchmark.py --gcp --workers 2 --warmups 1 --repetitions 5 \
  --readiness-timeout 900 --output-dir results/gcp/raw --experiment-id "$series-2w"
# On worker4, start its worker Compose project, then on the master:
sudo python3 benchmarks/benchmark.py --gcp --workers 3 --warmups 1 --repetitions 5 \
  --readiness-timeout 900 --output-dir results/gcp/raw --experiment-id "$series-3w"
```

Use `sudo docker compose -f compose-worker.gcp.yaml up -d` on each VM when adding it. Check the hostnames in both cluster reports, not just the counts: at full scale, expect worker2, worker3 and worker4, with no master entry. The benchmark checks the worker counts and rejects a live DataNode at the master IP. It uploads the same bytes to a fresh HDFS namespace at each scale and validates every result against the Python reference. Only the Hadoop job is timed. Raw logs and downloaded outputs are separate from the historical local results. Use a new series ID when repeating. If a trial fails, inspect the JSONL records for the error before rerunning with a new ID; use only the completed runs for the final comparison.

On a machine with the benchmark plotting dependencies installed (on Ubuntu, install them in a Python virtual environment), analyze only the three successful cloud logs:

```bash
python3 benchmarks/analyze.py --dataset medium --workers 1 2 3 \
  --input "results/gcp/raw/$series-1w.jsonl" "results/gcp/raw/$series-2w.jsonl" "results/gcp/raw/$series-3w.jsonl" \
  --output-dir results/gcp/processed --graphs-dir results/gcp/graphs
```

Check for five valid measured trials at each worker count. Copy the completed
logs, tables, graphs and selected validated output back into the team checkout
and commit them under `results/gcp/`. Update the report and demo with the cloud
numbers. Do not combine them with the existing single-host results.

## 9. Stopping, restarting and preventing charges

Stop Hadoop gracefully inside VMs as needed: `sudo docker compose -f compose-master.gcp.yaml stop` or `sudo docker compose -f compose-worker.gcp.yaml stop`.

The GCP benchmark leaves its HDFS data in place. If you need to free space,
use the exact `hdfs_benchmark_root` from that run's JSONL log to remove only
its benchmark subtree once its evidence is backed up.

From Cloud Shell:

```bash
gcloud compute instances stop cst435-master cst435-worker2 cst435-worker3 cst435-worker4 --zone="$ZONE"
```

Stopping VMs suspends VM CPU billing but disks and some external IP resources can still incur charges. For permanent cleanup, after backing up everything needed, delete the four VMs and inspect retained disks, IP addresses, firewall rules and the VPC. Deletion is irreversible for data not backed up.

## 10. Evidence for report

- Cloud Console showing four separate VMs with internal IPs
- Hostname and `docker compose ps` on each VM
- `hdfs dfsadmin -report -live` showing 3 live DataNodes
- `yarn node -list -states RUNNING` showing 3 NodeManagers
- Successful WordCount output and counters
- YARN job/task assignments demonstrating tasks run on multiple VMs
- 1/2/3-worker elapsed time table, multiple repetitions, speedup and efficiency

## Official documentation

- Google Compute Engine create instance: https://docs.cloud.google.com/compute/docs/create-linux-vm-instance
- GCP private IP addresses: https://docs.cloud.google.com/compute/docs/ip-addresses
- Firewall rules: https://docs.cloud.google.com/firewall/docs/using-firewalls
- SSH through IAP: https://docs.cloud.google.com/compute/docs/connect/ssh-using-iap
- Docker Engine on Ubuntu: https://docs.docker.com/engine/install/ubuntu/
- Apache Hadoop 3.5.0 Docker: https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-common/HadoopDocker.html
- Apache Hadoop 3.5.0 cluster setup: https://hadoop.apache.org/docs/r3.5.0/hadoop-project-dist/hadoop-common/ClusterSetup.html
- Apache Hadoop Streaming: https://hadoop.apache.org/docs/r3.5.0/hadoop-streaming/HadoopStreaming.html
- Google Billing budgets: https://docs.cloud.google.com/billing/docs/how-to/budgets

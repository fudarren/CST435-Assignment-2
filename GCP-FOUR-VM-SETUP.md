# CST435 Assignment 2 — Four GCP VMs / four Hadoop workers

This is a lab setup, not a production/security-hardened Hadoop cluster. It has **not yet been tested on your GCP account**. The Docker Compose YAML has been parsed successfully. Keep Hadoop ports private to the GCP VPC.

## Architecture

- cst435-master — 10.42.0.10 — Hadoop NameNode, YARN ResourceManager, Worker 1 (DataNode+NodeManager)
- cst435-worker2 — 10.42.0.11 — Worker 2 (DataNode+NodeManager)
- cst435-worker3 — 10.42.0.12 — Worker 3 (DataNode+NodeManager)
- cst435-worker4 — 10.42.0.13 — Worker 4 (DataNode+NodeManager)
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

## 4. Clone team repo and add deployment files (on each Ubuntu VM)

Your GitHub team repository needs to contain the original Apache `Dockerfile` and `log4j.properties` from branch `docker-hadoop-3.5.0`, plus the new files included in this pack:

```
Dockerfile
log4j.properties
config.gcp
compose-master.gcp.yaml
compose-worker.gcp.yaml
worker.env.example
```

Clone the team repository (for a private repository, authenticate using a safe GitHub method such as a read-only deploy key, or securely transfer files; do not put a personal access token in commands saved to Git history):

```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPO.git
cd YOUR_REPO
```

Check files are present: `ls Dockerfile log4j.properties config.gcp compose-*.gcp.yaml`.

On each VM, create a persistent directory. The Apache Hadoop runner user typically has UID 1000 and GID 100; verify `id hadoop` inside the built image if you encounter permissions errors:

```bash
sudo mkdir -p /srv/cst435/data-store
sudo chown -R 1000:100 /srv/cst435/data-store
```

On the **master VM only**:

```bash
sudo mkdir -p /srv/cst435/name-store
sudo chown -R 1000:100 /srv/cst435/name-store
```

## 5. Start the master VM services and Worker 1

On `cst435-master` in the team repository:

```bash
sudo docker compose -f compose-master.gcp.yaml config
sudo docker compose -f compose-master.gcp.yaml build
sudo docker compose -f compose-master.gcp.yaml up -d
sudo docker compose -f compose-master.gcp.yaml ps
sudo docker compose -f compose-master.gcp.yaml exec namenode hdfs dfsadmin -report
sudo docker compose -f compose-master.gcp.yaml exec resourcemanager yarn node -list
```

Expected when startup has completed: `Live datanodes (1)` and `Total Nodes:1`. The image's startup script formats a new NameNode only when `/data/name` is absent. Do not delete `/srv/cst435/name-store` or reformat the NameNode after DataNodes are joined; it changes the cluster identity.

## 6. Start Workers 2, 3, 4

On each worker VM, from its team repository directory:

```bash
# On worker2:
printf 'WORKER_IP=10.42.0.11\n' > .env
# On worker3, use 10.42.0.12; on worker4, use 10.42.0.13.

sudo docker compose -f compose-worker.gcp.yaml config
sudo docker compose -f compose-worker.gcp.yaml build
sudo docker compose -f compose-worker.gcp.yaml up -d
sudo docker compose -f compose-worker.gcp.yaml ps
```

Each worker runs a DataNode and NodeManager on the same GCP VM host network, using the private VM IP. Check each VM's `.env` before starting: all WORKER_IP values must be unique.

On the master, re-run the reports. Target: `Live datanodes (4)` and `Total Nodes:4`.

Inspect errors with:

```bash
sudo docker compose -f compose-worker.gcp.yaml logs --tail=120 datanode
sudo docker compose -f compose-worker.gcp.yaml logs --tail=120 nodemanager
```

## 7. Hadoop smoke test on master

```bash
sudo docker compose -f compose-master.gcp.yaml exec namenode hdfs dfs -mkdir -p /cst435/input
printf 'apple banana apple\n' | sudo docker compose -f compose-master.gcp.yaml exec -T namenode hdfs dfs -put - /cst435/input/sample.txt
sudo docker compose -f compose-master.gcp.yaml exec namenode hadoop jar /opt/hadoop/share/hadoop/mapreduce/hadoop-mapreduce-examples-3.5.0.jar wordcount /cst435/input /cst435/output-smoke-01
sudo docker compose -f compose-master.gcp.yaml exec namenode hdfs dfs -cat /cst435/output-smoke-01/part-r-00000
```

Expected counts: `apple 2` and `banana 1` (tab separated). A reused output directory causes an error; choose a new directory for each run. The tiny sample does not prove all four machines processed work; a larger file with multiple input splits does.

## 8. Compare 1 worker vs 4 workers

For a clean comparison, perform one-worker baseline first. Leave master services and Worker 1 running; stop the worker Compose services on worker2/3/4, then confirm `Total Nodes:1` in YARN. Upload input while only Worker 1 is active, so HDFS replication=1 stores input on the master's DataNode. Run multiple timing trials using unique output paths.

Then start the worker services on worker2/3/4 and confirm `Total Nodes:4` and `Live datanodes (4)`. Reuse the **same input files and same program**, with new output paths. Map tasks only run concurrently if there are multiple input splits and adequate YARN resources. Inspect task/node placement in the YARN dashboard/logs.

Example shell measurement on the master (use larger dataset for real benchmarks):

```bash
time sudo docker compose -f compose-master.gcp.yaml exec -T namenode \
  hadoop jar /opt/hadoop/share/hadoop/mapreduce/hadoop-mapreduce-examples-3.5.0.jar \
  wordcount /cst435/input /cst435/output-run-001
```

Note that wall-clock time includes startup/scheduling/communication overhead. Record YARN application elapsed time separately. For Python mapper/reducer, use Hadoop Streaming with a Python interpreter installed in the image on all VMs.

## 9. Stopping, restarting and preventing charges

Stop Hadoop gracefully inside VMs as needed: `sudo docker compose -f compose-master.gcp.yaml stop` or `sudo docker compose -f compose-worker.gcp.yaml stop`.

From Cloud Shell:

```bash
gcloud compute instances stop cst435-master cst435-worker2 cst435-worker3 cst435-worker4 --zone="$ZONE"
```

Stopping VMs suspends VM CPU billing but disks and some external IP resources can still incur charges. For permanent cleanup, after backing up everything needed, delete the four VMs and inspect retained disks, IP addresses, firewall rules and the VPC. Deletion is irreversible for data not backed up.

## 10. Evidence for report

- Cloud Console showing four separate VMs with internal IPs
- Hostname and `docker compose ps` on each VM
- `hdfs dfsadmin -report` showing 4 live DataNodes
- `yarn node -list` showing 4 NodeManagers
- Successful WordCount output and counters
- YARN job/task assignments demonstrating tasks run on multiple VMs
- 1-worker vs 4-worker elapsed time table, multiple repetitions and speedup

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

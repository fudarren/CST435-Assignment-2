#!/usr/bin/env bash
# Starts the MASTER node: the HDFS NameNode (keeps the list of files and
# where their blocks are) and the YARN ResourceManager (hands out tasks to
# the workers). Both run in this one container.
set -e

# First start only: create an empty HDFS file system.
if [ ! -d /tmp/hdfs/name/current ]; then
  echo "[master] first start: formatting HDFS"
  hdfs namenode -format -force -nonInteractive
fi

echo "[master] starting NameNode (web UI: http://localhost:9870)"
hdfs namenode &

echo "[master] starting ResourceManager (web UI: http://localhost:8088)"
yarn resourcemanager &

# Keep the container alive while both run; if either stops, stop the container
# so 'docker compose ps' shows the problem.
wait -n
echo "[master] a service stopped, see 'docker compose logs master'"
exit 1

#!/usr/bin/env bash
# Starts one WORKER node: an HDFS DataNode (stores blocks of the input files)
# and a YARN NodeManager (runs map and reduce tasks). Scale the number of
# workers with:  docker compose up -d --scale worker=N
set -e

echo "[worker] waiting for the master ..."
until (echo > /dev/tcp/master/8020) 2>/dev/null; do sleep 2; done

echo "[worker] starting DataNode"
hdfs datanode &

echo "[worker] starting NodeManager"
yarn nodemanager &

wait -n
echo "[worker] a service stopped, see 'docker compose logs worker'"
exit 1

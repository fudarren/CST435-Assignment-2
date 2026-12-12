#!/usr/bin/env bash
# Run the Python WordCount on the cluster and record the time.
# Run it inside the master container, e.g. from PowerShell:
#   docker compose exec master bash /opt/wordcount/run_wordcount.sh small
#   docker compose exec master bash /opt/wordcount/run_wordcount.sh large 2
#
# Arguments: <dataset: small|medium|large>  [number of reducers, default 2]
# Output:    results/<dataset>/part-*   and one line added to results/timings.csv
set -e
DS=${1:?usage: run_wordcount.sh <dataset> [reducers]}
REDUCERS=${2:-2}
LOCAL_IN=/opt/datasets/$DS
HDFS_IN=/cst435/input/$DS
HDFS_OUT=/cst435/output/$DS
JAR=$(ls /opt/hadoop/share/hadoop/tools/lib/hadoop-streaming-*.jar | head -1)

[ -d "$LOCAL_IN" ] || { echo "No $LOCAL_IN. Run prepare_dataset.py on your computer first."; exit 1; }

# Wait until the workers have joined (they need ~30-60 s after "docker compose up")
WANT=${CST435_EXPECTED_WORKERS:-$(getent ahostsv4 worker | awk '{print $1}' | sort -u | wc -l)}
for i in $(seq 1 30); do
  WORKERS=$(yarn node -list 2>/dev/null | grep -c RUNNING || true)
  [ "$WORKERS" -ge 1 ] && [ "$WORKERS" -ge "$WANT" ] && break
  echo "== Waiting for workers to join ($WORKERS/$WANT ready)..."
  sleep 5
done
if [ -n "${CST435_EXPECTED_WORKERS:-}" ] && [ "$WORKERS" -ne "$WANT" ]; then
  echo "Expected $WANT running workers, found $WORKERS" >&2
  exit 1
fi
echo "== Workers running: $WORKERS   dataset: $DS   reducers: $REDUCERS"

# Upload the input to HDFS the first time (after 'docker compose down' HDFS is empty)
if ! hdfs dfs -test -d "$HDFS_IN"; then
  echo "== Uploading $DS to HDFS"
  hdfs dfs -mkdir -p /cst435/input
  hdfs dfs -put "$LOCAL_IN" "$HDFS_IN"
fi
hdfs dfs -rm -r -f -skipTrash "$HDFS_OUT" >/dev/null

echo "== Running MapReduce job"
cd /opt/wordcount
TIMING_FILE=$(mktemp)
trap 'rm -f "$TIMING_FILE"' EXIT
python3 measure_command.py "$TIMING_FILE" hadoop jar "$JAR" \
  -D mapreduce.job.name="wordcount-$DS-${WORKERS}w" \
  -D mapreduce.job.reduces="$REDUCERS" \
  -files mapper.py,reducer.py \
  -mapper "python3 mapper.py" \
  -combiner "python3 reducer.py" \
  -reducer "python3 reducer.py" \
  -input "$HDFS_IN" \
  -output "$HDFS_OUT"
SECS=$(cat "$TIMING_FILE")
rm -f "$TIMING_FILE"
trap - EXIT

# Copy the result out to the results/ folder on your computer
rm -rf "/opt/results/$DS"
hdfs dfs -get "$HDFS_OUT" "/opt/results/$DS"
if [ "${CST435_BENCHMARK:-0}" != "1" ]; then
  [ -f /opt/results/timings.csv ] || echo "time,dataset,workers,reducers,seconds" > /opt/results/timings.csv
  echo "$(date '+%Y-%m-%d %H:%M:%S'),$DS,$WORKERS,$REDUCERS,$SECS" >> /opt/results/timings.csv
fi

echo
echo "== Done in $SECS s with $WORKERS worker(s). Top 10 words:"
cat /opt/results/$DS/part-* | sort -k2,2nr | head -10
if [ "${CST435_BENCHMARK:-0}" = "1" ]; then
  echo "== Saved to results/$DS"
else
  echo "== Saved to results/$DS and results/timings.csv"
fi

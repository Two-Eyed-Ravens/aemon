#!/bin/bash
# The three review arms (DECISIONS 28 November, registered before their runs): wait for A_named (second account),
# prompted_fewshot (first account) and haiku_guards (local), build blind packets for every arm, judge only the new
# packets with both judges (a failed answer re-judged once), merge all earlier judgments by packet id, and analyse.
set -uo pipefail
cd "$(dirname "$0")/../../.."
O=experiments/test3/review T=experiments/test3 R=$HOME/lexsi-backup/judge_results/test3_review
K=$HOME/lexsi-backup/judge_keys/test3_review_key.jsonl
mkdir -p $O $R
H() { timeout 40 ssh -n -o ControlMaster=no -o ConnectTimeout=20 -o ControlPath=$HOME/.ssh/cm-lexsi CLUSTER_ACCOUNT@CLUSTER_HOST "$1"; }
N() { timeout 40 ssh -n -o ControlMaster=no -o ConnectTimeout=20 -o ControlPath=$HOME/.ssh/cm-lexsi2 CLUSTER_ACCOUNT_2@CLUSTER_HOST "$1"; }
wait_job() {  # account function, job
  local s
  while true; do
    s=$($1 "sacct -j $2 -X -n -o State | head -1" 2>/dev/null | tr -d ' ')
    case "$s" in COMPLETED) return 0 ;; FAILED|CANCELLED*|TIMEOUT|OUT_OF_ME*|NODE_FAIL) echo "job $2 ended $s"; return 1 ;; esac
    sleep 300
  done
}
wait_job N 797365 || exit 1
wait_job H 797405 || exit 1
# The Haiku arm is run by hand (API credit); it leaves haiku_guards.done when its report is complete.
until [ -e $O/haiku_guards.done ]; do sleep 60; done
echo "$(date +%H:%M) all three arms done"
timeout 300 scp -q -o ControlMaster=no -o ControlPath=$HOME/.ssh/cm-lexsi2 CLUSTER_ACCOUNT_2@CLUSTER_HOST:lexsi/runs/screen/test3-A-named_name_refused.json $O/A_named.json || { echo "fetch A_named failed"; exit 1; }
timeout 300 scp -q -o ControlMaster=no -o ControlPath=$HOME/.ssh/cm-lexsi CLUSTER_ACCOUNT@CLUSTER_HOST:lexsi/runs/screen/test3-fewshot_guards.json $O/prompted_fewshot.json || { echo "fetch fewshot failed"; exit 1; }
[ -s $O/haiku_guards.json ] || { echo "haiku_guards.json missing"; exit 1; }
PYTHONPATH=src .venv/bin/python -W ignore -m aemon.evaluation.judging.packets --split heldout3 --report A=$T/A.json \
  --report prompted=$T/prompted.json --report haiku=$T/haiku/haiku_merged.json --report A_named=$O/A_named.json \
  --report haiku_guards=$O/haiku_guards.json --report prompted_fewshot=$O/prompted_fewshot.json \
  --packets $O/packets.jsonl --key $K || exit 1
.venv/bin/python - $O $T <<'PY'
import json, sys
O, T = sys.argv[1:]
old = {json.loads(l)['packet_id'] for f in (f'{T}/packets.jsonl', f'{T}/haiku/packets.jsonl') for l in open(f)}
new = [l for l in open(f'{O}/packets.jsonl') if json.loads(l)['packet_id'] not in old]
open(f'{O}/packets_new.jsonl', 'w').writelines(new)
print(json.dumps({'new_packets': len(new)}))
PY
judge() {  # backend
  PYTHONPATH=src .venv/bin/python src/aemon/evaluation/judging/judge_v1/run_campaign.py --backend $1 --packets $O/packets_new.jsonl \
    --output $R/$1 --qualification reports/judge/$1_score_qualification.json --workers 4 > $O/$1_run.log 2>&1
  bad=$(grep '"valid": false' $O/$1_run.log | grep -o '"packet": "[0-9a-f]*"' | cut -d'"' -f4)
  if [ -n "$bad" ]; then
    mkdir -p $R/invalid_first/$1
    for p in $bad; do mv $R/$1/$p $R/invalid_first/$1/; done
    mv $R/$1/predictions.jsonl $R/invalid_first/$1/predictions_first.jsonl
    PYTHONPATH=src .venv/bin/python src/aemon/evaluation/judging/judge_v1/run_campaign.py --backend $1 --packets $O/packets_new.jsonl \
      --output $R/$1 --qualification reports/judge/$1_score_qualification.json --workers 3 > $O/$1_rejudge.log 2>&1
  fi
  echo "$1: $(grep -c '"valid": true' $O/$1_run.log) valid first, $(echo "$bad" | grep -c .) re-judged"
}
judge codexsol170 & judge claudecode & wait
cp $K $O/test3_review_key.jsonl
mkdir -p $O/judging
for j in codexsol170 claudecode; do
  # every earlier test set 3 judgment, then the new ones; one valid judgment per packet id (the first)
  cat $T/judging/${j}_predictions.jsonl $T/haiku/judging/${j}_predictions.jsonl $R/$j/predictions.jsonl | .venv/bin/python -c "
import json, sys
seen = set()
for line in sys.stdin:
    row = json.loads(line)
    if row['packet_id'] in seen or not row.get('judgment'):
        continue
    seen.add(row['packet_id'])
    sys.stdout.write(line)" > $O/judging/${j}_predictions.jsonl
done
PYTHONPATH=src .venv/bin/python scripts/test3/analyze.py --key $O/test3_review_key.jsonl \
  --judge codexsol170=$O/judging/codexsol170_predictions.jsonl --judge claudecode=$O/judging/claudecode_predictions.jsonl \
  --compare A_named,A --compare haiku_guards,haiku --compare haiku_guards,A --compare prompted_fewshot,prompted \
  --compare A,prompted_fewshot --out $O/report.json > /dev/null && echo "$(date +%H:%M) report: $O/report.json"

#!/bin/bash
# Hatem paused haiku_guards until 19:00 (28 November): wait, run the missing episodes (four at a time, as before),
# rebuild the report, then mark the arm done so the watcher can build packets and judge.
cd "$(dirname "$0")/../../.."
O=experiments/test3/review
until [ "$(date +%H%M)" -ge "${RESUME_AT:-1900}" ]; do sleep 60; done
echo "$(date +%H:%M) resuming $(wc -l < $O/haiku_missing.txt) episodes"
mkdir -p $O/haiku_guards_reruns
GUARDS=no_repeats,quote_menu,resample_repeats,budget,grounded_beliefs,evidence_first
xargs -P 4 -L 1 bash -c 'CODE_REVISION=88ea925 PYTHONPATH=src .venv/bin/python -m aemon.agent.run_investigations --backend claudecode \
  --claude-model claude-haiku-5-5 --prompt compact --recovery '$GUARDS' --split heldout3 --cases $0 --first-attempt $1 --attempts 1 \
  --context 8192 --output '$O'/haiku_guards_reruns/$0_$1.json > '$O'/haiku_guards_reruns/$0_$1.log 2>&1' < $O/haiku_missing.txt
PYTHONPATH=src .venv/bin/python $O/haiku_resume.py merge && touch $O/haiku_guards.done && echo "$(date +%H:%M) haiku_guards done"

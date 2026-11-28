"""Finish the haiku_guards arm after Hatem paused it (28 November, 86 of 96 episodes done): list the missing (case,
attempt) pairs, or merge the kept episodes with the reruns into the report the runner would have written.

Usage: python haiku_resume.py missing    -> one "case attempt" per line
       python haiku_resume.py merge      -> experiments/test3/review/haiku_guards.json
"""

import json
import sys
from pathlib import Path

from aemon.agent.run_investigations import summary
from aemon.environment.cases import load_cases

REVIEW = Path('experiments/test3/review')
KEPT = REVIEW / 'haiku_guards.episodes.jsonl'
RERUNS = REVIEW / 'haiku_guards_reruns'


def kept() -> tuple[dict, list[dict]]:
    lines = KEPT.read_text().splitlines()
    rows = [json.loads(line) for line in lines[1:]]
    # a harness_error row is an episode that did not run to an end; it is run again like a missing one
    return json.loads(lines[0])['config'], [row for row in rows if 'harness_error' not in row]


def wanted() -> list[tuple[str, int]]:
    cases = (REVIEW / 'cases.txt').read_text().strip().split(',')
    return [(case, attempt) for case in cases for attempt in (0, 1)]


def main() -> None:
    config, records = kept()
    if sys.argv[1] == 'missing':
        done = {(r['case'], r['attempt']) for r in records}
        for case, attempt in wanted():
            if (case, attempt) not in done:
                print(case, attempt)
        return
    errors = []
    for path in sorted(RERUNS.glob('*.json')):
        rerun = json.loads(path.read_text())
        records += rerun['records']
        errors += rerun.get('harness_errors') or []
    order = {pair: i for i, pair in enumerate(wanted())}
    records.sort(key=lambda r: order[(r['case'], r['attempt'])])
    cases = load_cases(','.join(sorted({r['case'] for r in records})), split='heldout3')
    report = dict(config, prompt=config['arguments']['prompt'], summary=summary(records), harness_errors=errors, records=records)
    try:
        from aemon.evaluation.diagnostics.audit import audit

        report['auditkit'] = audit(records, cases)
    except ImportError as error:
        report['auditkit'] = {'skipped': str(error)}
    report['paused'] = {'why': 'Hatem paused the Claude Code run at 16:05 (85 of 96 episodes kept, one CLI timeout rerun) until 19:00',
                        'reruns': sorted(p.name for p in RERUNS.glob('*.json'))}  # fmt: skip
    (REVIEW / 'haiku_guards.json').write_text(json.dumps(report, indent=1))
    print(json.dumps({'records': len(records), 'harness_errors': len(errors), 'finished': report['summary']['finished']}))


if __name__ == '__main__':
    main()

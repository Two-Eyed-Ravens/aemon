"""Is "complements" a number? The 2x2 interaction on test set 3: how much more the guards add to the fine-tuned model
than to the prompted one, (A - A_noguards) - (prompted - P_compact_none), per case and attempt with all four runs
scored, then the company t-interval of scripts/test3/analyze.py (mean of the two judges, and each judge alone). Also
the finished runs per cell, since the prompted model finishes so few that the guards have little to act on.

Usage: PYTHONPATH=src python scripts/test3/interaction.py
"""

import json
import statistics
from collections import defaultdict
from pathlib import Path

from scripts.test3.analyze import company_t, run_scores

ROOT = Path(__file__).resolve().parents[2]
CELL = ROOT / 'experiments' / 'test3' / 'prompted_more' / 'P_compact_none'
ARMS = ('A', 'A_noguards', 'prompted', 'P_compact_none')
REPORTS = {
    'A': ROOT / 'experiments/test3/A.json',
    'A_noguards': ROOT / 'experiments/test3/noguards/test3-A-noguards_none.json',
    'prompted': ROOT / 'experiments/test3/prompted.json',
    'P_compact_none': CELL / 'test3-prompted-compact-noguards_none.json',
}


def interaction(key: list[dict], scores: dict[int, float]) -> dict:
    cells: dict[tuple[str, int], dict[str, float]] = defaultdict(dict)
    for i, row in enumerate(key):
        if i in scores and row['arm'] in ARMS:
            cells[(row['case'], row['attempt'])][row['arm']] = scores[i]
    by_company: dict[str, list[float]] = defaultdict(list)
    for (case, _), arms in cells.items():
        if all(arm in arms for arm in ARMS):
            value = (arms['A'] - arms['A_noguards']) - (arms['prompted'] - arms['P_compact_none'])
            by_company[case.split('-')[0]].append(value)
    means = {company: statistics.mean(values) for company, values in sorted(by_company.items())}
    return {
        'quadruples': sum(map(len, by_company.values())),
        'companies': len(means),
        'mean_of_company_means': statistics.mean(means.values()),
        'company_t_interval': company_t(by_company),
        'companies_above_zero': sum(value > 0 for value in means.values()),
    }


def main() -> None:
    key = [json.loads(line) for line in (CELL / 'test3_P_compact_none_key.jsonl').read_text().splitlines() if line.strip()]
    judges = {name: run_scores(key, str(CELL / 'judging' / f'{name}_predictions.jsonl'))[0] for name in ('codexsol170', 'claudecode')}
    both = set(judges['codexsol170']) & set(judges['claudecode'])
    primary = {i: (judges['codexsol170'][i] + judges['claudecode'][i]) / 2 for i in both}
    finished = {arm: sum(r['stop_reason'] == 'finished' for r in json.loads(path.read_text())['records']) for arm, path in REPORTS.items()}
    result = {
        'mean_of_judges': interaction(key, primary),
        'codexsol170': interaction(key, judges['codexsol170']),
        'claudecode': interaction(key, judges['claudecode']),
        'finished_of_96': finished,
    }
    (ROOT / 'experiments' / 'test3' / 'interaction.json').write_text(json.dumps(result, indent=1) + '\n')
    print(json.dumps(result, indent=1))


if __name__ == '__main__':
    main()

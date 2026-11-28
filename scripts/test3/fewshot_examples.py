"""Build the few-shot examples for the prompted 8B (DECISIONS 28 November): two finished Command A+ investigations of
training companies, as the sequence of accepted tool calls, one per line with shortened arguments, so both fit the 8K
context beside the state (the calls themselves are schema-constrained at decoding). Deterministic: runs sorted by case id, the first two of distinct companies.

Usage: python scripts/test3/fewshot_examples.py REPORT [REPORT ...] --out data/fewshot/teacher_examples.txt
"""

import argparse
import json
from pathlib import Path

from aemon.data.splits import is_validation
from aemon.environment.cases import load_cases

MAX_STRING = 24
MAX_ITEMS = 1


def shorten(value: object) -> object:
    if isinstance(value, str):
        return value if len(value) <= MAX_STRING else value[:MAX_STRING] + '...'
    if isinstance(value, list):
        return [shorten(item) for item in value[:MAX_ITEMS]]
    if isinstance(value, dict):
        return {key: shorten(item) for key, item in value.items()}
    return value


def render(record: dict, question: str) -> str:
    steps = [step(call['name'], shorten(call['arguments'])) for call in record['calls'] if call['accepted']]
    return f'Question: {question}\n' + '\n'.join(steps)


def step(name: str, arguments: object) -> str:
    if not isinstance(arguments, dict) or not arguments:
        return name
    pairs = '; '.join(f'{key}={value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}' for key, value in arguments.items())
    return f'{name}: {pairs}'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('reports', nargs='+', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    questions = {case.id: case.question for case in load_cases()}
    finished = []
    for path in args.reports:
        for record in json.loads(path.read_text())['records']:
            if record['stop_reason'] == 'finished' and record['case'] in questions and not is_validation(record['case']):
                finished.append(record)
    chosen: list[dict] = []
    for record in sorted(finished, key=lambda r: (r['case'], r.get('attempt', 0))):
        company = record['case'].split('-')[0]
        if all(company != other['case'].split('-')[0] for other in chosen):
            chosen.append(record)
        if len(chosen) == 2:
            break
    header = 'Two complete example investigations by an expert, on other companies, one accepted call per line (tool: arguments):'
    body = '\n\n'.join(f'Example {n}\n' + render(record, questions[record['case']]) for n, record in enumerate(chosen, start=1))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(header + '\n\n' + body + '\n')
    print(json.dumps({'examples': [record['case'] for record in chosen], 'characters': len(header) + len(body)}))


if __name__ == '__main__':
    main()

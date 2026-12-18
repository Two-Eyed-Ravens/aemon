"""Build the public GitHub snapshot of this repository: no history, no third-party papers, and personal or internal
identifiers replaced by placeholders. The dossier is published as it is (Hatem, 2026-11-11: "keep them as they are and
publish them"), so public runs read the same excerpts as the evaluated ones. The earlier cut to one short quote per
excerpt is removed from this build.

The public copy is a research project's repository: the rewording table also takes out every reference to the
setting the work was first done in, maps the working paths and identifiers to neutral names, and the build stops if any
such reference is left outside a bibliographic entry (Hatem, 16 December).

Usage: python scripts/release/build_public_repo.py --out DIR
       python scripts/release/build_public_repo.py --in-place DIR   # apply the same rules to an existing public clone
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

REPO = Path(__file__).resolve().parents[2]
DROP = (
    'papers/',
    'sources/',
    'docs/PUBLIC_README.md',
    'SUMMARY.md',
    'TODO.md',
    # working notes for the people and agents building it, and an older draft the README supersedes
    'docs/AGENT_BRIEF.md',
    'docs/SCHEDULE.md',
    'docs/ARTICLE_DRAFT.md',
    # Stage 2 working notes and the superseded Markdown draft of the paper (the LaTeX source is the paper)
    'docs/stage2/MORNING_REPORT_',
    'docs/stage2/PAPER_DRAFT.md',
    'docs/stage2/PAPER_OUTLINE.md',
    'docs/stage2/RELEASE_CHECKLIST.md',
    # the rewording table itself, and internal working notes (handovers, advisory reviews, a code review, how a
    # source was fetched)
    'scripts/release/public_rewording.json',
    'docs/archive/',
    'docs/reviews/codex_handover.md',
    'docs/briefs/',
    'docs/reviews/beyond-black-boxes-source-check.md',
    'reviews/reproduction/',
    'reviews/v2_round2/advisory_',
    'reviews/v2_examples/advisory_review_gemini.txt',
    # product-phase plans and labelling sheets (with their key) stay private until Hatem says otherwise
    'docs/PRODUCT_PLAN.md',
    'docs/SIMULATION_DESIGN.md',
    'docs/RIGHTS_AUDIT.md',
    'reports/labelling/',
    # the description of the setting the work was first done in, not of the study
    'docs/TRACK3.md',
    # the presentation slide deck, its preview and an article thumbnail that names that setting (Hatem, 17 December)
    'docs/stage2/SLIDES_STAGE2.pdf',
    'docs/stage2/figures/slides_preview.png',
    'docs/stage2/figures/thumbnail_stage2.png',
    # an internal code-review note
    'docs/reviews/claude-pr2-review.md',
    # the map of the private repository's commit subjects (removed from the public copy on 17 December)
    'docs/history/commit_map_private.tsv',
)
# the source papers and their extracted text are the publishers', not ours; internal working notes stay private too
# Personal and internal identifiers, replaced by placeholders in the public copy (named in the README)
SCRUB = {
    'CLUSTER_ACCOUNT': 'CLUSTER_ACCOUNT',
    'CLUSTER_ACCOUNT_2': 'CLUSTER_ACCOUNT_2',
    'CLUSTER_HOST': 'CLUSTER_HOST',
    '/home/USER': '/home/USER',
    '/home/USER': '/home/USER',
}
# Personal email addresses, by pattern so the address itself is never written here: the Claude Code CLI added its
# user context to one Haiku run's input, and the reply echoed it (DECISIONS 28 November)
PERSONAL_EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@(gmail\.com|studbocconi\.it)')
# Internal working notes are reworded to what was done, in the public copy only (Hatem,
# 21 November); the table lives in a file the public copy leaves out, since it holds the phrases it removes. The judges
# keep their names: they are the instruments. Each pair must match exactly once.
PUBLIC_EDITS = json.loads((REPO / 'scripts/release/public_rewording.json').read_text())
REWORD = PUBLIC_EDITS['reword']
CUT_SECTIONS = PUBLIC_EDITS['cut_sections']
# File-scoped prose patterns, then whole-line prose rewrites per file (any number of matches), then the path and identifier
# names applied to every text file, in order; what may still name the original setting is only a bibliographic entry
PROSE = PUBLIC_EDITS['prose']
PROSE_PATTERNS = [(re.compile(rule['pattern']), rule['replacement'], rule['files']) for rule in PUBLIC_EDITS['prose_patterns']]
NAMES = PUBLIC_EDITS['names']
NAME_PATTERNS = [(re.compile(pattern), replacement) for pattern, replacement in PUBLIC_EDITS['name_patterns']]
LEFT = re.compile(PUBLIC_EDITS['left_pattern'], re.IGNORECASE)
LEFT_ALLOWED = [re.compile(pattern) for pattern in PUBLIC_EDITS['left_allowed']]


# Raw run records over this size live only in the Hugging Face dataset (its experiments/ folder holds every file); the
# repository keeps what the numbers are computed from: answer keys, judges' predictions, reports and small files
SLIM_BYTES = 2_000_000
SLIM_KEEP = ('_key', 'predictions', 'report', 'packets')
DATASET_TREE = 'https://huggingface.co/datasets/two-eyed-ravens/aemon-8b/blob/main/'


def slim_experiments(out: Path) -> None:
    moved = []
    # a file a test or a reproduction script reads stays, whatever its size
    readers = [*(out / 'tests').glob('*.py'), *(out / 'app').glob('test_*.py'), *(out / 'scripts/test3').glob('*.py'), *(out / 'scripts/paper').glob('*.py')]
    tests = ''.join(path.read_text() for path in readers)
    for path in sorted((out / 'experiments').rglob('*')):
        keep = any(word in path.name for word in SLIM_KEEP) or f"'{path.name}'" in tests or path.relative_to(out).as_posix() in tests
        if path.is_file() and path.stat().st_size > SLIM_BYTES and not keep:
            moved.append(path.relative_to(out).as_posix())
            path.unlink()
    lines = [f'- [{name}]({DATASET_TREE}{name})' for name in moved]
    (out / 'experiments' / 'MOVED.md').write_text(
        '# Large run records, in the Hugging Face dataset\n\n'
        f'These {len(moved)} raw run records (over 2 MB each) are kept in the dataset '
        '[two-eyed-ravens/aemon-8b](https://huggingface.co/datasets/two-eyed-ravens/aemon-8b), whose `experiments/` folder '
        "mirrors this one file for file. Answer keys, judges' predictions and reports stay here, so every number can be "
        'recomputed from a clone.\n\n' + '\n'.join(lines) + '\n'
    )


def cut_section(text: str, heading: str, path: str) -> str:
    """Remove the section under `heading` up to the next heading of the same or a higher level."""
    lines = text.split('\n')
    starts = [i for i, line in enumerate(lines) if line == heading]
    if len(starts) != 1:
        raise SystemExit(f'section not found exactly once in {path}: {heading[:60]}')
    level = len(heading) - len(heading.lstrip('#'))
    start = starts[0]
    end = start + 1
    while end < len(lines):
        marks = len(lines[end]) - len(lines[end].lstrip('#'))
        if 0 < marks <= level and lines[end][marks : marks + 1] == ' ':
            break
        end += 1
    return '\n'.join(lines[:start] + lines[end:])


TEXT_NAMES = {'Dockerfile'}
TEXT = {
    '.tsv',
    '.sha256',
    '.sha',
    '.jinja',
    '.py',
    '.md',
    '.json',
    '.jsonl',
    '.txt',
    '.ts',
    '.tsx',
    '.js',
    '.css',
    '.html',
    '.sh',
    '.sbatch',
    '.toml',
    '.cfg',
    '.yml',
    '.yaml',
    '.csv',
    '.log',
    '.out',
    '.err',
    '.tex',
    '.bib',
    '.R',
}


def replace_lines(text: str, before: str, after: str) -> str:
    """Replace `before` wherever it stands as whole lines (it ends with its newline, or at the end of the file)."""
    end = '' if before.endswith('\n') else r'\Z'
    return re.sub('(?m)^' + re.escape(before) + end, lambda _: after, text)


def scrub(path: str, text: str, strict: bool = True) -> str:
    """The public text of one file. `strict` (a fresh build) requires each exact reword to match once; on an existing
    public clone (`strict=False`) a reword or section already applied is skipped."""
    new = text
    for old, placeholder in SCRUB.items():
        new = new.replace(old, placeholder)
    new = PERSONAL_EMAIL.sub('USER_EMAIL', new)
    for before, after in REWORD.get(path, []):
        count = new.count(before)
        if count == 0 and not strict:
            continue
        if count != 1:
            raise SystemExit(f'reword not found exactly once in {path}: {before[:60]}')
        new = new.replace(before, after)
    for heading in CUT_SECTIONS.get(path, []):
        if strict or heading in new.split('\n'):
            new = cut_section(new, heading, path)
    for pattern, replacement, files in PROSE_PATTERNS:
        if path in files:
            new = pattern.sub(replacement, new)
    for before, after in PROSE.get(path, []):
        new = replace_lines(new, before, after)
    for old, replacement in NAMES:
        new = new.replace(old, replacement)
    for pattern, replacement in NAME_PATTERNS:
        new = pattern.sub(replacement, new)
    return new


def is_text(path: Path) -> bool:
    return path.suffix in TEXT or path.name in TEXT_NAMES


def readable(path: Path) -> str | None:
    """The file's text, or None for a binary file."""
    try:
        return path.read_text()
    except UnicodeDecodeError:
        return None


def left_lines(root: Path, files: list[str]) -> list[str]:
    """Lines that still name the original setting or a removed item, outside the bibliographic entries allowed to."""
    found = []
    for f in files:
        text = readable(root / f) or ''
        for number, line in enumerate(text.split('\n'), 1):
            if LEFT.search(line) and not any(allowed.search(line) for allowed in LEFT_ALLOWED):
                found.append(f'{f}:{number}: {line.strip()[:100]}')
    return found


def pdfs_left(root: Path, files: list[str]) -> list[str]:
    """PDFs whose text still names the original setting: they are copied as they are, so their sources need the fix."""
    if shutil.which('pdftotext') is None:
        return ['(pdftotext not installed: PDFs not checked)']
    found = []
    for f in (f for f in files if f.endswith('.pdf')):
        text = subprocess.run(['pdftotext', str(root / f), '-'], capture_output=True, text=True).stdout
        if any(LEFT.search(line) and not any(allowed.search(line) for allowed in LEFT_ALLOWED) for line in text.split('\n')):
            found.append(f)
    return found


def check_left(root: Path, files: list[str]) -> None:
    left = left_lines(root, files)
    if left:
        raise SystemExit(f'{len(left)} lines still name the original setting or a removed item; add rules to public_rewording.json:\n' + '\n'.join(left[:40]))


def build(out: Path) -> dict[str, int | str]:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    files = subprocess.run(['git', 'ls-files'], cwd=REPO, capture_output=True, text=True, check=True).stdout.splitlines()
    changed = dropped = 0
    for f in files:
        if f.startswith(DROP):
            dropped += 1
            continue
        src, dst = REPO / f, out / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        if is_text(src):
            text = src.read_text(errors='surrogateescape')
            new = scrub(f, text)
            changed += new != text
            dst.write_text(new, errors='surrogateescape')
            shutil.copymode(src, dst)  # keep scripts executable after the rewrite
        else:
            shutil.copy2(src, dst)
    slim_experiments(out)
    # The public README is its own document: results and how to run them, without the internal working notes
    (out / 'README.md').write_text(scrub('README.md', (REPO / 'docs/PUBLIC_README.md').read_text()))
    return {'files': len(files) - dropped, 'dropped': dropped, 'redacted_files': changed, 'excerpts': 'as they are'}


def in_place(root: Path) -> dict[str, int | str]:
    """Apply the rules to an existing public clone without rebuilding it from this repository's current files."""
    files = subprocess.run(['git', 'ls-files'], cwd=root, capture_output=True, text=True, check=True).stdout.splitlines()
    changed = removed = 0
    for f in files:
        path = root / f
        if f.startswith(DROP):
            path.unlink(missing_ok=True)  # a rerun on a clone whose dropped files are not yet committed
            removed += 1
        elif is_text(path):
            text = path.read_text(errors='surrogateescape')
            new = scrub(f, text, strict=False)
            if new != text:
                path.write_text(new, errors='surrogateescape')
                changed += 1
    return {'files': len(files), 'removed': removed, 'redacted_files': changed}


def main() -> None:
    a = argparse.ArgumentParser()
    target = a.add_mutually_exclusive_group(required=True)
    target.add_argument('--out')
    target.add_argument('--in-place')
    args = a.parse_args()
    if args.out:
        root = Path(args.out)
        summary = build(root)
        files = [p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()]  # every file, so a type missing from TEXT is caught
    else:
        root = Path(args.in_place)
        summary = in_place(root)
        files = subprocess.run(['git', 'ls-files'], cwd=root, capture_output=True, text=True, check=True).stdout.splitlines()
        files = [f for f in files if (root / f).is_file()]
    texts = [(root / f).read_text(errors='ignore') for f in files]
    unscrubbed = sum(text.count(k) for text in texts for k in SCRUB) + sum(len(PERSONAL_EMAIL.findall(text)) for text in texts)
    report: dict[str, object] = {**summary, 'identifiers_left': unscrubbed, 'pdfs_naming_the_setting': pdfs_left(root, files)}
    print(json.dumps(report))
    check_left(root, files)


if __name__ == '__main__':
    main()

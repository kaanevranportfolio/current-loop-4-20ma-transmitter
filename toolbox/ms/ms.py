"""ms: the single milestone tool. Validates the roadmap, writes status, freezes and reopens milestones.

Commands: status [--write] | validate | verify | freeze Mn | reopen Mn --reason "..." |
          scaffold <name> | migrate [--dry-run]
Exit code: 0 ok, 1 precondition or verification failed, 2 format error.

Stdlib only. Reports facts, makes no decisions. Deletes nothing and never overwrites an existing
file (one exception: the derived milestones/STATUS.md). Only `migrate` writes MILESTONES.md
(keeping the old one). Never runs git; prints the command instead.

Rules, kept in one place:
- Every milestone closes with `freeze Mn`. There are no phases.
- An approval line in APPROVALS.md counts only if it was written AFTER the last reopen of its
  milestone (each reopen records the line count of APPROVALS.md at that moment).
- Reopen cascades: reopening Mn also reopens every milestone that depends on it, directly or not.
"""

SKILL_VERSION = "3.0.0"
import argparse
import fnmatch
import glob
import hashlib
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

FIELDS = ('Depends', 'Goal', 'Criteria', 'Decision', 'Freeze')
CRITERION_TYPES = ('file', 'tickets', 'approval', 'report')
STATUSES = ('OPEN', 'IN_PROGRESS', 'PAUSED', 'DONE', 'BLOCKED')
MIN_MS, MAX_MS = 4, 12
MAX_MS_LINES = 10        # not counting the heading, blank lines and the 'Criteria:' label
MAX_SUMMARY_LINES = 40
MAX_STATUS_LINES = 12
LOG_HEADER = ('date', 'event', 'target', 'approval_lines', 'note')


def win(path):
    return str(path).replace('/', '\\')


def read_lines(path):
    text = Path(path).read_bytes().decode('utf-8', errors='replace').lstrip('﻿')
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    return lines


def write_new(path, lines):
    with open(path, 'x', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def tsv(s):
    return re.sub(r'[\t\r\n]+', ' ', str(s))


def tsv_write(path, header, rows):
    write_new(path, ['\t'.join(header)] + ['\t'.join(tsv(x) for x in r) for r in rows])


def tsv_read(path):
    rows = [s.split('\t') for s in read_lines(path) if s.strip()]
    return rows[1:] if rows else []


# --------------------------------------------------------------------------- parsing

@dataclass
class Criterion:
    id: str
    type: str
    value: str
    text: str
    line: int


@dataclass
class Milestone:
    id: str
    num: int
    title: str
    line: int
    depends: list = field(default_factory=list)
    goal: str = ''
    criteria: list = field(default_factory=list)
    decision: str = ''
    freeze: list = field(default_factory=list)
    fields: list = field(default_factory=list)   # (field, line)
    lines: int = 0


@dataclass
class Doc:
    header: dict = field(default_factory=dict)
    milestones: list = field(default_factory=list)
    errors: list = field(default_factory=list)   # (line, message)


_MS_HEADING = re.compile(r'^##\s+M(\d+)\s*[·:\-–]\s*(.+?)\s*$')
_MS_LIKE = re.compile(r'^##\s+M\d')
_CRIT_ID = re.compile(r'^K(\d+)\.(\d+)$')
_FIELD = re.compile(r'^([^:|]+?)\s*:\s*(.*)$')
_FIELD_BY_KEY = {f.lower(): f for f in FIELDS}


def parse(lines):
    doc = Doc()
    cur, in_comment, in_criteria = None, False, False
    for no, raw in enumerate(lines, 1):
        s = raw.strip()
        if in_comment:
            in_comment = '-->' not in s
            continue
        if s.startswith('<!--'):
            in_comment = '-->' not in s
            continue
        if s.startswith('##'):
            in_criteria = False
            m = _MS_HEADING.match(s)
            cur = None
            if m:
                cur = Milestone(id=f'M{int(m.group(1))}', num=int(m.group(1)), title=m.group(2), line=no)
                doc.milestones.append(cur)
            elif _MS_LIKE.match(s):
                doc.errors.append((no, "milestone heading is not '## Mn · Title'"))
            continue
        if not s:
            continue
        if cur is None:
            if doc.milestones:
                continue                      # trailing sections such as ## Sources
            m = _FIELD.match(s)
            if s.startswith('#'):
                doc.header.setdefault('_title', s.lstrip('#').strip())
            elif m:
                doc.header[m.group(1).strip()] = m.group(2).strip()
            else:
                doc.errors.append((no, "header line is not 'Key: value'"))
            continue
        cur.lines += 1
        if s.startswith('-'):
            if in_criteria:
                _parse_criterion(doc, cur, s, no)
            else:
                doc.errors.append((no, 'list item outside Criteria:'))
            continue
        m = _FIELD.match(s)
        name = _FIELD_BY_KEY.get(m.group(1).strip().lower()) if m else None
        if name is None:
            doc.errors.append((no, f'unknown line: {s[:40]}'))
            continue
        value = m.group(2).strip()
        in_criteria = name == 'Criteria'
        cur.fields.append((name, no))
        if name == 'Depends':
            cur.depends = [] if value == '-' else [d.strip().upper() for d in value.split(',') if d.strip()]
        elif name == 'Goal':
            cur.goal = value
        elif name == 'Criteria':
            cur.lines -= 1
            if value:
                doc.errors.append((no, "'Criteria:' takes no value on its own line"))
        elif name == 'Decision':
            cur.decision = value
        elif name == 'Freeze':
            cur.freeze = [d.strip() for d in value.split(',') if d.strip()]
    return doc


def _parse_criterion(doc, ms, s, no):
    parts = [p.strip() for p in s.lstrip('-').strip().split('|', 2)]
    if len(parts) != 3 or ':' not in parts[1]:
        doc.errors.append((no, "criterion is not '- Kn.m | type:value | text'"))
        return
    ctype, value = parts[1].split(':', 1)
    ms.criteria.append(Criterion(parts[0], ctype.strip().lower(), value.strip(), parts[2], no))


# --------------------------------------------------------------------------- validation

def _path_ok(path):
    p = path.strip().replace('\\', '/')
    return bool(p) and not p.startswith('/') and not re.match(r'^[A-Za-z]:', p) and '..' not in p.split('/')


def validate(doc):
    err = list(doc.errors)
    by_id, seen = {}, {}
    for m in doc.milestones:
        if m.id in by_id:
            err.append((m.line, f'{m.id} defined more than once'))
        by_id.setdefault(m.id, m)
    if not MIN_MS <= len(doc.milestones) <= MAX_MS:
        err.append((1, f'{len(doc.milestones)} milestones; must be {MIN_MS}-{MAX_MS}'))
    for m in doc.milestones:
        names = [a for a, _ in m.fields]
        at = lambda a: next((n for x, n in m.fields if x == a), m.line)  # noqa: E731
        for a in FIELDS:
            if a not in names:
                err.append((m.line, f'{m.id}: missing field: {a}'))
            elif names.count(a) > 1:
                err.append((at(a), f'{m.id}: field repeated: {a}'))
        unique = list(dict.fromkeys(names))
        if unique != [a for a in FIELDS if a in unique]:
            err.append((m.line, f'{m.id}: field order must be ' + ', '.join(FIELDS)))
        if m.lines > MAX_MS_LINES:
            err.append((m.line, f'{m.id}: {m.lines} lines; at most {MAX_MS_LINES}'))
        for d in m.depends:
            if d == m.id:
                err.append((at('Depends'), f'{m.id}: depends on itself'))
            elif d not in {x.id for x in doc.milestones}:
                err.append((at('Depends'), f'{m.id}: depends on undefined {d}'))
        if 'Goal' in names and not m.goal:
            err.append((at('Goal'), f'{m.id}: Goal is empty'))
        if 'Decision' in names and not m.decision:
            err.append((at('Decision'), f"{m.id}: Decision is empty (write 'none')"))
        if 'Freeze' in names and not m.freeze:
            err.append((at('Freeze'), f'{m.id}: Freeze list is empty'))
        for g in m.freeze:
            if not _path_ok(g):
                err.append((at('Freeze'), f'{m.id}: invalid Freeze path: {g}'))
        if 'Criteria' in names and not m.criteria:
            err.append((at('Criteria'), f'{m.id}: no criteria'))
        for c in m.criteria:
            k = _CRIT_ID.match(c.id)
            if not k:
                err.append((c.line, f'criterion id is not Kn.m: {c.id}'))
            elif int(k.group(1)) != m.num:
                err.append((c.line, f'{c.id}: must be K{m.num}.x under {m.id}'))
            if c.id in seen:
                err.append((c.line, f'{c.id} defined more than once (line {seen[c.id]})'))
            seen.setdefault(c.id, c.line)
            if c.type not in CRITERION_TYPES:
                err.append((c.line, f'{c.id}: unknown type: {c.type}'))
            elif c.type in ('file', 'report') and not _path_ok(c.value):
                err.append((c.line, f'{c.id}: invalid path: {c.value}'))
            elif c.type in ('tickets', 'approval') and c.value != '-':
                err.append((c.line, f'{c.id}: value of {c.type} must be -'))
    for cycle in _cycles(by_id):
        err.append((by_id[cycle[0]].line, 'dependency cycle: ' + ' -> '.join(cycle)))
    return sorted(set(err), key=lambda e: e[0])


def _cycles(by_id):
    state, out = {}, []

    def visit(n, stack):
        state[n] = 1
        stack.append(n)
        for d in by_id[n].depends:
            if d in by_id:
                if state.get(d) == 1:
                    out.append(stack[stack.index(d):] + [d])
                elif d not in state:
                    visit(d, stack)
        stack.pop()
        state[n] = 2

    for n in by_id:
        if n not in state:
            visit(n, [])
    return out


# --------------------------------------------------------------------------- files and hashes

def matches(root, pattern):
    d = pattern.strip().replace('\\', '/')
    if not _path_ok(d):
        return None
    return sorted(m.replace(os.sep, '/') for m in glob.glob(d, root_dir=str(root), recursive=True))


def expand(root, patterns):
    """(files, patterns with no match); a matching directory contributes every file in it."""
    root, files, empty = Path(root), set(), []
    for d in patterns:
        found = False
        for m in matches(root, d) or []:
            p = root / m
            for f in ([p] if p.is_file() else [x for x in p.rglob('*') if x.is_file()] if p.is_dir() else []):
                files.add(f.relative_to(root).as_posix())
                found = True
        if not found:
            empty.append(d)
    return sorted(files), empty


def sha256(path):
    h, n = hashlib.sha256(), 0
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
            n += len(block)
    return h.hexdigest(), n


def manifest_check(root, manifest):
    """[(state, path)]; state is OK | CHANGED | MISSING."""
    root = Path(root).resolve()
    if not Path(manifest).is_file():
        return [('MISSING', 'MANIFEST.tsv')]
    out = []
    for r in tsv_read(manifest):
        if len(r) < 2:
            continue
        p = (root / Path(*re.split(r'[\\/]', r[0]))).resolve()
        if root not in p.parents or not p.is_file():
            out.append(('MISSING', r[0]))
        else:
            out.append(('OK' if sha256(p)[0] == r[1].lower() else 'CHANGED', r[0]))
    return out


# --------------------------------------------------------------------------- project

@dataclass
class Ticket:
    id: str
    status: str = None
    tag: str = None      # 'Mn' | '-' | None (no Milestone line)


_FROZEN = re.compile(r'^(M\d+)_(\d{8})$')


def read_tickets(root):
    out = []
    for p in sorted((Path(root) / 'tickets').glob('T-*.md')):
        k = re.match(r'^T-(\d+)\.md$', p.name)
        if not k:
            continue
        t = Ticket(id=f'T-{int(k.group(1)):03d}')
        for s in read_lines(p):
            s = s.strip()
            if s.startswith('## '):
                break                      # header region only
            m = re.match(r'^Status\s*:\s*([A-Za-z_]+)', s)
            if m and t.status is None and m.group(1).upper() in STATUSES:
                t.status = m.group(1).upper()
            m = re.match(r'^Milestone\s*:\s*(M\d+|-)', s, re.I)
            if m and t.tag is None:
                t.tag = '-' if m.group(1) == '-' else f'M{int(m.group(1)[1:])}'
        out.append(t)
    return out


class Project:
    def __init__(self, root):
        self.root = Path(root)
        self.md = self.root / 'milestones' / 'MILESTONES.md'
        self.freeze_dir = self.root / 'milestones' / 'freeze'
        self.log = self.freeze_dir / 'LOG.tsv'
        self.approvals_md = self.root / 'milestones' / 'APPROVALS.md'
        self.doc = parse(read_lines(self.md))
        self.errors = validate(self.doc)
        self.by_id = {m.id: m for m in self.doc.milestones}
        self.tickets = read_tickets(self.root)
        self.frozen = {}
        if self.freeze_dir.is_dir():
            for d in sorted(self.freeze_dir.iterdir()):
                k = _FROZEN.match(d.name)
                if k and d.is_dir():
                    self.frozen[k.group(1)] = d.name
        self._log = tsv_read(self.log) if self.log.is_file() else []
        self._approvals = self._read_approvals()

    def _read_approvals(self):
        """{Kn.m: [(line no, error)]}; line format: Kn.m | name | YYYY-MM-DD | note"""
        out = {}
        if not self.approvals_md.is_file():
            return out
        for no, s in enumerate(read_lines(self.approvals_md), 1):
            parts = [x.strip() for x in s.split('|')]
            if not _CRIT_ID.match(parts[0]):
                continue
            error = ''
            if len(parts) < 3 or not parts[1]:
                error = 'malformed line'
            else:
                try:
                    date.fromisoformat(parts[2])
                except ValueError:
                    error = 'date is not YYYY-MM-DD'
            out.setdefault(parts[0], []).append((no, error))
        return out

    def approval_line_count(self):
        return len(read_lines(self.approvals_md)) if self.approvals_md.is_file() else 0

    def last_reopen(self, mid):
        """(approval threshold, date, note) of this milestone's last reopen, or None."""
        last = None
        for r in self._log:
            if len(r) >= 4 and r[1] == 'reopen' and r[2] == mid:
                last = (int(r[3] or 0), r[0], r[4] if len(r) > 4 else '')
        return last

    def dependents(self, mid):
        """Milestones that depend on mid directly or indirectly, in document order."""
        hit, changed = {mid}, True
        while changed:
            changed = False
            for m in self.doc.milestones:
                if m.id not in hit and hit & set(m.depends):
                    hit.add(m.id)
                    changed = True
        return [m.id for m in self.doc.milestones if m.id in hit and m.id != mid]

    def active(self):
        return [m for m in self.doc.milestones
                if m.id not in self.frozen and all(d in self.frozen for d in m.depends)]

    # -- criteria
    def check(self, ms, c):
        if c.type == 'file':
            return (True, '') if matches(self.root, c.value) else (False, f'no match: {c.value}')
        if c.type == 'report':
            files, _ = expand(self.root, [c.value])
            if not files:
                return False, f'no match: {c.value}'
            for d in files:
                result = [s.strip() for s in read_lines(self.root / d) if s.strip().upper().startswith('RESULT:')]
                if not result:
                    return False, f'no RESULT line: {win(d)}'
                if not re.match(r'^RESULT:\s*PASS\b', result[-1].upper()):
                    return False, f'{win(d)}: {result[-1][:40]}'
            return True, ''
        if c.type == 'tickets':
            ts = [t for t in self.tickets if t.tag == ms.id]
            if not ts:
                return False, f'no ticket carries Milestone: {ms.id}'
            bad = [f'{t.id} {t.status or "?"}' for t in ts if t.status != 'DONE']
            return (False, ', '.join(bad)) if bad else (True, '')
        if c.type == 'approval':
            rows = self._approvals.get(c.id, [])
            if not rows:
                return False, 'no line in APPROVALS.md'
            r = self.last_reopen(ms.id)
            if any(not error and n > (r[0] if r else 0) for n, error in rows):
                return True, ''
            if any(not error for _, error in rows):
                return False, f'approval predates reopen ({r[1]}); /approve {c.id} again'
            return False, f'APPROVALS.md:{rows[0][0]} {rows[0][1]}'
        return False, f'unknown type: {c.type}'

    def results(self, ms):
        return [(c, *self.check(ms, c)) for c in ms.criteria]

    def untagged(self):
        return [t for t in self.tickets if t.tag is None and t.status != 'DONE']

    def summary(self, mid):
        return self.root / 'milestones' / 'SUMMARY' / f'{mid}.md'

    def freeze_blockers(self, mid, with_summary=True):
        ms = self.by_id.get(mid)
        if ms is None:
            return [f'{mid} is not defined in MILESTONES.md']
        if mid in self.frozen:
            return [f'{mid} is already frozen: milestones\\freeze\\{self.frozen[mid]}']
        out = []
        if self.errors:
            out.append(f'validate: {len(self.errors)} errors')
        for d in ms.depends:
            if d not in self.frozen:
                out.append(f'dependency {d} is not frozen')
            else:
                n = sum(x != 'OK' for x, _ in manifest_check(
                    self.root, self.freeze_dir / self.frozen[d] / 'MANIFEST.tsv'))
                if n:
                    out.append(f'dependency {d}: {n} sealed files CHANGED (ms.py verify)')
        for c, ok, why in self.results(ms):
            if not ok:
                out.append(f'{c.id} {c.type}: {why}')
        if not any(c.type == 'tickets' for c in ms.criteria):
            out += [f'ticket {t.id} {t.status or "?"}' for t in self.tickets
                    if t.tag == mid and t.status != 'DONE']
        out += [f'untagged ticket {t.id} {t.status or "?"} (no Milestone line)' for t in self.untagged()]
        out += [f'Freeze: no match: {d}' for d in expand(self.root, ms.freeze)[1]]
        if with_summary:
            p = self.summary(mid)
            if not p.is_file():
                out.append(f'milestones\\SUMMARY\\{mid}.md is missing')
            elif len(read_lines(p)) > MAX_SUMMARY_LINES:
                out.append(f'milestones\\SUMMARY\\{mid}.md has {len(read_lines(p))} lines; at most {MAX_SUMMARY_LINES}')
        return out

    def log_append(self, rows):
        self.freeze_dir.mkdir(parents=True, exist_ok=True)
        new = not self.log.is_file()
        with open(self.log, 'a', encoding='utf-8', newline='\n') as f:
            if new:
                f.write('\t'.join(LOG_HEADER) + '\n')
            for r in rows:
                f.write('\t'.join(tsv(x) for x in r) + '\n')


# --------------------------------------------------------------------------- status

def status_lines(p):
    mss = p.doc.milestones
    done = sum(m.id in p.frozen for m in mss)
    top = [f'State: {"COMPLETE" if mss and done == len(mss) else "in progress"} ({done}/{len(mss)} frozen)']
    unmet, bottom = [], []
    for m in p.active():
        res = p.results(m)
        top.append(f'Active: {m.id} · {m.title} · criteria {sum(o for _, o, _ in res)}/{len(res)}')
        bad = [(c, why) for c, o, why in res if not o]
        unmet += [f'  {c.id}  {c.type}  {why}' for c, why in bad]
        r = p.last_reopen(m.id)
        if r:
            bottom.append(f'Reopened: {m.id} ({r[1]}: {r[2][:50]})')
        if not p.freeze_blockers(m.id, with_summary=False):
            bottom.append(f'Ready: /ms freeze {m.id}' + ('' if p.summary(m.id).is_file() else ' (write the summary first)'))
        elif bad and all(c.type == 'approval' for c, _ in bad):
            bottom.append('Waiting: /approve ' + ' '.join(c.id for c, _ in bad))
    n = lambda s: sum(t.status == s for t in p.tickets)  # noqa: E731
    t = (f"Tickets: {len(p.tickets)} (open {n('OPEN')}, in progress {n('IN_PROGRESS')}, "
         f"paused {n('PAUSED')}, blocked {n('BLOCKED')})")
    if p.untagged():
        t += ' · untagged ' + ', '.join(x.id for x in p.untagged())
    seals = []
    for mid, name in sorted(p.frozen.items(), key=lambda kv: int(kv[0][1:])):
        k = sum(d != 'OK' for d, _ in manifest_check(p.root, p.freeze_dir / name / 'MANIFEST.tsv'))
        seals.append(f'{mid} ' + ('OK' if k == 0 else f'CHANGED {k}'))
    bottom = [t, 'Seals: ' + (' · '.join(seals) if seals else '-')] + bottom
    if p.errors:
        bottom.append(f'Format: {len(p.errors)} errors (ms.py validate)')
    room = MAX_STATUS_LINES - len(top) - len(bottom)
    if len(unmet) > room:
        keep = max(room - 1, 0)
        unmet = unmet[:keep] + [f'  … +{len(unmet) - keep} more criteria']
    return (top + unmet + bottom)[:MAX_STATUS_LINES]


def status_write(p):
    with open(p.root / 'milestones' / 'STATUS.md', 'w', encoding='utf-8', newline='\n') as f:
        f.write(f'# STATUS · {datetime.now():%Y-%m-%d %H:%M} · written by ms.py, do not edit\n')
        f.write('\n'.join(status_lines(p)) + '\n')


def cmd_status(p, write=False):
    for s in status_lines(p):
        print(s)
    if write:
        status_write(p)
    return 2 if p.errors else 0


def cmd_validate(p):
    if not p.errors:
        print(f'validate: clean ({len(p.doc.milestones)} milestones)')
        return 0
    for no, msg in p.errors:
        print(f'MILESTONES.md:{no}: {msg}')
    return 2


def cmd_verify(p):
    if not p.frozen:
        print('verify: nothing is frozen')
        return 0
    count = {'OK': 0, 'CHANGED': 0, 'MISSING': 0}
    for mid, name in sorted(p.frozen.items(), key=lambda kv: int(kv[0][1:])):
        for state, path in manifest_check(p.root, p.freeze_dir / name / 'MANIFEST.tsv'):
            count[state] += 1
            if state != 'OK':
                print(f'{state}  {mid}  {path}')
    print(f"verify: OK {count['OK']}, CHANGED {count['CHANGED']}, MISSING {count['MISSING']}")
    return 1 if count['CHANGED'] or count['MISSING'] else 0


# --------------------------------------------------------------------------- freeze, reopen

def cmd_freeze(p, mid, today=None):
    blockers = p.freeze_blockers(mid)
    if blockers:
        print(f'freeze {mid}: preconditions not met, nothing written')
        for s in blockers:
            print(f'- {s}')
        return 1
    ms = p.by_id[mid]
    today = today or date.today()
    target = p.freeze_dir / f'{mid}_{today:%Y%m%d}'
    files, _ = expand(p.root, ms.freeze)
    manifest = [(win(d), *sha256(p.root / d)) for d in files]
    criteria = [(c.id, c.type, c.value, 'OK' if ok else 'UNMET', why) for c, ok, why in p.results(ms)]
    try:
        target.mkdir(parents=True)
    except FileExistsError:
        print(f'freeze {mid}: {win(target.relative_to(p.root))} already exists, nothing written')
        return 1
    shutil.copyfile(p.summary(mid), target / 'SUMMARY.md')
    tsv_write(target / 'MANIFEST.tsv', ('path', 'sha256', 'bytes'), manifest)
    tsv_write(target / 'CRITERIA.tsv', ('criterion', 'type', 'value', 'state', 'why'), criteria)
    p.log_append([(today.isoformat(), 'freeze', mid, '', target.name)])
    print(f'freeze {mid}: {win(target.relative_to(p.root))}\\ ({len(manifest)} files, {len(criteria)} criteria)')
    if (p.root / '.git').exists():
        print(f'git: git tag freeze-{mid}-{today:%Y%m%d}   (not run)')
    p2 = Project(p.root)
    status_write(p2)
    print(status_lines(p2)[0])
    return 0


def _old_name(path):
    cand, n = path.with_name(path.name + '_OLD'), 2
    while cand.exists():
        cand = path.with_name(f'{path.name}_OLD{n}')
        n += 1
    return cand


def cmd_reopen(p, mid, reason, today=None):
    reason = (reason or '').strip()
    if not reason:
        print('reopen: --reason is required')
        return 2
    if mid not in p.by_id:
        print(f'reopen {mid}: not defined in MILESTONES.md')
        return 1
    if mid not in p.frozen:
        print(f'reopen {mid}: not frozen')
        return 1
    chain = p.dependents(mid)
    n = p.approval_line_count()
    day = (today or date.today()).isoformat()
    p.log_append([(day, 'reopen', mid, n, reason)] +
                 [(day, 'reopen', d, n, f'cascade: {mid} reopened ({reason})') for d in chain])
    for x in [mid] + chain:
        if x in p.frozen:
            src = p.freeze_dir / p.frozen[x]
            dst = _old_name(src)
            src.rename(dst)
            print(f'reopen {x}: {src.name} -> {dst.name}')
        else:
            print(f'reopen {x}: was not frozen; its approvals are void')
    print(f'Approvals void: {", ".join([mid] + chain)} · each needs /approve and /ms freeze again')
    status_write(Project(p.root))
    return 0


# --------------------------------------------------------------------------- scaffold

SKIP_DIRS = {'__pycache__', '.pytest_cache', '.venv', '.git', 'create-milestone', 'check-milestone'}
SKIP_FILES = {'.env', 'milestone_lib.py', 'MANIFEST.tsv', 'CLAUDE.hazirlik.md', 'CLAUDE.proje.md'}
EMPTY_DIRS = ('prep', 'sim', 'milestones/freeze', 'milestones/SUMMARY')
TEMPLATES = ('docs_template', 'toolbox_template', 'root_template')
ROOT_FILES = {            # file in root_template -> place in the project
    'CLAUDE.md': 'CLAUDE.md', 'GEMINI.md': 'GEMINI.md', 'COORDINATOR.md': 'COORDINATOR.md', 'gitignore': '.gitignore',
    'tickets/TEMPLATE.md': 'tickets/TEMPLATE.md', 'tickets/INDEX.md': 'tickets/INDEX.md',
    'claude_skills/ticket/SKILL.md': '.claude/skills/ticket/SKILL.md',
    'claude_skills/go/SKILL.md': '.claude/skills/go/SKILL.md',
    'claude_skills/ms/SKILL.md': '.claude/skills/ms/SKILL.md',
    'agents_skills/ticket/SKILL.md': '.agents/skills/ticket/SKILL.md',
    'agents_skills/go/SKILL.md': '.agents/skills/go/SKILL.md',
    'agents_skills/ms/SKILL.md': '.agents/skills/ms/SKILL.md'}


def _skip(folder, names):
    return [a for a in names if a in SKIP_DIRS or a in SKIP_FILES or a.endswith('.pyc')]


def template_root(explicit=None):
    if explicit:
        return Path(explicit).resolve()
    tb = Path(__file__).resolve().parent.parent
    return tb.parent if tb.name == 'toolbox_template' else None


def _template_gaps(base):
    gaps = [d for d in TEMPLATES if not (base / d).is_dir()]
    return gaps + [f'root_template\\{win(f)}' for f in ROOT_FILES if not (base / 'root_template' / f).is_file()]


def toolbox_version(toolbox):
    h = hashlib.sha256()
    for f in sorted(x for x in Path(toolbox).rglob('*') if x.is_file() and '__pycache__' not in x.parts):
        h.update(f.relative_to(toolbox).as_posix().encode() + b'\0' + sha256(f)[0].encode() + b'\n')
    return h.hexdigest()[:12]


def _copy_root(base, target):
    """root_template -> project root; claude_skills -> .claude\\skills. Never overwrites; returns skipped."""
    skipped = []
    for f, place in ROOT_FILES.items():
        dst = target / place
        if dst.exists():
            skipped.append(dst)
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base / 'root_template' / f, dst)
    return skipped


def cmd_scaffold(base, name):
    if not re.match(r'^[A-Za-z0-9_-]+$', name or ''):
        print('scaffold: the name may contain only A-Z a-z 0-9 _ -')
        return 2
    gaps = _template_gaps(base)
    if gaps:
        print('scaffold: template incomplete, nothing written')
        for e in gaps:
            print(f'- {e}')
        return 1
    target = base / name
    try:
        target.mkdir()
    except FileExistsError:
        print(f'scaffold: {name}\\ already exists, nothing written')
        return 1
    shutil.copytree(base / 'docs_template', target / 'docs', ignore=_skip)
    shutil.copytree(base / 'toolbox_template', target / 'toolbox', ignore=_skip)
    _copy_root(base, target)
    for d in EMPTY_DIRS:
        (target / d).mkdir(parents=True, exist_ok=True)
        (target / d / '.gitkeep').touch()
    version = toolbox_version(target / 'toolbox')
    (target / 'milestones' / 'TOOLBOX_VERSION.txt').write_text(version + '\n', encoding='utf-8')
    print(f'scaffold {name}: {target}')
    print('  docs\\ · toolbox\\ · tickets\\ · .claude\\skills\\ · .agents\\skills\\ · CLAUDE.md · GEMINI.md · COORDINATOR.md')
    print(f'  toolbox version: {version}')
    return 0


# --------------------------------------------------------------------------- migrate (v1 Turkish, two-phase -> v2)

V1_FIELDS = {'bağımlı': 'Depends', 'hedef': 'Goal', 'kriterler': 'Criteria',
             'karar noktası': 'Decision', 'dondur': 'Freeze'}
V1_DROPPED = ('faz', 'geçici')
V1_TYPES = {'dosya': 'file', 'bilet-hepsi': 'tickets', 'onay': 'approval'}
V1_STATUS = {'AÇIK': 'OPEN', 'YAPILIYOR': 'IN_PROGRESS', 'YARIM': 'PAUSED', 'TAMAM': 'DONE', 'ENGELLİ': 'BLOCKED'}
V1_TICKET_LINES = (            # (line prefix, replacement); the rest of the line is kept
    ('Durum:', 'Status:'), ('Atanan:', 'Assignee:'), ('Bağımlı:', 'Depends:'),
    ('## İstek', '## Request (coordinator writes)'), ('Ne yapılacak:', 'What:'), ('Girdi:', 'Input:'),
    ('Beklenen çıktı:', 'Expected output:'), ('### Karar', '### Decision (coordinator writes, only after a pause)'),
    ('## Sonuç', '## Result (worker writes)'), ('Yapılanlar:', 'Done:'), ('Varsayımlar:', 'Assumptions:'),
    ('Değişen dosyalar:', 'Changed files:'), ('## Yarım kaldıysa', '## If paused (worker writes)'),
    ('Neden durdum:', 'Why stopped:'), ('Kalan:', 'Remaining:'), ('Karar bekleniyor:', 'Decision needed:'))
V1_MOVE = ('toolbox/create-milestone', 'toolbox/check-milestone', 'toolbox/common/milestone_lib.py', 'CLAUDE.md',
           '.claude/skills/ticket', '.claude/skills/go', 'tickets/SABLON.md', 'milestones/MILESTONES.md',
           'milestones/freeze/LOG.tsv', 'milestones/CLAUDE.proje.md', 'milestones/TOOLBOX_SURUM.txt')
V1_RENAME = (('milestones/ONAYLAR.md', 'milestones/APPROVALS.md'), ('milestones/OZET', 'milestones/SUMMARY'))


def _v1_roadmap(lines):
    """(new lines, {Mn: phase}). Translates field names and criterion types, drops Faz and Geçici."""
    out, phase, cur, in_ms, skip_comment = [], {}, None, False, False
    for raw in lines:
        s = raw.strip()
        if skip_comment:
            skip_comment = '-->' not in s
            continue
        if s.startswith('<!--'):
            if 'BİÇİM' in s or 'faz: tasarim' in s:
                skip_comment = '-->' not in s
                continue
            out.append(raw)
            continue
        if s.startswith('##'):
            m = _MS_HEADING.match(s)
            in_ms, cur = bool(m), (f'M{int(m.group(1))}' if m else None)
            out.append('## Sources' if s == '## Kaynaklar' else raw)
            continue
        m = _FIELD.match(s)
        key = m.group(1).strip().lower() if m else ''
        if in_ms and key in V1_DROPPED:
            if key == 'faz':
                phase[cur] = m.group(2).strip().lower()
            continue
        if in_ms and key in V1_FIELDS:
            value = m.group(2).strip()
            if key == 'karar noktası' and value.lower() == 'yok':
                value = 'none'
            out.append(f'{V1_FIELDS[key]}: {value}'.rstrip())
            continue
        if in_ms and s.startswith('-'):
            parts = [x.strip() for x in s.lstrip('-').strip().split('|', 2)]
            if len(parts) == 3 and ':' in parts[1]:
                t, v = parts[1].split(':', 1)
                out.append(f'- {parts[0]} | {V1_TYPES.get(t.strip().lower(), t.strip())}:{v.strip()} | {parts[2]}')
                continue
        out.append(raw)
    return out, phase


def _v1_ticket(lines):
    out = []
    for raw in lines:
        s = raw.strip()
        for old, new in V1_TICKET_LINES:
            if s.startswith(old):
                rest = '' if old.startswith('#') else s[len(old):]
                if old == 'Durum:':
                    word = rest.split('<')[0].strip()
                    rest = ' ' + V1_STATUS.get(word, word)
                raw = new + rest
                break
        out.append(raw)
    return out


def _v1_index(lines):
    out = []
    for raw in lines:
        if raw.replace(' ', '').startswith('|ID|'):
            for a, b in (('Başlık', 'Title'), ('Atanan', 'Assignee'), ('Durum', 'Status'), ('Bağımlı', 'Depends')):
                raw = raw.replace(a, b)
        for old, new in V1_STATUS.items():
            raw = re.sub(rf'\|\s*{old}\s*\|', f'| {new} |', raw)
        out.append(raw)
    return out


def cmd_migrate(root, base, dry=False, today=None):
    root = Path(root)
    ms_dir, v1 = root / 'milestones', root / 'milestones' / '_v1'
    old_lines = read_lines(ms_dir / 'MILESTONES.md')
    new_lines, phase = _v1_roadmap(old_lines)
    problems = []
    if not phase:
        problems.append('MILESTONES.md is not in the v1 format (no Faz field)')
    if v1.exists():
        problems.append('milestones\\_v1 exists (migrate already ran)')
    if base is None or _template_gaps(base):
        problems.append('template root not found or incomplete; run the template copy: '
                        '<root>\\toolbox_template\\ms\\ms.py migrate --root <project>')
    new_doc = parse(new_lines)
    problems += [f'after translation MILESTONES.md:{no}: {msg}' for no, msg in validate(new_doc)[:5]]
    ticket_files = sorted(f for f in (root / 'tickets').glob('*.md') if f.name == 'INDEX.md' or f.name.startswith('T-')) \
        if (root / 'tickets').is_dir() else []
    for f in ticket_files:
        if any(s.strip().startswith('Durum:') and 'YAPILIYOR' in s.split('<')[0] for s in read_lines(f)[:6]):
            problems.append(f'ticket {f.name} is YAPILIYOR (finish or pause it first)')
    if problems:
        print('migrate: preconditions not met, nothing written')
        for s in problems:
            print(f'- {s}')
        return 1

    move = [x for x in V1_MOVE if (root / x).exists()]
    rename = [(a, b) for a, b in V1_RENAME if (root / a).exists() and not (root / b).exists()]
    final = ms_dir / 'final'
    frozen_now = {k.group(1) for d in ((ms_dir / 'freeze').iterdir() if (ms_dir / 'freeze').is_dir() else [])
                  if (k := _FROZEN.match(d.name))}
    sealed = [m for m in new_doc.milestones if phase.get(m.id) == 'hazirlik' and m.id not in frozen_now] \
        if (final / 'FINAL.md').is_file() else []
    day = today or date.today()
    for s in (read_lines(final / 'FINAL.md') if sealed else []):
        k = re.match(r'^Tarih:\s*(\d{4}-\d{2}-\d{2})', s.strip())
        if k:
            day = date.fromisoformat(k.group(1))

    print('migrate' + (' --dry-run: nothing changed. Plan:' if dry else ':'))
    for x in move:
        print(f'move    {win(x)} -> milestones\\_v1\\{win(x)}')
    for a, b in rename:
        print(f'rename  {win(a)} -> {win(b)}')
    print('write   milestones\\MILESTONES.md (English fields, no phases)')
    print(f'rewrite {len(ticket_files)} files in tickets\\ (headings and status words; originals copied to _v1\\tickets)')
    print('rename  SUMMARY.md and CRITERIA.tsv inside ' + (', '.join(sorted(frozen_now)) or 'no') + ' freeze folders')
    for m in sealed:
        print(f'seal    milestones\\freeze\\{m.id}_{day:%Y%m%d}\\ (from the /final record; final\\ stays in place)')
    print('copy    toolbox\\ms\\, CLAUDE.md, COORDINATOR.md, tickets\\TEMPLATE.md, .claude\\skills\\ticket and go')
    if dry:
        print('Commit the project in git before running migrate for real.')
        return 0

    for x in move:
        (v1 / x).parent.mkdir(parents=True, exist_ok=True)
        (root / x).rename(v1 / x)
    for a, b in rename:
        (root / a).rename(root / b)
    write_new(ms_dir / 'MILESTONES.md', new_lines)
    if ticket_files:
        shutil.copytree(root / 'tickets', v1 / 'tickets', dirs_exist_ok=True)
        for f in ticket_files:
            lines = read_lines(f)
            lines = _v1_index(lines) if f.name == 'INDEX.md' else _v1_ticket(lines)
            with open(f, 'w', encoding='utf-8', newline='\n') as h:
                h.write('\n'.join(lines) + '\n')
    for d in ((ms_dir / 'freeze').iterdir() if (ms_dir / 'freeze').is_dir() else []):
        if _FROZEN.match(d.name):
            for a, b in (('OZET.md', 'SUMMARY.md'), ('KRITER.tsv', 'CRITERIA.tsv')):
                if (d / a).is_file() and not (d / b).exists():
                    (d / a).rename(d / b)
    if not (root / 'toolbox' / 'ms').exists():
        shutil.copytree(base / 'toolbox_template' / 'ms', root / 'toolbox' / 'ms', ignore=_skip)
    skipped = _copy_root(base, root)
    if not (root / 'docs' / 'VALUES.md').exists() and (base / 'docs_template' / 'VALUES.md').is_file():
        (root / 'docs').mkdir(exist_ok=True)
        shutil.copyfile(base / 'docs_template' / 'VALUES.md', root / 'docs' / 'VALUES.md')

    log = []
    fm = tsv_read(final / 'MANIFEST.tsv') if sealed and (final / 'MANIFEST.tsv').is_file() else []
    fk = tsv_read(final / 'KRITER.tsv') if sealed and (final / 'KRITER.tsv').is_file() else []
    for m in sealed:
        target = ms_dir / 'freeze' / f'{m.id}_{day:%Y%m%d}'
        target.mkdir(parents=True)
        globs = [g.replace('\\', '/') for g in m.freeze]
        rows = [r for r in fm if any(fnmatch.fnmatch(r[0].replace('\\', '/'), g)
                                     or r[0].replace('\\', '/').startswith(g.rstrip('/*') + '/') for g in globs)]
        tsv_write(target / 'MANIFEST.tsv', ('path', 'sha256', 'bytes'), rows)
        tsv_write(target / 'CRITERIA.tsv', ('criterion', 'type', 'value', 'state', 'why'),
                  [[r[0], V1_TYPES.get(r[1], r[1])] + r[2:] for r in fk if len(r) > 1 and r[0].startswith(f'K{m.num}.')])
        for cand in (final / 'OZET' / f'{m.id}.md', ms_dir / 'SUMMARY' / f'{m.id}.md'):
            if cand.is_file():
                shutil.copyfile(cand, target / 'SUMMARY.md')
                break
        log.append((day.isoformat(), 'freeze', m.id, '', f'{target.name} (migrated from the /final record)'))
    p = Project(root)
    if log:
        p.log_append(log)
        p = Project(root)
    status_write(p)
    print('migrate: done. Status:')
    for s in status_lines(p):
        print(s)
    for a in skipped:
        if a.name != 'INDEX.md':
            print(f'skipped (already there): {win(a.relative_to(root))}')
    print('By hand: carry project-specific lines from _v1\\CLAUDE.md into the new CLAUDE.md; '
          'restart the VS Code session; paste COORDINATOR.md into the Desktop project instructions.')
    return 0


# --------------------------------------------------------------------------- entry

def project_root(explicit):
    if explicit:
        return Path(explicit).resolve()
    for start in (Path.cwd(), Path(__file__).resolve().parent):
        for d in (start, *start.parents):
            if (d / 'milestones' / 'MILESTONES.md').is_file():
                return d
    return None


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(prog='ms.py', description=__doc__.split('\n')[0])
    ap.add_argument('command', nargs='?', default='status',
                    choices=['status', 'validate', 'verify', 'freeze', 'reopen', 'scaffold', 'migrate'])
    ap.add_argument('target', nargs='?', help='freeze/reopen: Mn · scaffold: project name')
    ap.add_argument('--reason', help='required for reopen')
    ap.add_argument('--write', action='store_true', help='status: also write milestones\\STATUS.md')
    ap.add_argument('--dry-run', action='store_true', help='migrate: print the plan, change nothing')
    ap.add_argument('--root', help='project root (scaffold: template root)')
    ap.add_argument('--template', help='migrate: template root (default: where this script lives)')
    a = ap.parse_args(argv)

    if a.command == 'scaffold':
        base = template_root(a.root)
        if base is None:
            print("scaffold: this script is not under 'toolbox_template'; pass --root <template root>")
            return 1
        return cmd_scaffold(base, a.target)
    root = project_root(a.root)
    if root is None or not (root / 'milestones' / 'MILESTONES.md').is_file():
        print('milestones\\MILESTONES.md not found')
        return 1
    if a.command == 'migrate':
        return cmd_migrate(root, template_root(a.template), dry=a.dry_run)
    target = a.target
    if a.command in ('freeze', 'reopen'):
        k = re.fullmatch(r'[Mm]?(\d+)', target or '')
        if not k:
            ap.error(f'{a.command} needs Mn')
        target = f'M{int(k.group(1))}'
    p = Project(root)
    if a.command == 'status':
        return cmd_status(p, a.write)
    if a.command == 'validate':
        return cmd_validate(p)
    if a.command == 'verify':
        return cmd_verify(p)
    if a.command == 'freeze':
        return cmd_freeze(p, target)
    return cmd_reopen(p, target, a.reason)


if __name__ == '__main__':
    sys.exit(main())

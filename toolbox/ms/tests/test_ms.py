"""Tests for ms.py. Run: python -m unittest toolbox\\ms\\tests\\test_ms.py (stdlib only; pytest also works)."""
import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import ms  # noqa: E402

ROADMAP = """# MILESTONES · test
Topic: x

## M1 · Requirements
Depends: -
Goal: g
Criteria:
- K1.1 | file:docs\\m1.md | f
- K1.2 | approval:- | a
Decision: none
Freeze: docs\\m1.md

## M2 · Design
Depends: M1
Goal: g
Criteria:
- K2.1 | file:docs\\m2.md | f
- K2.2 | tickets:- | t
- K2.3 | approval:- | a
Decision: none
Freeze: docs\\m2.md

## M3 · Schematic
Depends: M2
Goal: g
Criteria:
- K3.1 | report:docs\\erc.md | r
- K3.2 | approval:- | a
Decision: none
Freeze: docs\\erc.md

## M4 · Side branch
Depends: M1
Goal: g
Criteria:
- K4.1 | approval:- | a
Decision: none
Freeze: docs\\m4.md
"""


def ticket(root, n, status, tag='-'):
    lines = [f'# T-{n:03d} · t', f'Status: {status}']
    if tag is not None:
        lines.append(f'Milestone: {tag}')
    (root / 'tickets' / f'T-{n:03d}.md').write_text('\n'.join(lines) + '\n\n## Request\nStatus: OPEN\n', encoding='utf-8')


def approve(root, *ids):
    with open(root / 'milestones' / 'APPROVALS.md', 'a', encoding='utf-8') as f:
        for i in ids:
            f.write(f'{i} | kaan | 2026-11-10 | ok\n')


def run(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = fn(*a, **k)
    return code, buf.getvalue()


class Flow(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        for d in ('milestones/SUMMARY', 'tickets', 'docs'):
            (self.root / d).mkdir(parents=True)
        (self.root / 'milestones' / 'MILESTONES.md').write_text(ROADMAP, encoding='utf-8')
        for i in (1, 2, 4):
            (self.root / 'docs' / f'm{i}.md').write_text(f'v1 {i}\n')
        (self.root / 'docs' / 'erc.md').write_text('errors: 0\nRESULT: PASS\n')
        for i in range(1, 5):
            (self.root / 'milestones' / 'SUMMARY' / f'M{i}.md').write_text('summary\n')

    def tearDown(self):
        shutil.rmtree(self.root)

    def p(self):
        return ms.Project(self.root)

    def freeze(self, mid):
        return run(ms.cmd_freeze, self.p(), mid)

    def test_roadmap_and_template_are_valid(self):
        self.assertEqual(self.p().errors, [])
        doc = ms.parse(ms.read_lines(HERE.parent / 'MILESTONES_TEMPLATE.md'))
        self.assertEqual(ms.validate(doc), [])
        self.assertEqual(len(doc.milestones), 7)

    def test_freeze_needs_approval_and_frozen_dependency(self):
        code, out = self.freeze('M1')
        self.assertEqual(code, 1)
        self.assertIn('K1.2 approval', out)
        approve(self.root, 'K2.3')
        ticket(self.root, 1, 'DONE', 'M2')
        code, out = self.freeze('M2')
        self.assertIn('dependency M1 is not frozen', out)
        approve(self.root, 'K1.2')
        self.assertEqual(self.freeze('M1')[0], 0)
        self.assertEqual(self.freeze('M2')[0], 0)
        self.assertTrue((self.root / 'milestones' / 'STATUS.md').is_file())

    def test_untagged_open_ticket_blocks_and_is_reported(self):
        approve(self.root, 'K1.2')
        ticket(self.root, 1, 'PAUSED', tag=None)
        code, out = self.freeze('M1')
        self.assertEqual(code, 1)
        self.assertIn('untagged ticket T-001', out)
        self.assertIn('untagged T-001', '\n'.join(ms.status_lines(self.p())))
        ticket(self.root, 1, 'PAUSED', tag='-')
        self.assertEqual(self.freeze('M1')[0], 0)

    def test_status_word_inside_request_is_ignored(self):
        ticket(self.root, 1, 'DONE', 'M2')
        self.assertEqual(self.p().tickets[0].status, 'DONE')

    def test_reopen_cascades_and_voids_approvals(self):
        approve(self.root, 'K1.2', 'K2.3', 'K3.2', 'K4.1')
        ticket(self.root, 1, 'DONE', 'M2')
        for m in ('M1', 'M2', 'M3'):
            self.assertEqual(self.freeze(m)[0], 0, m)
        self.assertEqual(run(ms.cmd_reopen, self.p(), 'M1', '')[0], 2)
        code, out = run(ms.cmd_reopen, self.p(), 'M1', 'spec changed')
        self.assertEqual(code, 0)
        p = self.p()
        self.assertEqual(p.frozen, {})
        self.assertIn('M4', out)                         # never frozen, approval still void
        lines = '\n'.join(ms.status_lines(p))
        self.assertIn('Waiting: /approve K1.2', lines)
        self.assertNotIn('Ready', lines)
        self.assertEqual(self.freeze('M1')[0], 1)        # old approval no longer counts
        approve(self.root, 'K1.2')
        self.assertEqual(self.freeze('M1')[0], 0)        # same day: old folder was renamed _OLD
        code, out = self.freeze('M2')
        self.assertIn('approval predates reopen', out)
        code, out = self.freeze('M4')
        self.assertIn('approval predates reopen', out)
        approve(self.root, 'K2.3')
        self.assertEqual(self.freeze('M2')[0], 0)

    def test_reopen_middle_keeps_upstream_and_side_branch(self):
        approve(self.root, 'K1.2', 'K2.3', 'K3.2', 'K4.1')
        ticket(self.root, 1, 'DONE', 'M2')
        for m in ('M1', 'M2', 'M3', 'M4'):
            self.assertEqual(self.freeze(m)[0], 0, m)
        self.assertIn('COMPLETE', ms.status_lines(self.p())[0])
        run(ms.cmd_reopen, self.p(), 'M2', 'value changed')
        self.assertEqual(sorted(self.p().frozen), ['M1', 'M4'])

    def test_report_criterion(self):
        approve(self.root, 'K1.2', 'K2.3', 'K3.2')
        ticket(self.root, 1, 'DONE', 'M2')
        self.freeze('M1'), self.freeze('M2')
        (self.root / 'docs' / 'erc.md').write_text('errors: 2\nRESULT: FAIL 2 errors\n')
        code, out = self.freeze('M3')
        self.assertEqual(code, 1)
        self.assertIn('RESULT: FAIL', out)
        (self.root / 'docs' / 'erc.md').write_text('no verdict\n')
        self.assertIn('no RESULT line', self.freeze('M3')[1])

    def test_changed_sealed_file_is_seen_and_blocks_dependents(self):
        approve(self.root, 'K1.2', 'K2.3')
        ticket(self.root, 1, 'DONE', 'M2')
        self.freeze('M1')
        (self.root / 'docs' / 'm1.md').write_text('edited\n')
        code, out = run(ms.cmd_verify, self.p())
        self.assertEqual(code, 1)
        self.assertIn('CHANGED  M1', out)
        self.assertIn('M1 CHANGED 1', '\n'.join(ms.status_lines(self.p())))
        self.assertIn('sealed files CHANGED', self.freeze('M2')[1])

    def test_status_stays_within_limit(self):
        self.assertLessEqual(len(ms.status_lines(self.p())), ms.MAX_STATUS_LINES)

    def test_v1_roadmap_translation(self):
        v1 = ['# MILESTONES · x', 'Konu: y', '<!-- BİÇİM', 'eski', '-->', '', '## M1 · Gereksinimler', 'Faz: hazirlik',
              'Geçici: hayır', 'Bağımlı: -', 'Hedef: h', 'Kriterler:', '- K1.1 | dosya:docs\\SPEC.md | t',
              '- K1.2 | onay:- | o', '- K1.3 | bilet-hepsi:- | b', 'Karar noktası: yok', 'Dondur: docs\\SPEC.md']
        new, phase = ms._v1_roadmap(v1)
        self.assertEqual(phase, {'M1': 'hazirlik'})
        doc = ms.parse(new)
        self.assertEqual([e for e in ms.validate(doc) if 'milestones; must be' not in e[1]], [])
        self.assertEqual([c.type for c in doc.milestones[0].criteria], ['file', 'approval', 'tickets'])
        self.assertEqual(doc.milestones[0].decision, 'none')

    def test_v1_ticket_translation(self):
        new = ms._v1_ticket(['# T-001 · a', 'Durum: YARIM   <!-- AÇIK | YAPILIYOR -->', 'Milestone: M2',
                             '## İstek (koordinatör yazar)', 'Ne yapılacak: şunu yap', '## Sonuç (işçi yazar)'])
        self.assertEqual(new[1], 'Status: PAUSED')
        self.assertEqual(new[3], '## Request (coordinator writes)')
        self.assertEqual(new[4], 'What: şunu yap')


if __name__ == '__main__':
    unittest.main()

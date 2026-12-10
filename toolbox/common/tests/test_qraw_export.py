"""Offline test of tools\qraw_export.py step values (00_coordination/T035). Synthetic .qraw (real, double, stepped) and engine log;
nothing here is a real simulation. The .qraw header itself carries no per-run step values (only the first ".param"), so the
values are read from the log "k of K steps:  .step <p>=<v>" lines.
Run: python -m unittest discover tools\tests"""
import pathlib
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import qraw_export  # noqa: E402


def write_qraw(path, runs):
    """runs: list of lists of (t, v). Header like QSPICE64: Flags real stepped, Variables Time / V(a)."""
    n = sum(len(r) for r in runs)
    hdr = ("Title: * synthetic\nDate: x\nPlotname: Transient Analysis\nFlags: real stepped\nNo. Variables: 2\n"
           f"No. Points: {n}\nCommand: QSPICE64\n.param X=3\nVariables:\n\t0\tTime\ttime\n\t1\tV(a)\tvoltage\nBinary:\n")
    body = b"".join(struct.pack("<dd", t, v) for r in runs for t, v in r)
    pathlib.Path(path).write_bytes(hdr.encode("ascii") + body)


def head_line(csv):
    return pathlib.Path(csv).read_text(encoding="utf-8").split("\n")[0]


class StepInfo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = pathlib.Path(self.tmp.name)
        (self.d / "sim" / "out").mkdir(parents=True)
        self.raw = self.d / "sim" / "tb_x.qraw"
        self.csv = self.d / "sim" / "out" / "tb_x.csv"
        write_qraw(self.raw, [[(0.0, 1.0 * k), (1e-6, 2.0 * k), (2e-6, 3.0 * k)] for k in (1, 2, 3)])

    def tearDown(self):
        self.tmp.cleanup()

    def log(self, text):
        (self.d / "sim" / "out" / "tb_x.log").write_text(text, encoding="utf-8")

    def test_step_values_from_the_log_in_engine_order(self):
        self.log("1 of 3 steps:  .step x=1\n2 of 3 steps:  .step x=2\n3 of 3 steps:  .step x=3\nsome other line\n")   # list 3 1 2 written
        qraw_export.export(self.raw, self.csv)
        self.assertEqual(head_line(self.csv), "# testbench=tb_x.cir; qraw_points=9; decimated_to=9; step_count=3; "
                                              "step_param=x; step_values=1,2,3; step_source=log")
        lines = self.csv.read_text(encoding="utf-8").split("\n")
        self.assertEqual(lines[1], "step,Time,V(a)")                          # existing columns unchanged
        self.assertTrue(lines[2].startswith("1,0,1"))

    def test_negative_and_exponent_values_are_kept_as_written(self):
        self.log("1 of 3 steps:  .step sgn=-1\n2 of 3 steps:  .step sgn=1e-06\n3 of 3 steps:  .step sgn=1\n")
        qraw_export.export(self.raw, self.csv)
        self.assertTrue(head_line(self.csv).endswith("step_param=sgn; step_values=-1,1e-06,1; step_source=log"))

    def test_no_log_or_unusable_log_leaves_the_header_as_before(self):
        qraw_export.export(self.raw, self.csv)                                # no log at all
        self.assertEqual(head_line(self.csv), "# testbench=tb_x.cir; qraw_points=9; decimated_to=9; step_count=3")
        for text in ("1 of 3 steps:  .step x=1\n2 of 3 steps:  .step x=2\n",                         # a run missing
                     "1 of 3 steps:  .step a=1 b=2\n2 of 3 steps:  .step a=1 b=3\n3 of 3 steps:  .step a=2 b=3\n",   # two parameters
                     "1 of 3 steps:  .step x=1\n3 of 3 steps:  .step x=2\n2 of 3 steps:  .step x=3\n"):   # out of order
            self.log(text)
            qraw_export.export(self.raw, self.csv)
            self.assertEqual(head_line(self.csv), "# testbench=tb_x.cir; qraw_points=9; decimated_to=9; step_count=3", text)

    def test_unstepped_run_gets_no_step_fields(self):
        write_qraw(self.raw, [[(0.0, 1.0), (1e-6, 2.0)]])
        self.log("1 of 1 steps:  .step x=1\n")
        qraw_export.export(self.raw, self.csv)
        self.assertNotIn("step_values", head_line(self.csv))


if __name__ == "__main__":
    unittest.main()

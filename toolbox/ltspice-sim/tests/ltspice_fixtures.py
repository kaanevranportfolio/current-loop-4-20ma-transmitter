"""Synthetic LTspice files for the offline tests of tools\\run_ltspice.py (00_coordination/T041). Nothing here is a real simulation."""
import pathlib
import struct


def header(names, npts, stepped=False, double=False, offset=0.0, plotname="Transient Analysis"):
    kinds = ["time" if plotname.startswith("Transient") else "voltage"] + ["voltage"] * (len(names) - 1)
    txt = ("Title: * synthetic\nDate: Fri Oct 23 12:00:00 2026\nPlotname: " + plotname + "\n"
           f"Flags: real{' double' if double else ''} forward{' stepped' if stepped else ''}\nNo. Variables: {len(names)}\nNo. Points: {npts}\n"
           f"Offset:   {offset:.16e}\nCommand: Linear Technology Corporation LTspice\nVariables:\n")
    txt += "".join(f"\t{i}\t{n}\t{k}\n" for i, (n, k) in enumerate(zip(names, kinds)))
    txt += "Binary:\n"
    return txt.encode("utf-16-le")


def record(row, layout="f32"):
    """row = (t, v1, v2, ...): float64 time + float32 others (LTspice 26, KH-052) or float64 for all."""
    if layout == "f64":
        return struct.pack("<" + "d" * len(row), *row)
    return struct.pack("<d", row[0]) + struct.pack("<" + "f" * (len(row) - 1), *row[1:])


def raw_bytes(names, runs, layout="f32", npts_in_header=None, offset=0.0, plotname="Transient Analysis"):
    n = sum(len(r) for r in runs)
    h = header(names, n if npts_in_header is None else npts_in_header, stepped=len(runs) > 1, double=layout == "f64", offset=offset,
               plotname=plotname)
    return h + b"".join(record(row, layout) for r in runs for row in r)


def write_raw(path, names, runs, layout="f32", offset=0.0, plotname="Transient Analysis"):
    pathlib.Path(path).write_bytes(raw_bytes(names, runs, layout, offset=offset, plotname=plotname))

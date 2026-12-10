# SYMBOLS_INDEX - library symbols of docs\sim\symbols.py (generated, do not edit by hand)

Pin offset = (px, py) from the symbol origin at R0 (SVG, y down); absolute pin = origin + rotate(offset); GRID = 1 unit;
rotate: R90 (-py, px), R180 (-px, -py), R270 (py, -px). Exit = side a wire leaves the pin (the pin sits at the end of the lead).
No mirrors. A symbol whose status is not OK is refused by the Sheet.

| Symbol | Pins (name offset exit) | Rotations | Special connections | Test | Status |
|---|---|---|---|---|---|
| resistor | 1 (-40,0) L; 2 (40,0) R | R0, R90, R180, R270 | - | tests/test_symbols.py::test_resistor | OK |
| capacitor | 1 (-40,0) L; 2 (40,0) R | R0, R90, R180, R270 | - | tests/test_symbols.py::test_capacitor | OK |
| inductor | 1 (-40,0) L; 2 (40,0) R | R0, R90, R180, R270 | - | tests/test_symbols.py::test_inductor | OK |
| diode | A (-40,0) L; K (40,0) R | R0, R90, R180, R270 | anode = terminal 0, cathode = terminal 1 | tests/test_symbols.py::test_diode | OK |
| vsource | + (0,-40) U; - (0,40) D | R0, R180 | flip = R180 | tests/test_symbols.py::test_vsource | OK |
| isource | + (0,-40) U; - (0,40) D | R0, R180 | flip = R180; current flows from terminal 0 to terminal 1 | tests/test_symbols.py::test_isource | OK |
| opamp | INP (-25,-28) L; INN (-25,28) L; VCC (45,-70) U; VEE (45,70) D; OUT (135,0) R | R0 | terminal k <-> role by the roles= argument (node order of the model) | tests/test_symbols.py::test_opamp | OK |
| bjt | C (30,-50) U; B (-40,0) L; E (30,50) D; S (56,0) R | R0 | S (substrate) only when the netlist has 4 nodes | tests/test_symbols.py::test_bjt | OK |
| mosfet | D (36,-60) U; G (-50,0) L; S (36,60) D; B (60,0) R | R0 | body = source in the netlist: body joined to the source inside the glyph, terminal B sits on pin S; body on its own net: pin B, not joined | tests/test_symbols.py::test_mosfet | OK |
| subckt | n pins: left (-24, y) L, right (w+24, y) R | R0 | box w x h, n pins in netlist order: first (n+1)//2 on the left edge (offset -24, exit L), the rest on the right edge (offset w+24, exit R), y = h*(row+1)/(cnt+1) (fractional, as drawn today; a layout puts the origin where the pins land on whole units) | tests/test_symbols.py::test_subckt | OK |
| icblock | n pins: left (-20, y) L, right (W+20, y) R, top (x, -20) U, bottom (x, H+20) D; pitch 30 (left/right), 70 (top/bottom) | R0 | generic N-pin IC box generated from PINMAP rows (sh.icblock): pin k = .SUBCKT node position k+1; side from the row (column `side` or `side=<s>` in Note), else by pin name; lead 20 on the grid; exit normal to the edge; three names per pin (net at the pin, DS pin no + name inside, SP node inside) | tests/test_symbols.py::test_icblock | OK |
| ground (glyph) | T (0,0) D | R0 | ground symbol on a pin that exits down: lead 10 down + three bars (R0 only) | tests/test_symbols.py::test_ground | OK |

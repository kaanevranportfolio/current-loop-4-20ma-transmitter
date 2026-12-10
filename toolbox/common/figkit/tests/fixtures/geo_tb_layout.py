"""Positive layout of geo_tb.cir (00_coordination/T047, T049): every wire horizontal / vertical, every wire ends on a pin of its net,
no wire through a symbol body, every wire leaves its pins outward (exit rule). The negative tests change single lines of this file."""
TITLE = "geometry fixture: circuit (geo_tb.cir)"
WIDTH, HEIGHT = 800, 560


def layout(sh, nl):
    sh.vsource("V2", 200, 300)
    sh.ground(("V2", 1))
    sh.vsource("V1", 600, 300)
    sh.ground(("V1", 1))
    sh.mosfet("M1", 400, 300)
    sh.capacitor("C_GD", 300, 160, rot=270)                    # pin 0 (U1_OUT) bottom, pin 1 (LP) top
    sh.resistor("R_S", 436, 440, rot=90)
    sh.ground(("R_S", 1))
    sh.wire(("V2", 0), ("M1", 1), via=[(200, 240), (300, 240), (300, 300)])  # WIRE_GATE
    sh.wire(("C_GD", 0), ("M1", 1), via=[(300, 300)])
    sh.wire(("C_GD", 1), ("M1", 0), via=[(300, 100), (436, 100)])   # WIRE_CGD_LP
    sh.wire(("V1", 0), ("M1", 0), via=[(600, 220), (436, 220)])
    sh.wire(("M1", 2), ("R_S", 0))
    sh.probe_node("V(SRC)", ("R_S", 0), 20, -30)

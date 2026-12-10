"""make_em_report.py -- Cok sayfali otomatik PDF muhendislik raporu ureticisi (cevrimdisi matplotlib PdfPages).

Kullanim (uv):
  uv run --no-project --offline --with matplotlib --with pillow --with numpy python toolbox/paraview/make_em_report.py --summary docs/solver_ladder_summary.json --top-png kicad_rev/full/rev_full_top.png --field-png kicad_rev/full/palace/pv_rev_full_fem_3d.png --sparam-png kicad_rev/full/palace/s_params_rev_full_fdtd_vs_fem.png --out kicad_rev/full/rev_full_em_report.pdf
"""

SKILL_VERSION = "3.0.0"
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from PIL import Image


def add_page_header(fig, title: str, subtitle: str):
    fig.text(0.06, 0.945, title, fontsize=14.5, fontweight="bold", color="#0f172a")
    fig.text(0.06, 0.918, subtitle, fontsize=9.5, color="#475569")
    line = plt.Line2D([0.06, 0.94], [0.905, 0.905], color="#cbd5e1", lw=1.0, transform=fig.transFigure)
    fig.add_artist(line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", required=True, help="docs/solver_ladder_summary.json")
    ap.add_argument("--top-png", required=True)
    ap.add_argument("--field-png", required=True)
    ap.add_argument("--sparam-png", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    data = json.loads(Path(args.summary).read_text(encoding="utf-8"))
    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    plt.rcParams["font.family"] = "DejaVu Sans"

    with PdfPages(out_p) as pdf:
        # Sayfa 1: Yonetici Ozeti ve Coklu Cozucu Dogrulama Merdiveni
        fig = plt.figure(figsize=(11.69, 8.27), dpi=150)  # A4 yatay
        add_page_header(
            fig,
            "OpenEMS_Gemini -- 3B EM & PCB Muhendislik Dogrulama Raporu",
            "T-026 rev_full (USB D+- Kesit Karti) | openEMS v0.37.0 (FDTD) <-> AWS Palace c9f2dfe (3B FEM)",
        )

        ax = fig.add_axes([0.06, 0.46, 0.88, 0.40])
        ax.axis("off")
        ax.set_title("1. Coklu Cozucu Dogrulama Merdiveni", loc="left", fontsize=11.5, fontweight="bold", pad=8)
        rows = [[s["stage"], s["solvers"], s["key_metric"], s["status"]] for s in data["ladder_stages"]]
        tbl = ax.table(
            cellText=rows,
            colLabels=["Basamak", "Cozuculer", "Ana Dogrulama Metrigi", "Durum"],
            loc="upper center",
            cellLoc="left",
            colWidths=[0.27, 0.28, 0.37, 0.08],
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(8.5)
        tbl.scale(1.0, 2.0)
        for (r, c), cell in tbl.get_celld().items():
            if r == 0:
                cell.set_facecolor("#1e293b")
                cell.set_text_props(color="white", fontweight="bold")
            else:
                cell.set_facecolor("#f8fafc" if r % 2 else "white")

        rf = data["rev_full"]
        ax2 = fig.add_axes([0.06, 0.08, 0.88, 0.34])
        ax2.axis("off")
        ax2.set_title(
            f"2. T-026 rev_full Sayisal Ozet (0.1-3.0 GHz | |Sdd21| RMS={rf['rms_Sdd21_dB']} dB, "
            f"|Sdd11| RMS={rf['rms_Sdd11_dB']} dB, Pasiflik RMS={rf['rms_pas']})",
            loc="left",
            fontsize=11.0,
            fontweight="bold",
            pad=8,
        )
        s_rows = [
            [
                f"{s['f_GHz']:.2f} GHz",
                f"{s['oems_Sdd11_dB']:.2f} / {s['oems_Sdd21_dB']:.3f}",
                f"{s['palace_Sdd11_dB']:.2f} / {s['palace_Sdd21_dB']:.3f}",
                f"{s['oems_Scd21_dB']:.2f} / {s['palace_Scd21_dB']:.2f}",
                f"{s['oems_pas']:.4f} / {s['palace_pas']:.4f}",
            ]
            for s in rf["samples"]
        ]
        tbl2 = ax2.table(
            cellText=s_rows,
            colLabels=[
                "Frekans",
                "openEMS Sdd11 / Sdd21 [dB]",
                "Palace Sdd11 / Sdd21 [dB]",
                "Scd21 (oEMS / Palace) [dB]",
                "Pasiflik (oEMS / Palace)",
            ],
            loc="upper center",
            cellLoc="center",
            colWidths=[0.12, 0.24, 0.24, 0.22, 0.18],
        )
        tbl2.auto_set_font_size(False)
        tbl2.set_fontsize(8.5)
        tbl2.scale(1.0, 1.75)
        for (r, c), cell in tbl2.get_celld().items():
            if r == 0:
                cell.set_facecolor("#0f766e")
                cell.set_text_props(color="white", fontweight="bold")
        pdf.savefig(fig)
        plt.close(fig)

        # Sayfa 2: KiCad Geometri ve ParaView 3B FEM Alan Gorseli
        fig = plt.figure(figsize=(11.69, 8.27), dpi=150)
        add_page_header(
            fig,
            "Geometri ve 3B FEM Elektrik Alan Dagilimi (2.0 GHz)",
            "Sol: KiCad rev_full kesit kuponu (22x16 mm, 64 via, R3/R4=22 ohm) | Sag: AWS Palace ParaView |E| kesitleri",
        )
        ax_l = fig.add_axes([0.04, 0.10, 0.44, 0.76])
        ax_l.imshow(Image.open(args.top_png))
        ax_l.axis("off")
        ax_l.set_title("rev_full_top.png (F.Cu / B.Cu / Via Cifi)", fontsize=10.5, pad=6)

        ax_r = fig.add_axes([0.50, 0.10, 0.46, 0.76])
        ax_r.imshow(Image.open(args.field_png))
        ax_r.axis("off")
        ax_r.set_title("pv_rev_full_fem_3d.png (z=1.48 mm & z=-0.35 mm)", fontsize=10.5, pad=6)
        pdf.savefig(fig)
        plt.close(fig)

        # Sayfa 3: S-Parametre Karsilastirma Grafigi
        fig = plt.figure(figsize=(11.69, 8.27), dpi=150)
        add_page_header(
            fig,
            "Karma Mod S-Parametre Capraz Dogrulamasi (0.1 - 3.0 GHz)",
            "openEMS v0.37.0 (0.906M FDTD hucre) vs AWS Palace c9f2dfe (367k tet, Order 1)",
        )
        ax_s = fig.add_axes([0.06, 0.08, 0.88, 0.78])
        ax_s.imshow(Image.open(args.sparam_png))
        ax_s.axis("off")
        pdf.savefig(fig)
        plt.close(fig)

    print(f"PDF raporu olusturuldu: {out_p} ({out_p.stat().st_size} byte)")


if __name__ == "__main__":
    main()

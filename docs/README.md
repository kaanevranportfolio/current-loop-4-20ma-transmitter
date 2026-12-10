# docs_template

`toolbox_template` ile aynı mantık: `docs\` klasörünün temiz, belgesiz iskeleti.

**Kopyalama:** yeni projede `toolbox_template` → `toolbox\`, bu klasör → `docs\` adıyla kopyalanır (proje kökünün altına).

| Alt klasör | Kullanan skill |
|------------|----------------|
| `ref\` (`INDEX.md`; `_crops\` ilk kırpmada oluşur) | datasheet-intake, datasheet-lookup |
| `check\`, `review\crops\` | check-pdf |
| `figures\` | figures, check-pdf |
| `sim\` (testbench başına `sim\<tb>\`) | figures, qspice-sim, ltspice-sim |

**Uyarı:** buradaki hiçbir dosya proje belgesi değildir; ilk belge `D01` olur (D numarası 01'den başlar).

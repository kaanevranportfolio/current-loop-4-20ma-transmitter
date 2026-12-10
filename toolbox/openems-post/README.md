# toolbox/openems-post — İki Uzunluk De-Embedding ve Son İşlem

İki farklı hat uzunluğundan ($L_1, L_2$) yayılma sabiti $\gamma = \alpha + j\beta$, $\varepsilon_{\text{eff}}$ (faz farkı ve $T$/ABCD özdeğer) ve port parazitiği ayıklanmış karakteristik empedans ($Z_{0,B}, Z_{0,C}, Z_{0,\text{sym}}$) çıkarır (T-014, T-017).

## Kullanım (yalnız `uv`)

```powershell
# İki sim klasörü veya result.mat
uv run --no-project --system-certs --with scipy --with numpy python toolbox\openems-post\two_length_post.py <yol_L1> <yol_L2> [--fmin 0.5e9] [--fmax 3e9] [--ref-ee EE] [--ref-z0 Z0] [--npz cikis.npz] [--plot cikis.png]

# Touchstone .s2p girdisi
uv run --no-project --system-certs --with scipy --with numpy python toolbox\openems-post\two_length_post.py hat_L1.s2p hat_L2.s2p --L1 20 --L2 40

# Sentetik hat doğrulaması
uv run --no-project --system-certs --with scipy --with numpy python toolbox\openems-post\two_length_post.py --self-test
```

- **Girdi:** İki `result.mat` (`f, s11, s21, Zref, L`), `sim_*` klasörü veya `.s2p` Touchstone (`.s2p` için `--L1`, `--L2` [mm] zorunlu). `--plot` verilirse `--with matplotlib` gerekir.
- **Çıktı:** Bant ortalamalı $\varepsilon_{\text{eff}}$, $\alpha$, $Z_{0,B}$ (şönt port), $Z_{0,C}$ (seri port), $Z_{0,\text{sym}}$ ve şönt port kapasitesi $C_p$; isteğe bağlı `.npz` ve `.png`.

## Sınırlar
- Simetrik ve karşılıklı 2-kapı ($S_{22}=S_{11}, S_{12}=S_{21}$) varsayar.
- $|\sin(\beta L)| < 0.3$ yarım dalga rezonans noktaları $Z_{0,B}/Z_{0,C}$ ortalamasından dışlanır.
- `TL` portlarda `Zref = ZL(f)` iki koşuda farklı olabildiğinden özdeğer hesabı doğrudan dalga kaskad matrisi (`s2t`) üzerinden yapılır.

## Doğrulama Sayıları (T-017 regresyon)
- `--self-test` ($Z_0=105\,\Omega, \varepsilon_{\text{eff}}=2.85, C_p=45\,\text{fF}$): `ee_eig=2.850000`, `Z0_B=105.0000/105.0000`, `Cp=45.000 fF`.
- **T-010** (`sim_F0_cpw_L20_A_sg` / `sim_F0_cpw_L40_A_sg`, `0.5–3 GHz`): `eps_eff` faz farkı `2.7422`, özdeğer `2.7424`.
- **T-014** (`sim_F0_lh_L20_A_one_R110_sg` / `sim_F0_lh_L40_A_one_R110_sg`, `0.5–1.8 GHz`): `eps_eff` özdeğer `2.6879` (`2.688`), faz farkı `2.6846` (`2.685`), `Z0_B` `118.26 / 116.71` (`118.3 / 116.7`).

---

## Faz 3 Araçları (Touchstone, Karma Mod, SPICE Makromodel, Kayıplı Malzeme & Port Kütüphanesi)

| Modül | Görev | Doğrulama (`[S]`) |
|---|---|---|
| `touchstone_io.py` | Genel $N$-port `.sNp` okuma/yazma (`RI`/`MA`/`DB`), Palace `port-S.csv` → `.sNp`, pasiflik/karşılıklılık denetimi | `--self-test` + `rev_full_palace.s4p` (`30` frekans, `Z0=45 Ω`, `rec_err=8.85e-14`) |
| `mixed_mode.py` | Bockelman-Eisenstadt ortogonal dönüşümü ($S_{dd}, S_{dc}, S_{cd}, S_{cc}$) ve diferansiyel pasiflik | `--self-test` + `rev_full_palace.s4p` (`1 GHz`: `Sdd21=-1.601 dB @ -52.4°`) |
| `spice_macromodel.py` | `.s2p`/`.s4p` → QSPICE/LTspice `.subckt` (`--mode freq` `FREQ` tablosu veya `--mode rlgc` pasif $\pi$-ağ; `--diff`) | `--self-test` (`< %1` RLGC) + `rev_full_diff.sub` (`Z0=90 Ω`) |
| `lossy_material.m` | `add_conducting_sheet` (`AddConductingSheet` + Hammerstad pürüzlülük) & `add_lossy_dielectric` ($\tan\delta \to \kappa$) | `test_phase3_octave.m` (`sigma_eff=3.122e+07 S/m`, `kappa=5.0069e-03 S/m`) |
| `port_library.m` | `add_diff_lumped_ports` (sert mesh kilidi kontrolü) & `add_tl_port_checked` (PML sınır kontrolü) | `test_phase3_octave.m` (`WriteOpenEMS` XML doğrulaması) |

```powershell
# Faz 3 birim testleri ve rev_full Palace -> Touchstone -> Karma Mod -> SPICE zinciri
uv run --no-project --offline --with numpy python toolbox\openems-post\touchstone_io.py --self-test
uv run --no-project --offline --with numpy python toolbox\openems-post\mixed_mode.py --self-test
uv run --no-project --offline --with numpy python toolbox\openems-post\spice_macromodel.py --self-test
powershell -NoProfile -ExecutionPolicy Bypass -File toolbox\openems-run\run_oems.ps1 toolbox\openems-post\test_phase3_octave.m -NoProgress

uv run --no-project --offline --with numpy python toolbox\openems-post\touchstone_io.py --from-palace kicad_rev\full\palace\postpro\rev_full\port-S.csv --ports 1,2,3,4 --z0 45 --out kicad_rev\full\palace\rev_full_palace.s4p
uv run --no-project --offline --with numpy python toolbox\openems-post\mixed_mode.py kicad_rev\full\palace\rev_full_palace.s4p --freqs 0.1,0.5,1.0,2.0,3.0
uv run --no-project --offline --with numpy python toolbox\openems-post\spice_macromodel.py kicad_rev\full\palace\rev_full_palace.s4p --diff --out kicad_rev\full\palace\rev_full_diff.sub
```

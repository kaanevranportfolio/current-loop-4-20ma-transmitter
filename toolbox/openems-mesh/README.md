# toolbox/openems-mesh — Kural Tabanlı Mesh, Bütçe ve Yakınsama Araçları

openEMS / Octave betikleri için ortak mesh kademelendirme, kural tabanlı 3B mesh üretimi, kuru koşu CSX XML bütçe/kilit denetimi, çoklu-mesh yakınsama kıyaslayıcı ve DC-sıfırlı özel uyarım araçları (T-010, T-017, Faz 2).

## Araçlar

### `grade_lines.m`
`x = grade_lines(fx, mr, q)` — `SmoothMeshLines` yerine kullanılır.
- **Girdi:** Sabit çizgi vektörü `fx` (tümü korunur), en büyük hücre `mr`, hedef komşu oranı `q` (örn. `1.3`).
- **Çıktı:** Aralık uzunluğuna ölçeklenmiş, sabit kenar çizgilerini koruyan 1B mesh koordinat vektörü.
- **Sınır:** Ölçekleme nedeniyle komşu oranı `q`'yu küçük miktarda aşabilir; betik çıktısında `mr` kontrolü yapılmalıdır.

### `rule_mesh.m`
`[mesh, stats] = rule_mesh(cfg)` — Kural tabanlı 3B FDTD mesh üretici (Octave).
- **Kurallar:**
  - `metal_x`, `metal_y` (`Nx2` `[a, b]` aralıkları) için **1/3–2/3 metal kenar kuralı** (`d_edge = min(edge_res, (b-a)/3)`).
  - `lock_x`, `lock_y`, `lock_z` (portlar, toplu elemanlar, 2B `ConductingSheet`, dielektrik arayüzler) için sert düzlem kilidi (`1e-12` doğrulamalı).
  - `f_max`, `eps_r_max`, `ppw` (varsayılan `20`) ile $\lambda_{\min}/\text{ppw}$ üst hücre sınırı.
  - `z_layers` / `z_cells` ile katman içi en az hücre sayısı ve `grade_lines` geçiş çapa yumuşatması.
- **Çıktı:** `mesh.x/y/z` ve `stats` (`Nx, Ny, Nz, N_total`, eksen min/max/oran, `ppw_eff`, `dt_cfl_s`, `locks_ok`).

### `mesh_budget.py`
Kuru koşu sonrası üretilen openEMS/CSXCAD `.xml` dosyasını denetler (yalnız Python standart kütüphanesi).
```powershell
uv run --offline --no-project python toolbox\openems-mesh\mesh_budget.py <csx.xml> --fmax 2e9 --epsr 4.4 [--steps 50000] [--log <oems.log>] [--json-out <out.json>]
```
- **Kontroller:**
  1. `grid_budget`: hücre sayısı (`Nx×Ny×Nz`), min/max hücre, 3B CFL `dt_cfl_s`, kaba RAM tahmini (`~100 B/hücre`, `[A]`) ve varsa `--log` gerçek openEMS `dt` kıyası.
  2. `grading_ratio`: eksen bazlı komşu hücre oranı (`≤ 1.5` PASS, `1.5..2.0` WARN, `> 2.0` FAIL).
  3. `dispersion_ppw`: $\lambda_{\min}/\text{max\_cell}$ (`≥ 15` PASS, `10..15` WARN, `< 10` FAIL).
  4. `zero_thickness_locks`: `Properties` altındaki sıfır kalınlıklı `Box` (`P1 == P2`) primitiflerinin (`ProbeBox Type="1"` H-alanı çift ızgara akım probları hariç) `1e-9` içinde mesh çizgisine oturduğunu doğrular.
- **Çıkış kodu:** `FAIL > 0` ise `1`, aksi halde `0`.

### `mesh_convergence.py`
Sıralı (kaba → orta → ince) çoklu-mesh koşularından elde edilen S-parametre CSV'lerini kıyaslar.
```powershell
uv run --offline --no-project python toolbox\openems-mesh\mesh_convergence.py --cases coarse:a.csv,med:b.csv,fine:c.csv [--fmin 0.1e9] [--fmax 2e9] [--rms-limit 0.20] [--max-limit 0.50] [--json-out out.json]
```
- `f_Hz`/`freq_Hz`/`f_GHz`, `S11_dB`/`Sdd11_dB`, `S21_dB`/`Sdd21_dB` veya karmaşık `S11_re/im`, `S21_re/im` sütunlarını okur.
- Ardışık çiftlerde `RMS ΔS21`, `max |ΔS21|`, `RMS ΔS11`, `max |ΔS11|` hesaplar; son çift limitlerin altındaysa `CONVERGED` (`0`), değilse `NOT_CONVERGED` (`1`) döner.

### `pec_connectivity.py`
`openEMS --debug-PEC --no-simulation` çıktısı (`PEC_dump.vtp`) ile `kicad2csx` JSON'unu birleştirip FDTD mesh'inin oluşturduğu bakır sürekliliğini denetler.
```powershell
uv run --offline --no-project --with vtk --with numpy --with shapely python toolbox\openems-mesh\pec_connectivity.py <sim>\PEC_dump.vtp <kart.json> [--vtp-scale 1000.0] [--nets ...] [--json-out rapor.json]
```
- **Kontroller:** `PAD_LOST` (pad/via içinde PEC düğümü yok), `OPEN` (sinyal neti birden fazla bileşene bölünmüş), `SHORT` (farklı netler aynı bileşende; bakır çokgenler dışında kalan köprü kenarı koordinatlarını listeler). `GND` adaları `WARN` sayılır. `FAIL > 0` ise `1` döner.

### `set_sgauss_excite.m`
`[FDTD, fs, T0, tau] = set_sgauss_excite(FDTD, f_min, f_max)`
- **Girdi:** `FDTD` yapısı, alt ve üst bant frekansları `f_min`, `f_max` [Hz].
- **Çıktı:** `SetCustomExcite(FDTD, f_max, fs)` ile DC bileşeni sıfır Gauss × sinüs uyarımı (`T0 = 9/(2π·fc)`, `tau = 3/(2π·fc)`).
- **Sınır:** Çitsiz MSL/toplu yapılarda `SetGaussExcite`'ın DC kalıntısından kaynaklanan statik enerji platosunu önlemek için kullanılır; zarfın `openEMS` `SetGaussExcite` zarfıyla aynı olduğu varsayılır (`[A]`).

## Doğrulama
- **Octave 10.3.0 (`grade_lines.m` / `set_sgauss_excite.m`):**
  - `grade_lines([0 0.1 0.3 1], 0.2, 1.3)` → 8 çizgi, `min=0.0870`, `max=0.1750`.
  - `grade_lines([-30 0 1.53 31.53], 0.5, 1.3)` → `any(x == 0) == 1` ve `any(x == 1.53) == 1` (sabit uç kilidi).
- **Octave 10.3.0 (`rule_mesh.m`, `[S]`):**
  - 2 GHz / `eps_r=4.4` diferansiyel kesit testi: `Nx=50, Ny=40, Nz=19 (38000)`, `max_ratio=1.500`, `ppw_eff=20.491`, `locks_ok=1`, 1/3–2/3 kenar çizgileri `1e-12` içinde doğrulandı.
  - 0.2 mm dar iz testi: `min_dy=0.0653`, `locks_ok=1`, `ppw_eff >= 20`.
- **Python (`test_mesh_tools.py`, `[S]`):**
  - `uv run --offline --no-project python toolbox\openems-mesh\test_mesh_tools.py` → `Ran 6 tests in 0.030s, OK` (`mesh_budget` 4 test + `mesh_convergence` 2 test).
- **Python (`test_pec_connectivity.py`, `[S]`):**
  - `uv run --offline --no-project --with vtk --with numpy --with shapely python toolbox\openems-mesh\test_pec_connectivity.py` → `Ran 3 tests in 0.088s, OK` (temiz PASS, köprü kısa devre `SHORT`, eksik kenar `OPEN`).
- `native_cpwg/grade_lines.m` ince sarmalayıcısı geriye uyumluluk için `toolbox/openems-mesh/grade_lines.m`'e yönlendirir.

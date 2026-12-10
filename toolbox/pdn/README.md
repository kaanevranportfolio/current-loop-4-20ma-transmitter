# `toolbox/pdn` — PDN Empedans ve Dekuplaj Analizi

FastHenry2 frekans taraması `R(f)`, `L(f)` çıktısını (`f_Hz, R_ohm, L_H`) dekuplaj kapasitörü RLC modelleri ve düzlem kapasitansı (`C_plane`) ile birleştirerek `Z_PDN(f)` profilini, anti-rezonans piklerini, `Z_target` uyumluluğunu ve 50 Ω Touchstone `.s1p` dosyasını üretir.

## Kullanım

```powershell
uv run --no-project --offline --with numpy --with matplotlib python toolbox/pdn/pdn_impedance.py `
  --rl-csv pdn_fasthenry/sweep/A_b/A_b.csv `
  --z-target 0.2 `
  --out-dir pdn_fasthenry/z_profile
```

## Parametreler
- `--rl-csv`: FastHenry2 frekans taraması CSV yolu (`f_Hz`, `R_ohm`, `L_H`).
- `--caps-json`: Kapasitör listesi JSON dosyası (`name`, `C_F`, `ESR_ohm`, `ESL_H`, `L_mount_H`, `qty`). Verilmezse yerleşik `sensor_node` profili kullanılır.
- `--c-plane`: Düzlem kapasitansı (F, varsayılan `0`).
- `--z-target`: Hedef empedans (Ω, varsayılan `0.2`).

## FasterCap Araçları (`csx2fc.py`, `run_fastercap.py`)
```powershell
uv run --no-project --offline --with shapely python toolbox/pdn/csx2fc.py pdn_fasthenry/sensor_node.json --nets +3V3 GND --er 4.5 --out-dir pdn_fasthenry/fastercap_sensor_node
uv run --no-project --offline --with numpy python toolbox/pdn/run_fastercap.py pdn_fasthenry/fastercap_sensor_node/scene.lst --tol 0.02 --prefix sensor_node
```
Not: Windows'ta `FasterCap.exe` sandbox dışında (`BypassSandbox: true`) çalıştırılır.

## Model Varsayımları (`[A]`)
- Yerleşik `sensor_node` profili: `C2+C3` (`2 × 22 µF`, `ESR = 15 mΩ`, `ESL = 0.8 nH`, `L_mount = 0.4 nH`) ve `C6` (`100 nF`, `ESR = 30 mΩ`, `ESL = 0.45 nH`, `L_mount = 0.35 nH`) tipik MLCC değerleri `[A]` olarak kullanılmıştır.
- Ölçülen en yüksek FastHenry frekansının (`100 MHz`) üzerinde `R(f)` deri etkisiyle `sqrt(f)` olarak ölçeklenir, `L(f)` son değerde sabit tutulur.

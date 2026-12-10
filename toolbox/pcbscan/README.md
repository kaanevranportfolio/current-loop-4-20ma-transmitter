# toolbox/pcbscan — İz Referans ve Döküm Ortamı Tarayıcısı

`kicad2csx` JSON çıktısındaki her iz segmentini 0.05 mm adımlarla tarayarak aynı katmandaki yan GND boşluğuna ve karşı katmandaki alt GND varlığına göre sınıflar (`CPWG`, `HIBRIT`, `MSL` × `/altGND`, `/altGND_YOK`).

## Kullanım (yalnız `uv`)

```powershell
uv run --no-project --system-certs --with shapely python toolbox\pcbscan\ref_scan.py KART.json [--nets +3V3,VBUS] [--esik 0.6] [--maxg 2.0] [--gnd GND] [--csv cikti.csv]
```

- **Girdi:** `kicad2csx.py` JSON dosyası (segment geometrisi `src` alanından okunur, `Y = -y_KiCad`).
- **Çıktı:** Katman GND alanları ($\text{mm}^2$), seçilen netlerin kategori bazlı toplam uzunlukları [mm] ve istenirse `--csv` segment tablosu.

## Sınırlar
- Yalnız `--gnd` (varsayılan `GND`) bakırına bakar; diferansiyel çiftte karşı taraftaki eş izi (örn. USB D+/D−) görmez.
- `--esik` (varsayılan `0.6 mm`) kullanıcı/stackup seçimine bağlıdır.

## Windows Doğrulama (`pdn_fasthenry/sensor_node.json`, `--nets +3V3,VBUS`)
- `B.Cu GND alani: 1193.7 mm2`, `F.Cu GND alani: 877.1 mm2`
- `+3V3 toplam 89.9 mm`: `HIBRIT/altGND 49.2`, `CPWG/altGND 15.6`, `HIBRIT/altGND_YOK 7.0`, `CPWG/altGND_YOK 6.6`, `MSL/altGND 6.3`, `MSL/altGND_YOK 5.2`
- `VBUS toplam 37.0 mm`: `CPWG/altGND 16.5`, `HIBRIT/altGND 8.9`, `HIBRIT/altGND_YOK 6.6`, `MSL/altGND 2.9`, `CPWG/altGND_YOK 1.5`, `MSL/altGND_YOK 0.5`

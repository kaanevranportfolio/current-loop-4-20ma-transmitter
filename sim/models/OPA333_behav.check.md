# check-spice raporu: OPA333_behav.lib

Araç: check_spice 2.0 (T-037, T-043, T-045). Komut: `check_spice.py sim\models\OPA333_behav.lib --pinmap docs\PINMAP.md --part OPA333 --out sim\models\OPA333_behav.check.md`. Üretim: 2026-12-10 10:49.

## (a) Kimlik

- yol: `sim\models\OPA333_behav.lib`
- boyut: 1000 bayt; satır: 25; .SUBCKT sayısı: 1
- SHA-256: `94e2c8d8969f794d5081502091bbb8e81f5c165fb63b1ffe1a469cb4f43185c3`
- seçilen alt devre: `OPA333` (satır 4-25)
- `.SUBCKT` satırı (aynen): `.SUBCKT OPA333 INP INN VP VN OUT`
- port sırası (1 tabanlı): 1=INP, 2=INN, 3=VP, 4=VN, 5=OUT
- dosyadaki alt devreler: `OPA333` (satır 4)
- aynı ad iki kez tanımlı: yok
- model başlığı ile `docs\ref` kaydı, belge revizyonu: **bilinmiyor**: kayıtta `D05_*` girdisi 0 adet (doc_registry.json)

## (b) Model başlığı yorumları (dosyanın başı, aynen)

```text
1: * OPA333 Behavioral Macromodel (Datasheet-derived from TI SBOS351E)
2: * Zero-drift, rail-to-rail I/O, 1.8 V to 5.5 V supply, IQ = 17 uA typ, GBW = 350 kHz
3: * Pin order: 1=INP, 2=INN, 3=VP, 4=VN, 5=OUT
```

## (c) Port tablosu

| Konum | Port | Sınıf | Gövdede geçtiği satırlar | Datasheet pini (PINMAP) | Not |
|---|---|---|---|---|---|
| 1 | INP | BAĞLI | 8, 10, 11, 16 | 3 +IN | - |
| 2 | INN | BAĞLI | 9, 12, 13, 16 | 4 -IN | - |
| 3 | VP | BAĞLI | 6, 10, 12, 19, 23 | 5 V+ | - |
| 4 | VN | BAĞLI | 6, 8, 9, 11, 13, 16, …(+4) | 2 V- | - |
| 5 | OUT | BAĞLI | 24 | 1 OUT | - |

## (d) Pin eşleşmesi (PINMAP tablosu ve gerçek `.SUBCKT`)

Tablo: `docs\PINMAP.md` (parça `OPA333`, model dosyası `OPA333_behav.lib`).

| Datasheet pin | Belge/sayfa | Konum | SPICE düğümü (tablo) | Etiket | Durum | Ayrıntı |
|---|---|---|---|---|---|---|
| 3 +IN | D05 p.3 | 1 | INP | [A] | EŞLEŞTİ | konum 1 = `INP` |
| 4 -IN | D05 p.3 | 2 | INN | [A] | EŞLEŞTİ | konum 2 = `INN` |
| 5 V+ | D05 p.3 | 3 | VP | [A] | EŞLEŞTİ | konum 3 = `VP` |
| 2 V- | D05 p.3 | 4 | VN | [A] | EŞLEŞTİ | konum 4 = `VN` |
| 1 OUT | D05 p.3 | 5 | OUT | [A] | EŞLEŞTİ | konum 5 = `OUT` |

## (e) Parametreler

| Ad | Değer | Satır | Sınıf |
|---|---|---|---|
| (yok) | - | - | `.SUBCKT` başlığında `PARAMS:` not found; gövdede `.PARAM` not found |

## (f) Makine okunur bölüm

<!-- CHECK_SPICE_JSON_BEGIN -->
```json
{
 "tool": "check_spice 2.0 (T-037, T-043, T-045)",
 "model_path": "sim\\models\\OPA333_behav.lib",
 "model_sha256": "94e2c8d8969f794d5081502091bbb8e81f5c165fb63b1ffe1a469cb4f43185c3",
 "subckt": "OPA333",
 "part": "OPA333",
 "ports": [
   {"name": "INP", "position": 1, "cls": "BAĞLI", "lines": [8, 10, 11, 16], "datasheet_pin": "3 +IN", "group": ""},
   {"name": "INN", "position": 2, "cls": "BAĞLI", "lines": [9, 12, 13, 16], "datasheet_pin": "4 -IN", "group": ""},
   {"name": "VP", "position": 3, "cls": "BAĞLI", "lines": [6, 10, 12, 19, 23], "datasheet_pin": "5 V+", "group": ""},
   {"name": "VN", "position": 4, "cls": "BAĞLI", "lines": [6, 8, 9, 11, 13, 16, 17, 18, 20, 23], "datasheet_pin": "2 V-", "group": "gnd-r"},
   {"name": "OUT", "position": 5, "cls": "BAĞLI", "lines": [24], "datasheet_pin": "1 OUT", "group": ""}
 ],
 "mapping": [
   {"datasheet_pin": "3 +IN", "spice_node": "INP", "position": "1", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "4 -IN", "spice_node": "INN", "position": "2", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "5 V+", "spice_node": "VP", "position": "3", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "2 V-", "spice_node": "VN", "position": "4", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "1 OUT", "spice_node": "OUT", "position": "5", "status": "EŞLEŞTİ"}
 ]
}
```
<!-- CHECK_SPICE_JSON_END -->

## (g) Pin grupları (PINMAP Note hücresindeki `grp=` işareti)

İşaret yoksa port normal pindir. Bu bölüm PINMAP işaretini ve port adlarını olgu olarak yazar; grubu araç belirlemez.

### (g1) Grup işareti, port başına

| Konum | Port | Grup işareti | Sınıf |
|---|---|---|---|
| 1 | INP | - | BAĞLI |
| 2 | INN | - | BAĞLI |
| 3 | VP | - | BAĞLI |
| 4 | VN | gnd-r | BAĞLI |
| 5 | OUT | - | BAĞLI |

### (g2) Adı GND içeren portlar (ad eşleşmesi: model port adı ya da PINMAP datasheet pin adı)

Adı GND içeren port yok.

### (g3) İşaret ile gövde sınıfı

`grp=dummy` işaretli port için gövde sınıfı KULLANILMIYOR dışında olan yok.

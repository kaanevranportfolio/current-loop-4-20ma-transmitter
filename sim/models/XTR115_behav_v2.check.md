# check-spice raporu: XTR115_behav_v2.lib

Araç: check_spice 2.0 (T-037, T-043, T-045). Komut: `check_spice.py sim\models\XTR115_behav_v2.lib --pinmap docs\PINMAP.md --part XTR115 --out sim\models\XTR115_behav_v2.check.md`. Üretim: 2026-12-10 10:49.

## (a) Kimlik

- yol: `sim\models\XTR115_behav_v2.lib`
- boyut: 1503 bayt; satır: 30; .SUBCKT sayısı: 1
- SHA-256: `2799417048166f2cf8a14d8fcf7227d06af17cd6163527a283f802d56f54d5f2`
- seçilen alt devre: `XTR115` (satır 12-30)
- `.SUBCKT` satırı (aynen): `.SUBCKT XTR115 VREF IIN IRET IO E B VP VREG`
- port sırası (1 tabanlı): 1=VREF, 2=IIN, 3=IRET, 4=IO, 5=E, 6=B, 7=VP, 8=VREG
- dosyadaki alt devreler: `XTR115` (satır 12)
- aynı ad iki kez tanımlı: yok
- model başlığı ile `docs\ref` kaydı, belge revizyonu: **bilinmiyor**: model başlığında `Datasheet:` satırı not found

## (b) Model başlığı yorumları (dosyanın başı, aynen)

```text
1: * XTR115 Behavioral Macromodel v2 (Datasheet-derived from TI SBOS124C)
2: * Physical current-divider topology: R1 = 2.475 kohm (IIN-IO), R2 = 25 ohm (IRET-IO)
3: * Pin order matches SOIC-8 (D) package:
4: *   1: VREF  (2.500 V reference output, referenced to IRET)
5: *   2: IIN   (Current input, virtual ground to IRET)
6: *   3: IRET  (Local return for input circuitry, VREF and VREG)
7: *   4: IO    (Loop return / negative supply terminal)
8: *   5: E     (External NPN emitter connection, tied to IRET)
9: *   6: B     (External NPN base drive)
10: *   7: VP    (V+ loop supply, 7.5 V to 36 V)
11: *   8: VREG  (5.0 V regulator output, referenced to IRET)
```

## (c) Port tablosu

| Konum | Port | Sınıf | Gövdede geçtiği satırlar | Datasheet pini (PINMAP) | Not |
|---|---|---|---|---|---|
| 1 | VREF | BAĞLI | 22 | 1 VREF | - |
| 2 | IIN | BAĞLI | 16, 27 | 2 IIN | - |
| 3 | IRET | BAĞLI | 14, 17, 19, 21, 24, 27 | 3 IRET | - |
| 4 | IO | BAĞLI | 16, 17, 19, 21, 24, 27, …(+1) | 4 IO | - |
| 5 | E | BAĞLI | 14 | 5 E | - |
| 6 | B | BAĞLI | 28 | 6 B | - |
| 7 | VP | BAĞLI | 19, 21, 24, 27 | 7 V+ | - |
| 8 | VREG | BAĞLI | 25 | 8 VREG | - |

## (d) Pin eşleşmesi (PINMAP tablosu ve gerçek `.SUBCKT`)

Tablo: `docs\PINMAP.md` (parça `XTR115`, model dosyası `XTR115_behav_v2.lib`).

| Datasheet pin | Belge/sayfa | Konum | SPICE düğümü (tablo) | Etiket | Durum | Ayrıntı |
|---|---|---|---|---|---|---|
| 1 VREF | D01 p.4 | 1 | VREF | [R] | EŞLEŞTİ | konum 1 = `VREF` |
| 2 IIN | D01 p.4 | 2 | IIN | [R] | EŞLEŞTİ | konum 2 = `IIN` |
| 3 IRET | D01 p.4 | 3 | IRET | [R] | EŞLEŞTİ | konum 3 = `IRET` |
| 4 IO | D01 p.4 | 4 | IO | [R] | EŞLEŞTİ | konum 4 = `IO` |
| 5 E | D01 p.4 | 5 | E | [R] | EŞLEŞTİ | konum 5 = `E` |
| 6 B | D01 p.4 | 6 | B | [R] | EŞLEŞTİ | konum 6 = `B` |
| 7 V+ | D01 p.4 | 7 | VP | [R] | EŞLEŞTİ | konum 7 = `VP` |
| 8 VREG | D01 p.4 | 8 | VREG | [R] | EŞLEŞTİ | konum 8 = `VREG` |

## (e) Parametreler

| Ad | Değer | Satır | Sınıf |
|---|---|---|---|
| (yok) | - | - | `.SUBCKT` başlığında `PARAMS:` not found; gövdede `.PARAM` not found |

## (f) Makine okunur bölüm

<!-- CHECK_SPICE_JSON_BEGIN -->
```json
{
 "tool": "check_spice 2.0 (T-037, T-043, T-045)",
 "model_path": "sim\\models\\XTR115_behav_v2.lib",
 "model_sha256": "2799417048166f2cf8a14d8fcf7227d06af17cd6163527a283f802d56f54d5f2",
 "subckt": "XTR115",
 "part": "XTR115",
 "ports": [
   {"name": "VREF", "position": 1, "cls": "BAĞLI", "lines": [22], "datasheet_pin": "1 VREF", "group": ""},
   {"name": "IIN", "position": 2, "cls": "BAĞLI", "lines": [16, 27], "datasheet_pin": "2 IIN", "group": ""},
   {"name": "IRET", "position": 3, "cls": "BAĞLI", "lines": [14, 17, 19, 21, 24, 27], "datasheet_pin": "3 IRET", "group": "gnd-r"},
   {"name": "IO", "position": 4, "cls": "BAĞLI", "lines": [16, 17, 19, 21, 24, 27, 29], "datasheet_pin": "4 IO", "group": "gnd"},
   {"name": "E", "position": 5, "cls": "BAĞLI", "lines": [14], "datasheet_pin": "5 E", "group": ""},
   {"name": "B", "position": 6, "cls": "BAĞLI", "lines": [28], "datasheet_pin": "6 B", "group": ""},
   {"name": "VP", "position": 7, "cls": "BAĞLI", "lines": [19, 21, 24, 27], "datasheet_pin": "7 V+", "group": ""},
   {"name": "VREG", "position": 8, "cls": "BAĞLI", "lines": [25], "datasheet_pin": "8 VREG", "group": ""}
 ],
 "mapping": [
   {"datasheet_pin": "1 VREF", "spice_node": "VREF", "position": "1", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "2 IIN", "spice_node": "IIN", "position": "2", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "3 IRET", "spice_node": "IRET", "position": "3", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "4 IO", "spice_node": "IO", "position": "4", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "5 E", "spice_node": "E", "position": "5", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "6 B", "spice_node": "B", "position": "6", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "7 V+", "spice_node": "VP", "position": "7", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "8 VREG", "spice_node": "VREG", "position": "8", "status": "EŞLEŞTİ"}
 ]
}
```
<!-- CHECK_SPICE_JSON_END -->

## (g) Pin grupları (PINMAP Note hücresindeki `grp=` işareti)

İşaret yoksa port normal pindir. Bu bölüm PINMAP işaretini ve port adlarını olgu olarak yazar; grubu araç belirlemez.

### (g1) Grup işareti, port başına

| Konum | Port | Grup işareti | Sınıf |
|---|---|---|---|
| 1 | VREF | - | BAĞLI |
| 2 | IIN | - | BAĞLI |
| 3 | IRET | gnd-r | BAĞLI |
| 4 | IO | gnd | BAĞLI |
| 5 | E | - | BAĞLI |
| 6 | B | - | BAĞLI |
| 7 | VP | - | BAĞLI |
| 8 | VREG | - | BAĞLI |

### (g2) Adı GND içeren portlar (ad eşleşmesi: model port adı ya da PINMAP datasheet pin adı)

Adı GND içeren port yok.

### (g3) İşaret ile gövde sınıfı

`grp=dummy` işaretli port için gövde sınıfı KULLANILMIYOR dışında olan yok.

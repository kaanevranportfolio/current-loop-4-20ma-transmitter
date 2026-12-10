# check-spice raporu: XTR115_behav.lib

Araç: check_spice 2.0 (T-037, T-043, T-045). Komut: `check_spice.py docs\sim\models\XTR115_behav.lib --pinmap docs\PINMAP.md --part XTR115`. Üretim: 2026-12-10 09:49.

## (a) Kimlik

- yol: `docs\sim\models\XTR115_behav.lib`
- boyut: 1656 bayt; satır: 34; .SUBCKT sayısı: 1
- SHA-256: `0d88828229f10b6f164bcec704f38c556fe6105234462a74edce9251e4418e98`
- seçilen alt devre: `XTR115` (satır 12-34)
- `.SUBCKT` satırı (aynen): `.SUBCKT XTR115 VREF IIN IRET IO E B VP VREG`
- port sırası (1 tabanlı): 1=VREF, 2=IIN, 3=IRET, 4=IO, 5=E, 6=B, 7=VP, 8=VREG
- dosyadaki alt devreler: `XTR115` (satır 12)
- aynı ad iki kez tanımlı: yok
- model başlığı ile `docs\ref` kaydı, belge revizyonu: **bilinmiyor**: model başlığında `Datasheet:` satırı not found

## (b) Model başlığı yorumları (dosyanın başı, aynen)

```text
1: * XTR115 Behavioral Macromodel (Datasheet-derived from TI SBOS124C, rev. Jan 2026)
2: * Note: TI does not publish an official PSpice/SPICE model for XTR115/XTR116.
3: * Pin order matches SOIC-8 (D) package:
4: *   1: VREF  (2.500 V reference output, referenced to IRET)
5: *   2: IIN   (Current input, virtual ground to IRET)
6: *   3: IRET  (Local return for input circuitry, VREF and VREG)
7: *   4: IO    (Loop return / negative supply terminal)
8: *   5: E     (External NPN emitter connection, 25 ohm internal sense to IO)
9: *   6: B     (External NPN base drive)
10: *   7: VP    (V+ loop supply, 7.5 V to 36 V)
11: *   8: VREG  (5.0 V regulator output, referenced to IRET)
```

## (c) Port tablosu

| Konum | Port | Sınıf | Gövdede geçtiği satırlar | Datasheet pini (PINMAP) | Not |
|---|---|---|---|---|---|
| 1 | VREF | BAĞLI | 26 | 1 VREF | - |
| 2 | IIN | BAĞLI | 18 | 2 IIN | - |
| 3 | IRET | BAĞLI | 19, 21, 23, 25, 28 | 3 IRET | - |
| 4 | IO | BAĞLI | 14 | 4 IO | - |
| 5 | E | BAĞLI | 16 | 5 E | - |
| 6 | B | BAĞLI | 32 | 6 B | - |
| 7 | VP | BAĞLI | 23, 25, 28, 31 | 7 V+ | - |
| 8 | VREG | BAĞLI | 29 | 8 VREG | - |

## (d) Pin eşleşmesi (PINMAP tablosu ve gerçek `.SUBCKT`)

Tablo: `docs\PINMAP.md` (parça `XTR115`, model dosyası `XTR115_behav.lib`).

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
 "model_path": "docs\\sim\\models\\XTR115_behav.lib",
 "model_sha256": "0d88828229f10b6f164bcec704f38c556fe6105234462a74edce9251e4418e98",
 "subckt": "XTR115",
 "part": "XTR115",
 "ports": [
   {"name": "VREF", "position": 1, "cls": "BAĞLI", "lines": [26], "datasheet_pin": "1 VREF", "group": ""},
   {"name": "IIN", "position": 2, "cls": "BAĞLI", "lines": [18], "datasheet_pin": "2 IIN", "group": ""},
   {"name": "IRET", "position": 3, "cls": "BAĞLI", "lines": [19, 21, 23, 25, 28], "datasheet_pin": "3 IRET", "group": "gnd-r"},
   {"name": "IO", "position": 4, "cls": "BAĞLI", "lines": [14], "datasheet_pin": "4 IO", "group": "gnd"},
   {"name": "E", "position": 5, "cls": "BAĞLI", "lines": [16], "datasheet_pin": "5 E", "group": ""},
   {"name": "B", "position": 6, "cls": "BAĞLI", "lines": [32], "datasheet_pin": "6 B", "group": ""},
   {"name": "VP", "position": 7, "cls": "BAĞLI", "lines": [23, 25, 28, 31], "datasheet_pin": "7 V+", "group": ""},
   {"name": "VREG", "position": 8, "cls": "BAĞLI", "lines": [29], "datasheet_pin": "8 VREG", "group": ""}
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

# check-spice raporu: SI2309CDS.lib

Araç: check_spice 2.0 (T-037, T-043, T-045). Komut: `check_spice.py docs\sim\models\SI2309CDS.lib --pinmap docs\PINMAP.md --part SI2309CDS-T1-GE3`. Üretim: 2026-12-10 09:49.

## (a) Kimlik

- yol: `docs\sim\models\SI2309CDS.lib`
- boyut: 451 bayt; satır: 23; .SUBCKT sayısı: 1
- SHA-256: `b8d71d12d78fa6bcfef038d24ce70d396012a1660fcce861719292af3e87816d`
- seçilen alt devre: `SI2309CDS` (satır 4-23)
- `.SUBCKT` satırı (aynen): `.SUBCKT SI2309CDS D G S`
- port sırası (1 tabanlı): 1=D, 2=G, 3=S
- dosyadaki alt devreler: `SI2309CDS` (satır 4)
- aynı ad iki kez tanımlı: yok
- model başlığı ile `docs\ref` kaydı, belge revizyonu: **bilinmiyor**: model başlığında `Datasheet:` satırı not found

## (b) Model başlığı yorumları (dosyanın başı, aynen)

```text
1: * SI2309CDS-T1-GE3 P-Channel MOSFET (Datasheet-derived, Vishay 68980)
2: * VDS = -60 V, RDS(on) ~ 380 mOhm @ VGS = -10 V, Package: SOT-23
3: * Pins: 1=D (Drain), 2=G (Gate), 3=S (Source)
```

## (c) Port tablosu

| Konum | Port | Sınıf | Gövdede geçtiği satırlar | Datasheet pini (PINMAP) | Not |
|---|---|---|---|---|---|
| 1 | D | BAĞLI | 5, 6 | 3 D | - |
| 2 | G | BAĞLI | 5 | 1 G | - |
| 3 | S | BAĞLI | 5, 6 | 2 S | - |

## (d) Pin eşleşmesi (PINMAP tablosu ve gerçek `.SUBCKT`)

Tablo: `docs\PINMAP.md` (parça `SI2309CDS-T1-GE3`, model dosyası `SI2309CDS.lib`).

| Datasheet pin | Belge/sayfa | Konum | SPICE düğümü (tablo) | Etiket | Durum | Ayrıntı |
|---|---|---|---|---|---|---|
| 1 G | D03 p.1 | 2 | G | [R] | EŞLEŞTİ | konum 2 = `G` |
| 2 S | D03 p.1 | 3 | S | [R] | EŞLEŞTİ | konum 3 = `S` |
| 3 D | D03 p.1 | 1 | D | [R] | EŞLEŞTİ | konum 1 = `D` |

## (e) Parametreler

| Ad | Değer | Satır | Sınıf |
|---|---|---|---|
| (yok) | - | - | `.SUBCKT` başlığında `PARAMS:` not found; gövdede `.PARAM` not found |

## (f) Makine okunur bölüm

<!-- CHECK_SPICE_JSON_BEGIN -->
```json
{
 "tool": "check_spice 2.0 (T-037, T-043, T-045)",
 "model_path": "docs\\sim\\models\\SI2309CDS.lib",
 "model_sha256": "b8d71d12d78fa6bcfef038d24ce70d396012a1660fcce861719292af3e87816d",
 "subckt": "SI2309CDS",
 "part": "SI2309CDS-T1-GE3",
 "ports": [
   {"name": "D", "position": 1, "cls": "BAĞLI", "lines": [5, 6], "datasheet_pin": "3 D", "group": ""},
   {"name": "G", "position": 2, "cls": "BAĞLI", "lines": [5], "datasheet_pin": "1 G", "group": ""},
   {"name": "S", "position": 3, "cls": "BAĞLI", "lines": [5, 6], "datasheet_pin": "2 S", "group": ""}
 ],
 "mapping": [
   {"datasheet_pin": "1 G", "spice_node": "G", "position": "2", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "2 S", "spice_node": "S", "position": "3", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "3 D", "spice_node": "D", "position": "1", "status": "EŞLEŞTİ"}
 ]
}
```
<!-- CHECK_SPICE_JSON_END -->

## (g) Pin grupları (PINMAP Note hücresindeki `grp=` işareti)

İşaret yoksa port normal pindir. Bu bölüm PINMAP işaretini ve port adlarını olgu olarak yazar; grubu araç belirlemez.

### (g1) Grup işareti, port başına

| Konum | Port | Grup işareti | Sınıf |
|---|---|---|---|
| 1 | D | - | BAĞLI |
| 2 | G | - | BAĞLI |
| 3 | S | - | BAĞLI |

### (g2) Adı GND içeren portlar (ad eşleşmesi: model port adı ya da PINMAP datasheet pin adı)

Adı GND içeren port yok.

### (g3) İşaret ile gövde sınıfı

`grp=dummy` işaretli port için gövde sınıfı KULLANILMIYOR dışında olan yok.

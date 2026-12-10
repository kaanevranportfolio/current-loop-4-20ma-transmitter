# check-spice raporu: SMBJ36A.lib

Araç: check_spice 2.0 (T-037, T-043, T-045). Komut: `check_spice.py docs\sim\models\SMBJ36A.lib --pinmap docs\PINMAP.md --part SMBJ36A-13-F`. Üretim: 2026-12-10 09:49.

## (a) Kimlik

- yol: `docs\sim\models\SMBJ36A.lib`
- boyut: 335 bayt; satır: 15; .SUBCKT sayısı: 1
- SHA-256: `ab8efaad504acb591fb591258db6b578229a9354219ae992008d14d6654c90fc`
- seçilen alt devre: `SMBJ36A` (satır 4-15)
- `.SUBCKT` satırı (aynen): `.SUBCKT SMBJ36A K A`
- port sırası (1 tabanlı): 1=K, 2=A
- dosyadaki alt devreler: `SMBJ36A` (satır 4)
- aynı ad iki kez tanımlı: yok
- model başlığı ile `docs\ref` kaydı, belge revizyonu: **bilinmiyor**: model başlığında `Datasheet:` satırı not found

## (b) Model başlığı yorumları (dosyanın başı, aynen)

```text
1: * SMBJ36A-13-F Unidirectional TVS Diode (Datasheet-derived, Diodes Inc. ds19002)
2: * VRWM = 36 V, VBR = 40.0 V min @ 1 mA, VC = 58.1 V @ 10.3 A, 600 W SMB
3: * Pins: 1=K (Cathode), 2=A (Anode)
```

## (c) Port tablosu

| Konum | Port | Sınıf | Gövdede geçtiği satırlar | Datasheet pini (PINMAP) | Not |
|---|---|---|---|---|---|
| 1 | K | BAĞLI | 5 | 1 Cathode | - |
| 2 | A | BAĞLI | 5 | 2 Anode | - |

## (d) Pin eşleşmesi (PINMAP tablosu ve gerçek `.SUBCKT`)

Tablo: `docs\PINMAP.md` (parça `SMBJ36A-13-F`, model dosyası `SMBJ36A.lib`).

| Datasheet pin | Belge/sayfa | Konum | SPICE düğümü (tablo) | Etiket | Durum | Ayrıntı |
|---|---|---|---|---|---|---|
| 1 Cathode | D04 p.1 | 1 | K | [R] | EŞLEŞTİ | konum 1 = `K` |
| 2 Anode | D04 p.1 | 2 | A | [R] | EŞLEŞTİ | konum 2 = `A` |

## (e) Parametreler

| Ad | Değer | Satır | Sınıf |
|---|---|---|---|
| (yok) | - | - | `.SUBCKT` başlığında `PARAMS:` not found; gövdede `.PARAM` not found |

## (f) Makine okunur bölüm

<!-- CHECK_SPICE_JSON_BEGIN -->
```json
{
 "tool": "check_spice 2.0 (T-037, T-043, T-045)",
 "model_path": "docs\\sim\\models\\SMBJ36A.lib",
 "model_sha256": "ab8efaad504acb591fb591258db6b578229a9354219ae992008d14d6654c90fc",
 "subckt": "SMBJ36A",
 "part": "SMBJ36A-13-F",
 "ports": [
   {"name": "K", "position": 1, "cls": "BAĞLI", "lines": [5], "datasheet_pin": "1 Cathode", "group": ""},
   {"name": "A", "position": 2, "cls": "BAĞLI", "lines": [5], "datasheet_pin": "2 Anode", "group": "gnd"}
 ],
 "mapping": [
   {"datasheet_pin": "1 Cathode", "spice_node": "K", "position": "1", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "2 Anode", "spice_node": "A", "position": "2", "status": "EŞLEŞTİ"}
 ]
}
```
<!-- CHECK_SPICE_JSON_END -->

## (g) Pin grupları (PINMAP Note hücresindeki `grp=` işareti)

İşaret yoksa port normal pindir. Bu bölüm PINMAP işaretini ve port adlarını olgu olarak yazar; grubu araç belirlemez.

### (g1) Grup işareti, port başına

| Konum | Port | Grup işareti | Sınıf |
|---|---|---|---|
| 1 | K | - | BAĞLI |
| 2 | A | gnd | BAĞLI |

### (g2) Adı GND içeren portlar (ad eşleşmesi: model port adı ya da PINMAP datasheet pin adı)

Adı GND içeren port yok.

### (g3) İşaret ile gövde sınıfı

`grp=dummy` işaretli port için gövde sınıfı KULLANILMIYOR dışında olan yok.

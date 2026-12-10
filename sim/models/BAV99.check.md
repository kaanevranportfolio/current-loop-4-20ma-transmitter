# check-spice raporu: BAV99.lib

Araç: check_spice 2.0 (T-037, T-043, T-045). Komut: `check_spice.py sim\models\BAV99.lib --pinmap docs\PINMAP.md --part BAV99 --out sim\models\BAV99.check.md`. Üretim: 2026-12-10 10:49.

## (a) Kimlik

- yol: `sim\models\BAV99.lib`
- boyut: 347 bayt; satır: 16; .SUBCKT sayısı: 1
- SHA-256: `27aa996b5982ec08cff49a506526a328423bc7f17a417196735044f0a9e94f20`
- seçilen alt devre: `BAV99` (satır 4-16)
- `.SUBCKT` satırı (aynen): `.SUBCKT BAV99 A1 K2 MID`
- port sırası (1 tabanlı): 1=A1, 2=K2, 3=MID
- dosyadaki alt devreler: `BAV99` (satır 4)
- aynı ad iki kez tanımlı: yok
- model başlığı ile `docs\ref` kaydı, belge revizyonu: **bilinmiyor**: kayıtta `D06_*` girdisi 0 adet (doc_registry.json)

## (b) Model başlığı yorumları (dosyanın başı, aynen)

```text
1: * BAV99 Dual Series High-Speed Switching Diode (Datasheet-derived, Nexperia)
2: * VR = 100 V, IF = 215 mA, IR < 5 nA @ 25 C
3: * Pins: 1=A1 (Anode 1), 2=K2 (Cathode 2), 3=MID (Common K1/A2)
```

## (c) Port tablosu

| Konum | Port | Sınıf | Gövdede geçtiği satırlar | Datasheet pini (PINMAP) | Not |
|---|---|---|---|---|---|
| 1 | A1 | BAĞLI | 5 | 1 A1 | - |
| 2 | K2 | BAĞLI | 6 | 2 K2 | - |
| 3 | MID | BAĞLI | 5, 6 | 3 K1/A2 | - |

## (d) Pin eşleşmesi (PINMAP tablosu ve gerçek `.SUBCKT`)

Tablo: `docs\PINMAP.md` (parça `BAV99`, model dosyası `BAV99.lib`).

| Datasheet pin | Belge/sayfa | Konum | SPICE düğümü (tablo) | Etiket | Durum | Ayrıntı |
|---|---|---|---|---|---|---|
| 1 A1 | D06 p.1 | 1 | A1 | [A] | EŞLEŞTİ | konum 1 = `A1` |
| 2 K2 | D06 p.1 | 2 | K2 | [A] | EŞLEŞTİ | konum 2 = `K2` |
| 3 K1/A2 | D06 p.1 | 3 | MID | [A] | EŞLEŞTİ | konum 3 = `MID` |

## (e) Parametreler

| Ad | Değer | Satır | Sınıf |
|---|---|---|---|
| (yok) | - | - | `.SUBCKT` başlığında `PARAMS:` not found; gövdede `.PARAM` not found |

## (f) Makine okunur bölüm

<!-- CHECK_SPICE_JSON_BEGIN -->
```json
{
 "tool": "check_spice 2.0 (T-037, T-043, T-045)",
 "model_path": "sim\\models\\BAV99.lib",
 "model_sha256": "27aa996b5982ec08cff49a506526a328423bc7f17a417196735044f0a9e94f20",
 "subckt": "BAV99",
 "part": "BAV99",
 "ports": [
   {"name": "A1", "position": 1, "cls": "BAĞLI", "lines": [5], "datasheet_pin": "1 A1", "group": ""},
   {"name": "K2", "position": 2, "cls": "BAĞLI", "lines": [6], "datasheet_pin": "2 K2", "group": ""},
   {"name": "MID", "position": 3, "cls": "BAĞLI", "lines": [5, 6], "datasheet_pin": "3 K1/A2", "group": ""}
 ],
 "mapping": [
   {"datasheet_pin": "1 A1", "spice_node": "A1", "position": "1", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "2 K2", "spice_node": "K2", "position": "2", "status": "EŞLEŞTİ"},
   {"datasheet_pin": "3 K1/A2", "spice_node": "MID", "position": "3", "status": "EŞLEŞTİ"}
 ]
}
```
<!-- CHECK_SPICE_JSON_END -->

## (g) Pin grupları (PINMAP Note hücresindeki `grp=` işareti)

İşaret yoksa port normal pindir. Bu bölüm PINMAP işaretini ve port adlarını olgu olarak yazar; grubu araç belirlemez.

### (g1) Grup işareti, port başına

| Konum | Port | Grup işareti | Sınıf |
|---|---|---|---|
| 1 | A1 | - | BAĞLI |
| 2 | K2 | - | BAĞLI |
| 3 | MID | - | BAĞLI |

### (g2) Adı GND içeren portlar (ad eşleşmesi: model port adı ya da PINMAP datasheet pin adı)

Adı GND içeren port yok.

### (g3) İşaret ile gövde sınıfı

`grp=dummy` işaretli port için gövde sınıfı KULLANILMIYOR dışında olan yok.

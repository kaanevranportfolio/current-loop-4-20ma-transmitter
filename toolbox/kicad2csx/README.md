# kicad2csx: KiCad → CSXCAD doğrudan hattı (T-009)

`.kicad_pcb` dosyasını (KiCad 9 ve 10 biçimi) doğrudan okur, geometriyi JSON'a yazar. `ImportKicadJson.m` bu JSON'dan openEMS/CSXCAD geometrisini kurar. .hyp/hyp2mat hattının yerine geçer. Neden: hyp2mat 2021'de arşivlendi, openEMS 0.37 paketinde yok; arıza çıkarsa düzelten yok. Ayrıca `kicad-cli` HyperLynx dışa aktaramıyor.

## Kullanım

```powershell
# 1) JSON (yalnız uv; bağımlılık yok)
uv run --no-project python toolbox\kicad2csx\kicad2csx.py KART.kicad_pcb CIKTI.json [--nets GND,SIG] [--clip xmin,xmax,ymin,ymax] [--arcseg 32] [--summary]
# stackup yoksa: [--thickness 1.51] [--er 4.5] [--tand 0.02] [--cu 0.035]
# yalnız kuru özet (JSON yazmadan):
uv run --no-project python toolbox\kicad2csx\kicad2csx.py KART.kicad_pcb --summary
```

```matlab
% 2) Octave betiğinde (çizim birimi mm)
addpath(fullfile(pwd, '..', 'toolbox', 'kicad2csx'));
CSX = InitCSX();
[CSX, kc] = ImportKicadJson(CSX, 'kart.json', 'copper', 'pec');   % 'pec' | 'sheet' | 'thick'
...
CSX = DefineRectGrid(CSX, 1e-3, mesh);
```

Örnek betik: `kicad_csx_flush\ms_csx_flush.m`.

## Koordinat kuralı (bütün araçlarda aynı)

- Birim mm.
- **X = x_KiCad, Y = −y_KiCad.** KiCad'de y aşağı doğru artar; CSXCAD'de y yukarı. Bu kural .hyp dışa aktarımı ve Elmer `kicad2gmsh.py` ile aynı, bu yüzden koordinatlar .hyp ile birebir karşılaştırılabilir.
- Koordinatlar mutlak KiCad koordinatlarıdır; orijin kaydırılmaz.
- `--clip` sınırları da (X, Y) cinsindendir.
- z yukarı; z = 0 en alttaki bakır katman.
- Bakır kalınlığı z yığınına **katılmaz**: bakır sıfır kalınlıklı tabaka, dielektrikler üst üste dizilir. 2 katmanlı kartta B.Cu z = 0, F.Cu z = h. Bu T-003/T-005 düzeniyle aynı.
- Bakır kalınlığı JSON'da `t` olarak durur; `'copper','sheet'` (kayıp modeli) ve `'copper','thick'` bunu kullanır. `thick`: üst katman z..z+t, alt katman z−t..z, iç katman z ± t/2.
- Maske katmanları yığının dışında: üst maske h..h+t, alt maske −t..0.

## JSON alanları

| Alan | İçerik |
|---|---|
| `stackup` | Katmanlar ustten alta: `kind` copper / dielectric / mask, `t`, `z` (bakır) ya da `z0`..`z1`, `er`, `tand`, `material` |
| `copper_layers` | Katman → `z`, `t`, `side` (top / bottom / inner) |
| `outline` | Edge.Cuts kapalı döngüleri, alana göre büyükten küçüğe (ilk = dış sınır), saat yönü tersi |
| `bbox` | [Xmin, Xmax, Ymin, Ymax] (outline'dan; outline yoksa bakırdan) |
| `polygons` | `layer`, `net`, `kind` (segment / arc / pad / zone / via_pad / graphic), `src`, `pts` (N×2) |
| `vias` | Silindir: `x`, `y`, `r_drill`, `r_pad`, `z0`, `z1`, `layers`, `net`, `kind` (via / pth) |
| `unsupported`, `warnings`, `counts` | Okunamayan öğeler (tür → sayı + örnek), uyarılar, öğe sayıları |

## ImportKicadJson seçenekleri

| Seçenek | Varsayılan | Anlamı |
|---|---|---|
| `'copper'` | `'pec'` | `pec`: AddMetal + sıfır kalınlık AddPolygon. `sheet`: AddConductingSheet(σ, t). `thick`: AddMetal + AddLinPoly (kalınlık t) |
| `'sigma'` | 5.8e7 | `sheet` için iletkenlik [S/m] |
| `'unit'` | 1e-3 | Çizim biriminin metre karşılığı (`sheet` kalınlığı için) |
| `'mask'` | false | true: maske katmanlarını dielektrik olarak ekle (öncelik 90) |
| `'loss'` | false | true: kappa = 2π·f_kappa·ε0·εr·tanδ |
| `'f_kappa'` | 1e9 | Kayıp için referans frekans [Hz] |
| `'vias'` | true | Via/PTH namlusu: PEC silindir, yarıçap `r_drill`, z0..z1 (öncelik 300) |
| `'outline'` | true | Dielektrik: dış Edge.Cuts döngüsünün LinPoly'si. false ya da döngü yoksa bbox kutusu |

- Öncelikler: maske 90, dielektrik 100, bakır 200, via 300.
- Özellik adları: `<katman>_copper` (ör. `F.Cu_copper`), `Dielectric_<katman_adı>` (boşluk → `_`), `via_barrel`. Katman başına tek bakır özelliği vardır; net ayrımı JSON'da kalır.
- Çıktı `kc`: `layers` (name, z, t, side, prop), `diel`, `bbox`, `outline`, `polygons`, `nvia`, `d` (ham JSON).

## Desteklenen KiCad öğeleri

- **Stackup:** `setup > stackup`: copper, core/prepreg (dielectric, `epsilon_r`, `loss_tangent`, `material`), Top/Bottom Solder Mask (er yoksa 3.3). Silk ve paste geçilir.
- **Stackup yoksa:** açık `UYARI: STACKUP YOK` + kullanıcı parametreleri (`--thickness`, `--er`, `--tand`, `--cu`). Varsayılanlar: dielektrik = `general thickness` − 2·0.035 mm, er 4.5, tanδ 0.
- **Net'ler:** KiCad 9 (`(net 1 "ad")` + net tablosu) ve KiCad 10 (`(net "ad")`). `--nets` filtresi bakır çokgenleri ve via'lara uygulanır.
- **Kart sınırı (Edge.Cuts):** `gr_line`, `gr_arc`, `gr_rect`, `gr_circle`, `gr_poly` ve footprint içindeki `fp_*` eşdeğerleri. Çizgi/yay parçaları 1 µm toleransla zincirlenip kapalı döngülere birleştirilir.
- **İz (`segment`):** dikdörtgen + iki yarım daire uç (KiCad izleri her zaman yuvarlak uçlu). Yarım daire `--arcseg`/2 kenarla yaklaşılır (varsayılan 16).
- **Yay iz (`arc`):** start–mid–end çemberi örneklenir, ±w/2 ofset, yuvarlak uçlar.
- **Zone dolgusu:** dosyadaki `filled_polygon` (katman başına). Yeniden doldurma yapılmaz. KiCad delikli dolguyu "kırık" (fractured) tek dış sınır olarak saklar: delikler sıfır genişlikli bir yarıkla dışa bağlıdır. Bu biçim olduğu gibi AddPolygon'a verilir. `pts` içindeki `arc` öğeleri örneklenir. Keepout / rule area zone'ları atlanır.
- **Footprint pad'leri:** `rect`, `roundrect` (r = rratio·min(sx, sy)), `circle`, `oval` (stadyum). Footprint dönüşü konuma uygulanır. Pad açısı dosyada mutlak (footprint açısı dahil) olarak saklanır ve öyle kullanılır. Katmanlar: `F.Cu`, `B.Cu`, `*.Cu`, `F&B.Cu`. SMD ve PTH bakırı; PTH deliği silindir (`kind: pth`). NPTH pad'leri sayılır, bakırı yok.
- **Via:** silindir (yarıçap drill/2, katman aralığı z0..z1; delik kaplaması = dolu bakır silindir) + her bakır katmanda pad diski (çap `size`). blind/micro via'lar katman aralığında silindir olur (uyarı).
- **Bakır grafikler:** kart düzeyi `gr_poly`, `gr_rect`, `gr_line`, `gr_arc`, `gr_circle` (dolu) ve footprint içi `fp_*` bakır şekilleri. .hyp bunları dışa aktarmıyordu (KiCad #10244).
- **Kırpma (`--clip`):** Sutherland–Hodgman kutu kırpması; via merkezi kutu dışındaysa atlanır.

## Desteklenmeyenler ve sınırlar (çıktıda `unsupported` / `UYARI` olarak listelenir)

- Pad şekli `custom` ve `trapezoid` → dikdörtgen (size) yaklaşımı. `roundrect` pahı (chamfer) yok sayılır. `padstack` (katman başına farklı şekil) → ön katman şekli.
- Oval delik → küçük çaplı silindir. Pad drill offset → bakır kaydırılır, delik pad merkezinde kalır.
- Footprint içindeki zone; bakır metin (`gr_text`, `fp_text`); doldurulmamış bakır daire; bakır poligonun kenar çizgisi (stroke); `gr_curve` (Bezier).
- Doldurulmamış zone (`filled_polygon` yok) → atlanır. Dolgu eskiyse sonuç da eskidir; önce KiCad'de doldur (B) ve kaydet.
- Edge.Cuts'taki iç döngüler (kart içindeki kesikler) JSON'da durur, ama `ImportKicadJson` dielektriği yalnız dış döngüden kurar (uyarı verir).
- Katman başına tek bakır özelliği vardır; aynı katmandaki çakışan çokgenler (pad + iz + zone) birleştirilmez, üst üste çizilir (PEC'te sorun değil). `sheet` modelinde çakışan kısımlar kalınlık olarak toplanmaz.
- Stackup'ta `addsublayer` → yalnız ilk alt katman okunur. Çok katmanlı kartta stackup yoksa dielektrikler eşit bölünür (doğrulanmadı).
- Port, mesh ve PML uzatması bu aracın işi değil; simülasyon betiği kurar (ör. `ms_csx_flush.m`).

## Doğrulama (T-009)

- `kicad_hyp_flush\ms_flush.kicad_pcb`: JSON çokgenleri .hyp POLYGON köşeleriyle 1 µm içinde aynı (en büyük fark 1.2e-9 mm). Karşılaştırma aracı: `kicad_csx_flush\compare_hyp.py`.
- `ms_csx_flush.m` (MSL port, mesh A, band): T-007 G2 (hyp2mat, 0.37) ile eps_eff ve Z0 farkı ≤ %0.02. Ayrıntı `kicad_csx_flush\README.md`.

## Geometri Ön-Kontrolü (`preflight_csx.py`)

`kicad2csx.py` ile üretilen JSON geometrisini openEMS/Palace koşusundan önce 6 modülde denetler. `kicad2csx.py` sıfır bağımlılıkla kalmaya devam eder; `preflight_csx.py` önbellekteki `shapely` ile çalışır.

```powershell
uv run --offline --no-project --with shapely python toolbox\kicad2csx\preflight_csx.py KART.json ^
  [--gnd GND] [--signal-nets NET1,NET2] [--fmax 5e9] [--min-clearance 0.05] ^
  [--connect-tol 1e-3] [--port-edges xmin,xmax] [--pml-edges ymin,ymax] [--edge-tol 0.01] ^
  [--floating-fail-area 0.5] [--max-return-via 2.5] [--strict] [--json-out rapor.json]
```

### Seçenekler

| Seçenek | Varsayılan | Anlamı |
|---|---|---|
| `--gnd` | `GND` | Referans toprak net adı |
| `--signal-nets` | `''` (tüm adlı netler) | Virgülle ayrılmış sinyal net adları |
| `--fmax` | `5e9` | En yüksek frekans (Hz); $\lambda_g$ ve via çiti aralığı için |
| `--min-clearance` | `0.05` | Netler arası minimum açıklık uyarısı (mm) |
| `--connect-tol` | `1e-3` | 3B bağlantı grafiği birleştirme toleransı (mm) |
| `--port-edges` | `''` | Kesit-port kenarları (`xmin,xmax,ymin,ymax` alt kümesi; dielektrik + GND + sinyal flush) |
| `--pml-edges` | `''` | Kesit-PML duvar kenarları (`xmin,xmax,ymin,ymax` alt kümesi; dielektrik + GND flush) |
| `--edge-tol` | `0.01` | Kenar temas toleransı (mm) |
| `--floating-fail-area` | `0.5` | Yüzer GND adası `FAIL` alanı eşiği (mm²) |
| `--max-return-via` | `2.5` | Sinyal geçiş via'sı → en yakın GND via üst sınırı (mm) |
| `--strict` | kapalı | `WARN` bulgularında da çıkış kodu `1` döndür |
| `--json-out` | `''` | Makine-okunur JSON rapor dosyası yaz |

### 6 Denetim Modülü ve Çıkış Kodları

1. **`stackup_geometry`**: JSON `warnings`/`unsupported` özeti, çoklu `Edge.Cuts`, dejenere çokgen/via ve çakışık bakır `z` düzlemleri.
2. **`short_clearance`**: Aynı katmanda netler arası örtüşme/sıfır boşluk (`FAIL`), düşük açıklık (`WARN`), adsız bakır teması (`WARN`) ve via deliklerinin farklı net bakırını delmesi (`FAIL`).
3. **`connectivity_islands`**: 3B Union-Find ile yüzer GND adası (`>= --floating-fail-area` → `FAIL`), adsız yüzer bakır (`WARN`), sinyal neti kopukluğu (`WARN`) ve `< 2` katmanda bağlanan askıda via (`WARN`).
4. **`section_pml`**: `--port-edges` için dielektrik + alt GND + sinyal kesit-flush sürekliliği; `--pml-edges` için dielektrik + alt GND kesit-flush sürekliliği (`FAIL`/`PASS`).
5. **`via_fence`**: Üst/iç GND adalarında dikişsiz bakır (`0` via → `FAIL`), Prim MST ile via çiti aralığı (`> λg/10` → `WARN`) ve sinyal geçiş via'larına en yakın GND dönüş via mesafesi (`WARN`).
6. **`fdtd_readiness`**: $\varepsilon_r$, toplam $h$, $\lambda_g$, $h/\lambda_g$, $\lambda_g/20$, önerilen en ince yatay hücre (`min_gap/3`) ve mikro-kenar (`< 1e-4 mm`) sayısı (`INFO`).

- **Çıkış kodları:** `0` (`FAIL=0`, `--strict` varsa `WARN=0`), `1` (aksi halde).

### Doğrulama Özeti

- **Birim testleri (`toolbox\kicad2csx\test_preflight.py`):** 8/8 sentetik vaka `OK` (`0.033 s`, `EXIT=0`).
- **`kicad_csx_flush\ms_flush.json` (`--port-edges xmin,xmax --pml-edges ymin,ymax`):** `FAIL=0, WARN=0, PASS=8, INFO=1, EXIT=0`.
- **`kicad_rev\rev_usb.json` (`--pml-edges xmin,xmax,ymin,ymax --fmax 2e9`):** `FAIL=0, WARN=0, PASS=8, INFO=1, EXIT=0`.
- **`usb_openems\usb_full.json` (`--fmax 2e9`):** `FAIL=0, WARN=5, PASS=2, INFO=4, EXIT=0`.

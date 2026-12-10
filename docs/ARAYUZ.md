# ARAYUZ - model, pin eşleme ve simülatör alanı (bu projeye uyarlanmış arayüz notu, T-034 adım 4)
Köken: v3 `docs\INTERFACES.md` bölüm 3, 10, 11 (C:\pipelines\buck_tps54302_v3, salt okunur) bu projenin düzenine uyarlandı. FACTS.md ve SPEC.md bu projede yoktur, atıf yapılmaz. Yapı: toolbox (kod) + docs (belge); SPICE modeli bir belgedir.

## Etiketler (her olguda)
[V] bir belgede okundu (belge, sayfa) | [M] ölçüldü (sayılarla) | [C] hesaplandı; mühendisin yeniden ürettiği simülasyon ve araç koşuları dahil | [R] ajan raporu, mühendis yeniden üretmedi (belge metninden okuma dahil) | [A] varsayım. [V] yalnız mühendis koyar; ajan veya araç yazmaz.

## 1. Model kaydı (`docs\sim\models\MODELS.md`)
Sim-kritik her parça için bir satır; alanlar: `part` (tam MPN) | `model_file` | `source_url` | `retrieved` | `sha256` | `represents` (switching/averaged, ne içerir) | `cannot_show` | `pin_order` (düğüm sırası, datasheet pin adlarıyla) | etiket. Bilinmeyen hücre `?` yazılır, uydurulmaz. Model yoksa ve parça sim-kritikse parça seçilemez; pasifler için parazitli genel R/L/C serbesttir (model sayılmaz).
Model başına belgeler (yanında): `<model>.check.md` (`toolbox\check-spice\check_spice.py` olgu raporu: (a) kimlik, (b) model başlığı yorumları, (c) port tablosu, (d) pin eşleşmesi, (e) parametreler, (f) json, (g) pin grupları; karar vermez, onay vermez, bloklamaz; mühendis onayı pin eşleme kontrol PDF'indedir, [V]) ve `<model>_CAPABILITY.md` (yalnız model metninden, satır numaralı).

## 2. Pin eşleme tablosu (`docs\PINMAP.md`, bölüm adı "Pin eşleme")
Simülasyon devre şekilleri her terminal için üç ad gösterir: datasheet pini (DS), SPICE model düğümü (SP), testbench net (TB). DS ve SP bu tablodan, TB testbench `.cir` dosyasından gelir. Parça başına terminal başına bir satır. Başlık satırı tam olarak `toolbox\common\figkit\pin_map.py` COLS'tur:
`Part | Doc (D<nn>) | Page | Pkg pin no | Datasheet pin name | Model file | .SUBCKT node position | SPICE node name | Label | Note`
Sonuna isteğe bağlı `side` sütunu (left|right|top|bottom|boş) eklenebilir (`circuits.py` ve `check_spice.py` kabul eder; `pin_map.py` yalnız sade başlığı kabul eder). Aynı bölümdeki ikinci tablo ("Ayrıntı") araç tarafından okunmaz.
Note işaretleri (boşlukla ayrılmış): `side=<s>`, `draw=no` (şemada çizilmez, mühendis kararı), `grp=<grup>` (T-052). İşaretsiz pin normaldir (GNDSENSE dahil), bağlantısı datasheet ve devreden çıkar. Tek sözdizimi `pin_map.group_of`; bilinmeyen sözcük, `iso` dışında alan adı, hücrede iki işaret hata:
- `grp=gnd`: adi GND (GND, GND_1); testbench'te doğrudan 0'a.
- `grp=gnd-r`: AGND, SGND, DGND; 0'a 1 mΩ ile [A], datasheet değeri DEĞİL.
- `grp=iso[:alan]`: yalıtımlı toprak; 0'a bağlanmaz, alanlar arası megaohm [A], değeri mühendis belirler.
- `grp=dummy`: dış komponente bağlanmayan pin (LM317 OUT_1); boşta, şemada çizilmez, legend satırı yazılmaz (`draw=no` için de, T-054).
Şema: `gnd`/`gnd-r` tek GND sembolüne gider; `gnd-r` dirençleri çizilmez, altyazı/legend'a not yazılmaz. Rapor: check-spice (g).
GND sembolü netlist'teki gerçek bağlantıdan çizilir (T-066): pinin neti 0'sa (ya da `gnd-r` için 1 mΩ ile 0'a katlanmışsa) sembol çizilir; `grp=` işareti yalnız "bu pin GND grubunda" der, bağlantı iddia etmez.
Net 0 değilse (ya da pin boşta ise) sembol çizilmez, gerçek bağlantı çizilir ve şema üreticisi `WARNING: XU1 pin GND (grp=gnd): netlist'te net <ad>, 0 değil; toprak sembolü çizilmedi` yazar (öneri içermez).
Netlist kanıtı: `check_spice.py ... --tb <lt>.cir --tb <qs>.cir` raporun (g4) bölümüne her örneğin GND grubu portlarının düğümünü satır numarasıyla yazar; simülasyon çıktısı 0'a bağlılığı tek başına kanıtlamaz.
Gerilim kaynağı kutup işareti (T-065): düz negatif DC değerde (V(n+) - V(n-) < 0) `+` n- tarafına, `-` n+ tarafına çizilir (yalnız iki karakter yer değiştirir; konum, pin, yön aynı); etiket netlist değerini işaretiyle gösterir ("DC -2.5 V"). PWL/SIN/PULSE/AC ve sıfır/pozitif değerde işaret değişmez; sayı olmayan değer (parametre, `{...}`) işareti değiştirmez ve şema üreticisi WARNING yazar. `Schematic.vsource(swap_marks=None)`: `None` kural, `True` zorla çevir, `False` zorla çevirme.
Kurallar: (1) Datasheet sütunları yalnız belgenin kendisinden gelir, etiket [R]; mühendis crop ile karşılaştırınca [V]. (2) SPICE sütunları model dosyasının `.SUBCKT` satırı okunarak yazılır (konum 1 tabanlı), etiket [R]; bir koşu doğrularsa [M]. (3) Bilinmeyen hücre `?`; şekilde taralı kutu ve altbilgide `UNMAPPED TERMINALS: n`. (4) Testbench'te olup tabloda olmayan terminal WARNING'dir. (5) Pin sırası ile `.SUBCKT` sırası farklı olabilir; hata değildir. (6) Tabloyu gerçek `.SUBCKT` satırıyla `check_spice.py` karşılaştırır ve satır başına durumu yazar (EŞLEŞTİ / FARKLI / ADI-FARKLI / MODELDE-FAZLA-UÇ / TABLODA-FAZLA-SATIR; rapor bölüm (d)); pin_map.py tabloyu karşılaştırmadan basar.
Mühendis kontrol belgesi: aynı tablo + Crop sütunuyla `docs\check\pinmap_<part>.md` -> `check_pdf` ile PDF.
Araçlar: `python toolbox\common\figkit\pin_map.py --cir sim\<tb>.cir --instance XU1 --part <MPN> --pin-map docs\PINMAP.md --out <fig>.svg`; `circuits.py ... --pin-map docs\PINMAP.md --part XU1=<MPN>`.

## 3. Simülatör alanı ve model politikası
- `simulator` alanı (`qspice` | `ltspice`; LTspice için sürümle: `ltspice 26.1.1`) şuralarda yazılır: `docs\sim\INDEX.md` satırı, her `result.png` altlığı (`result.py` CONFIG `simulator`; yoksa `simulator: not stated` + WARNING), LTspice sonuç dosyaları `_lt` sonekiyle (`<stem>_lt.csv`, `<stem>_lt.summary.md`, `<stem>_lt.progress.json/.log`; QSPICE'ın `<stem>.csv` adı kullanılmaz). Alan yoksa sonuç qspice sayılmaz, eksik alan hatadır.
- Aynı sonucu iki simülatörde koşturan satırlar ayrı satırdır; farkı ayrıca raporla, kabul edilebilir farka mühendis karar verir.
- Model politikası: üretici modeli byte-exact, `docs\sim\models\` altında, testbench `sim\<tb>.cir` içinde `.include ..\docs\sim\models\<dosya>` ile (yol `sim\` klasörüne göre, örnek: `sim\lm317_basic.cir`). Araç ve ajan modeli ASLA değiştirmez; tek meşru ayar yolu modelin `.SUBCKT` başlığındaki `PARAMS:` parametreleridir (testbench örnek satırında, amaçlı; simülatörde doğrulama ölçülmedi). Modelin SHA-256 ve kaynak bilgisi `MODELS.md`'de, testbench satırında SHA-256 `docs\sim\INDEX.md`'de.
- LTspice'ın kendi kütüphanesinden gelen parçalar projeye kopyalanmaz; yalnız oradaki parça sonuçta "LTspice library part" diye etiketlenir ve üretici modelinin yerini almaz. QSPICE'ın okuyamadığı modelle LTspice'ta koşulan sonuç iki gerçekle etiketlenir: `simulator=ltspice` ve "model QSPICE'ta okunamıyor".

## 4. Simülasyon öncesi kapı sırası (eski projelerden; koşuculara bağlantısı bu projede henüz yok)
model kaydı (MODELS.md) -> `check_spice.py` raporu (`<model>.check.md`) -> `<model>_CAPABILITY.md` -> pin eşleme tablosu + onaylı pinmap PDF (`docs\check\pinmap_<part>.pdf`, [V]) -> smoke koşusu -> asıl simülasyon -> şekiller. Rapor yoksa simülasyon kurulmaz. Şema üretimi (`circuits.py`, `--pin-map` ile) raporu T-044'ten beri okur ve rapor yoksa ya da model SHA-256 uyuşmuyorsa şema üretmez; koşucuların rapora bağlanması ayrı iştir. Bu madde sırayı kaydeder.

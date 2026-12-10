# FastHenry2 (Windows) — başsız çalıştırma ve doğrulama (T-015)

## Kurulum
- FastFieldSolvers Software Bundle **5.2.0** (2019-07-30), x64. Kurulum klasörü `C:\Program Files (x86)\FastFieldSolvers\` (64 bit kurucu da `(x86)` altına kuruyor; kayıt defteri `HKLM\SOFTWARE\FastFieldSolvers\*\Settings\Path`).
- Çalıştırılabilirler:
  - `FastHenry2\FastHenry2.exe`: FastHenry 3.6.2 portu (2019-04-08). Belgeler: `FastHenry2.chm`, `FastHenry_User_Guide.pdf`, `FastHenry_nonuniform_gndplane_manual.pdf`. Araçlar: `Utilities\` (MakeLcircuit, MakeLnegative, ReadOutput, Zbuf, skin_depth_calculator.xlsx).
  - `FastCap2\FastCap2.exe` (3.6.0) ve geometri üreteçleri (`Utilities\`).
  - `FasterCap\FasterCap.exe` (6.0.7).
  - `FastModel\FastModel.exe` (3.0.1, görselleştirici).
- Örnekler: `C:\Users\Public\Documents\FastFieldSolvers\FastHenry2\` (`*.inp`, `Automation\VBScript\fhdriv.vbs`).

## Başsız çalıştırma
- Windows portu v3.0'dan beri **komut satırı argümanı almıyor**; dışarıdan sürüş yalnız Automation (COM) ile yapılıyor. Kaynak: `FastHenry2\History.txt`, "Porting Version 3.0": *"Added Automation support. Removed the possibility to pass arguments to FastHenry when launching from the command line (must use Automation)."*
- COM nesnesi `FastHenry2.Document` (LocalServer32 = FastHenry2.exe). Automation ile açılınca pencere **gizli** başlar. Kaynak: FastHenry2.chm, "FastHenry2 Automation Overview" ve "ShowWindow Method".
- Metotlar (chm): `Run(commandLine)` (konsol komut satırı, örn. `"x.inp" -S tag`), `IsRunning`, `Stop`, `GetFrequencies`, `GetResistance`, `GetInductance` (3B dizi [frekans][satır][sütun]), `GetRowPortNames`, `GetColPortNames`, `Quit`.
- Sorun ve çözümü (pywin32): nesne tip bilgisi vermiyor. `GetTypeInfo` hata veriyor, bu yüzden `gencache.EnsureDispatch` olmuyor. Geç bağlamada da sıfır argümanlı metotlar özellik okuması sanılıyor: `fh.Quit` erişimi Quit'i çalıştırıyor, `fh.Quit()` ise `'bool' object is not callable` hatası veriyor. `run_fh.py` bu yüzden metotları `_oleobj_.Invoke(dispid, 0, DISPATCH_METHOD, True, ...)` ile çağırıyor.
- `Zc.mat` girdi dosyasının klasörüne yazılıyor. `-S <ad>` seçeneği dosya adını `Zc<ad>.mat` yapıyor; böylece koşular birbirinin çıktısının üstüne yazmıyor.

### run_fh.py
```
uv run --no-project --with pywin32 python toolbox/fasthenry/run_fh.py GIRDI.inp [-o CIKTI.csv] [--timeout 600]
```
(bu makinede uv paket indirmek için `--system-certs` istiyor)
- FastHenry'yi gizli çalıştırır, `Zc<girdi>.mat` dosyasını okur, CSV yazar: `f_Hz, i, j, R_ohm, L_H, ReZ_ohm, ImZ_ohm, R_com_ohm, L_com_H`. L = Im(Z)/(2πf). `*_com` sütunları Automation'ın tam hassasiyetli değerleri; Zc.mat 6 anlamlı basamak verir. İkisi arasındaki göreli fark 1e-4'ü aşarsa uyarı basar.
- Çıkış kodu: 0 başarılı, 2 çalıştırılamadı, 3 zaman aşımı, 4 çıktı okunamadı. Koşu sonunda FastHenry2.exe kapanıyor (tasklist'te kalan süreç yok).
- `--opts "..."`: FastHenry komut satırı seçenekleri (Kullanım Kılavuzu §2.3). Örnek: `-a off` (çok kutuplu otomatik inceltme kapalı), `-p diag` (köşegen önkoşullayıcı).
- Konsol günlüğü `SetLogCallback` (FastHenry2.chm) ile `<girdi>.log` dosyasına yazılır. Zc.mat çıkmazsa günlüğün son satırları basılır. (T-016)

## Girdi biçimi (özet; ayrıntı FastHenry_User_Guide.pdf)
- `.units mm`, `.default sigma=5.8e4` (mm birimiyle; 5.8e7 S/m).
- Düğüm `N1 x= y= z=`. Parça `E1 N1 N2 w= h= nwinc= nhinc=`: kesit w×h, filamanlar nwinc×nhinc.
- Düzgün düzlem `g1 x1.. y1.. z1.. x2.. x3.. thick= seg1= seg2=`, düzlem düğümleri `+ nin (x,y,z)`.
- `.equiv` düğümleri kısa devre eder, `.external A B` port tanımlar, `.freq fmin= fmax= ndec=` frekansları verir, dosya `.end` ile biter.
- Girdi üreteci: `mk_microstrip.py L seg1 seg2 nwinc [fmin fmax ndec]` → `ms_<L>.inp`. T-003 mikroşeridi: w 2.9, h 1.51 mm, 35 µm bakır, 20 mm genişlikte düzlem; iz uzak uçta düzleme kısa devre.

## Doğrulama (T-015; girdiler ve çıktılar `fasthenry_test/`)
100 MHz. L' = (L40 − L20) / 20 mm. Mesh, ms_20 için seg1 40, ms_40 için seg1 80.

| seg2 / nwinc | L20 (nH) | L40 (nH) | L' (nH/m) | Linux'a göre (302.6) | xs2d'ye göre (306.0) | openEMS T-003'e göre (305.8) | süre L40 |
|---|---|---|---|---|---|---|---|
| 40 / 12  | 6.13576 | 12.18977 | 302.70 | +0.03 % | −1.08 % | −1.01 % | 1.4 s |
| 80 / 16  | 6.13775 | 12.19305 | 302.76 | +0.05 % | −1.06 % | −0.99 % | 10.1 s |
| 120 / 24 | 6.13331 | 12.18310 | 302.49 | −0.04 % | −1.15 % | −1.08 % | 31.5 s |

- Linux sonucu (L20 6.136, L40 12.190) ile tek tek fark ≤ %0.06. Kabul ölçütleri (Linux ≤ %0.5, xs2d ≤ %2) sağlandı.
- Üç mesh, Linux'taki üç mesh değeriyle (302.7 / 302.8 / 302.5) aynı. Windows ikilisi ile MIT kaynağından derlenen Linux sürümü aynı sonucu veriyor.

## Frekans taraması (ms_40, mesh 80/40/12)
Dosyalar: `fasthenry_test/ms_40_RL.csv`, `ms_40_RL.png`. Ham çıktılar: `ms_40_sweep.csv` (1–100 MHz, ndec 5) ve `ms_40_lowf.csv` (100 Hz–1 MHz, ndec 2; DC karşılaştırması için ek koşu).

| f | R (mΩ) | L (nH) |
|---|---|---|
| 100 Hz (≈DC) | 8.617 | 15.347 |
| 100 kHz | 9.298 | 13.363 |
| 1 MHz | 10.890 | 12.440 |
| 10 MHz | 14.016 | 12.225 |
| 100 MHz | 16.552 | 12.190 |

- DC el hesabı (referans): iz R = L/(σ w t) = 6.795 mΩ. Düzlem, akım 20 mm genişliğin tamamına düzgün yayılırsa 0.985 mΩ. Toplam 7.780 mΩ.
- FastHenry DC değeri 8.617 mΩ. İz katkısı el hesabıyla aynı (tek parça, düzgün filamanlar), bu durumda düzlem katkısı 1.82 mΩ çıkıyor.
- [A] Fark, düzlemin iki noktadan beslenmesinden geliyor olabilir: akım noktadan yayılırken ek direnç oluşur (nin/nout). Kaba tahmin: her uçta (1/π)·ln(W/(π·a)) kare, a ≈ 0.5 mm hücre alınırsa ≈ 0.81 kare. İki uçta toplam ≈ 0.80 mΩ eder; 0.985 + 0.80 ≈ 1.78 mΩ, gözlenen 1.82 mΩ'a yakın.
- L 15.35 nH'den (DC, dönüş akımı düzleme yayılmış) 12.19 nH'ye iniyor. İniş 10 kHz–1 MHz arasında; köşe kabaca R/(2πL) ≈ 90 kHz. Bu, dönüş akımının izin altında toplanmasıyla (yakınlık etkisi) uyumlu.
- R, 1 MHz'ten 100 MHz'e 10.9'dan 16.6 mΩ'a çıkıyor; burada iz genişliğinde ve düzlemde akım kenarlara/iz altına toplanıyor.
- SINIR: girdide `nhinc=1` var ve düzlem kalınlığı tek filaman. Deri derinliği 1 MHz'te 66 µm, 100 MHz'te 6.6 µm (< 35 µm). Kalınlık yönündeki deri etkisi çözülmüyor; bu yüzden 10–100 MHz'te R düşük kalır [A]. L' sonucuna etkisi küçük (mesh tablosu). R(f) gerekiyorsa nhinc ≥ 3 ile yeniden koşulmalı.

## csx2fh.py: KiCad (kicad2csx JSON) → FastHenry (T-016)

```
uv run --no-project python toolbox/kicad2csx/kicad2csx.py KART.kicad_pcb KART.json
uv run --no-project python toolbox/fasthenry/csx2fh.py KART.json CIKTI.inp --planes mesh --pitch 1.0 --nwinc 7 --nhinc 5     --port U3.2 U3.1 --short C2.1 C2.2 [--short ...] [--freq 1e2 1e8 5] [--heal i,j] [--cut L:x1,y1,x2,y2] [--model m.json]
uv run --system-certs --no-project --with pywin32 python toolbox/fasthenry/run_fh.py CIKTI.inp --opts "-a off -p diag"
```
- Düğüm belirteci: `REF.PAD` (pad merkezi, F.Cu öncelikli), `REF.PAD@B.Cu`, `L:X,Y` (katmandaki en yakın düğüm) ya da `L:x1,y1,x2,y2` (dikdörtgendeki tüm zone hücreleri tek düğüme bağlanır; rijit uç). X = x_KiCad, Y = −y_KiCad (kicad2csx kuralı).
- `--nets` (varsayılan `+3V3,GND`) seçilen netlerin bakırını modele alır. Diğer netler yalnız `--heal` dışlaması için kullanılır.

### Model seçimleri
| Öğe | FastHenry karşılığı | Gerekçe |
|---|---|---|
| İz (`segment`) | `E` elemanı; merkez çizgisi JSON `src`'den, w = iz genişliği, h = t, `nwinc × nhinc` | Uçlar 1 µm içinde birleşir. Başka izin ortasına değen uç o izi böler (T bağlantısı). |
| Via / PTH | Her katmanda düğüm + dikey `E`, kare kesit kenarı √π·r_drill | Dolu silindirle aynı kesit (kicad2csx kuralı). |
| Pad | Merkez düğümü. Pad içine düşen iz ucundan merkeze `E` (w = padin iç genişliği). | Pad bakırının direnci yaklaşık. |
| Zone dolgusu (`filled_polygon`, kırık/delikli) | Grup bbox'ı `pitch`'e en yakın tam sayıda hücreye bölünür. Merkezi çokgen içinde olan hücre bir düğüm (çift-tek kuralı, kırık biçimdeki sıfır genişlikli yarık sorun olmaz). | Kenar dolgu sınırıyla aynı; `g` düzlemindeki yarım hücre taşması yok. |
| Pad/via → zone | `--tie area` (varsayılan): pad/via alanına (0.75·pitch kenar payıyla) düşen hücreler pad düğümüne `.equiv` (rijit pad). `nearest`: tek hücre. | Termal kollar ızgarada çözülmez; pad bakırı rijit sayılır. |
| Yüzen bileşen | Hiçbir şeye bağlanmayan zone adacıkları atılır (`--keep-floating` ile kalır). | |
| Kısa devre edilmiş eleman | `.equiv` zinciriyle iki ucu aynı düğüme düşen eleman atılır. `.equiv`'ler sınıf başına yıldız biçimine indirilir. | Akım taşımaz. Windows FastHenry2 gereksiz/döngülü `.equiv`'lerde sessizce duruyordu. |
| `--heal` | Verilen segmentler (JSON `polygons` sırası) kaldırılmış sayılır. Şeridi `heal-clear` kadar genişletilir, `--heal-net` zone'u orayı doldurur; başka net bakırına `heal-clear`'dan yakın hücreler hariç. | Yalnız what-if; kart dosyasına dokunulmaz. |

### Zone kipi: `--planes mesh` kullan
- `--planes g`: aynı ızgara FastHenry'nin düzgün düzlemi olarak yazılır (köşeler = en dış hücre merkezleri, dolu olmayan hücreler `hole point`). Basit vakada (ms_flush) segment ağıyla birebir aynı sonucu verdi (12.49947 nH), 400 kat hızlı. AMA pad/via `.equiv`'leri olan gerçek kartta (sensor_node) Windows FastHenry2 dosyayı okuduktan sonra **sessizce duruyor**: günlükte hata yok, Zc.mat yok. Bu, ızgara aralığından bağımsız (0.5 / 1 / 2 mm). `.equiv`'ler yıldız biçimine indirilince bir adım ilerliyor, bu kez çok kutuplu özetten sonra duruyor. Nedeni bulunamadı (`.equiv` yarılama: tek suçlu satır yok).
- `--planes mesh`: her hücre arası ayrı `E` elemanı. sensor_node'da çalışıyor. `-a off` gerekli; yoksa "Huh? filament not expected length" (çok kutuplu otomatik inceltme) hatası çıkıyor.
- Süre: varsayılan önkoşullayıcı (`cube`) 1 mm ızgarada 4 frekans için 644 s harcadı. `-p diag` aynı sonucu (fark ≤ 1e-4) 86 s'de veriyor (1 mm, 11k filaman). 0.7 mm'de (22k filaman) 4 frekans 1725 s.

### Doğrulama (T-016 adım 2; `pdn_fasthenry/conv_test/`)
`kicad_hyp_flush/ms_flush.kicad_pcb`: F.Cu'da 2.9 mm × 40 mm şerit zone, B.Cu'da 20 × 40 mm GND zone. Port x = 100'de (şerit → düzlem), kısa devre x = 140'ta. 100 MHz, nhinc 1.

| Model | L (nH) | Not |
|---|---|---|
| T-015 `mk_microstrip` (E iz, `g` düzlem), z düzeni csx2fh ile aynı (düzlem merkezi −t/2) `ref_ms40_zshift` | 12.268 | referans |
| aynı, düzlem ve port düğümleri hücre merkezine çekilmiş (hat 0.58 mm kısa) `ref_v2_plane_inset` | 12.093 | uç düzeni etkisi −1.4 % |
| aynı, iz `g` şeridi, tek düğümden besleme `ref_v1_strip_g` | 12.536 | şeritte akım yayılması +3.6 % |
| csx2fh, tek düğümden besleme, p 0.58 / 0.29 (`flushg_*`) | 12.499 / 12.513 | ref_v1 ile aynı düzen |
| csx2fh, segment ağı p 0.58 (`flush_p0.58`) | 12.49947 | `g` ile aynı, 312 s |
| **csx2fh, rijit uç (0.6 mm × şerit genişliği), p 0.58 / 0.29 / 0.145** (`flushr_*`) | 12.405 / 12.182 / 12.114 | referansa göre +1.1 / −0.7 / −1.25 % |
| yarık: B.Cu'da x 119.5–120.5, y ±5 mm kesik, rijit uç, p 0.58 / 0.29 (`slot_*`) | 13.226 / 13.101 | yarıksız duruma göre +6.6 / +7.5 % (L artmalıydı: arttı) |

- Kabul (≤ %2): rijit uçlu ve en ince ızgarada fark −1.25 %. Kalan fark, 0.6 mm'lik rijit uç bölgesi ile T-015'in nokta portu arasındaki farktan geliyor [A].
- Eşdeğer düzende (ref_v2'ye göre) fark +0.2 %.

### Sınırlar
- Yay iz (`arc`) kiriş olarak alınır (uyarı verir). sensor_node'da yay iz yok.
- Izgara düzgün ve kaba. 1 mm hücre, 0.2 mm iz + 0.2 mm boşluk kesiklerini (≈0.6 mm) yarı yarıya çözer; ince kesiklerin etkisi eksik kalabilir.
- Pad şekli: merkez düğümü + rijit zone bağı. Termal kol geometrisi yok.
- Kapasite yok (FastHenry). Dielektrik L'yi etkilemez.

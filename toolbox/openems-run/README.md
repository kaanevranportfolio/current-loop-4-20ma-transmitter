# run_oems.ps1: openEMS betiklerini başsız çalıştırma

Bir openEMS/Octave betiğini `octave-cli` ile pencere açmadan çalıştırır, tüm çıktıyı log'a yazar ve log'daki `===== SONUÇ` bloğunu ekrana basar.

## Kullanım

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File toolbox\openems-run\run_oems.ps1 <betik.m> [-Set "ad=deger;ad2=deger2"] [-TimeoutMin N] [-NoProgress] [-OemsRoot <klasör>]
```

Örnek:

```powershell
cd native_microstrip
powershell -NoProfile -ExecutionPolicy Bypass -File ..\toolbox\openems-run\run_oems.ps1 ms_native.m -Set "model='M1';L=40;port='msl';meshv='A';excite='band'"
```

- `-ExecutionPolicy Bypass` gerekli, çünkü bu makinede betik çalıştırma kapalı. Bayrak yalnız o süreç için geçerli; sistem ayarı değişmez.
- `-Set`: değişkenler betikten **önce** atanır. Değer Octave ifadesi olarak değerlendirilir (`mesh_div=3`, `run_sim=false`, `f_max=8e9`). Betik, bu değişkenleri `if ~exist('ad','var'), ad=varsayilan; end` kalıbıyla tanımlamalı ve `clear` çağırmamalıdır.
- `-TimeoutMin`: varsayılan 60 dakika.
- `-NoProgress`: canlı ilerleme gösterimini kapatır (varsayılan: açık).
- `-OemsRoot`: openEMS kök klasörü, varsayılan `C:\openEMS`. Kökte `openEMS.exe` ve `matlab\` olmalı. Tek kurulum olduğu için normalde verilmez; başka bir sürümü denemek için kalır.
- Log'un ilk iki satırı: `openEMS koku` ve `openEMS surumu` (openEMS.exe banner'ından).

## Tek sürüm: openEMS v0.37.0, hyp2mat yok

- Makinede tek kurulum var: `C:\openEMS` = openEMS v0.37.0 (CSXCAD v0.7.0), resmi MSVC ZIP. v0.0.36 2026-11-30'da kaldırıldı (T-008). Gerekçe: 0.37 sonuçlarda eşdeğer (G1–G3 farkı < %0.1, T-007); ayrıca toplu elemanda L/LEtype destekliyor, 0.0.36 ise L'yi uyarı vermeden atıyordu.
- hyp2mat yok; araç hyp2mat yolu eklemez. Neden: hyp2mat 2021'de arşivlendi, openEMS 0.37 paketinde yok; arıza çıkarsa düzelten yok. KiCad geometrisi bunun yerine KiCad → CSXCAD doğrudan hattıyla kurulur (T-009). Bu yüzden `kicad_hyp_microstrip` ve `kicad_hyp_flush` betikleri artık koşmaz; yalnız kayıt olarak durur.

## Canlı ilerleme

Koşu sürerken araç log'u her 2 saniyede bir okur ve openEMS'in enerji raporlarını alt alta, sade biçimde ekrana basar. openEMS satırındaki hız ve MC/s bilgisi atılır:

```
[uyarim]  sinyal uzunlugu 1713 adim (bu adimdan sonra enerji dusmeli)
[     4 s]  adim      330   E =   -0.00 dB
[    16 s]  adim     2146   E =  -20.30 dB
[UYARI] enerji kuyrugu yavas: son 5000 adimda yalniz 0.80 dB dustu (karar kullanicinin)
```

- `[uyarim]` satırı, openEMS'in "Excitation signal length" değeriyle bir kez basılır.
- `[UYARI]` satırı, uyarım bittikten sonra son 5000 adımda enerji 1 dB'den az düştüyse bir kez basılır. Araç bu durumda koşuyu durdurmaz; karar kullanıcının.
- Teşhis kuralı (kullanıcı): Uyarım boyunca dB'nin inip çıkması normaldir. Uyarım geçtikten sonra dB kolay düşmüyorsa (takılma, salınım ya da çok yavaş iniş), kurulumda sorun var demektir.
- Durdurmak için `octave-cli` ve `openEMS` süreçlerini sonlandır. Durdurulan bir koşunun SONUÇ bloğu olmaz.

## Araç ne yapar

1. Betiğin klasörüne geçer.
2. Octave'ı `--norc` ile başlatır. `~\.octaverc` okunmaz; yol araçta eklenir: `<OemsRoot>\matlab`.
3. Şunları ayarlar: `set(0,'defaultfigurevisible','off')`, `confirm_recursive_rmdir(false)`, `more off`, `headless = true`.
4. `-Set` atamalarını yapar, ardından `run(betik)` çalıştırır. Bu adımlar try/catch içindedir; hata mesajı ve çağrı yığını log'a yazılır.
5. stdout'u `<betik klasörü>\logs\<betik>_<yyyyMMdd_HHmmss>.log` dosyasına yazar. stderr aynı log'un sonuna, `--- stderr ---` başlığı altında eklenir.

### Grafikler

octave-cli'da Qt grafik araç kiti yoktur. Varsayılan fltk ise görünmez bir figürü dosyaya basamaz (`print: rendering with fltk toolkit requires visible figure`). Bu yüzden betik, figürü açtıktan hemen sonra şu satırı içermelidir:

```matlab
figure; if exist('headless','var'), graphics_toolkit(gcf,'gnuplot'); end
```

`set(0,'defaultfigure__graphics_toolkit__',...)` ile varsayılanı değiştirmek işe yaramadı; figür başına seçim gerekiyor. `CSXGeomPlot`/AppCSXCAD betikte `show_geom=false` ile kapalı kalmalıdır.

## Kural: tek seferde tek koşu

Simülasyonlar asla paralel başlatılmaz; her koşu bir öncekinin bitmesini bekler. Birden çok koşu gerekiyorsa tek bir sıralı döngü kullanılır. Bu kural kullanıcı talimatıdır (2026-11-30).

## Çıkış kodları

| Kod | Anlamı |
|-----|--------|
| 0   | Başarılı |
| 1   | Octave hatası (log'da `OCTAVE HATASI:` satırı) |
| 2   | Betik yok, `-Set` biçimi hatalı ya da octave-cli, `<OemsRoot>\openEMS.exe` veya `<OemsRoot>\matlab` bulunamadı (log yazılmaz) |
| 124 | Zaman aşımı. Octave sonlandırılır ve **çalışan tüm `openEMS.exe` süreçleri** de durdurulur. |

## Ortam (2026-11-30 itibarıyla doğrulandı)

- octave-cli: `C:\Program Files\GNU Octave\Octave-10.3.0\mingw64\bin\octave-cli.exe`
- openEMS kökü: `C:\openEMS` (v0.37.0; Python wheel'leri kurulmadı). `C:\openEMS\CSXCAD\matlab` yok; CSXCAD fonksiyonları `C:\openEMS\matlab` içinde.
- GUI'deki "OpenEMS paths loaded successfully" mesajının kaynağı `C:\Users\kaane\.octaverc`. Bu dosya `C:\openEMS\matlab`, `matlab\Tutorials` ve `matlab\examples\*` klasörlerini ekler; hepsi 0.37'de var, dosya T-008'de değişmedi.

## Bilinen davranış: koşudan koşuya küçük fark

openEMS, `EndCriteria` enerji kontrolünü duvar saatine bağlı aralıklarla yapar. Bu yüzden aynı girdiyle durma adımı değişebilir: ms_straight `mesh_div=3` iki koşuda 3360 ve 3276 iterasyonda durdu. `EndCriteria=1e-4` ile bu fark, S-parametrelerinin son basamağında ±0.01 dB oynama olarak görünür.

## `energy_stats.py` (T-010, T-017)

openEMS koşu loglarından uyarım zarfı sonunu (`n_env`), `-20 / -30 / -40 / -50 dB` adımlarını, zarf sonrası sönüm eğimini (`dB/1k`) ve `>0.5 dB` enerji yükselişlerini (ripple) Markdown tablosu olarak çıkarır.

```powershell
uv run --no-project python toolbox\openems-run\energy_stats.py [--fc 2.75e9] [LOG_VEYA_KLASOR ...]
```

- Doğrulama (T-013 X1, `cpwg_native_20261201_110417.log`): `-20 / -30 / -40 / -50 dB` adımları `14454 / 19491 / 24747 / 28689`, ripple `18 / 1.02 dB`.

# toolbox/blender: openEMS alan dökümünden başsız Blender animasyonu (T-018)

Bu araç openEMS'in tek düzlemlik E(t) dökümünü videoya ve durağan karelere çevirir. Blender GUI'siz (başsız) çalışır ve MCP kullanmaz. Blender'ın Python'una paket kurulmaz: HDF5 dökümü önce uv Python ile `.npz`'ye çevrilir, Blender yalnız numpy ile bu npz'yi okur.

## Ortam (2026-12-01)
- Blender 5.3.0: `C:\Program Files\Blender Foundation\Blender 5.3\blender.exe`. Build 2026-11-10, hash 02f0899d78e3.
- GPU ve sürücü: Intel UHD Graphics (i5-13420H'nin gömülü grafiği), sürücü 32.0.101.7088 (17.06.2026).
- Başsız modda GPU arka ucu: **Vulkan**. Bilgi `gpu.platform` modülünden okunur; ilk render'dan önce okunamaz (gpu modülü başlatılmamış olur).

## Motor süreleri (1280×720, 1 kare, küçük sahne: düzlem + küp + güneş)
Sınama betiği: `engine_test.py`.

| Motor | Durum | Süre |
|---|---|---|
| Workbench | çalıştı | 2.9 s (GPU başlatma dahil) |
| Eevee | çalıştı | 2.8 s (ilk açılışta shader derlemesiyle 42 s) |
| Cycles (CPU, 64 örnek) | çalıştı | 58 s |

Alan sahnesinde (~19 bin köşeli ızgara + 116 bakır poligonu, Eevee 32 örnek, saydamlık BLENDED) kare başına ~2–2.5 s sürer; ilk kare 23 s (shader).

## Kullanım (proje kökünden)
```
uv run --system-certs --no-project --with h5py --with numpy python toolbox/blender/h5_to_npz.py usb_openems/sim_usb/Et_usb.h5 blender_viz/usb_field.npz usb_openems/usb_model.json
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup -P toolbox/blender/field_anim.py -- blender_viz/usb_field.npz blender_viz --stills 0.6,0.9,1.35 --db 30 --labels "J1:125.6:-97.4;R3/R4:138.8:-97.3;U3:142.0:-97.3"
```
- `h5_to_npz.py` DUMP.h5 OUT.npz [MODEL.json]
  - Dökümden şunları çıkarır: kare zamanları, ızgara koordinatları (mm), |E| ve Ez.
  - Model JSON verilirse F.Cu/B.Cu poligonlarını ve via'ları da ekler. Bu JSON kicad2csx'in ya da usb_prep.py'nin çıktısıdır.
  - Yalnız tek düzlemli dökümü (nz = 1) okur.
- `field_anim.py` NPZ OUTDIR seçenekleri:

  | Seçenek | Varsayılan | Ne yapar |
  |---|---|---|
  | `--frames` | 300 | video kare sayısı |
  | `--fps` | 30 | kare hızı |
  | `--engine` | BLENDER_EEVEE | motor; ya da BLENDER_WORKBENCH, CYCLES |
  | `--stills` | 0.6,0.9,1.3 | durağan karelerin zamanları (ns) |
  | `--only-stills` | kapalı | yalnız durağan kareleri üretir, video yok |
  | `--res` | 1280x720 | çözünürlük |
  | `--db` | 40 | log ölçeğin alt sınırı (dB) |
  | `--zscale` | 2.0 | yükseklik ölçeği (mm) |
  | `--title` | | başlık metni |
  | `--labels` | | `"AD:x:y;..."`, kart koordinatıyla (mm) |

- Ölçek: s = clip((20·log10(|E|/maks) + db)/db, 0, 1). Maksimum, tüm dökümün maksimumudur.
  - Yükseklik = zscale·s mm, bakırın 0.05 mm üstünde.
  - Renk tek tonlu ardışık: açıktan koyuya mavi.
  - Saydamlık s ile artar.
- Ara kare: video karesi dökümün zaman aralığına doğrusal eşlenir. İki döküm karesi arasında s doğrusal enterpole edilir.
- Video: Blender'ın kendi FFMPEG çıkışı (MPEG4/H.264). Ayrı ffmpeg gerekmez.
- Sahne:
  - Taş opak bir kutudur, F.Cu bakırı düz yüzeylerdir, via'lar küçük disklerdir. B.Cu taşın altında kaldığı için çizilmez.
  - Başlık, zaman ve ölçek metni kameraya bağlıdır.
  - Kamera sabit eğik bakış: (0, −27, 23) mm, 40 mm lens.

## Sınırlar
- Dökümdeki tek bir düzlemi gösterir; hacim gösterimi yoktur.
- Bakır poligonlarında delik desteklenmez. kicad2csx dökümleri parçalı (fractured) verir, delik alanı yoktur.
- Kamera ve etiket konumları USB kırpması için ayarlıdır; başka kesitte `--labels` ve kamera satırı elle değiştirilmelidir.
- Kare başına yaklaşık süre gömülü Intel grafikte geçerlidir; ayrı ekran kartında farklı olur.
- openEMS ya da FastHenry koşusuyla aynı anda render yapılmaz (proje kuralı).

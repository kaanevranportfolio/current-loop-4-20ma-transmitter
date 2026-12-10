# toolbox/paraview — Başsız ParaView 6.0 Alan Görselleştirme ve Video Hattı

openEMS VTK zaman alanı elektrik alan dökümlerinden (`Et_xy_*.vtr`, `Et_yz_*.vtr`) başsız (`--force-offscreen-rendering`) PNG kareleri ve `vtkMP4Writer` (H.264) ile MP4 video üretir (T-023).

## Betikler

| Betik | Çalıştırıcı | İş |
|---|---|---|
| `fd_add_dumps.m` | Octave / openEMS | PML dışı `Et_xy` (iz üstü) ve `Et_yz` (kesit) VTK döküm kutularını ve `fdgeom_*.json` geometrisini ekler (`OverSampling` kutuya özel). |
| `fd_scan.py` | `pvpython` | `|E|` istatistiği (maks, %99, %99.9) hesaplayıp ortak renk ölçeği JSON'u üretir. |
| `fd_scan_comp.py` | `pvpython` | İşaretli bileşen (`|Ex|, |Ey|, |Ez|`) dilimlerini hesaplar (simetrik ayrışan skala için). |
| `fd_render.py` | `pvbatch --force-offscreen-rendering` | Tek model için 1920×1080 kareler (`|E|` log ölçek + kesit E yön okları + log metrikleri). |
| `fd_render_sbs.py` | `pvbatch --force-offscreen-rendering` | İki modeli (önce \| sonra) aynı perspektifte, 2× süpersample (3840×2160 → 1920×1080) ve ayrışan `Ez` skalasıyla yan yana render eder (`--only`, `--mesh`, `--cover`). |
| `fd_encode.py` | `pvpython` | `f_*.png` dizisinden `vtkMP4Writer` (Windows Media Foundation H.264) ile MP4 üretir (varsayılan 30 fps, önerilen 20 Mbit/s). |
| `fd_compose.py` | `pvpython` | Durağan PNG'lerden kapak ve yan yana karşılaştırma görseli birleştirir. |
| `make_em_report.py` | `uv` (`matplotlib`, `pillow`) | Doğrulama merdiveni JSON + KiCad PNG + ParaView 3B render + S-parametre grafiğinden 3 sayfalık A4 PDF mühendislik raporu üretir. |

## Sınırlar ve Ortam
- ParaView 6.0.1 (`C:\Program Files\ParaView 6.0.1\bin\pvbatch.exe` / `pvpython.exe`); GUI açılmaz.
- Sistemde `ffmpeg` kurulu olmadığı için `fd_encode.py` CRF yerine `vtkMP4Writer` sabit bit hızı (`20e6` bit/s) kullanır.
- VTK metin katmanı yalnız ASCII karakter basar (`|` ve Türkçe karakterler basılmaz).
- Doğrulanmış tam akış ve çıktılar: `paraview_viz/README.md` (T-023: 666 kare, 1920×1080, 20 Mbit/s, `10.34 MB`, `hata 0`).

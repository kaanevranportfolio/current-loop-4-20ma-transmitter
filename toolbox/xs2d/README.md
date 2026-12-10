# toolbox/xs2d — 2B Quasi-Statik Hat Kesiti Çözücüsü

`scikit-fem` (P1 üçgen) ile 2B düz hat kesitlerinin Maxwell kapasite matrisi ($C, C_0$), mod $\varepsilon_{\text{eff}}$ ve karakteristik empedans ($Z_0, Z_c$) değerlerini hesaplar.

## Dosyalar ve Kullanım (yalnız `uv`)

```powershell
# Kalibrasyon ve T-011/T-013 hibrit kesit doğrulaması
uv run --no-project --system-certs --with scikit-fem --with scipy python toolbox\xs2d\kalibrasyon.py

# Üç kesit (mikroşerit / hibrit / CPWG) |E| görseli (çalışma dizinine kesit_empedans.png yazar)
uv run --no-project --system-certs --with scikit-fem --with scipy --with matplotlib python toolbox\xs2d\ornek_kesit_gorsel.py
```

- **Girdi:** İletken listesi `(ad, z, y0, y1)` [mm], `h`, `er`, `slab`, `box`, `hmin`.
- **Çıktı:** `C`, `C0` matrisleri, indirgenmiş kapasite (`reduce_ref`), mod $\varepsilon_{\text{eff}}$ ve gerilim/akım vektörleri (`modes`).

## Sınırlar
- Yalnız hat boyunca değişmeyen düz 2B kesit; 3B süreksizlik (köşe, via, pad, port) yok.
- Quasi-statik (dispersiyon yok), kayıpsız dielektrik, sıfır kalınlıklı iletken, dış sınır Neumann.

## Windows Doğrulama Sayıları (`kalibrasyon.py`, `hmin = 0.002 mm`)

| Durum | $Z_0$ [Ω] | $\varepsilon_{\text{eff}}$ | Referans / Not |
|---|---|---|---|
| Mikroşerit (`w=0.2, h=1.6, er=4.5`) | `145.04` | `3.0163` | D02 `144.51 / 2.982` |
| CPWG bağlı (`s=0.2, gw=4.0`) | `87.68` | `2.7600` | Qucs `88.21 / 2.7596` |
| CPWG yüzer (CPW tanımı) | `88.18` | `2.7537` (ana mod) | openEMS T-010 `88.1` |
| Hibrit yüzer (ana mod `iz→yan`) | `111.31` | `2.7782` | `Z(iz→alt) 96.15` |
| Hibrit bağlı | `105.59` | `2.8104` | – |

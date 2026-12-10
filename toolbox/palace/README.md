# toolbox/palace — WSL2 Üzerinden AWS Palace (3B FEM) Çalıştırıcısı

Windows PowerShell'den WSL2 (`Ubuntu-22.04`) içinde derlenmiş **AWS Palace** 3B tam-dalga FEM çözücüsünü başsız ve sıralı çalıştırır.

## Kurulum (WSL2 `Ubuntu-22.04`)
- **İkili yolu:** `/home/kaan/palace/install/bin/palace` (`palace-x86_64.bin`, 70 MB)
- **Sürüm / Şema:** Palace `c9f2dfe`, Schema `6-7-0`
- **Temel bağımlılıklar:** OpenMPI `4.1.2`, MFEM `4.10.0`, libCEED `1.0.1`, HYPRE `3.2.1`, PETSc `3.26.2`, SLEPc `3.26.1`, SuperLU_DIST `9.3.0`, SUNDIALS `7.9.0`, OpenBLAS `0.3.20`, `gmsh 4.8.4`
- **Derleme notu (`GCC 11.4.0`):** `/home/kaan/palace/palace/models/postoperatorcsv.cpp` satır 348 ve 364'te (`DimLabel`, `LabelIndexCol`) GCC 11 ile uyumsuz olan C++20 `constexpr std::string` belirteci `std::string` olarak düzeltildi.

## Kullanım

```powershell
# Kuru doğrulama (-dry-run)
powershell -NoProfile -ExecutionPolicy Bypass -File toolbox\palace\run_palace.ps1 <model.json> -DryRun

# Tam koşu (varsayılan: -Np 6, -Distro Ubuntu-22.04)
powershell -NoProfile -ExecutionPolicy Bypass -File toolbox\palace\run_palace.ps1 <model.json> [-Np 6]
```

- **Girdi:** Palace `.json` yapılandırması (göreli `Mesh` `.msh` yolu `.json` klasörüne göre çözülür).
- **Çıktı:** `<model_klasoru>\logs\<model>_palace_<tarih>.log` ve `.json` içinde belirtilen `Output` klasörü (`port-V.csv`, `port-I.csv`, `port-S.csv`, `paraview/` vb.).

## Sınırlar
- Yalnız CPU MPI koşusu (`PALACE_WITH_CUDA=OFF`, `PALACE_WITH_OPENMP=OFF`).
- Başka bir ağır çözücü (`openEMS`, `FastHenry2`, `ElmerSolver`, `pvbatch`) çalışırken paralel başlatılmaz.
- `run_palace.ps1` WSL IPC kullandığından `wsl.exe` erişimine izin veren ortamda çalıştırılmalıdır.

## Duman Testi Doğrulaması
- `/home/kaan/palace/examples/coaxial/coaxial_matched.json` (`-np 4`): Exit code `0`, tepe bellek `240.9M`, `port-I.csv` / `port-V.csv` / `domain-E.csv` / `paraview/` çıktıları üretildi.

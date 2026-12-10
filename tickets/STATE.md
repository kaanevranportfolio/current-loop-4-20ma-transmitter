# STATE · current-loop-4-20ma-transmitter
Checkpoint: #3 · 2026-12-10 11:28
Son commit: current-loop-4-20ma-transmitter: 39f0fd4 "T-004: rotate J1 terminal block outward toward board edge"

## Bugünün yönü
M1 (`T-001`, `T-002`), M2 (`T-003`) ve M3 (`T-004`) tamamlanıp mühürlendi (3/4 frozen). Durum için `tickets/INDEX.md` ve `milestones/STATUS.md` dosyalarına bak; sırada son aşama olan M4 (`T-005`, İngilizce portfolyo `README.md` ve GitHub yayını) var.

## Aktif kararlar
- M1–M3 mühürlü: `XTR115` + `OPA333` (`V18`) + `BAV99` (`V19`) devre değerleri (`docs/VALUES.md`), LTspice/QSPICE doğrulaması (`docs/design/verification.md`, `RESULT: PASS`) ve `47.0 × 26.5 mm` 2-katmanlı KiCad PCB (`docs/review/layout_audit.md`, `RESULT: PASS`, `hardware/production/*`) kilitlendi (`milestones/SUMMARY/M1.md`, `M2.md`, `M3.md`).
- Python / repo dili: Python komutları `uv run --no-project ...` ile çalışır; sohbet Türkçe, repo dosyaları/dokümanlar/commitler İngilizce.

## Bekleyenler (kimden ne)
- Mühendis (isteğe bağlı git): `git tag freeze-M1-20261210`, `git tag freeze-M2-20261210`, `git tag freeze-M3-20261210` ve kalan M1/M2/M3 çalışma ağacı dosyalarının commit'i.
- Asistan: Yeni sohbette `/go 5` (`T-005`: İngilizce portfolyo `README.md`, görsel galeri bağlantıları ve GitHub deposu/yayını).

## Dikkat
- `uv` ve KiCad yazma komutları bu proje aktif workspace dışında olduğu için `BypassSandbox: true` ve `--no-project` gerektirir.

## Sonraki adım
- `T-005` (`/go 5`) ile M4 İngilizce portfolyo `README.md` ve GitHub yayınına başlamak.

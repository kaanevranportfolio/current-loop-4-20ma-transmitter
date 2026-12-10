---
name: go
description: In the code session, when the user writes "/go" or a bare "go", find the next or paused ticket without a number and work it. Not for phrases like "go ahead" outside ticket work.
version: "3.0.0"
---

# /go: continue with the next ticket

Run the ticket skill with no argument. The selection and stopping rules live there.

## Versiyon Doğrulaması (Script Öncesi Zorunlu)
- Skill sürümü: `3.0.0` (`SKILL_VERSION = "3.0.0"`).
- Bu skill kapsamında herhangi bir `.py` / `.ps1` / `.m` scriptini çalıştırmadan önce scriptteki `SKILL_VERSION` değerinin bu skill sürümü (`3.0.0`) ile eşleştiğini doğrula (`uv run --no-project python toolbox\verify_skill_version.py <SKILL.md> <script>` veya `--version` / `Select-String SKILL_VERSION`). Uyuşmazlık varsa scripti çalıştırma ve kullanıcıyı uyar.

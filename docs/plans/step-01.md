# Kế hoạch bước 1: hạ tầng

Code đã viết ở Chặng A theo [step-01.md](../prompts/step-01.md). Còn lại:

1. `make apply`, `make inventory`, `make configure`.
2. Thêm vào `make verify` mục 11: IMDS, SSH từ chối mật khẩu và root, giờ, mount đĩa.
3. `scripts/drills/step-01.sh`: reboot, `make stop`, `make start`; so IP, UUID, dữ liệu.

Destroy rồi dựng lại: CHỜ, theo run-all.md.

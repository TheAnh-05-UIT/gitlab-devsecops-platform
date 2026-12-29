# Bằng chứng bước 1: hạ tầng

Kết quả đầy đủ của `make verify` (mục 1 đến 11) ở [verify-latest.txt](verify-latest.txt).

## Thời gian đo được, ngày 2026-12-30

| Việc | Lệnh | Thời gian |
|---|---|---|
| Tạo 40 tài nguyên lần đầu | `make apply` | 1 phút 22 giây |
| Cấu hình baseline 3 VM | `make configure` | 2 phút 59 giây |

## Sự cố: `scripts/drills/step-01.sh`

Mỗi VM có file đánh dấu trên đĩa dữ liệu, so IP riêng, UUID đĩa và file đó trước và sau.

| Thử | Kết quả |
|---|---|
| Reboot cả 3 VM | Lên lại sau 35 giây; IP, UUID và dữ liệu giữ nguyên |
| `make stop` | 40 giây |
| `make start` | 256 giây, với cách chờ cũ (status check của EC2); IP riêng, UUID, dữ liệu và cả 2 Elastic IP giữ nguyên |

Sau đó `make start` được đổi sang chờ SSH thay cho status check.

## CHỜ

Destroy rồi dựng lại từ đầu: người dùng tự quyết định, vì lệnh đó xóa cả dữ liệu.

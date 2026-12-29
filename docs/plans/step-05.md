# Kế hoạch bước 5: production và rollback

- Role `postgresql`: PostgreSQL 17.12 cài thẳng trên k3s-1, dữ liệu trên đĩa riêng.
  Chỉ nhận một user, một database, từ dải IP của pod, bắt buộc TLS.
- Chỉ pod mang nhãn `platform/database: production` trong namespace production có
  NetworkPolicy đi tới cổng 5432.
- Job `production` chạy tay, chỉ có ở nhánh bảo vệ, dùng lại đúng digest của staging.
- Role `db_backup` (k3s-1) và `db_backup_relay` (gitlab): theo [backup.md](../backup.md).
- Migration chỉ thêm, chạy ở initContainer, nên bản cũ chạy được với schema mới.

| Kiểu lỗi | Ai phát hiện | Quay lại bằng |
|---|---|---|
| Pod không sẵn sàng | Helm, sau `progressDeadlineSeconds` 90 giây | Tự động, `--rollback-on-failure` |
| App chạy nhưng trả lỗi | Người, hoặc cảnh báo `AppErrors` | Job `rollback-production` |

Bài thử: `scripts/drills/step-05.py` (hai kiểu rollback, qua MR thật) và
`scripts/drills/step-05-backup.py` (GitLab chết đúng lúc backup).

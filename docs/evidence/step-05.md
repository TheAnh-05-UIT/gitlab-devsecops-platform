# Bằng chứng bước 5: production và rollback

Nghiệm thu `scripts/verify/step-05.py`: [verify-latest.txt](verify-latest.txt). Mọi lần duyệt
production dưới đây do tài khoản thử nghiệm `maintainer-test` bấm qua API, **là duyệt để
test**, không phải người thật duyệt.

## Rollback: `scripts/drills/step-05.py`, 2026-12-30 02:39 tới 02:55

Hai bản lỗi đi qua MR, `main` và staging thật; lỗi chỉ lộ ra ở production.

| Kiểu | Bản lỗi | Kết quả đo được |
|---|---|---|
| Pod không sẵn sàng | Sai cổng trong cấu hình production | Helm phát hiện sau 91 giây rồi tự quay lại, cả job 101 giây. Trong lúc đó 65 lần gọi đều do bản cũ `9af74a7e` trả lời, không gián đoạn |
| App trả lỗi | Sai giới hạn đăng ký, kèm migration 003 | Đăng ký trả 500. Bấm `rollback-production`: 24 giây tới lúc đăng ký lại được, riêng job 15 giây |
| Bản cũ với schema mới | Sau rollback, schema vẫn có 003 | Bản `9af74a7e` đọc và ghi bình thường |

Triển khai production bình thường mất 11 tới 17 giây.

91 giây gần như toàn bộ là `progressDeadlineSeconds: 90`. Giảm số này thì quay lại sớm
hơn, nhưng dễ hủy nhầm một bản khởi động chậm.

## Backup khi GitLab chết: `scripts/drills/step-05-backup.py`

| Điều kiện trong [backup.md](../backup.md) | Kết quả đo được |
|---|---|
| 1. k3s-1 không giải mã được | Không có khóa riêng trên máy, thử giải mã thất bại |
| 2. Token chỉ ghi vào project backup | Ghi và đọc project app, đọc và xóa trong project backup: đều bị từ chối |
| 3. Giữ 3 bản | Sau khi gửi bù xong, còn đúng 3 bản |
| 4. GitLab chết thì giữ lại, gửi bù | Dừng GitLab, tạo 4 bản: giữ đủ 4. GitLab sống lại, cả 4 tự tới S3 sau 506 giây |
| 5. Kiểm checksum sau khi lên S3 | Sửa một byte: báo `SAI CHECKSUM` |
| 6. Dọn bản cũ trên GitLab | Còn tối đa 3 bản, chỉ dọn bản đã có trên S3 |
| 7. Khôi phục không cần GitLab | Dừng GitLab, khôi phục từ S3 trong 33 giây |
| 8. Cảnh báo quá 26 giờ | Luật `BackupTooOld` trong Prometheus đã có. Heartbeat ra ngoài đã bật, xem [step-06](step-06.md); chưa thử để quá 26 giờ |

506 giây là do hai timer 5 phút nối tiếp nhau. Sau bài thử, cả hai được rút xuống 2 phút.

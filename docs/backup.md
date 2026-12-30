# Backup

Trạng thái: đã triển khai cả 8 điều kiện và thử, trừ một phần của điều kiện 8: heartbeat ra ngoài
đã bật và gửi được, nhưng chưa thử để quá 26 giờ cho nó báo DOWN. Kết quả:
[step-05](evidence/step-05.md), [step-06](evidence/step-06.md), [step-07](evidence/step-07.md).

## Khóa mã hóa

`scripts/generate-secrets.sh` sinh một cặp khóa age trong
`~/.config/gitlab-devsecops-platform/`:

| File | Ở đâu |
|---|---|
| `backup-age.pub` | Đưa lên VM để mã hóa |
| `backup-age.key` | Chỉ ở máy người dùng, dùng khi khôi phục. Mất là mất mọi backup |

## PostgreSQL production

k3s-1 không có quyền AWS nên bản dump đi qua GitLab bằng cổng 443 đã mở:

```
k3s-1: pg_dump -> mã hóa -> giữ tại chỗ -> Package Registry của project backup
VM gitlab: lấy file từ GitLab -> S3 -> kiểm checksum -> heartbeat -> dọn bản cũ trên GitLab
```

Điều kiện, đều phải có test ở bước 5:

| # | Điều kiện | Cách kiểm |
|---|---|---|
| 1 | Mã hóa bằng khóa công khai, k3s-1 không giữ khóa giải mã | Tìm trên k3s-1 không có khóa riêng; giải mã tại đó thất bại |
| 2 | Token chỉ ghi được vào một project backup riêng | Dùng token đó với project app: bị từ chối |
| 3 | Giữ 3 bản mã hóa gần nhất trên k3s-1 | Chạy 4 lần, còn đúng 3 bản |
| 4 | GitLab chết thì giữ lại, tự gửi bù | Dừng GitLab, chạy backup, bật lại, bản đó tới được S3 |
| 5 | Kiểm checksum sau khi lên S3 | Sửa một file, bước kiểm phải báo sai |
| 6 | Tự dọn bản cũ trên GitLab, chỉ sau khi S3 đã xác nhận | Đếm số bản sau nhiều lần chạy |
| 7 | Khôi phục lấy thẳng từ S3, không cần GitLab | Dừng GitLab rồi khôi phục vào database tạm |
| 8 | Quá 26 giờ chưa thành công thì cảnh báo | Heartbeat `db-backup` chỉ gửi sau khi điều kiện 5 đạt. Đã bật, báo qua email |

Bản chưa gửi được không tính vào giới hạn 3 bản và không bị xóa, để điều kiện 3 không
làm mất dữ liệu của điều kiện 4.

Giới hạn cần biết:

- Khi GitLab chết kéo dài, bản mới nhất chỉ có trên k3s-1. Mất luôn k3s-1 lúc đó thì
  RPO tính từ bản cuối cùng đã lên S3.
- Mã hóa bằng khóa công khai chống đọc trộm, không chứng minh ai tạo ra file. Checksum
  phát hiện file hỏng, không phát hiện file bị cố ý thay.

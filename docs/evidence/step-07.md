# Bằng chứng bước 7: khôi phục

Diễn tập ngày 2026-12-30, từ máy `gitlab` (10.20.10.10) sang `gitlab-2` (10.20.10.20).
Cách làm: [restore.md](../restore.md). Nghiệm thu: [verify-latest.txt](verify-latest.txt).

## So dữ liệu trước khi chuyển: `scripts/compare-gitlab.py gitlab gitlab-2`

```
PASS  7   repo: 3 trên gitlab, 3 trên gitlab-2
PASS  7   commit: 54 trên gitlab, 54 trên gitlab-2
PASS  7   nhánh và tag: 7 trên gitlab, 7 trên gitlab-2
PASS  7   user: 3 trên gitlab, 3 trên gitlab-2
PASS  7   thành viên: 3 trên gitlab, 3 trên gitlab-2
PASS  7   MR: 22 trên gitlab, 22 trên gitlab-2
PASS  7   image: 41 trên gitlab, 41 trên gitlab-2
PASS  7   biến CI/CD: 1 trên gitlab, 1 trên gitlab-2
PASS  7   pipeline: 36 trên gitlab, 36 trên gitlab-2
PASS  7   runner: 6 trên gitlab, 6 trên gitlab-2
```

Không chỉ đếm: từng SHA commit, trạng thái MR, digest đọc từ manifest thật và hàm băm của
giá trị biến đều phải trùng.

## RTO

| Mốc | Giờ |
|---|---|
| Dừng runner, bắt đầu backup cuối | 03:48:49 |
| Bắt đầu khôi phục, coi như máy cũ vừa mất | 03:52:07 |
| GitLab trên máy mới sẵn sàng (251 giây) | 03:56:18 |
| So dữ liệu xong | 04:00:46 |
| Bắt đầu chuyển DNS, runner, giám sát | 04:00:55 |
| `make configure` xong | 04:11:03 |
| Pipeline đầu tiên trên máy mới đạt | 04:11:56 |

- **RTO khi VM thay thế đã cài sẵn: 19 phút 49 giây**, trong đó khoảng 4 phút là so dữ liệu
  và một lần chạy lỗi của script so sánh.
- Dựng từ con số không thì cộng thêm: tạo VM 1 phút 22 giây (đo), cài GitLab khoảng 9 phút
  (suy từ log apt, vì lần cài đó bị treo ở bước chờ do lỗi DNS, đã sửa). Ước tính khoảng
  30 phút, **chưa đo liền một mạch**.

## RPO

**Mất máy đột ngột thì mất tối đa 24 giờ dữ liệu**, cộng thời gian VM bị tắt, vì backup chạy
mỗi ngày một lần. Số 0 của lần diễn tập này không áp dụng cho sự cố thật.

| | Mất máy đột ngột | Lần diễn tập này |
|---|---|---|
| GitLab | Tối đa 24 giờ | 0, vì đã dừng runner rồi mới tạo backup cuối |
| Database production, mất k3s-1 | Tối đa 24 giờ, tính từ bản cuối đã lên S3 | Không thử mất k3s-1 |
| Database production, chỉ GitLab chết | Không mất: dump vẫn chạy, nằm chờ ở k3s-1 | Không mất |

Lab hay bị tắt nên timer đặt `Persistent=true`: lỡ giờ thì chạy bù khi bật.

## "latest" chỉ nhận bản của máy đang phục vụ

Sau diễn tập, lab tự bật lại máy cũ. Nếu nó chạy backup thì bản đó có giờ mới nhất nhưng dữ
liệu cũ. Từ nay manifest ghi máy tạo, và `restore-gitlab.sh latest` bỏ qua bản của máy khác.
Test: `scripts/tests/test-restore-latest.sh`, 9 trường hợp.

## Máy cũ

Đã stop lúc 04:15:50, không xóa, còn đủ hai đĩa. Nằm trong `retired_vms` nên `make start`
không bật.
AWS Academy vẫn tự bật nó mỗi lần Start Lab (đã xảy ra sáng 2026-12-30, nó không tạo backup nào);
hai timer backup trên máy đã bị tắt hẳn. Hai đĩa và Elastic IP của nó vẫn tính phí tới khi người dùng quyết định.

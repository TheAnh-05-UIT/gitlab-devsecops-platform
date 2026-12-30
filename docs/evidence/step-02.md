# Bằng chứng bước 2: GitLab

Nghiệm thu `scripts/verify/step-02.py`: [verify-latest.txt](verify-latest.txt).

| Loại test | Cách thử | Kết quả |
|---|---|---|
| Chức năng | Push code; đẩy rồi kéo image, so digest | Đạt |
| Chức năng | Backup lên S3, tải ngược về so SHA-256 | Đủ ba phần: dữ liệu, `gitlab-secrets.json`, `gitlab.rb` |
| Bị chặn | Push thẳng và force push vào `main`, bằng token quản trị | `protected branch` |
| Bị chặn | Merge khi pipeline chưa đạt; kéo image khi không đăng nhập | Bị từ chối; HTTP 401 |
| Chạy lại | `make configure` lần hai | `changed=0` |

## Sự cố: `scripts/drills/step-02.sh`

| Thử | Kết quả đo được |
|---|---|
| `kill -9` Puma, PostgreSQL, Registry | Tự phục hồi sau 46 giây |
| Reboot VM | GitLab sẵn sàng sau 170 giây, tính cả 15 giây chờ trước khi đo thì khoảng 3 phút |
| VM tắt qua giờ backup | Sau khi bật, timer tự chạy bù và tạo bản mới trên S3 |

## Thời gian backup

| Bản | Kích thước trước mã hóa | Thời gian |
|---|---|---|
| Đầu tiên, GitLab gần trống | | 45 giây |
| Sau khi có app và 36 pipeline | 2,0 GB | 189 giây |
| 2026-12-30 11:49, trên `gitlab-2`, cùng lúc với demo | 2,5 GB | 271 giây |

Phần lớn dung lượng là artifact chứa file image. Hạn giữ đã rút từ 1 ngày xuống 2 giờ.

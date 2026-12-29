# Kế hoạch bước 2: GitLab

| Thành phần | Phiên bản ghim |
|---|---|
| GitLab CE | 19.6.4-ce.0, bản vá cuối của nhánh trước 19.7.0 vừa phát hành |
| AWS CLI trên VM gitlab | 2.31.35, kiểm SHA-256 |

- Role `gitlab`: swap 4 GB, cài gói, TLS bằng chứng chỉ của CA nội bộ, tắt monitoring
  tích hợp, tài khoản root và token quản trị lấy từ `generated.env`.
- Registry giữ metadata trên filesystem (`registry['database']['enabled'] = false`).
  Mặc định của GitLab 19 là database riêng, `gitlab-backup` không tự chứa phần đó.
- `scripts/gitlab-setup.py`: đưa cấu hình trong GitLab về trạng thái khai báo qua API,
  chạy sau Ansible trong `make configure`, lần hai báo 0 thay đổi.
- Role `gitlab_backup`: timer hằng ngày `Persistent=true`, mã hóa bằng khóa công khai
  age, tải lên S3, tải ngược lại để so SHA-256. Ba phần: dữ liệu, `gitlab-secrets.json`,
  `gitlab.rb`; hai file cấu hình ở tiền tố riêng.
- Bucket backup tạo bằng `ensure-bucket.sh backup`. VM gitlab gắn LabInstanceProfile.
- S3 chưa tự xóa bản cũ: run-all.md cấm xóa backup.

Tài liệu: docs.gitlab.com, mục memory constrained environments, back up GitLab,
container registry metadata database (đọc đúng tag v19.6.4).

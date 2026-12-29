# Bằng chứng bước 4: pipeline tới staging

Kết quả nghiệm thu `scripts/verify/step-04.py` ở [verify-latest.txt](verify-latest.txt).

| Loại test | Cách thử | Kết quả |
|---|---|---|
| Chức năng | Merge vào `main` | Staging tự cập nhật đúng commit, smoke test đạt |
| Bị chặn | MR chứa token giả dạng `glpat-` | Hỏng ở `gitleaks`, `publish` không chạy, GitLab không cho merge, log không in token |
| Bị chặn | MR thêm `urllib3==1.26.4` | Hỏng ở `trivy-backend`, không có image nào trên Registry |
| Bị chặn | Developer đẩy image vào đường dẫn chính | Registry từ chối |
| Chạy lại | Chạy lại nghiệm thu | Đạt như lần đầu |

Trivy còn chặn đúng image của chính dự án khi viết app: CVE-2025-47273 trong bản
`setuptools` đi kèm `pip`. Cách sửa là bỏ `pip` khỏi image, không bỏ qua cảnh báo.

## Thời gian đo được

| Đoạn | Lần 1 | Lần 2 |
|---|---|---|
| Pipeline MR, chưa có review app | 110 giây | 111 giây |
| Pipeline MR, có review app | 135 giây | |
| Merge tới khi staging xong | 147 giây | 135 giây |

## Lỗi gặp và nguyên nhân

| Triệu chứng | Nguyên nhân | Sửa |
|---|---|---|
| `unit-test` treo khi nối PostgreSQL | `icc: false` chặn luôn service của chính job | Mỗi job một mạng riêng, `FF_NETWORK_PER_BUILD` |
| `apk upgrade` không phân giải được tên | BuildKit bỏ DNS 127.0.0.11 rồi dùng 8.8.8.8, vốn bị chặn | Khai báo DNS nội bộ trong `buildkitd.toml` |
| `publish` bị 401 | GitLab chỉ nhận hai cấp đường dẫn image dưới project | Dùng `mr-<số>/backend` |

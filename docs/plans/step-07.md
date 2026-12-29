# Kế hoạch bước 7: khôi phục

1. Terraform thêm `gitlab-2`, 10.20.10.20, cùng security group và phiên bản GitLab.
2. Dừng mọi runner, tạo bản backup cuối trên máy cũ.
3. `scripts/restore-gitlab.sh`: tải từ S3, so checksum, giải mã, khôi phục.
4. `scripts/compare-gitlab.py`: so từng commit, nhánh, user, MR, image (đọc manifest
   thật), biến CI/CD (so hàm băm, không in giá trị).
5. Đạt thì đổi `active_gitlab` trong `terraform/envs/lab/main.tf`, chạy `make configure`,
   bật runner, chạy một pipeline thật.
6. Tắt máy cũ, đưa vào `retired_vms`. Không xóa.
7. Khôi phục database production vào database tạm, so từng dòng.

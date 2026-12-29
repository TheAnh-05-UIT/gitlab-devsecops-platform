# Trạng thái

Cập nhật: 2026-12-30. Trạng thái dùng: CHƯA LÀM, ĐANG LÀM, ĐẠT, KHÔNG ĐẠT, CHỜ.

**Đang ở:** xong Chặng A, chờ người dùng làm danh sách bên dưới rồi nhắn "BẮT ĐẦU".
Trên AWS mới có bucket state, còn thiếu versioning; `make bootstrap` sẽ sửa.

| Bước | Trạng thái | Ghi chú |
|---|---|---|
| 1. Hạ tầng | ĐANG LÀM | Code xong, test được phần không cần AWS. Chưa apply. Destroy rồi dựng lại: CHỜ, theo run-all.md |
| 2. GitLab | CHƯA LÀM | |
| 3. K3s và runner | CHƯA LÀM | |
| 4. Staging | CHƯA LÀM | |
| 5. Production | CHƯA LÀM | |
| 6. Giám sát | CHƯA LÀM | |
| 7. Khôi phục | CHƯA LÀM | |
| 8. Review app | CHƯA LÀM | |

## Việc người dùng làm tay

Trước "BẮT ĐẦU":

- [x] Cài make, shellcheck
- [x] Tạo `terraform/envs/lab/terraform.tfvars`
- [x] `scripts/create-ca.sh`
- [ ] Cài age
- [ ] `make bootstrap`
- [ ] `scripts/issue-cert.sh`
- [ ] `scripts/generate-secrets.sh`
- [ ] Điền `secrets.env`, `scripts/check-secrets.sh --send` đạt (thiếu vẫn chạy được, bước 6 ghi CHỜ)
- [ ] Sao lưu `~/.config/gitlab-devsecops-platform` ra nơi khác
- [ ] Kiểm ngân sách, phiên lab còn thời gian, credentials còn hiệu lực

Trong lúc chạy:

- [ ] Gia hạn phiên lab và credentials khi hết hạn
- [ ] Sửa `admin_cidr` nếu IP nhà đổi

Sau khi xong:

- [ ] Tin CA trên Windows, sửa file hosts theo [tls.md](tls.md)
- [ ] Tự kiểm theo FINAL-REPORT, quyết định có destroy hay không

## Quyết định

| Ngày | Quyết định | Lý do |
|---|---|---|
| 2026-12-29 | dnsmasq trên từng VM thay Route 53 | Lab không cho tạo hosted zone. Người dùng chọn |
| 2026-12-30 | `make apply` cũng dừng khi có resource đã mất ngoài Terraform | Nếu không, apply sẽ lặng lẽ tạo đĩa trống thay đĩa đã mất |
| 2026-12-30 | `make start` dùng chung phần chặn đó, không hỏi yes | Cần chạy không có người; `-refresh-only` chỉ cập nhật state |
| 2026-12-30 | Hai URL heartbeat: gitlab và production | Một URL chung thì không biết bên nào hỏng |
| 2026-12-30 | Bucket S3 tạo bằng `scripts/ensure-bucket.sh`, bỏ `terraform/bootstrap` | SCP cấm đọc Object Lock mà AWS provider luôn đọc, xem [aws-limits.md](aws-limits.md). Người dùng yêu cầu |
| 2026-12-30 | Backup PostgreSQL production đi qua GitLab rồi sang S3, theo [backup.md](backup.md) | k3s-1 không được gắn instance profile. Người dùng đồng ý, có điều kiện |
| 2026-12-30 | Mã hóa mọi backup bằng age, bỏ mật khẩu mã hóa đối xứng | VM chỉ giữ khóa công khai nên không giải mã được backup |
| 2026-12-30 | Thêm heartbeat thứ ba `db-backup`, chu kỳ 24 giờ và chờ thêm 2 giờ | Báo quá 26 giờ kể cả khi VM chết |
| 2026-12-30 | Chấp nhận rủi ro LabInstanceProfile trên VM gitlab | Người dùng quyết định, xem mục Rủi ro |

## Rủi ro đã biết

- **LabInstanceProfile trên VM gitlab (đã chấp nhận).** Chi tiết và cách giảm nhẹ ở
  [aws-limits.md](aws-limits.md).
- Backup trên S3 không khóa chống xóa được, vì Object Lock bị cấm.
- Phiên lab hết hạn thì VM tắt và credentials mất hiệu lực giữa chừng.
- `terraform/bootstrap/terraform.tfstate` là state cũ, không còn được dùng. Người dùng
  tự quyết định giữ hay xóa.

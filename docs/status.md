# Trạng thái

Cập nhật: 2026-12-30. Trạng thái dùng: CHƯA LÀM, ĐANG LÀM, ĐẠT, KHÔNG ĐẠT, CHỜ.

**Đang ở:** xong Chặng A, chờ người dùng làm danh sách bên dưới rồi nhắn "BẮT ĐẦU".
Chưa có tài nguyên nào trên AWS.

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

- [ ] Cài make, shellcheck
- [ ] Tạo `terraform/envs/lab/terraform.tfvars`
- [ ] `scripts/create-ca.sh`
- [ ] `scripts/issue-cert.sh`
- [ ] `scripts/generate-secrets.sh`
- [ ] Điền `secrets.env`, `scripts/check-secrets.sh --send` đạt (thiếu vẫn chạy được, bước 6 ghi CHỜ)
- [ ] `make bootstrap`
- [ ] Sao lưu `~/.config/gitlab-devsecops-platform` ra nơi khác
- [ ] Kiểm ngân sách, bắt đầu phiên lab mới, cập nhật credentials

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
| 2026-12-30 | Dự kiến: k3s-1 mã hóa bản dump rồi đẩy lên GitLab (Package Registry, cổng 443), VM gitlab chép sang S3 | k3s-1 không được gắn instance profile nên không ghi thẳng S3 được. Chờ người dùng xác nhận |

## Rủi ro đã biết

- LabInstanceProfile dùng LabRole, quyền rất rộng (gồm cả xóa EC2 trong account).
  Ai chiếm được VM gitlab sẽ có quyền đó. Lab không cho tạo role hẹp hơn. Giảm nhẹ:
  IMDSv2, hop limit 1, nên container không lấy được credentials.
- Phiên lab hết hạn thì VM tắt và credentials mất hiệu lực giữa chừng.
- State của bootstrap chỉ nằm trên máy người dùng.

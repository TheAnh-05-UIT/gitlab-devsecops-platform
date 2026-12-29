# Trạng thái

Cập nhật: 2026-12-30. Trạng thái dùng: CHƯA LÀM, ĐANG LÀM, ĐẠT, KHÔNG ĐẠT, CHỜ.

**Đang ở:** phần Kết thúc, dừng lúc khoảng 05:10 vì phiên lab hết giờ (AWS trả về
`voc-cancel-cred`). Báo cáo nháp: [FINAL-REPORT.md](FINAL-REPORT.md).

## Làm tiếp từ đây

Trước tiên người dùng: Start Lab, chép credentials mới vào profile `aws-academy`, kiểm IP
nhà còn khớp `admin_cidr`. Sau đó, theo đúng thứ tự:

1. **Kiểm máy cũ `gitlab` (10.20.10.10) còn tắt.** Lab có thể tự bật mọi VM khi mở phiên.
   Nếu đang chạy, timer backup trên đó có thể chạy bù và đẩy dữ liệu cũ lên S3 thành bản
   "mới nhất". Tắt timer theo [restore.md](restore.md) rồi stop máy. Kiểm luôn bản GitLab
   mới nhất trên S3 là do `gitlab-2` tạo.
2. `make start`, chờ GitLab sẵn sàng.
3. **Không duyệt job production của pipeline đang chờ.** Demo dừng giữa cảnh 5, nên `main`
   của event-registration có thể đang chứa cấu hình lỗi cố ý
   (`MAX_REGISTRATIONS_PER_EMAIL: năm`). Bản production cuối cùng biết chắc là `70ca3982`, chạy tốt.
4. `scripts/demo.py` từ đầu. Cảnh 2 đã được sửa để tự đưa cấu hình về đúng; phần sửa này
   **chưa được chạy thử**.
5. `make verify`, `make plan`, `gitleaks git` ở cả hai repo. Lưu output vào
   `docs/evidence/verify-latest.txt` và `demo.txt`, cập nhật FINAL-REPORT, commit, push.
6. `make stop`.

| Bước | Trạng thái | Ghi chú |
|---|---|---|
| 1. Hạ tầng | ĐANG LÀM | Mục 3 (chạy lại `changed=0`) hỏng ở k3s-1, đã sửa, riêng k3s-1 chạy lại đạt; cần `make verify` đầy đủ. Mục "destroy rồi dựng lại": CHỜ người dùng, vì sẽ xóa dữ liệu |
| 2. GitLab | ĐẠT | |
| 3. K3s và runner | ĐẠT | |
| 4. Staging | ĐẠT | |
| 5. Production | ĐẠT | |
| 6. Giám sát | ĐANG LÀM | Mục luật cảnh báo hỏng vì `db-backup.service` báo sai trạng thái, đã sửa; cần chạy lại. Mục "cảnh báo ra Telegram và heartbeat": CHỜ `secrets.env` |
| 7. Khôi phục | ĐẠT | GitLab đang chạy trên `gitlab-2`, máy cũ đã tắt, còn nguyên |
| 8. Review app | ĐẠT | |

## Việc người dùng làm tay

- [ ] Start Lab, cập nhật credentials (đang chặn mọi việc còn lại)
- [ ] Sao lưu lại `~/.config/gitlab-devsecops-platform` ra nơi khác: có thêm mật khẩu
      database, Grafana và `gitlab-tokens.env`. Mất `backup-age.key` là mất mọi backup
- [ ] Điền `secrets.env`, chạy `scripts/check-secrets.sh --send`, rồi `make configure`
- [ ] Tin CA trên Windows, sửa file hosts theo [tls.md](tls.md)
- [ ] Quyết định giữ hay xóa máy cũ `gitlab`: 80 GB đĩa và một Elastic IP vẫn tính phí
- [ ] Tự quyết định có chạy thử destroy rồi dựng lại hay không
- [ ] Trước khi dùng thật: xóa hoặc khóa tài khoản `dev-test`, `maintainer-test`
- [ ] Gia hạn phiên lab và credentials khi hết hạn; sửa `admin_cidr` nếu IP nhà đổi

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
| 2026-12-30 | GitLab 19.6.4, Runner 19.6.3 thay vì 19.7.0 vừa ra | Bản vá cuối của nhánh trước ổn định hơn |
| 2026-12-30 | Registry giữ metadata trên filesystem | Một bản `gitlab-backup` chứa đủ mọi thứ |
| 2026-12-30 | Không tự xóa backup trên S3 | run-all.md cấm xóa backup. Người dùng tự dọn |
| 2026-12-30 | Tách runner cho MR và nhánh bảo vệ, tách runner build image | Mã của MR không dùng chung gì với nhánh bảo vệ |
| 2026-12-30 | Build bằng BuildKit rootless, không privileged, không Docker socket | Build Runner chạy mã không tin cậy |
| 2026-12-30 | Luật iptables cố định chặn pod ra internet | NetworkPolicy có hiệu lực trễ 1 đến 2 giây |
| 2026-12-30 | Không dùng Alertmanager; báo động do heartbeat bên ngoài lo | Vẫn báo được khi K3s hoặc cả VM chết; pod không cần ra internet |
| 2026-12-30 | Số liệu của VM gitlab đi qua cổng 443, build-runner không có số liệu | Không mở thêm cổng |
| 2026-12-30 | Review app dùng chung một namespace, mỗi MR một release | Runner không cần quyền tạo namespace ở cấp cluster |
| 2026-12-30 | Máy khôi phục dùng Elastic IP riêng, không chuyển IP của máy cũ | Chuyển IP là thao tác thay thế, bị phần chặn của `make apply` từ chối |
| 2026-12-30 | Artifact chứa image giữ 2 giờ | Backup GitLab lên 2,0 GB chủ yếu vì artifact |
| 2026-12-30 | Chấp nhận rủi ro LabInstanceProfile trên VM gitlab | Người dùng quyết định, xem mục Rủi ro |

## Rủi ro đã biết

- **LabInstanceProfile trên VM gitlab (đã chấp nhận).** Chi tiết và cách giảm nhẹ ở
  [aws-limits.md](aws-limits.md).
- Trong 1 đến 2 giây đầu, pod mới vẫn gọi được địa chỉ nội bộ trước khi NetworkPolicy có
  hiệu lực. Lớp chặn lúc đó là mật khẩu và `pg_hba.conf`.
- Các review app dùng chung namespace nên có đường mạng tới nhau.
- Mã của MR đọc được token kéo image của namespace review: chỉ đọc, chỉ image của app.
- K3s, production và PostgreSQL cùng ở một VM. Mất k3s-1 là mất production cho tới khi
  khôi phục từ S3.
- Token `s3-relay` và token của tài khoản thử nghiệm hết hạn sau 180 ngày;
  chạy `make configure` sẽ cấp lại.
- Backup trên S3 không khóa chống xóa được, vì Object Lock bị cấm.
- Phiên lab hết hạn thì VM tắt và credentials mất hiệu lực giữa chừng.
- `terraform/bootstrap/terraform.tfstate` là state cũ, không còn được dùng. Người dùng
  tự quyết định giữ hay xóa.

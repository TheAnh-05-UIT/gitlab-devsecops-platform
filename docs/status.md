# Trạng thái

Cập nhật: 2026-12-30. Trạng thái dùng: CHƯA LÀM, ĐANG LÀM, ĐẠT, KHÔNG ĐẠT, CHỜ.

**Đang ở:** xong cả 8 bước và phần Kết thúc. Báo cáo: [FINAL-REPORT.md](FINAL-REPORT.md).
Production và staging chạy `77c75e66`, 2/2. Bản backup GitLab mới nhất: `20261230T044943Z`, do
`gitlab-2` tạo. Cả bốn VM đã tắt bằng `make stop` sau khi quay video ngày 2026-12-30.

Mỗi lần dùng lại: Start Lab, cập nhật credentials nếu hết hạn, **stop máy cũ `gitlab`
(10.20.10.10)** vì lab tự bật nó, rồi `make start`. Mạng đang dùng phải có đúng một IP public,
trùng `admin_cidr`; mạng đi ra bằng nhiều IP luân phiên thì không vào được VM.

| Bước | Trạng thái | Ghi chú |
|---|---|---|
| 1. Hạ tầng | ĐẠT | Mục "destroy rồi dựng lại": CHỜ người dùng, vì sẽ xóa dữ liệu |
| 2. GitLab | ĐẠT | |
| 3. K3s và runner | ĐẠT | |
| 4. Staging | ĐẠT | |
| 5. Production | ĐẠT | |
| 6. Giám sát | ĐẠT | Cảnh báo ra ngoài đã bật qua healthchecks.io và email, người dùng đã thử tay |
| 7. Khôi phục | ĐẠT | GitLab đang chạy trên `gitlab-2`, máy cũ đã tắt, còn nguyên |
| 8. Review app | ĐẠT | |

## Chuẩn bị công khai và video demo (2026-12-30)

- Đã rà lịch sử hai repo: không có secret thật. Người dùng chọn giữ nguyên lịch sử git.
- Hai repo có LICENSE MIT và mục "Cách làm"; commit mới dùng email noreply. Repo app qua MR !39.
- Video `~/demo-output/demo.mp4`: 1920x1080, 4 phút 56 giây, quay bằng
  [scripts/demo-video](../scripts/demo-video/README.md) từ MR !40, !42 và !43. Đã xem khung hình
  mỗi 4 giây. Không có cảnh email cảnh báo vì thiếu `~/demo-assets/email-down.png`.
- MR !44 đưa cấu hình về bản tốt; dữ liệu đăng ký thử trên production và tài khoản Grafana tạm đã xóa.
- Lỗi nhỏ thấy khi quay, chưa sửa: form đăng ký của app hiện cả khi chưa chọn sự kiện, vì
  CSS `form{display:grid}` đè thuộc tính `hidden`.

## Việc người dùng làm tay

- [ ] Sao lưu lại `~/.config/gitlab-devsecops-platform` ra nơi khác: có thêm mật khẩu
      database, Grafana và `gitlab-tokens.env`. Mất `backup-age.key` là mất mọi backup
- [x] Tạo ba check ở healthchecks.io, điền URL, thử nhận email (2026-12-30)
- [ ] Xem hết video, rồi tự đổi repo sang public. Với repo app, chỉ đẩy nhánh `main` lên GitHub
- [ ] Pause ba check trước khi `make stop`, bật lại sau `make start`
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
| 2026-12-30 | `restore-gitlab.sh latest` chỉ nhận bản do máy đang phục vụ tạo; bản cũ không ghi máy tạo thì phải chỉ đích danh id | Lab tự bật lại máy cũ, bản của nó có giờ mới nhưng dữ liệu cũ |
| 2026-12-30 | Telegram là tùy chọn, email của dịch vụ heartbeat là đủ | Người dùng chọn |
| 2026-12-30 | Chấp nhận rủi ro LabInstanceProfile trên VM gitlab | Người dùng quyết định, xem mục Rủi ro |

## Rủi ro đã biết

- Cảnh báo ra ngoài phụ thuộc healthchecks.io và hộp thư của người dùng. Tắt lab hay `make stop`
  cũng gây email DOWN; Pause check thì nhớ bật lại. Chưa thử tắt cả VM và chưa thử backup quá 26 giờ.
- Mất máy đột ngột thì mất tối đa 24 giờ dữ liệu, cộng thời gian VM bị tắt.
- Start Lab bật lại cả máy cũ `gitlab`. Timer backup trên đó đã tắt, nhưng phải stop bằng tay.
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

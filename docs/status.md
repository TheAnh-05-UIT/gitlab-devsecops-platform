# Trạng thái

Cập nhật: 2026-12-30. Trạng thái dùng: CHƯA LÀM, ĐANG LÀM, ĐẠT, KHÔNG ĐẠT, CHỜ.

**Đang ở:** phần Kết thúc, dừng lần hai lúc 08:40 vì **IP nhà đã đổi**: security group chỉ cho
`admin_cidr` cũ nên không vào được VM nào. Báo cáo nháp: [FINAL-REPORT.md](FINAL-REPORT.md).

Đã xong trong lần này:

- `main` của event-registration từng chứa cấu hình lỗi của demo cảnh 5
  (`MAX_REGISTRATIONS_PER_EMAIL: năm`). Đã sửa qua MR !24, staging chạy `7b57b270`.
- Hủy các pipeline cũ còn chờ duyệt production: #39, #32, #11. Production vẫn chạy bản tốt
  `70ca3982`. Pipeline #55 đang chờ duyệt, chứa cấu hình đúng.
- `restore-gitlab.sh latest` chỉ nhận bản do máy đang phục vụ tạo, test đạt 9/9 với AWS giả.
- Tắt hẳn hai timer backup trên máy cũ `gitlab`; nó không tạo backup nào khi lab tự bật.

## Làm tiếp từ đây

Người dùng làm trước:

1. Start Lab, credentials mới nếu đã hết hạn.
2. Dùng mạng chỉ có **một** IP public, rồi sửa `admin_cidr` trong
   `terraform/envs/lab/terraform.tfvars` thành IP đó dạng `/32`. Kiểm bằng cách chạy
   `curl https://checkip.amazonaws.com` khoảng 10 lần, phải luôn ra một IP. Mạng dùng lúc 08:40
   ngày 2026-12-30 đi ra bằng 7 IP luân phiên theo từng kết nối, nên không `/32` nào dùng được;
   giá trị `admin_cidr` mới đã điền nhưng **chưa apply**.
3. Máy cũ `gitlab` (10.20.10.10): stop trong AWS Console. Lab tự bật nó mỗi lần Start Lab, và lúc
   08:03 ngày 2026-12-30 nó được bật lại từ trình duyệt.

Sau đó, theo đúng thứ tự:

1. `make start`, rồi `make apply` nếu `admin_cidr` đã đổi. Chờ GitLab sẵn sàng.
2. `make configure`: **script backup mới có thể chưa lên `gitlab-2`**, lần cấu hình bị đứt khi đổi IP.
3. Trên `gitlab-2`: `sudo systemctl start gitlab-s3-backup.service`. Trước khi có bản này,
   `restore-gitlab.sh latest` sẽ từ chối vì các bản cũ không ghi máy tạo; vẫn dùng được khi
   chỉ đích danh id. Bản mới nhất do `gitlab-2` tạo: `20261229T211207Z`.
4. `scripts/demo.py`, đủ 5 cảnh. Phần sửa ở cảnh 2 **chưa được chạy thử**.
5. `git pull` ở `~/event-registration`, rồi `gitleaks git` ở cả hai repo; `make verify`; `make plan`.
   Lưu output vào `docs/evidence/verify-latest.txt` và `demo.txt`, hoàn tất FINAL-REPORT.
6. `make stop`, kiểm cả bốn VM đều stopped.

| Bước | Trạng thái | Ghi chú |
|---|---|---|
| 1. Hạ tầng | ĐANG LÀM | Mục 3 (chạy lại `changed=0`) hỏng ở k3s-1, đã sửa, riêng k3s-1 chạy lại đạt; cần `make verify` đầy đủ. Mục "destroy rồi dựng lại": CHỜ người dùng, vì sẽ xóa dữ liệu |
| 2. GitLab | ĐẠT | |
| 3. K3s và runner | ĐẠT | |
| 4. Staging | ĐẠT | |
| 5. Production | ĐẠT | |
| 6. Giám sát | ĐANG LÀM | Mục luật cảnh báo hỏng vì `db-backup.service` báo sai trạng thái, đã sửa; cần chạy lại. Mục cảnh báo ra ngoài: CHỜ URL heartbeat trong `secrets.env`, chỉ dùng email là đủ |
| 7. Khôi phục | ĐẠT | GitLab đang chạy trên `gitlab-2`, máy cũ đã tắt, còn nguyên |
| 8. Review app | ĐẠT | |

## Việc người dùng làm tay

- [ ] Ba việc ở đầu mục "Làm tiếp từ đây" (đang chặn mọi việc còn lại)
- [ ] Sao lưu lại `~/.config/gitlab-devsecops-platform` ra nơi khác: có thêm mật khẩu
      database, Grafana và `gitlab-tokens.env`. Mất `backup-age.key` là mất mọi backup
- [ ] Tạo ba check ở healthchecks.io, điền URL vào `secrets.env`, chạy `scripts/check-secrets.sh --send`, rồi `make configure`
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

- **Chưa có cảnh báo ra ngoài** cho tới khi có URL heartbeat: sự cố chỉ hiện trên Grafana.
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

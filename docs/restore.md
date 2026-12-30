# Khôi phục

Cần có ở máy quản trị: repo này, AWS credentials còn hiệu lực, và thư mục
`~/.config/gitlab-devsecops-platform` (khóa riêng `backup-age.key`, CA, chứng chỉ, token).
Mất `backup-age.key` là không mở được bản backup nào.

## GitLab, sang VM mới

1. Thêm một VM vào `vms` trong `terraform/envs/lab/main.tf` (chép khối `gitlab-2`, đổi tên
   và IP), rồi `make apply && make inventory`.
2. Cài cùng phiên bản GitLab: `scripts/configure.sh site.yml <VM mới>`.
3. Máy cũ còn sống thì dừng runner và tạo bản cuối:
   `sudo systemctl start gitlab-s3-backup.service`.
4. `scripts/restore-gitlab.sh latest <VM mới>`. Script từ chối ghi vào máy đang phục vụ, và
   `latest` chỉ nhận bản do máy đang phục vụ (`active_gitlab`) tạo. Bản khác thì ghi rõ id.
5. Máy cũ còn sống thì so dữ liệu: `scripts/compare-gitlab.py <VM cũ> <VM mới>`.
6. Tắt backup trên máy cũ, để nếu có ai bật lại thì nó không đẩy dữ liệu cũ lên S3 thành
   bản "mới nhất": `sudo systemctl disable --now gitlab-s3-backup.timer db-backup-relay.timer`.
7. Đổi `active_gitlab`, đưa máy cũ vào `retired_vms`, rồi
   `make apply && make inventory && make configure`. Bước này đổi DNS trên mọi VM.
8. Tạo ngay một backup trên máy mới, nếu không `latest` chưa có bản nào để chọn.
9. `make verify`. Sửa file hosts trên máy cá nhân sang IP mới, xem [tls.md](tls.md).

## Database production

Không cần GitLab còn sống. Khôi phục vào database mới, kiểm rồi mới đổi tên:

```bash
scripts/restore-db.sh latest event_registration_restored
```

Script không bao giờ ghi đè database đang có. Để đưa vào dùng, trên k3s-1:

```bash
sudo k3s kubectl -n production scale deploy --all --replicas=0
sudo -u postgres psql -c 'ALTER DATABASE event_registration RENAME TO event_registration_old'
sudo -u postgres psql -c 'ALTER DATABASE event_registration_restored RENAME TO event_registration'
sudo k3s kubectl -n production scale deploy --all --replicas=2
```

Số đo thật của lần diễn tập: [evidence/step-07.md](evidence/step-07.md).

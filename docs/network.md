# Mạng và bảng cổng

VPC `10.20.0.0/16`, một AZ, có Internet Gateway, không có NAT Gateway.

| Subnet | CIDR | VM | IP public |
|---|---|---|---|
| gitlab | 10.20.10.0/24 | gitlab-2, 10.20.10.20 (đang phục vụ); gitlab, 10.20.10.10 (đã tắt từ bước 7) | Elastic IP |
| build | 10.20.20.0/24 | build-runner, 10.20.20.10 | Tự cấp, đổi sau mỗi lần stop/start |
| k3s | 10.20.30.0/24 | k3s-1, 10.20.30.10 | Elastic IP |

Security group là lớp lọc cổng duy nhất, không bật ufw. Khai báo ở
`terraform/modules/security/main.tf`; sửa bên đó thì sửa cả bảng này.

## Inbound

| Đích | Cổng | Nguồn | Lý do |
|---|---|---|---|
| gitlab | 22 | admin_cidr | Quản trị, Ansible |
| gitlab | 443 | admin_cidr | Giao diện GitLab, git qua HTTPS, Registry |
| gitlab | 443 | sg-build | Runner nhận job, clone, đẩy image |
| gitlab | 443 | sg-k3s | Runner trong K3s nhận job, node kéo image |
| build-runner | 22 | admin_cidr | Quản trị, Ansible |
| k3s-1 | 22 | admin_cidr | Quản trị, Ansible |
| k3s-1 | 443 | admin_cidr | Mở ứng dụng qua ingress |
| k3s-1 | 6443 | admin_cidr | kubectl từ máy quản trị |

Hệ quả có chủ đích:

- build-runner chạy mã không tin cậy nên không tới được k3s-1 ở cổng nào.
- gitlab không tới được API của K3s. Deploy Runner nằm trong K3s và tự gọi ra
  gitlab, nên GitLab không cần giữ đường vào cluster.
- Git qua SSH chỉ dùng được từ admin_cidr, và cổng 22 là của SSH hệ thống.

## Outbound

| Nguồn | Cổng | Đích | Lý do |
|---|---|---|---|
| Mọi VM | 80 | 0.0.0.0/0 | Kho apt |
| Mọi VM | 443 | 0.0.0.0/0 | Tải gói, image, và gọi gitlab |

Mọi cổng khác đều bị chặn, ví dụ DNS và NTP công cộng, SMTP. Security group không
lọc các dịch vụ nội bộ sau của AWS nên không cần rule:

| Dịch vụ | Địa chỉ | Dùng cho |
|---|---|---|
| VPC Resolver | 169.254.169.253 | DNS |
| Time Sync | 169.254.169.123 | chrony |
| Instance metadata | 169.254.169.254 | cloud-init, bắt buộc IMDSv2, hop limit 1 |

## DNS nội bộ

| Tên | IP |
|---|---|
| gitlab.devsecops.internal | 10.20.10.20 |
| registry.devsecops.internal | 10.20.10.20 |
| *.apps.devsecops.internal | 10.20.30.10 |

Learner Lab không cho tạo Route 53 zone (`route53:CreateHostedZone` bị từ chối
theo IAM simulate), nên `enable_private_dns = false` và role `internal_dns` cài
dnsmasq trên từng VM. Mỗi dnsmasq chỉ phục vụ VM của nó, không mở cổng 53. Nếu
sau này có quyền Route 53 thì đặt `enable_private_dns = true`: role sẽ không chạy
nữa, còn VM đã cài thì gỡ gói dnsmasq và xóa
`/etc/systemd/resolved.conf.d/devsecops.conf` bằng tay, hoặc tạo lại VM. Bản ghi luôn lấy từ `dns_records` trong `terraform/envs/lab/main.tf`.

## Khi IP nhà bạn đổi

SSH và GitLab sẽ timeout. Sửa `admin_cidr` trong `terraform.tfvars`, rồi
`make plan` và `make apply`. Chỉ các rule admin thay đổi, VM không bị tạo lại.

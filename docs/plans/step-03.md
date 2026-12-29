# Kế hoạch bước 3: K3s và runner

| Thành phần | Phiên bản ghim |
|---|---|
| K3s | v1.37.4+k3s1 (kênh stable) |
| Docker Engine trên build-runner | 29.10.2 |
| GitLab Runner | 19.6.3, cùng nhánh với GitLab |
| BuildKit rootless | v0.35.2 |
| Image cho job deploy (kubectl, helm) | alpine/k8s:1.37.4 |

**Runner.** Token tạo qua API, mỗi runner một thẻ (tag) và một mức bảo vệ:

| Runner | Ở đâu | Chạy cho | Thẻ |
|---|---|---|---|
| build-mr, image-mr | build-runner, Docker | Nhánh thường, MR | cùng tên |
| build-protected, image-protected | build-runner, Docker | Chỉ nhánh bảo vệ | cùng tên |
| deploy | K3s, namespace deploy-runner | Chỉ nhánh bảo vệ | deploy |

- Hai runner `image-*` chỉ được chạy image BuildKit, vì BuildKit rootless cần tắt
  seccomp và một AppArmor profile riêng. Runner `build-*` giữ giới hạn mặc định.
- Không privileged, không mount Docker socket, tắt cache volume, nên không có gì dùng
  chung giữa MR và nhánh bảo vệ.

**K3s.** Traefik nghe 443 bằng chứng chỉ `*.apps`. Namespace staging và production:
Pod Security `restricted`, NetworkPolicy chặn mặc định. ServiceAccount của job deploy
chỉ có Role ở hai namespace đó, không sửa được RBAC và NetworkPolicy.

**DNS.** dnsmasq đã nghe trên IP riêng của VM; Docker và K3s trỏ về đó. Không mở cổng 53.

Thứ tự `make configure`: Ansible `site.yml`, `gitlab-setup.py` (tạo runner, lưu token),
Ansible `integrations.yml` (đưa token vào VM và K3s).

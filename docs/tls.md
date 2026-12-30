# CA nội bộ và TLS

`scripts/create-ca.sh` tạo root CA trong `~/.config/gitlab-devsecops-platform/ca/`:

| File | Đi đâu |
|---|---|
| `root-ca.key` | Ở nguyên máy bạn, có mật khẩu. Không vào repo, state, VM hay log |
| `root-ca.crt` | Ansible đưa lên mọi VM; bạn cài vào Windows và WSL |

CA có name constraints: chỉ ký được tên thuộc `devsecops.internal`, không ký được
IP. Vì vậy chứng chỉ phải dùng tên miền.

## Cấp chứng chỉ máy chủ

`scripts/issue-cert.sh` hỏi mật khẩu CA một lần, rồi cấp vào
`~/.config/gitlab-devsecops-platform/certs/`:

| File | Tên miền |
|---|---|
| `gitlab.crt`, `gitlab.key` | gitlab.devsecops.internal |
| `registry.crt`, `registry.key` | registry.devsecops.internal |
| `apps.crt`, `apps.key` | *.apps.devsecops.internal |

Thời hạn 825 ngày. Wildcard chỉ khớp một cấp: `a.apps` được, `a.b.apps` không. Đã có
thì script giữ nguyên; dùng `--renew` để cấp lại, bản cũ chuyển vào `certs/old-*`.

## Tin CA trên WSL

```bash
sudo cp ~/.config/gitlab-devsecops-platform/ca/root-ca.crt \
  /usr/local/share/ca-certificates/devsecops-internal-root-ca.crt
sudo chmod 644 /usr/local/share/ca-certificates/devsecops-internal-root-ca.crt
sudo update-ca-certificates
```

## Tin CA trên Windows

Từ WSL, chép certificate (không phải khóa) sang Windows:

```bash
cp ~/.config/gitlab-devsecops-platform/ca/root-ca.crt /mnt/c/Users/<tên>/Downloads/
```

Trong PowerShell, không cần quyền quản trị:

```powershell
Import-Certificate -FilePath "$HOME\Downloads\root-ca.crt" -CertStoreLocation Cert:\CurrentUser\Root
```

Windows hiện hộp thoại xác nhận. So fingerprint với kết quả của lệnh sau rồi mới
đồng ý (Windows hiện SHA-1):

```bash
openssl x509 -in ~/.config/gitlab-devsecops-platform/ca/root-ca.crt -noout -fingerprint -sha1
```

Chrome và Edge dùng kho này. Nếu Firefox vẫn báo lỗi, bật
`security.enterprise_roots.enabled` trong `about:config`.

Gỡ khi không dùng nữa: mở `certmgr.msc`, Trusted Root Certification Authorities,
xóa "DevSecOps Internal Root CA".

## File hosts

Máy bạn không dùng DNS nội bộ nên phải khai tên bằng tay. Lấy hai Elastic IP:

```bash
jq -r '.all as $a | $a.hosts[$a.children.gitlab_active.hosts | keys[0], "k3s-1"].ansible_host' ansible/inventory/hosts.json
```

Mở Notepad bằng quyền quản trị, sửa `C:\Windows\System32\drivers\etc\hosts`:

```
<EIP gitlab>  gitlab.devsecops.internal registry.devsecops.internal
<EIP k3s-1>   event-registration.apps.devsecops.internal event-registration-staging.apps.devsecops.internal grafana.apps.devsecops.internal
```

- File hosts không hỗ trợ wildcard: mỗi app mới dưới `*.apps` cần thêm một tên.
- WSL mặc định chép file hosts của Windows vào `/etc/hosts` khi khởi động. Chạy
  `wsl --shutdown` rồi mở lại để cập nhật. Nếu đã đặt `generateHosts = false`
  trong `/etc/wsl.conf` thì sửa thêm `/etc/hosts`.
- Elastic IP giữ nguyên khi stop/start, nhưng đổi sau `make destroy`.

## Nơi phải tin CA ở các bước sau

Kho tin cậy của VM (đã làm ở bước này) không tự lan vào container.

Bước GitLab:

- `/etc/gitlab/trusted-certs/`, vì GitLab có kho riêng.

Bước runner:

- gitlab-runner: `tls-ca-file` trong `config.toml`.
- Docker daemon trên build-runner: dùng kho của VM nhưng chỉ đọc lúc khởi động,
  phải restart sau khi thêm CA; hoặc `/etc/docker/certs.d/registry.devsecops.internal/ca.crt`.
- Container chạy job: mount root certificate vào. Công cụ có kho riêng cần chỉ
  đường dẫn, ví dụ `SSL_CERT_FILE` (Trivy), `NODE_EXTRA_CA_CERTS` (Node.js),
  `REQUESTS_CA_BUNDLE` (Python). JVM dùng truststore riêng.
- Docker-in-Docker hoặc BuildKit nếu dùng: chúng không thừa hưởng CA của VM.

Bước K3s:

- containerd: `ca_file` trong `/etc/rancher/k3s/registries.yaml`.
- Review Runner và Deploy Runner: Secret chứa CA, khai qua `certsSecretName` của
  Helm chart; pod chạy job cũng cần mount CA.
- Pod nào gọi vào GitLab hoặc Registry qua HTTPS.

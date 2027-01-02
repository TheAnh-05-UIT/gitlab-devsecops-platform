# CA nội bộ và TLS

`scripts/create-ca.sh` tạo root CA trong `~/.config/gitlab-devsecops-platform/ca/`:

| File | Đi đâu |
|---|---|
| `root-ca.key` | Ở nguyên máy bạn, có mật khẩu. Không vào repo, state, VM hay log |
| `root-ca.crt` | Ansible đưa lên mọi VM; bạn cài vào Windows và WSL |

CA có name constraints: chỉ ký được tên thuộc `devsecops.example`, không ký được
IP. Vì vậy chứng chỉ phải dùng tên miền.

## Cấp chứng chỉ máy chủ

`scripts/issue-cert.sh` hỏi mật khẩu CA một lần, rồi cấp vào
`~/.config/gitlab-devsecops-platform/certs/`:

| File | Tên miền |
|---|---|
| `gitlab.crt`, `gitlab.key` | gitlab.devsecops.example |
| `registry.crt`, `registry.key` | registry.devsecops.example |
| `apps.crt`, `apps.key` | *.apps.devsecops.example |

Thời hạn 825 ngày. Wildcard chỉ khớp một cấp: `a.apps` được, `a.b.apps` không. Đã có
thì script giữ nguyên; dùng `--renew` để cấp lại, bản cũ chuyển vào `certs/old-*`.

## Client CA Trust Setup

### Chọn CA và xác minh danh tính

Máy khách chỉ cần chứng chỉ công khai root-ca.crt từ quản trị viên qua kênh đã xác thực. Không sao chép root-ca.key. Với OpenStack, bản công khai sau khi cấp nằm tại ~/.config/gitlab-devsecops-openstack/ca/root-ca.crt, kể cả khi dùng --shared-ca. Đường dẫn ở đầu trang thuộc profile AWS. Máy khách độc lập có thể dùng file đã nhận ở đường dẫn riêng.

Đối chiếu SHA-256 với fingerprint do quản trị viên xác nhận qua kênh khác. Kiểm tra thời hạn, CA:TRUE và ràng buộc tên miền. Dừng nếu khác. Miền devsecops.example bên dưới là ví dụ, phải dùng đúng tên trong SAN của môi trường. Không cấp lại CA chỉ để xử lý lỗi trust.

    CA="$HOME/.config/gitlab-devsecops-openstack/ca/root-ca.crt"
    openssl x509 -in "$CA" -noout -subject -dates -fingerprint -sha256
    openssl x509 -in "$CA" -noout -ext basicConstraints,nameConstraints

### DNS máy khách

Ưu tiên DNS nội bộ. Nếu máy khách không dùng DNS đó, lấy Floating IP đã xác minh từ inventory OpenStack. Với AWS lịch sử dùng Elastic IP tương ứng. Khai báo từng tên trong file hosts của Windows hoặc /etc/hosts của Linux nếu cần. WSL có thể tự sinh lại file hosts. Kiểm tra kết quả trong từng môi trường. File hosts không hỗ trợ wildcard, cần thêm hostname riêng cho mỗi Review App.

    <GitLab-IP> gitlab.devsecops.example registry.devsecops.example
    <K3s-IP> event-registration.apps.devsecops.example event-registration-staging.apps.devsecops.example grafana.apps.devsecops.example

### WSL và Ubuntu

Ưu tiên tin cậy theo từng lệnh. Kiểm tra SNI và hostname trước khi cài toàn hệ thống.

    host=gitlab.devsecops.example
    getent hosts "$host"
    openssl s_client -connect "$host:443" -servername "$host" -CAfile "$CA" -verify_hostname "$host" -verify_return_error </dev/null
    curl --cacert "$CA" -fsS "https://$host/-/readiness"
    curl --cacert "$CA" -sS -o /dev/null -w '%{http_code}\n' https://registry.devsecops.example/v2/

Yêu cầu verify code 0. Registry có thể trả 401 khi chưa đăng nhập. Lỗi xác thực TLS phải được xử lý trước HTTP. Nếu cần trust toàn máy, kiểm tra file đích chưa tồn tại và chỉ cài trên máy được phép.

    dest=/usr/local/share/ca-certificates/devsecops-internal-root-ca.crt
    if ! sudo test -e "$dest"; then
      sudo install -m 0644 "$CA" "$dest" && sudo update-ca-certificates
    fi
    curl -fsS "https://$host/-/readiness"

### Windows

Lưu file công khai vào Downloads. Trong PowerShell, tính SHA-256 trên DER, đối chiếu độc lập trước khi chạy lệnh import. Chỉ thêm vào kho của người dùng hiện tại.

    $path = Join-Path $HOME 'Downloads\root-ca.crt'
    $cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($path)
    $hash = [System.Security.Cryptography.SHA256]::Create()
    [BitConverter]::ToString($hash.ComputeHash($cert.RawData)).Replace('-', ':')

Sau khi đã xác minh fingerprint, thực hiện riêng lệnh sau.

    Import-Certificate -FilePath $path -CertStoreLocation Cert:\CurrentUser\Root

Mở lại trình duyệt, kiểm tra chuỗi chứng chỉ GitLab, Grafana và Staging. Windows, WSL và một số trình duyệt có kho CA riêng. Nếu vẫn lỗi, kiểm tra DNS, tên SAN, thời gian máy và kho mà ứng dụng thực sự dùng. Không tắt TLS verification. Khi kết thúc lab, chỉ gỡ chứng chỉ đã đối chiếu fingerprint nếu không còn dịch vụ nào phụ thuộc vào CA dùng chung.

## Nơi phải tin CA ở các bước sau

Kho tin cậy của VM (đã làm ở bước này) không tự lan vào container.

Bước GitLab:

- `/etc/gitlab/trusted-certs/`, vì GitLab có kho riêng.

Bước runner:

- gitlab-runner: `tls-ca-file` trong `config.toml`.
- Docker daemon trên build-runner: dùng kho của VM nhưng chỉ đọc lúc khởi động,
  phải restart sau khi thêm CA; hoặc `/etc/docker/certs.d/registry.devsecops.example/ca.crt`.
- Container chạy job: mount root certificate vào. Công cụ có kho riêng cần chỉ
  đường dẫn, ví dụ `SSL_CERT_FILE` (Trivy), `NODE_EXTRA_CA_CERTS` (Node.js),
  `REQUESTS_CA_BUNDLE` (Python). JVM dùng truststore riêng.
- Docker-in-Docker hoặc BuildKit nếu dùng: chúng không thừa hưởng CA của VM.

Bước K3s:

- containerd: `ca_file` trong `/etc/rancher/k3s/registries.yaml`.
- Review Runner và Deploy Runner: Secret chứa CA, khai qua `certsSecretName` của
  Helm chart; pod chạy job cũng cần mount CA.
- Pod nào gọi vào GitLab hoặc Registry qua HTTPS.

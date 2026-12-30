# gitlab-devsecops-platform

Nền tảng DevSecOps tự dựng trên AWS: GitLab CE, Registry, runner cách ly, K3s, pipeline có
quét bảo mật, review app cho mỗi MR, production duyệt tay, rollback, giám sát, backup mã
hóa và khôi phục đã diễn tập.

```
              admin (một IP)
        443 |            | 443, 6443
     +------v-----+   +--v-------------------------------+
     | GitLab CE  |   | k3s-1                            |
     | Registry   |<--+  Traefik                         |
     +--^------+--+443|  staging  production  review     |
        |443   |      |  deploy-runner  review-runner    |
  +-----+----+ |      |  Prometheus, Grafana             |
  | build-   | |      |  PostgreSQL production (ngoài K3s)|
  | runner   | |      +----------------------------------+
  +----------+ v
             S3: backup mã hóa bằng age, đã kiểm checksum
```

Mỗi ô là một VM đang chạy. Máy GitLab cũ (`gitlab`) đã tắt từ lần diễn tập khôi phục, còn giữ
đĩa. build-runner chạy mã không tin cậy nên không có đường nào tới k3s-1.

**Cảnh báo ra ngoài:** mỗi VM tự kiểm dịch vụ của mình và gửi heartbeat tới healthchecks.io; im
lặng quá hạn thì có email. `make stop` cũng làm heartbeat im lặng, nên hãy Pause ba check trước
khi tắt nếu không muốn nhận email. Cách cài: [secrets.env.example](secrets.env.example).

## Luồng giao hàng

```
MR:   Gitleaks -> Unit Test -> Build -> Trivy -> Publish mr-N/ -> Review app riêng
main: Gitleaks -> Unit Test -> Build -> Trivy -> Publish -> Staging -> [duyệt tay] -> Production
```

- Chỉ image qua được Trivy mới lên Registry. Từ đó mọi môi trường dùng digest, không dùng tag.
- Production chạy đúng digest đã chạy ở staging.
- Pod không sẵn sàng thì Helm tự quay lại; app trả lỗi thì bấm `rollback-production`.

## Bắt đầu

Cần: AWS Learner Lab (profile `aws-academy`), Terraform, Ansible, `jq`, `age`, `make`.

```bash
cp terraform/envs/lab/terraform.tfvars.example terraform/envs/lab/terraform.tfvars   # rồi sửa
make bootstrap                 # bucket giữ state
scripts/create-ca.sh           # CA nội bộ
scripts/issue-cert.sh          # chứng chỉ máy chủ
scripts/generate-secrets.sh    # mật khẩu và khóa backup
make plan && make apply && make inventory
make configure
make verify
```

App `event-registration` nằm ở repo riêng, trên chính GitLab này:
`scripts/app-release.py "Tiêu đề MR"` đưa commit từ `~/event-registration` vào `main`.

## Lệnh hay dùng

| Lệnh | Việc |
|---|---|
| `make start`, `make stop` | Bật, tắt các VM. Tắt khi không dùng để đỡ tốn tiền |
| `make verify` | Nghiệm thu 8 bước, in PASS, FAIL hoặc CHỜ |
| `scripts/pipelines.py event-registration` | Xem pipeline và log job hỏng |
| `scripts/demo.py` | Chạy kịch bản demo từ MR có secret tới rollback |
| `scripts/demo-video/` | Quay kịch bản đó thành video |
| `scripts/drills/` | Diễn tập sự cố |
| `scripts/restore-db.sh`, `scripts/restore-gitlab.sh` | Khôi phục từ S3 |

Mở trình duyệt: cài CA và sửa file hosts theo [docs/tls.md](docs/tls.md), rồi vào
`https://gitlab.devsecops.internal`, `https://event-registration.apps.devsecops.internal`,
`https://grafana.apps.devsecops.internal`.

## Cách làm

Đây là **môi trường lab** (AWS Academy Learner Lab), không phải hệ thống phục vụ người dùng thật.

- **Tôi** chọn kiến trúc, ra các quyết định, chấp nhận rủi ro, vận hành và tự tay thử cảnh báo.
- **Claude Code** viết phần lớn code và tài liệu, chạy test và diễn tập trên hệ thống thật.

Đề bài tôi giao nằm ở [docs/prompts](docs/prompts), luật làm việc ở [CLAUDE.md](CLAUDE.md), các
quyết định ở [docs/status.md](docs/status.md).

## Tài liệu

| File | Nội dung |
|---|---|
| [docs/FINAL-REPORT.md](docs/FINAL-REPORT.md) | Kết quả, số đo, rủi ro, câu hỏi phỏng vấn |
| [docs/status.md](docs/status.md) | Trạng thái và quyết định |
| [docs/network.md](docs/network.md) | Mạng và bảng cổng |
| [docs/backup.md](docs/backup.md), [docs/restore.md](docs/restore.md) | Backup và khôi phục |
| [docs/aws-limits.md](docs/aws-limits.md) | Giới hạn của Learner Lab |
| [docs/plans](docs/plans), [docs/evidence](docs/evidence) | Kế hoạch và bằng chứng từng bước |

## Giấy phép

[MIT](LICENSE)

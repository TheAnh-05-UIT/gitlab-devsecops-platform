# GitLab DevSecOps Platform

[![Validate](https://github.com/TheAnh-05-UIT/gitlab-devsecops-platform/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/TheAnh-05-UIT/gitlab-devsecops-platform/actions/workflows/validate.yml)

Làm sao đưa một thay đổi từ Merge Request đến Production trên ba VM, kiểm tra đúng image trước khi phát hành và phục hồi khi bản mới lỗi? Dự án thực hành quy trình này với ứng dụng **Event Registration**, từ quản lý hạ tầng đến diễn tập rollback và khôi phục backup.

Repository này chứa hạ tầng và công cụ vận hành. Repository [event-registration](https://github.com/TheAnh-05-UIT/event-registration) chứa ứng dụng, Dockerfile, Helm chart và pipeline. GitLab nội bộ là nơi chạy CI/CD. Đây là lab OpenStack một node K3s. AWS Academy đã hết hạn.

## Đọc và kiểm tra bản portfolio

Các địa chỉ TEST-NET, UUID và miền devsecops.example là dữ liệu mẫu. Số đo thuộc lab đã vận hành. Bản công khai không kèm state, credential hay dữ liệu backup. Dùng hai thư mục cùng cấp và xem [kiểm thử offline](docs/testing.md) và [cách cấu hình](docs/openstack/deployment.md) trước khi thao tác.

    cd gitlab-devsecops-platform
    make -f Makefile.openstack check
    make -f Makefile.openstack regression

Hai lệnh trên chạy offline. Makefile mặc định thuộc AWS, một số target thực hiện thay đổi thật. Không chạy make verify để kiểm tra bản tải về.

## Kiến trúc

Mũi tên biểu thị bên khởi tạo kết nối. Các đường nét đứt là thu thập metrics hoặc kiểm tra bên ngoài.

```mermaid
flowchart LR
  Dev[Developer] -->|Git và MR| GL
  subgraph G[VM GitLab]
    GL[GitLab CE]
    R[Container Registry]
  end
  B[VM Build Runner] -->|nhận job| GL
  B -->|publish| R
  subgraph K[VM K3s]
    D[Deployment runners] -->|nhận job| GL
    D -->|Helm qua API| C[K3s]
    C -->|pull theo digest| R
    C --> APP[Event Registration]
    APP -->|Production| PG[PostgreSQL trên host]
    M[Prometheus và Grafana] -.-> APP
    S[Self-check] -.-> APP
  end
  M -.-> G
  S -.-> H[Healthchecks.io]
  B -.-> H
  G -.-> H
  W[WSL và kho backup age] -->|SSH pull| G
  W -->|SSH pull| PG
  W -.-> H
```

GitLab và Registry ở ngoài cluster để vẫn truy cập được khi riêng K3s hỏng. Build Runner xử lý mã MR trên VM riêng. K3s chạy ứng dụng, runner triển khai và monitoring. PostgreSQL Production nằm ngoài Kubernetes nhưng cùng máy K3s.

## Công nghệ và mục tiêu

| Trách nhiệm | Công nghệ và quyết định |
|---|---|
| Hạ tầng | Terraform tiếp quản VM có sẵn và quản lý data volume. Ansible cấu hình máy theo inventory riêng |
| Kiểm tra thay đổi | GitLab CE điều phối Gitleaks, pytest và kiểm tra chính sách phát hành |
| Đóng gói | Docker executor chạy BuildKit rootless. Trivy kiểm image trước khi Crane đẩy lên Registry |
| Phát hành | Helm triển khai theo digest. K3s, Traefik và CoreDNS phục vụ lưu lượng nội bộ |
| Nghiệp vụ | Nginx phục vụ giao diện, Flask truy cập PostgreSQL, migration có chính sách riêng cho dữ liệu mẫu |
| Vận hành | Prometheus thu metrics, Grafana hiển thị, Healthchecks.io phát hiện mất heartbeat từ bên ngoài |
| Phục hồi | WSL nhận backup mã hóa age, đối chiếu SHA-256 và chạy restore cô lập bằng Docker |

## Từ commit đến Production

```mermaid
flowchart TD
  MR[Push vào MR] --> G
  Main[Merge vào protected main] --> G[Gitleaks]
  G --> T[Unit test và release policy]
  T --> B[Rootless BuildKit tạo hai tar]
  B --> S[Trivy và SHA-256]
  S --> P[Publish Registry và lưu hai digest]
  P -->|MR| R[Review App và cleanup]
  P -->|main| ST[Staging và smoke có ghi thử]
  ST --> V[Manifest đã kiểm tra]
  V --> M[Manual job Production]
  M --> H[Kiểm HEAD và promote cùng hai digest]
  H --> D[Helm rollout]
  D -->|Không Ready| F[Rollback nếu có bản trước]
  D -->|Ready| X[Smoke chỉ đọc]
  X -->|Lỗi và không drift| F
  X -->|Đạt| OK[Theo dõi dịch vụ]
```

Mỗi gate bắt buộc phải đạt trước bước tiếp theo. Job thủ công GitLab CE do người có quyền kích hoạt, không chứng minh phê duyệt độc lập nhiều người. Tag chỉ phục vụ tra cứu. Hai lần build cùng commit trong lab đã tạo ra digest khác nhau.

## Bảo mật và giới hạn

- Bảy runner registration trên hai VM thực thi job. Protected ref, runner khóa theo project, ServiceAccount, RBAC và NetworkPolicy giới hạn quyền. Các executor build vẫn chia sẻ một Docker host.
- TLS dùng CA nội bộ. Khóa giải mã backup nằm ngoài VM. Không đưa token, key, state, inventory sinh tự động hoặc raw evidence vào Git.
- K3s một node là điểm lỗi chung của ứng dụng và database. Hai replica hỗ trợ rolling update. Chưa thử HA, mất toàn vùng hay dựng lại toàn bộ từ trắng. Backup trên laptop phụ thuộc WSL và tình trạng thiết bị.

## Kết quả lab ngày 02/01/2027

| Phép thử | Quan sát |
|---|---|
| Phát hành | Job 114 đưa A lên Production. Sau hai diễn tập, bốn imageID và checksum dữ liệu thử khớp A ở revision 5 |
| Lỗi readiness | Khoảng 91 giây từ probe lỗi tới thu hồi replica B cuối |
| Lỗi smoke | 43,06 giây từ báo lỗi đến smoke A đạt. Hai mẫu API version trả khác 200 |
| Backup theo lịch | Timer WSL chạy lúc 03:00:09 UTC+7. Hai bộ backup PostgreSQL và GitLab qua kiểm tra checksum. Đây là một chu kỳ đã quan sát |
| Restore cô lập | GitLab 497 giây gồm tải artifact và Registry. PostgreSQL 9 giây. Chưa xác lập RTO/RPO toàn hệ thống |

Xem [điều kiện đo, digest và giới hạn](docs/openstack/portfolio.md). Các kết quả thuộc các release được ghi nhận, không đảm bảo trạng thái live hiện tại.

## Bản đồ repository

| Đường dẫn | Trách nhiệm |
|---|---|
| [terraform](terraform/) | Root OpenStack, root lab AWS và module AWS |
| [ansible](ansible/) | Role dùng chung, playbook và inventory theo môi trường |
| [scripts/openstack](scripts/openstack/) | Discovery, guard, backup, restore và test offline |
| [gitlab](gitlab/) | Project smoke-test kiểm runner trong lab AWS |
| [Makefile.openstack](Makefile.openstack) | Điểm vào kiểm tra offline. Makefile mặc định dành cho AWS |
| [docs](docs/) | Kỹ thuật, bằng chứng đã tóm tắt và giới hạn đo |

## Đọc theo nhu cầu

- **Kiến trúc** · [Hai môi trường và trust boundaries](docs/openstack/architecture.md) · [Ma trận trách nhiệm](docs/openstack/components.md)
- **Triển khai** · [Điều kiện và thứ tự thực hiện](docs/openstack/deployment.md) · [Client CA Trust Setup](docs/tls.md#client-ca-trust-setup)
- **Vận hành** · [Runbook theo profile](docs/openstack/operations.md) · [Chẩn đoán sự cố](docs/openstack/troubleshooting.md)
- **Thẩm định** · [Kết quả thực nghiệm](docs/openstack/portfolio.md)
- **AWS lịch sử** · [Giới hạn Academy](docs/aws-limits.md) · [Mạng](docs/network.md) · [Backup](docs/backup.md) · [Restore](docs/restore.md)

## License

[MIT](LICENSE)

## Demo and Operational Evidence

[Xem kết quả vận hành OpenStack](docs/openstack/portfolio.md) để đối chiếu pipeline 11, Review App và phục hồi cô lập. GitLab mất 497 giây trong lần thử có kiểm tra tải artifact qua HTTP và pull từ Registry. Đây là thời gian của bài thử cô lập. Khi kiểm tra giám sát, Prometheus thu thập metrics từ hai Pod backend Production và một Pod Staging.

## Development Approach

Chủ dự án chọn mô hình ba VM, tạo máy trên OpenStack, chạy cấp chứng chỉ với CA dùng chung, thực hiện backup state và restore cô lập, xác nhận email DOWN/UP và phê duyệt phát hành. AI hỗ trợ viết cấu hình, tự động hóa triển khai, kiểm thử, phân tích sự cố và biên soạn tài liệu.

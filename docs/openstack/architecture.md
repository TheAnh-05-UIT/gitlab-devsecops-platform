# Kiến trúc theo lớp

[Toàn cảnh và pipeline](../../README.md) · [Ma trận thành phần](components.md) · [Đo thực tế](portfolio.md)

Các sơ đồ mô tả profile OpenStack tại mốc nghiệm thu, ngoại trừ sơ đồ AWS. Mũi tên ghi loại lưu lượng hoặc bước điều khiển. Các tên là vai trò logic. Nguồn đối chiếu là mã platform trong working tree và ứng dụng tại MR !5, đối chiếu thêm với artifact và Pod của hai release. Checkout ứng dụng trên máy phát triển có thể khác GitLab main.

## Hạ tầng OpenStack

```mermaid
flowchart TB
  Laptop[Máy quản trị] -->|SSH qua Floating IP| Router[Neutron router]
  Router --> Net[Subnet riêng]
  Net --> G[Port GitLab • sg-default và sg-gitlab]
  Net --> R[Port Runner • sg-default và sg-build-runner]
  Net --> K[Port K3s • sg-default và sg-k3s]
  G --> Git[GitLab CE • Registry • dnsmasq]
  R --> Build[Docker • BuildKit • dnsmasq]
  K --> Node[K3s • PostgreSQL • dnsmasq]
  Build -->|HTTPS nội bộ| Git
  Node -->|HTTPS nội bộ| Git
  Git --- GD[Boot 40 + data 20 GiB]
  Build --- BD[Boot 30 GiB]
  Node --- KD[Boot 40 + data 10 GiB]
```

| Nova / alias Ansible | vCPU | RAM GiB | Boot GiB | SSD riêng | Trách nhiệm |
|---|---:|---:|---:|---|---|
| Gitlab / gitlab | 2 | 4 | 40 | 20 GiB tại /var/opt/gitlab | GitLab CE, DB và Registry tích hợp |
| Runner / runner | 2 | 2 | 30 | Không | Build và scan ngoài cluster |
| k3s / k3s | 4 | 4 | 40 | 10 GiB tại /var/lib/postgresql | Workload, runner deploy, monitoring và DB nghiệp vụ |

Quota Nova 8/8 vCPU và 10/12 GiB RAM. Quota Cinder sau attachment là 140/150 GiB. Không còn CPU để thêm node. Swap đã cấu hình 4 GiB trên GitLab, 2 GiB trên Runner và tắt trên K3s. Giữ 10 GiB dự phòng, không tính dung lượng trống trong filesystem là quota cloud. Cả ba boot volume cùng AZ az-03. Nova bật delete_on_termination cho boot nên không thể xem việc thay VM là vô hại.

Ba VM Ubuntu 24.04 tạo thủ công. [Root Terraform](../../terraform/envs/openstack/) dùng data source để đối chiếu. [Cấu hình adoption](../../terraform/envs/openstack/adoption.tf.example) chỉ trở thành managed resource trong workspace riêng, import ba UUID và yêu cầu no-op. Network, subnet, router, port, Floating IP, boot disk và SG được giữ theo hiện trạng. Root storage tạo hai volume và hai attachment. Hai state local độc lập với nhau và AWS. Ansible lấy alias và đích SSH từ mapping đã duyệt, kiểm thiết bị rồi mount ext4 bằng UUID.

Security Group cộng quyền trên port. Rule rộng của nhóm chung có thể vô hiệu hóa ý định của nhóm riêng. Đã thu hẹp ingress DNS và API trong phạm vi đã duyệt. Quản trị cluster qua SSH. SSH cho laptop động và egress vẫn cần rà soát, không suy CIDR từ NAT. Xem [phạm vi đã làm và đề xuất](network-hardening.md).

## AWS Academy trước migration

```mermaid
flowchart LR
  Admin[Quản trị] -->|Elastic IP| G
  Admin -->|Elastic IP| K
  subgraph VPC[VPC AWS lịch sử]
    subgraph GS[Subnet GitLab]
      G[EC2 gitlab-2] --- D[EBS dữ liệu GitLab]
      Old[gitlab cũ đã nghỉ]
    end
    subgraph BS[Subnet build]
      R[EC2 build-runner]
    end
    subgraph KS[Subnet cluster]
      K[EC2 k3s-1 và PostgreSQL] --- P[EBS dữ liệu DB]
    end
    R -->|GitLab và Registry| G
    K -->|pull image| G
    K -->|relay backup DB| G
  end
  G -->|LabInstanceProfile| S[S3 backup]
```

[Root lab](../../terraform/envs/lab/main.tf) giữ VM gitlab ban đầu trong retired_vms. gitlab-2 từng phục vụ sau bài restore. Đây là vai trò lịch sử, không tồn tại trong profile OpenStack. AWS dùng ba subnet, SG, EC2, EBS và S3. Quyền Academy giới hạn Route 53 nên dùng dnsmasq. Hạ tầng trường thay bằng Neutron, Nova và Cinder. Không kế thừa IAM, metadata EC2, backend S3 hoặc relay backup cũ. Tái sử dụng role GitLab, DNS, CA, K3s, PostgreSQL, monitoring, chart và code app. Biến khác nhau nằm trong [profile](../../ansible/openstack/profile.yml). Không có kiểm thử AWS live sau khi Academy hết hạn.

## GitLab và ranh giới tin cậy

GitLab CE quản lý project private, diff MR, protected main, pipeline và artifact. Registry nhận image từ job publish. Metadata job, database GitLab và Git repository do GitLab quản lý, tách khỏi DB nghiệp vụ. K3s hỏng vẫn có thể đọc repository nếu GitLab, DNS và đường mạng còn hoạt động. Ngược lại mất GitLab chặn cả pipeline và pull mới.

```mermaid
flowchart LR
  MR[MR không tin cậy] --> M
  MR --> I
  Main[Protected main] --> P
  Main --> Q
  subgraph Docker[VM Runner dùng chung Docker host]
    M[build-mr]
    I[image-mr]
    P[build-protected]
    Q[image-protected]
  end
  M -->|publish MR| Reg[Registry]
  P -->|publish main| Reg
  subgraph Cluster[K3s • Kubernetes executor]
    Rev[review] -->|RBAC| NSR[review namespace]
    St[staging] -->|RBAC| NSS[staging namespace]
    Pr[production] -->|RBAC| NSP[production namespace]
  end
  MR --> Rev
  Main --> St
  Main -->|job thủ công| Pr
  Cluster -->|pull qua registry-pull| Reg
```

Bảy registration khóa theo project, không nhận untagged. Bốn registration Docker trên Runner. Ba runner manager trên cluster tạo Pod job tạm trong namespace runner riêng. ServiceAccount của job nhận quyền trong namespace đích. Không cấp kubeconfig deploy cho build. Không dùng tag để kết luận an toàn. GitLab đánh dấu hai runner build chính và hai runner phát hành là protected. Review không có quyền phát hành. Runner không protected không tự động đồng nghĩa chỉ chạy MR. Phải kiểm cả rules, quyền project, biến protected và API authorization.

MR có thể thay đổi CI do chính nhánh cung cấp. Không cấp credential Production vào job MR. Registry path theo MR giúp phân loại, không chứng minh token bị giới hạn theo path. Phân biệt token CI dùng publish với Secret pull của cluster. Job deploy không cần push image. Phải kiểm scope token thực tế khi thay đổi cấu hình GitLab.

### Từ source đến digest

Điểm vào là ci/openstack.yml trong ứng dụng, include pipeline cơ sở và validation. Gitleaks quét lịch sử theo loại pipeline. Pytest chạy với PostgreSQL và ngưỡng coverage 80%. BuildKit rootless tạo tar frontend và backend, không mount Docker socket vào job. Trivy kiểm HIGH và CRITICAL có bản sửa, dùng --ignore-unfixed và exit code 1. Không tuyên bố không còn CVE. SHA-256 của tar được đối chiếu trước Crane push. Tar và checksum có hạn hai giờ. images.env chuyển reference sau push, validated-release.txt lưu pipeline, commit và hai digest sau Staging. OpenStack giữ artifact publish và Staging một ngày theo cấu hình. Kiểm thời hạn thực tế trước khi promote. Hash không xác minh danh tính người phát hành.

## K3s và dữ liệu ứng dụng

```mermaid
sequenceDiagram
  participant U as Trình duyệt
  participant D as Phân giải tên nội bộ
  participant T as Traefik
  participant F as Service frontend và Nginx
  participant B as Service backend và Flask
  participant P as PostgreSQL theo môi trường
  U->>D: Tìm địa chỉ hostname
  D-->>U: Địa chỉ Ingress
  U->>T: HTTPS và SNI
  T->>F: HTTP theo host và path
  F-->>T: HTML và JavaScript
  T-->>U: Giao diện
  U->>T: GET /api/events hoặc POST đăng ký
  T->>F: /api/
  F->>B: Proxy qua tên Service do CoreDNS phân giải
  B->>P: Đọc hoặc giao dịch ghi
  P-->>B: Kết quả
  B-->>F: JSON
  F-->>T: HTTP
  T-->>U: HTTPS
```

Máy khách cần phân giải tên lab và tin public Root CA. VM dùng systemd-resolved và dnsmasq. CoreDNS phục vụ Service trong cluster. Traefik kết thúc TLS, route đến frontend. Nginx phục vụ file tĩnh và proxy /api/. Backend kiểm sức chứa trong giao dịch có khóa hàng, ràng buộc cặp event và email duy nhất. API trả 201 cho đăng ký mới, 409 cho trùng. /healthz kiểm liveness, /readyz kiểm sẵn sàng backend, /api/version dùng cho smoke. Backend metrics không đi qua proxy API công khai.

| Môi trường | Release và DB | Giới hạn |
|---|---|---|
| Review | Một release mr-IID trong namespace review, PostgreSQL StatefulSet và PVC riêng | Một app theo budget, TTL 12 giờ qua auto_stop_in và stop-review. TTL phụ thuộc lịch GitLab |
| Staging | Namespace staging, PostgreSQL nội bộ, smoke ghi thử | Một replica mỗi Deployment, không dùng DB Production |
| Production | Namespace production, Secret kết nối PostgreSQL host, TLS yêu cầu trên kết nối DB | Hai replica mỗi Deployment, smoke chỉ đọc, bỏ seed |

PostgreSQL nội bộ dùng PVC 1 GiB cho mỗi StatefulSet. Đĩa local phụ thuộc node. Registry pull do kubelet và containerd thực hiện qua imagePullSecrets. Helm dùng Deployment và Service, init container chạy migration. Requests mặc định mỗi backend 25m/96Mi, frontend 10m/16Mi. Giới hạn RAM 192Mi và 64Mi. Review override CPU và budget riêng. Deployment đặt maxUnavailable 0, maxSurge 1. Cần tài nguyên dư cho Pod tạm. NetworkPolicy, Pod Security restricted, RBAC và lọc traffic DB host bổ sung cho namespace. Các release Review cùng namespace không phải tenant độc lập.

## Giám sát và phát hiện lỗi

Prometheus lấy metrics Node Exporter K3s, endpoint node-metrics qua GitLab và Pod backend theo discovery. Grafana truy vấn Prometheus. Self-check trên Runner kiểm gitlab-runner, Docker, gitlab-runner verify và dung lượng đĩa. Trên GitLab, truy vấn read-only cung cấp số job chờ, tuổi job cũ nhất và số runner build liên hệ trong hai giờ. Chỉ số này có thể trễ so với sự cố. Heartbeat dùng kiểm tra tại VM mỗi phút. Không có target scrape trực tiếp Runner trong danh sách target nghiệm thu. Kiểm PostgreSQL bằng pg_isready, đường /api/events và tuổi backup. Không tương đương giám sát query, lock hoặc replication. Theo dõi đĩa root/data và hạn certificate. Healthchecks.io nhận ping có điều kiện từ VM và sau backup trên WSL, gửi email khi mất và khi phục hồi. Không suy ra email từ một alert Prometheus. Retention Prometheus giới hạn 3 ngày và 1 GB theo profile.

## Backup và phục hồi

```mermaid
flowchart TD
  W[WSL timer] -->|SSH yêu cầu| G[GitLab backup và cấu hình]
  W -->|SSH yêu cầu| P[pg_dump custom]
  G --> E[age trên VM nguồn]
  P --> E
  E -->|luồng mã hóa| D[Ổ D • manifest và bản mã]
  T[State local] --> L[age trên WSL] --> D
  D --> V[Kiểm SHA-256 với receipt local]
  K[Khóa phục hồi ngoài VM] --> R[Giải mã trên WSL]
  V --> R
  R --> X[Docker cô lập]
  X --> C[Readiness • HEAD • artifact • Registry • DB]
```

GitLab backup gồm tar, gitlab.rb và gitlab-secrets.json mã hóa riêng. Không thay backup CA hoặc cấu hình máy quản trị. Bản tar native có thể còn trên VM. pg_dump chỉ chứa database ứng dụng, không bao gồm mọi role hệ thống. Script chọn giữ bản gần nhất theo 7 ngày và 4 tuần UTC có bản sao, trả ứng viên review_only, không tự xóa. SHA-256 và receipt giúp phát hiện sai khác, không chống kẻ thay cả hai. Laptop là một failure domain khác VM, không phải lưu trữ bất biến. Phân biệt audit archive, restore cô lập và phục hồi toàn site trong [báo cáo](portfolio.md).

## Phát hành và phục hồi

```mermaid
flowchart TD
  A[A ổn định] --> C[Chụp revision • hai digest • version • checksum DB]
  C --> B[Rollout B đã qua Staging]
  B -->|Không Ready| H[Helm rollback-on-failure]
  B -->|Ready| S[Smoke HTTPS]
  S -->|Đạt| F[Giữ B]
  S -->|Lỗi| D{Có revision trước và không drift?}
  D -->|Có| R[Helm rollback về A]
  D -->|Không| X[Dừng và điều tra]
  H --> V[Kiểm lại A và dữ liệu]
  R --> V
  V -->|Đạt| J[Job vẫn failed]
  V -->|Sai| X
```

Quy trình trên áp dụng khi đã có A. Lần đầu không có revision để quay lại. Khi smoke lỗi, ci/rollout.sh kiểm revision và image trước khi tự khôi phục. Sau lỗi readiness, người vận hành xác minh độc lập vì shell dừng ở helm upgrade. Không tự rollback schema. Migration 002 được ghi skipped để phiên bản cũ không chèn dữ liệu mẫu.

### Ngân sách Grafana sau nghiệm thu

Profile vận hành OpenStack dùng request 50m CPU, 256 MiB RAM và limit
512 MiB. Mặc định role AWS không đổi. resource_budget.json là đề xuất offline
đã đóng băng, không dùng con số 256 MiB của file đó làm limit live.
Ansible kiểm 1.024 MiB hệ thống + 512 MiB PostgreSQL + 1.280 MiB workload
+ 384 MiB Prometheus + 512 MiB Grafana = 3.712 MiB, dưới trần 3.800 MiB.
Đây là ngân sách thiết kế, không bảo đảm mọi container cùng dùng limit mà
node không bị pressure. K3s single node, không có swap.

Grafana dùng Recreate và SQLite trong lớp ghi container. ConfigMap cấp lại
dashboard và datasource, Secret cung cấp mật khẩu admin ban đầu. Người dùng,
phiên và thay đổi trong UI không tự bền qua thay Pod. Không có PVC Grafana.

# Ma trận trách nhiệm

[Kiến trúc](architecture.md) · [Triển khai](deployment.md). G, R và K lần lượt là VM GitLab, Runner và K3s. W là máy quản trị. Cột quyền mô tả phạm vi cần bảo vệ, không khẳng định mỗi credential chỉ có quyền tối thiểu.

| Thành phần | Trách nhiệm | Nơi chạy | Đầu vào | Đầu ra | Phụ thuộc | Ranh giới | Khi lỗi |
|---|---|---|---|---|---|---|---|
| Nova / Neutron | Compute, định tuyến | Cloud trường | Quota, port, SG | VM và kết nối | Project, router | Ownership, ingress | Không quản trị hoặc kết nối được |
| Cinder | Lưu block | Cloud | Volume, attachment | Đĩa boot và data | AZ, quota | Serial, UUID | Dừng dịch vụ thiếu mount |
| Terraform | So sánh trạng thái | W | HCL, API, state | Plan, mapping | Provider | Tách state, prevent_destroy | Dừng adoption khi drift |
| Ansible | Cấu hình theo vai trò | W tới G/R/K | Inventory, vars | Cấu hình host | SSH, sudo | Scope host, no_log | Có thể còn thay đổi một phần |
| dnsmasq / resolved | Phân giải nội bộ | G/R/K | Bản ghi, upstream | Địa chỉ dịch vụ | Route, DNS | Listener cục bộ hoặc mạng riêng | Runner không tải dependency |
| CA nội bộ | Ký leaf | W | CSR, SAN | Chuỗi tin cậy | Key ngoài VM | Chỉ phát public root | TLS hoặc pull thất bại |
| GitLab CE | Git, MR, job, artifact | G | Commit, pipeline | Job, metadata | Gitaly, DB GitLab | Project private, protected main | Dừng CI và truy cập source |
| Registry | Lưu manifest và blob | G | Image đã quét | Digest, layer | GitLab auth, disk | Quyền push khác pull | Pod mới có thể không khởi động |
| build-mr | Test, scan, publish MR | R Docker | Code và tar MR | Report, digest MR | GitLab, Registry | Không deploy | MR không đủ gate |
| image-mr | Build MR | R Docker | Dockerfile MR | Tar MR | BuildKit | Không dùng credential deploy | Mất đầu vào scan |
| build-protected | Test, scan, publish main | R Docker | Protected ref | Digest release | Artifact | Protected runner | Staging bị chặn |
| image-protected | Build main | R Docker | Source main | Hai tar | BuildKit | Protected runner | Không phát hành |
| Rootless BuildKit | Đóng gói component | R trong job | Source, base image | Tar | DNS, mirror | Không privileged hay Docker socket | Build lỗi |
| Gitleaks / pytest | Kiểm secret và hành vi | R | Git, test DB | Kết quả gate | Checkout, PostgreSQL test | Không dùng DB thật | Chặn build |
| Trivy / Crane | Scan rồi publish | R, job riêng | Tar, checksum | Reference theo digest | DB CVE, Registry | Token CI | Không có manifest hợp lệ |
| review | Deploy và dọn MR | K review-runner | Digest MR | Release tạm | API, Helm | review | Mất preview hoặc sót PVC |
| staging | Tự động triển khai | K staging-runner | Digest main | validated-release.txt | HTTPS, smoke | staging protected | Không promote |
| production | Phát hành, phục hồi | K production-runner | Manifest, quyết định thủ công | Revision | Git HEAD, CA, DB | production protected | Cần đối chiếu release đã chạy |
| K3s / kubelet | Điều phối và pull | K | PodSpec | Pod Ready | API, containerd | RBAC, Pod Security | Lỗi node ảnh hưởng mọi môi trường |
| Helm | Quản lý revision | Job deploy | Chart, values | Resource namespaced | K3s | ServiceAccount của job | Deployment có thể dở dang |
| Traefik / CoreDNS | Ingress và DNS cluster | K | Host, tên Service | Route và địa chỉ | TLS, endpoints | Chỉ route frontend | HTTP lỗi dù Pod còn chạy |
| Frontend | UI và reverse proxy | K | Request | HTML, JSON | Backend Service | Không truy cập DB | Mất UI hoặc lỗi proxy |
| Backend | API và nghiệp vụ | K | Event, đăng ký | Dữ liệu JSON | Schema, pool | Secret theo môi trường | Readiness hoặc giao dịch lỗi |
| Migration | Áp SQL trước phục vụ | K init container | SQL, ledger | Schema, cờ skipped | DB | Không tự hạ schema | Pod không Ready |
| DB test | Lưu dữ liệu riêng theo release | K StatefulSet | SQL test | Event, đăng ký | PVC | Review hoặc Staging | Smoke test lỗi |
| DB Production | Giao dịch thật | K ngoài cluster | SQL ứng dụng | Dữ liệu bền | Mount, lọc host | Không cấp quyền Review | API nghiệp vụ gián đoạn |
| Self-check | Kiểm dịch vụ thực | G/R/K | Timer, endpoint | Metrics, ping | DNS, TLS | URL riêng từng check | Ping hết hạn |
| Prometheus | Scrape, đánh giá rule | K monitoring | Metrics | Chuỗi thời gian, alert | Discovery | Chỉ đọc Pod trong namespace đích | Mất quan sát |
| Grafana | Hiển thị dashboard | K monitoring | PromQL | Panel | Prometheus | Login, HTTPS | Mất giao diện |
| Healthchecks.io | Phát hiện mất ping | Ngoài lab | Ping hợp lệ | Email DOWN/UP | Internet, integration | URL là secret | Không có cảnh báo ngoài |
| Pull backup | Thu bản mã | W | SSH stream, public recipient | Archive age, receipt | Ổ D, WSL | Key giải mã ở ngoài VM | Tăng khoảng mất dữ liệu |
| Restore | Thử phục hồi | W Docker | Bản mã, key qua operator | Kết quả xác minh | Đúng version, RAM | Cô lập với dịch vụ thật | Chưa chứng minh recovery |

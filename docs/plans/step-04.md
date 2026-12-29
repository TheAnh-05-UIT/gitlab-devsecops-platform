# Kế hoạch bước 4: pipeline tới staging

App ở `~/event-registration`, project `platform/event-registration` trên GitLab.

- Backend Flask, frontend tĩnh qua nginx, PostgreSQL 17 trong K3s cho staging.
- Migration chạy ở initContainer, có khóa, chỉ thêm chứ không xóa.
- Stage: Gitleaks, Unit Test (với PostgreSQL thật), Build ra file, Trivy, Publish,
  Staging, smoke test. Build chỉ ghi file `.tar`; job publish mới đẩy lên Registry, nên
  image chưa qua Trivy không bao giờ tới Registry.
- Trivy chặn HIGH và CRITICAL đã có bản vá.
- Image của MR ở `mr-<số MR>/` (GitLab chỉ nhận hai cấp dưới project); đường dẫn chính chỉ maintainer được đẩy.
- Deploy bằng digest lấy từ job publish của chính pipeline đó.
- Helm 4 với `--rollback-on-failure`.

| Công cụ | Phiên bản ghim |
|---|---|
| Gitleaks | v8.30.1 |
| BuildKit rootless | v0.35.2 |
| Trivy | 0.77.0 |
| crane | v0.22.1 |
| kubectl, Helm | alpine/k8s:1.37.4 (Helm 4.3.3) |

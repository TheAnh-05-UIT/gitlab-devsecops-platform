# BƯỚC 1: HẠ TẦNG
 
Dựng bước hạ tầng cho dự án "gitlab-devsecops-platform" trong thư mục hiện tại.
Kiến trúc đã chốt, không thiết kế lại. Nếu thấy vấn đề, ghi ra và hỏi tôi.
 
## Bối cảnh (ghi vào CLAUDE.md)
 
- Nền tảng DevSecOps tự dựng: GitLab CE và Registry nằm ngoài K3s.
- Ba VM: gitlab, build-runner (không tin cậy), k3s-1 (một node). Sau này thành 5 VM.
- Build Runner: Gitleaks, Unit Test, Docker Build, Trivy, đạt mới publish image.
- Review Runner và Deploy Runner chạy trong K3s, tách quyền theo namespace.
  Production duyệt tay, chỉ dùng image từ nhánh được bảo vệ, theo digest.
- PostgreSQL production cài thẳng trên k3s-1, đĩa riêng, sau này chuyển sang VM riêng.
- Repo này ở GitHub. Repo app event-registration sẽ ở GitLab tự dựng.
- Thứ tự: hạ tầng, GitLab, K3s và runner, pipeline tới staging, production và
  rollback, giám sát, khôi phục, review app.
 
## Phạm vi
 
Chỉ gồm: Terraform (mạng, security group, 3 VM, đĩa, DNS riêng), CA nội bộ và
Ansible baseline. KHÔNG cài GitLab, Docker, K3s, runner hay PostgreSQL. Không tạo
role hoặc thư mục rỗng cho các bước sau.
 
## Môi trường
 
- WSL Ubuntu, AWS Academy Learner Lab, us-east-1, credentials tạm có session token.
- Không tạo IAM user, role, policy. Không gắn instance profile cho VM nào.
- Biến: aws_profile, region, az, instance type, admin_cidr, project_name, đường dẫn
  SSH public key.
- Không đọc ~/.aws, terraform.tfvars hay file state.
 
## Phần 0: kiểm tra trước, chỉ đọc
 
Kiểm tra: aws sts get-caller-identity; phiên bản terraform (>= 1.10), ansible,
ansible-lint, gitleaks, pre-commit; m5.large, t3.medium, t3.large có trong AZ đã
chọn; quyền đọc Route 53; IP public hiện tại của tôi. Công cụ nào thiếu thì đưa
lệnh cài để tôi tự chạy.
 
Báo kết quả, trình bày kế hoạch file, rồi CHỜ TÔI ĐỒNG Ý mới viết code.
 
## Terraform
 
- terraform/bootstrap: S3 bucket chứa state, bật versioning, mã hóa, chặn public.
  Bucket này không bị xóa bởi make destroy.
- terraform/envs/lab dùng backend S3 với use_lockfile = true.
- terraform/modules: network, security, vm, dns.
- VPC 10.20.0.0/16, một AZ, Internet Gateway, không có NAT Gateway.
  Subnet public: gitlab 10.20.10.0/24, build 10.20.20.0/24, k3s 10.20.30.0/24.
- VM Ubuntu 24.04 LTS amd64 của Canonical, IP riêng cố định:
 
| VM | Loại | IP riêng | Đĩa gốc | Đĩa dữ liệu |
|---|---|---|---|---|
| gitlab | m5.large | 10.20.10.10 | 30 GB | 50 GB |
| build-runner | t3.medium | 10.20.20.10 | 50 GB | không |
| k3s-1 | t3.large | 10.20.30.10 | 50 GB | 20 GB |
 
- Elastic IP cho gitlab và k3s-1. build-runner dùng IP public tự cấp.
- Đĩa gp3, mã hóa. Đĩa dữ liệu là aws_ebs_volume riêng.
- Bắt buộc IMDSv2, http_put_response_hop_limit = 1.
- AMI mới không được làm VM bị tạo lại ngoài ý muốn.
- Tag: Project, Environment, Role, ManagedBy.
 
### Inbound (ngoài danh sách này không mở gì)
 
- Cả 3 VM: 22/tcp từ admin_cidr.
- gitlab: 443/tcp từ admin_cidr, sg-build, sg-k3s.
- k3s-1: 443/tcp và 6443/tcp từ admin_cidr.
- Rule nội bộ tham chiếu security group, không dùng CIDR.
- admin_cidr không có mặc định; validation từ chối 0.0.0.0/0.
 
### Outbound
 
Cả 3 VM chỉ được ra 80/tcp và 443/tcp.
 
### DNS
 
Route 53 private zone devsecops.internal gắn với VPC:
gitlab và registry trỏ về 10.20.10.10; *.apps trỏ về 10.20.30.10.
Có biến enable_private_dns. Nếu lab không cho dùng Route 53 thì dừng và báo tôi.
 
## CA nội bộ
 
- scripts/create-ca.sh tạo root CA vào ~/.config/gitlab-devsecops-platform/ca/,
  quyền 0600, khóa riêng có mật khẩu do tôi nhập. Đã có CA thì không ghi đè.
- Tôi tự chạy script này. Chỉ root certificate được đưa lên VM. Khóa riêng không
  vào repo, state, VM hay log.
- Chưa cấp chứng chỉ cho GitLab hoặc Registry ở bước này.
- docs/tls.md: cách tin CA trên Windows và WSL; dòng cần thêm vào file hosts; danh
  sách nơi phải tin CA ở bước runner và K3s.
 
## Ansible
 
- Script sinh inventory từ terraform output, không commit inventory sinh ra.
- role common: hostname, timezone Asia/Ho_Chi_Minh, chrony, gói cơ bản,
  unattended-upgrades, SSH chỉ dùng key và cấm root đăng nhập.
- role data_disk: tìm đĩa theo EBS volume ID, không giả định tên /dev/nvme1n1.
  Chỉ format khi đĩa chưa có filesystem. Mount bằng UUID:
  gitlab vào /var/opt/gitlab, k3s-1 vào /var/lib/postgresql.
- role internal_ca: cài root certificate vào kho tin cậy của cả 3 VM.
- Không bật ufw; security group là lớp lọc cổng.
 
## Quy tắc
 
- Không commit secret, state, tfvars thật hay private key. Có .gitignore và
  terraform.tfvars.example.
- Cài pre-commit với Gitleaks trước commit đầu tiên.
- Không tự chạy terraform apply hoặc destroy. Tôi tự chạy ở terminal khác.
- Hỏi tôi trước khi push lên GitHub.
- Commit nhỏ theo từng phần, message dạng Conventional Commits.
- Makefile: bootstrap, plan, apply, inventory, configure, verify, stop, start,
  destroy.
- docs/network.md ghi bảng cổng và lý do.
 
## Nghiệm thu (make verify in PASS hoặc FAIL từng mục)
 
1. terraform fmt -check, validate, ansible-lint đạt.
2. terraform plan sau apply báo không có thay đổi.
3. Chạy playbook lần hai: changed=0.
4. Cả 3 VM phân giải đúng gitlab, registry và test.apps.devsecops.internal.
5. Từ build-runner và k3s-1 tới 10.20.10.10:443: "connection refused" là đạt
   (rule đã mở, chưa có dịch vụ), timeout là không đạt.
6. Từ build-runner tới 10.20.30.10 cổng 22, 443, 6443: phải timeout.
7. Từ gitlab tới 10.20.30.10 cổng 6443: phải timeout.
8. Cả 3 VM ra được internet qua HTTPS.
9. Root certificate có trong kho tin cậy của cả 3 VM.
10. Gitleaks quét toàn bộ lịch sử commit: không có phát hiện.
 
Tôi kiểm tay, ghi kết quả vào docs/evidence/step-01.md:
 
11. Reboot từng VM: đĩa dữ liệu tự mount lại, IP riêng không đổi.
12. Destroy rồi apply và configure lại: make verify đạt toàn bộ, có ghi thời gian.
 
Viết xong, báo: mục nào đã kiểm được tại máy, lệnh tôi cần chạy theo thứ tự, việc
phải làm tay và chi phí ước tính.

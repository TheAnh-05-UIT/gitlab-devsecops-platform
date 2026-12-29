# gitlab-devsecops-platform

Nền tảng DevSecOps tự dựng trên AWS Academy Learner Lab. Kiến trúc đã chốt:
không thiết kế lại. Thấy vấn đề thì ghi ra và hỏi.

## Kiến trúc

- GitLab CE và Registry nằm ngoài K3s.
- Ba VM, sau này thành 5:

| VM | IP riêng | Vai trò |
|---|---|---|
| gitlab | 10.20.10.10 | GitLab CE, Registry |
| build-runner | 10.20.20.10 | Chạy job build, KHÔNG tin cậy |
| k3s-1 | 10.20.30.10 | K3s một node, PostgreSQL production |

- Build Runner: Gitleaks, Unit Test, Docker Build, Trivy. Đạt hết mới publish image.
- Review Runner và Deploy Runner chạy trong K3s, tách quyền theo namespace.
- Production duyệt tay, chỉ dùng image từ nhánh được bảo vệ, theo digest.
- PostgreSQL production cài thẳng trên k3s-1, đĩa riêng, sau này chuyển sang VM riêng.
- Repo này ở GitHub. Repo app event-registration sẽ ở GitLab tự dựng.

## Lộ trình

1. Hạ tầng (đang làm, đề bài: docs/prompts/step-01.md)
2. GitLab
3. K3s và runner
4. Pipeline tới staging
5. Production và rollback
6. Giám sát
7. Khôi phục
8. Review app

Chỉ làm bước hiện tại. Không tạo role hay thư mục rỗng cho bước sau.

## Môi trường

- WSL Ubuntu, us-east-1, credentials tạm có session token, hết hạn theo phiên lab.
- Không tạo IAM user, role, policy. Không gắn instance profile cho VM.
- Lab không cho tạo Route 53 zone. `enable_private_dns = false`, phân giải
  devsecops.internal bằng dnsmasq trên từng VM (role `internal_dns`).
- Hạn mức 5 Elastic IP và 5 VPC, dùng chung với dự án khác. Không đụng tài
  nguyên không có tag Project của repo này.

## Không được làm

- Không chạy: terraform apply, terraform destroy, make bootstrap, apply, start,
  stop, destroy. Người dùng tự chạy ở terminal khác.
- Không đọc: ~/.aws, terraform.tfvars, file state,
  ~/.config/gitlab-devsecops-platform/ca.
- Không commit secret, state, tfvars thật, private key, inventory sinh ra.
- Không push khi chưa hỏi.
- Không mở cổng ngoài bảng trong docs/network.md. Không bật ufw.

## Quy ước

- Commit nhỏ, Conventional Commits. pre-commit có Gitleaks, không dùng --no-verify.
- Rule nội bộ tham chiếu security group, không dùng CIDR.
- IP và tên miền chỉ khai báo ở Terraform. Ansible lấy qua inventory sinh ra.
- Playbook phải idempotent: chạy lần hai changed=0.
- Tài liệu viết tiếng Việt. Tên biến, tên resource và commit viết tiếng Anh.

## Lệnh

- Kiểm tại máy: `terraform fmt -check -recursive`, `terraform validate`,
  `ansible-lint`, `gitleaks git`
- ansible-lint cài riêng bằng pipx nên cần `ANSIBLE_COLLECTIONS_PATH`: xem hàm
  `lint` trong `scripts/verify.sh`
- `make plan`: xem thay đổi
- `make inventory`, `make configure`: sinh inventory, chạy Ansible
- `make verify`: nghiệm thu, in PASS hoặc FAIL từng mục

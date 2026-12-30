# gitlab-devsecops-platform

Nền tảng DevSecOps tự dựng trên AWS Academy Learner Lab. Kiến trúc đã chốt:
không thiết kế lại. Thấy vấn đề thì ghi ra và hỏi.

## Kiến trúc

- GitLab CE và Registry nằm ngoài K3s.
- Bốn VM, ba máy đang chạy. Lộ trình có thể thêm node K3s và VM PostgreSQL riêng:

| VM | IP riêng | Vai trò |
|---|---|---|
| gitlab-2 | 10.20.10.20 | GitLab CE, Registry. Máy đang phục vụ |
| gitlab | 10.20.10.10 | Máy cũ, đã tắt từ bước 7, giữ lại. Không bật, không xóa |
| build-runner | 10.20.20.10 | Chạy job build, KHÔNG tin cậy |
| k3s-1 | 10.20.30.10 | K3s một node, PostgreSQL production |

- Build Runner: Gitleaks, Unit Test, Docker Build, Trivy. Đạt hết mới publish image.
- Review Runner và Deploy Runner chạy trong K3s, tách quyền theo namespace.
- Production duyệt tay, chỉ dùng image từ nhánh được bảo vệ, theo digest.
- PostgreSQL production cài thẳng trên k3s-1, đĩa riêng, sau này chuyển sang VM riêng.
- Repo này ở GitHub. Repo app là `platform/event-registration` trên GitLab tự dựng,
  bản làm việc ở `~/event-registration`.

## Lộ trình

1. Hạ tầng
2. GitLab
3. K3s và runner
4. Pipeline tới staging
5. Production và rollback
6. Giám sát
7. Khôi phục
8. Review app

Đề bài và điều kiện "Xong khi": docs/prompts/run-all.md (bước 1 thêm
docs/prompts/step-01.md). Tóm tắt: docs/roadmap.md. Đang ở đâu: docs/status.md.

Làm lần lượt từng bước. Không tạo role hay thư mục rỗng cho bước sau.

Bắt đầu phiên mới: đọc file này, run-all.md và status.md, kiểm hiện trạng thật
rồi làm tiếp từ chỗ dở.

## Môi trường

- WSL Ubuntu, us-east-1, credentials tạm có session token, hết hạn theo phiên lab.
- Không tạo IAM user, role, policy. Chỉ VM GitLab được gắn LabInstanceProfile (từ
  bước 2, để backup ra S3).
- Lab không cho tạo Route 53 zone. `enable_private_dns = false`, phân giải
  devsecops.internal bằng dnsmasq trên từng VM (role `internal_dns`).
- SCP cấm đọc và ghi S3 Object Lock, nên không dùng resource hay data source
  `aws_s3_bucket` của Terraform. Mọi bucket tạo bằng scripts/ensure-bucket.sh. Chi
  tiết: docs/aws-limits.md.
- Hạn mức 5 Elastic IP và 5 VPC, dùng chung với dự án khác. Không đụng tài
  nguyên không có tag Project của repo này.

## Quyền

Chế độ chạy liên tục theo docs/prompts/run-all.md, bắt đầu khi người dùng nhắn
"BẮT ĐẦU". Khi đó không dừng hỏi: chọn phương án an toàn hơn, ghi quyết định vào
docs/status.md rồi làm tiếp.

Được tự làm, chỉ với tài nguyên có tag Project của repo này:

- make plan, apply, inventory, configure, verify, start, stop.
- SSH, reboot VM, dừng và bật dịch vụ để test.
- Cấu hình GitLab, K3s, runner; tạo dữ liệu, user, project, MR để test.
- Push nhánh main lên GitHub private, sau khi Gitleaks đạt.

Không được, trong mọi trường hợp:

- terraform destroy, make destroy; xóa VM, đĩa, bucket, backup.
- Gọi terraform apply trực tiếp, hoặc lách luật deny trong .claude/settings.json.
  `make apply` tự dừng nếu plan có xóa hoặc thay thế: tìm nguyên nhân, không sửa
  scripts/check-plan.sh để đi qua.
- make bootstrap, scripts/create-ca.sh, scripts/issue-cert.sh: người dùng tự chạy.
- Mở cổng ngoài bảng trong docs/network.md, nới admin_cidr, bật ufw, tạo IAM, đưa
  repo lên public, force push.
- Đọc hoặc in secret: ~/.aws, terraform.tfvars, file state, mọi thứ trong
  ~/.config/gitlab-devsecops-platform. Script tự nạp qua scripts/lib/secrets.sh,
  không in ra log. Task Ansible chạm vào secret phải có no_log.
- Đọc hoặc xóa terraform/bootstrap/terraform.tfstate: state cũ của người dùng.
- Commit secret, state, tfvars thật, private key, inventory sinh ra.
- Đụng tài nguyên của dự án khác.
- Bỏ test, nới điều kiện nghiệm thu, hoặc ghi số liệu không đo thật.

Việc cần quyền bị cấm: ghi là CHỜ trong docs/status.md, không lách.

## Quy ước

- Commit nhỏ, Conventional Commits. pre-commit có Gitleaks, không dùng --no-verify.
- Rule nội bộ tham chiếu security group, không dùng CIDR.
- IP và tên miền chỉ khai báo ở Terraform. Ansible lấy qua inventory sinh ra.
- Backup mã hóa bằng khóa công khai age; VM không giữ khóa giải mã. Điều kiện của
  backup database: docs/backup.md.
- Playbook phải idempotent: chạy lần hai changed=0.
- Tài liệu viết tiếng Việt. Tên biến, tên resource và commit viết tiếng Anh.

## Lệnh

- Kiểm tại máy: `terraform fmt -check -recursive`, `terraform validate`,
  `ansible-lint`, `gitleaks git`
- ansible-lint cài riêng bằng pipx nên cần `ANSIBLE_COLLECTIONS_PATH`: xem hàm
  `lint` trong `scripts/verify.sh`
- `make plan`: xem thay đổi. `make apply`: plan ra file, chặn xóa và thay thế, rồi
  apply đúng file đó, không hỏi
- `scripts/tests/`: test cho script, chạy trong `make verify`
- `scripts/check-secrets.sh`: kiểm secret đã điền chưa mà không in ra
- `make inventory`, `make configure`: sinh inventory, chạy Ansible
- `make verify`: nghiệm thu, in PASS, FAIL hoặc CHỜ từng mục
- Trong script, "gitlab" là máy GitLab đang phục vụ (`active_gitlab` trong
  `terraform/envs/lab/main.tf`); "vm:gitlab" là đúng VM tên đó. Khôi phục: docs/restore.md

# Triển khai và tiếp quản OpenStack

[Kiến trúc](architecture.md) · [Runbook chi tiết](operations.md) · [Sự cố](troubleshooting.md)

[Hướng dẫn cài dependency và kiểm thử](../testing.md)

Mốc đã thử là tiếp quản ba VM đã có. Chưa thử dựng lại toàn site từ trắng. Đặt hai checkout cạnh nhau với tên gitlab-devsecops-platform và event-registration. Kiểm tra offline bằng make -f Makefile.openstack check và make -f Makefile.openstack regression từ thư mục platform, không cần OpenRC. Dùng Python 3.11+, age, Bubblewrap và user namespaces trên Linux. Cài PyYAML và Jinja2 cho cả /usr/bin/python3 trong sandbox.

## Chuyển cấu hình ví dụ sang môi trường riêng

Chỉ làm trên bản triển khai private. Không dùng các giá trị mẫu để cấp phát. Kiểm tra độc lập các thông tin sau trước khi chấp nhận mapping.

| Nguồn | Nội dung phải đối chiếu |
|---|---|
| [topology.json](topology.json) | Project, UUID Nova, type SSD, AZ, quota, IP, SG và hostname với Horizon và API |
| [adoption.tf.example](../../terraform/envs/openstack/adoption.tf.example) | UUID network, port, boot volume và fixed address từ discovery |
| [targets.tf](../../terraform/envs/openstack/storage/targets.tf) | Project và hai server nhận volume. Sau review cập nhật SHA-256 của các file đã duyệt trong INPUTS của plan_storage.py và fixture mock tương ứng |
| [storage-targets.yml.example](../../ansible/openstack/storage-targets.yml.example) | Ba boot UUID bị cấm, hai data UUID có tiền tố VirtIO riêng, server, size và mountpoint. Kiểm tra chéo với reviewed_data_volumes |
| DNS và mạng | Đồng bộ miền devsecops.example ở hai repo, SAN, CA, ingress và CIDR trong pod-egress.service. Không đổi địa chỉ resource Terraform |

Chạy python3 -B scripts/openstack/verify_provider.py từ root trước discovery. Hồ sơ nằm trong .git/openstack của clone riêng, thư mục 0700, file 0600. Không dùng linked worktree. Script ghi provider.json bằng thao tác thay thế nguyên tử sau validate. Các thao tác ghi Terraform dùng khóa độc quyền và kiểm tra lại bằng chứng.

Tạo approval.json ở đó, bắt đầu bằng object rỗng. Chỉ thêm từng nhóm field sau khi review. SHA-256 gồm 64 ký tự hex thường. Tính bằng sha256sum trên file đã kiểm, không copy từ nguồn chưa xác minh.

1. Sau discovery thêm discovery (tên thư mục discovery-…) và discovery_sha256 của report.json. Đối chiếu hosts.json và mapping.json. Import cần phê duyệt riêng.
2. Sau adoption no-op thêm adoption (tên file evidence-…json) và adoption_sha256. Kiểm định danh state, quota và plan trước khi yêu cầu cấp volume.
3. Sau review saved plan thêm review (tên thư mục review-…), plan_sha256 và summary_sha256. Chỉ sau phê duyệt ghi approved_plan bằng đúng digest plan. Bất kỳ drift nào đều phải dừng và review lại. Hồ sơ local không thay thế kiểm soát quyền của operator.


## Chuẩn bị

- Máy quản trị WSL có Git, Bash, SSH, Python 3.11+, PyYAML, Jinja2, Bubblewrap cho test sandbox, OpenStackClient và openstacksdk cùng môi trường Python, jq, OpenSSL, age, Docker local, systemd user timer. Cần đường đến mạng trường, SSH key, host fingerprint tin cậy và console dự phòng.
- Terraform yêu cầu 1.10 trở lên, provider OpenStack dòng 3.x, đã dùng 3.6.0. Máy review có Terraform 1.17.2, Ansible Core 2.22.0 và Helm 4.3.2. Dùng collection trong [requirements](../../ansible/requirements.yml). Kiểm tra ShellCheck, Ansible Lint, Gitleaks, Python dependencies trước khi chạy gate.
- VM Ubuntu 24.04. Cấu hình tham chiếu GitLab CE 19.6.4-ce.0, K3s v1.37.4+k3s1, PostgreSQL 17, Prometheus v3.17.0, Grafana 13.4.1. Pipeline dùng Python 3.14.11, PostgreSQL test 17.12, BuildKit v0.35.2-rootless, Trivy 0.77.0, Crane v0.22.1. Xác nhận lại pin trong role và Dockerfile của ref triển khai trước nâng cấp.
- Đặt hai checkout riêng cạnh nhau. Lấy source từ remote đã xác minh. Kiểm tra SHA bằng git rev-parse HEAD. Không giả định nhánh local là protected main. Chọn Makefile.openstack và inventory OpenStack tường minh, không dùng make verify legacy.

## Chọn đường đi

**Project mới.** Chuẩn bị thủ công ba VM và tài nguyên mạng theo [bảng sizing](architecture.md), xác nhận quota, boot-from-volume, quyền SSH, SG, router và Floating IP. Không dùng nguyên UUID lab. Đối chiếu topology.json, ownership.tf, discovery.tf, adoption.tf.example, storage, inventory, các guard Python, tên miền, CA và đích backup. Nếu guard ràng buộc project cũ, dừng để review cấu hình và fixture. Không thay UUID trong state. Đây là phần chưa được thử clean rebuild.

**Tiếp quản lab.** Tìm state hiện tại và receipt backup trước khi làm gì khác. Kiểm tra đúng owner, UUID và port, không dựa vào tên hiển thị. Không import lại VM đã quản lý. Không dùng plan hoặc đường dẫn review lịch sử để apply.

## 1. Xác thực và kiểm tra offline

Dùng OpenRC tải từ Horizon đúng project. Đọc và tin cậy nội dung script trước khi source trong terminal riêng. Không bật shell trace. Không đưa thông tin nhạy cảm vào lịch sử lệnh. So khớp ID project ngoài log, không dùng token issue để kiểm tra.

```bash
umask 077
source "${OPENRC_FILE:?Đặt đường dẫn OpenRC ngoài Git}"
test "$(openstack project show "$PROJECT_ID" -f value -c id)" = "$PROJECT_ID"
terraform -chdir=terraform/envs/openstack init -backend=false -input=false -lockfile=readonly
terraform -chdir=terraform/envs/openstack validate
make -f Makefile.openstack check
```

PROJECT_ID phải lấy từ hồ sơ sở hữu đã xác nhận. Chỉ dùng init trên checkout kiểm tra có lockfile đúng nền tảng. Nếu thiếu provider hoặc lockfile, kiểm nguồn và checksum trước khi tiếp tục. Validate không chứng minh cloud khớp HCL.

## 2. Discovery, state và ổ đĩa

Chạy scripts/openstack/discover_project.py bằng Python có SDK trong terminal xác thực sau khi duyệt quyền đọc. Kiểm tra quota Nova, Cinder, volume type, attachment, subnet, SG thực gắn trên từng port, SSH, DNS, thời gian và dung lượng. Chỉ dùng báo cáo đã lọc đúng schema của [inventory](../../ansible/inventories/openstack/README.md). Không chuyển raw API vào Git.

```bash
python3 -B scripts/openstack/preflight.py inventory --project "$PROJECT_ID" < "$SANITIZED_REPORT" > "$REVIEW_INVENTORY"
```

Dùng đường dẫn output mới ngoài Git, kiểm ba alias, IP, SSH key path và deployment_profile. Đối chiếu với hosts.json từ discovery trước khi lưu vào ansible/inventories/openstack/hosts.json với mode 0600.

- Adoption chỉ sau phê duyệt import riêng, qua adopt_servers.py với --import-verified. Nếu có state dùng --resume-plan theo runbook. Đích là đúng ba UUID, prevent_destroy và 0 add/change/destroy. Nếu khác, dừng. Không apply để che drift.
- Storage dùng plan_storage.py, review saved plan, summary và SHA-256. Kiểm lại quota còn ít nhất 10 GiB sau hai ổ, đúng type và AZ. Chỉ lần cấp đầu mới cho hai create volume và hai attachment. apply_storage.py --check-local kiểm đầu vào, --apply-approved chỉ dành cho plan đã duyệt đúng checksum. Không tái sử dụng approval. Sau cấp yêu cầu plan no-op, SSH và filesystem đúng.
- Xác minh VirtIO serial, UUID Cinder, boot source, dung lượng và signature. Chỉ dùng storage.yml sau phê duyệt đúng thiết bị trống. Nếu đã có dữ liệu, không format. Xác minh findmnt, UUID trong fstab, chạy lại cùng scope yêu cầu changed=0.
- State adoption và storage ở workspace riêng dưới .git/openstack. Không dựa vào Git để phục hồi thư mục này. Cấu hình recipient rồi chạy backup-state.sh theo runbook trước thay đổi.

## 3. OS và dịch vụ

Giữ vars phê duyệt ngoài Git. Đọc assert đầu từng play, chỉ xác nhận các điều kiện đã kiểm như storage, backup, resolver, swap và isolation. Không gom mọi cờ thành true. Ví dụ sau chỉ kiểm syntax.

```bash
cd ansible
ansible-playbook -i inventories/openstack/hosts.json openstack/site.yml --syntax-check
ansible-playbook -i inventories/openstack/hosts.json openstack/integrations.yml --syntax-check
```

Khi được phép dùng cùng inventory, thay --syntax-check bằng --limit, tag tương ứng và -e "@$APPROVED_VARS" chỉ tới file kiểm riêng. Đọc --list-tasks trước. Tag always vẫn có hiệu lực. Chạy lại cùng phạm vi kiểm idempotency.

| Thứ tự | Play hoặc công cụ | Điều kiện chuyển bước |
|---|---|---|
| 1 | site.yml, tất cả host, prepare | SSH mới qua key, sudo, DNS nội bộ và public, NTP, RAM, mount. Không thay netplan hoặc reboot tùy tiện |
| 2 | issue-cert.sh với DEVSECOPS_PROFILE=openstack và --shared-ca nếu cần cấp lần đầu, site.yml tag trust | Kiểm fingerprint, SAN và chain. Chỉ phân phối public root và leaf cần cho dịch vụ tương ứng |
| 3 | site.yml giới hạn gitlab | Mount đúng, Puma Ready, HTTPS GitLab, /v2/ trả 401 khi ẩn danh |
| 4 | configure_registry.py | Xác minh project private, nhánh, deploy token pull và CI config path. Không chạy script setup AWS |
| 5 | Kiểm ingress rồi site.yml container_dns cho runner,k3s | Không công khai DNS hoặc 6443. Test từ container |
| 6 | register_runners.py build, integrations.yml giới hạn runner | Bốn registration, concurrency 1, RAM job 1024 MiB, Docker không privileged |
| 7 | site.yml giới hạn k3s, lần lượt cluster và database | Node Ready, DNS Pod, filter 5432, mount PostgreSQL, pg_isready |
| 8 | register_runners.py deploy, integrations.yml giới hạn k3s tag deploy_runners | Ba runner và ma trận deny chéo. Kiểm tra registry-pull từng môi trường |
| 9 | GitLab project và ứng dụng | Bảo vệ main, khóa runner, đặt ci/openstack.yml. Import main chỉ khi được duyệt, không mirror. MR trước, Staging rồi manual Production |
| 10 | integrations.yml tag observability trên k3s và exporters theo host | Hai target backend Production khi đã phát hành, rule, dashboard, self-check, heartbeat |

### Secret và backup

Profile WSL ở ~/.config/gitlab-devsecops-openstack, directory 0700, file secret 0600. Chuẩn bị generated.env, gitlab-tokens.env và secrets.env theo tên biến mà role và script profile yêu cầu. GITLAB_ADMIN_TOKEN chỉ dành cho thao tác quản trị cần quyền đó. Cấp token runner và pull riêng theo môi trường. Không đăng ký lại khi mất mapping. Kiểm chủ sở hữu và hạn token trong GitLab. Không dùng giá trị từ AWS. Giữ khóa age riêng, theo [quy trình tạo key và kiểm destination](operations.md). Chuẩn bị ổ D, WSL interop và Docker local trước thử restore.

Cấu hình sáu biến HEARTBEAT_URL_ với hậu tố GITLAB, RUNNER, STAGING, PRODUCTION, DB_BACKUP, GITLAB_BACKUP. Chỉ bật Production sau smoke. Cài cặp [user service và timer](../../scripts/openstack/systemd/) sau khi kiểm WorkingDirectory, PATH và quyền. Kiểm LastTriggerUSec, exit status và hai receipt mới, không suy từ trạng thái enabled.

## 4. Kiểm chứng chỉ đọc

Trên controller, đặt các biến host và CA theo môi trường tin cậy.

```bash
curl --cacert "$ROOT_CA" -fsS "https://$GITLAB_HOST/users/sign_in"
curl --cacert "$ROOT_CA" -sS -o /dev/null -w '%{http_code}\n' "https://$REGISTRY_HOST/v2/"
curl --cacert "$ROOT_CA" -fsS "https://$APP_HOST/api/version"
systemctl --user show openstack-backup.timer -p LastTriggerUSec -p NextElapseUSecRealtime
```

Trang đăng nhập kiểm tra HTTPS từ xa. Trên VM GitLab, kiểm tra thêm /-/readiness?all=1 qua loopback với đúng SNI như role self_check.

Trên K3s qua SSH đã xác minh host key, kiểm tra trong terminal riêng.

```bash
sudo k3s kubectl get nodes
sudo k3s kubectl -n production get deploy
sudo k3s kubectl -n production get pods -o custom-columns='IMAGE_ID:.status.containerStatuses[*].imageID'
sudo k3s kubectl -n monitoring get pods
sudo -u postgres pg_isready
findmnt /var/lib/postgresql
```

Đối chiếu digest với cả hai artifact, HEAD hiện tại và Registry. Xem [bảng sự cố](troubleshooting.md) khi sai. Không dùng curl -k hoặc retry Production để kiểm tra. Restore chỉ chạy trên máy cô lập. Script hiện tại gắn với backup và version lab cụ thể, cần review trước khi tái dùng.

### Bảo trì sau nghiệm thu

Xem [ngân sách Grafana live](architecture.md) và [quy trình rollout riêng](troubleshooting.md).
Không sửa fixture capacity để đồng bộ một override live. Mã fixture
ứng dụng phải đi cùng cấu hình service unit-test trong cùng ref. Dùng
PostgreSQL tạm trên mạng job cô lập, không truyền DATABASE_URL hoặc bất kỳ
biến PG* từ môi trường triển khai vào test. Xem README ứng dụng đã review.

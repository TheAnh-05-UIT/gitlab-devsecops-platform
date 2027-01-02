# Vận hành profile OpenStack

Xem [hướng dẫn triển khai](deployment.md) để chuẩn bị công cụ và kiểm tra offline. Những mục gắn với lần triển khai cụ thể chỉ dùng đối chiếu. Không chạy lại lệnh ghi lên hệ thống đã nghiệm thu.

## Trình tự sau phê duyệt

1. Duyệt riêng discovery chỉ đọc. Kiểm project ID, server list, flavor, AZ,
   port, subnet, network, router, FIP, SG và rule thực tế, quota Nova/Cinder,
   boot source và volume attachments. Chỉ dùng output đã lọc theo
   ansible/inventories/openstack/README.md. Đối chiếu SSH host keys đã biết,
   sudo, Ubuntu 24.04, ens3, gateway, netplan, dung lượng, swap, DNS và HTTPS.
   Không thay đổi mạng. Nếu là shared network khác owner, dừng và xác định
   ranh giới quản lý. Không import tài nguyên của trường.
2. Xác nhận provider, lock, mapping UUID và backend riêng. Backend local
   terraform/envs/openstack/openstack.tfstate chỉ dành cho một operator,
   cần quyền file riêng, ổ được bảo vệ và quy trình sao lưu ngoài máy trước
   import. Không dùng thư mục lab hay state AWS. Kiểm tra resource block của profile adoption.
   Duyệt cấu hình khớp từng resource, protection và import riêng từng UUID.
   Đối chiếu UUID sau import. Lọc summary plan không chứa before/after/state,
   truyền qua stdin cho python3 -B scripts/openstack/preflight.py plan.
   Chỉ nhận plan hoàn chỉnh no-op đủ ba managed servers. Guard không thay thế
   kiểm owner, địa chỉ và UUID. Dừng nếu drift hoặc có thay đổi. Không apply.
3. Duyệt storage và kho backup ngoài VM trước rollout. Tổng root 110 GB
   không xác định Cinder còn 40 GB. Không cấp volume, swap, resize hay format
   tự động. Kiểm tra dung lượng dự phòng cho Registry, artifact, pg_dump và
   bản GitLab tạm. Chọn retention từ số đo. Ghi phương pháp xác thực manifest,
   bảo vệ key và thử đọc bản dự phòng khi mất máy quản trị.
4. Duyệt OS, NTP, DNS, TLS rồi GitLab, Registry, Build Runner, K3s, DB và runner
   identities. Đánh giá RAM khi build, scan, rollout và backup. Chạy Ansible
   hai lần, lần sau changed=0. Nếu thiếu RAM dừng, điều chỉnh concurrency, TTL
   hoặc retention sau review. Không hạ security policy để tiết kiệm.
5. Đối chiếu source ứng dụng và main. Test âm tính trên fixture, Review cleanup,
   Staging smoke, digest, stale jobs, gate Production, alert và restore trước
   release. Chạy drill tách biệt, đo RTO/RPO. Không lấy sự tồn tại backup làm PASS.

## Tác động và đường lui

Bootstrap không tiêu quota cloud. Discovery dự kiến chỉ đọc. Adoption chỉ được
đổi state OpenStack sau duyệt. Không có dự toán chi phí áp dụng cho trường.
Thay đổi dịch vụ sau này có thể làm mất kết nối, đầy disk, OOM, lỗi TLS, lộ
quyền giữa job hoặc lệch schema. Dừng trước bước tiếp theo nếu có sai lệch.
Giữ bản cấu hình và state trước từng thay đổi trong nơi lưu bảo vệ. Khi mapping
sai, ngừng thao tác và đối chiếu bản state trước đó với operator, không destroy.
Khôi phục cấu hình dịch vụ đã duyệt, kiểm SSH/DNS và health. Rollback Helm về
revision tương thích, kiểm lại digest và smoke. Lỗi schema cần quy trình DB
riêng, restore sang DB tách biệt và so dữ liệu trước chuyển đổi. Reboot, resize,
format, delete, replace hay thay quyền ngoài thiết kế đều cần quyết định riêng.

## Chuẩn bị discovery chỉ đọc

Trong Horizon chọn đúng project, ghi nhận Project ID và region. Xem API Access
để lấy clouds.yaml hoặc OpenStack RC v3 nếu trường hỗ trợ. Ưu tiên profile
chỉ đọc của đúng project, có hạn sử dụng. Nếu chỉ có SSO, hỏi quản trị cách
dùng CLI được trường cho phép. Không tự cấp quyền. Giữ cấu hình tại
~/.config/openstack/clouds.yaml ngoài Git, thư mục 0700 và file 0600.
Kiểm nguồn file trước khi dùng. Không chạy OpenRC chưa review, in environment,
ghi password vào lệnh, tắt kiểm tra TLS hay bật debug.

Sau phê duyệt, xác minh scope token với Project ID đã biết, không in token.
Dừng nếu khác UUID. Chỉ đọc ba server, lần theo từng port, fixed IP, subnet,
router interface, FIP, SG và volume có ownership phù hợp. Kiểm cả rule cộng
gộp, egress và attachment. Đối chiếu Nova và Cinder limit, in_use, reserved
và quota theo volume type. Không suy ra từ df hoặc flavor. Xác minh host key
ngoài băng trước SSH, chỉ đọc hostname, sudo -n -l, DNS lặp, MemAvailable,
swap, lsblk, findmnt và df. Không chạy playbook.

Với báo cáo đã lọc và kiểm tra thủ công, chạy từ root, chỉ xuất stdout.
Không chuyển hướng vào inventory thật khi chưa kiểm kết quả.

```bash
python3 -B scripts/openstack/preflight.py inventory --project "$PROJECT_ID" < "$SANITIZED_REPORT"
python3 -B scripts/openstack/preflight.py mapping --project "$PROJECT_ID" < "$SANITIZED_REPORT"
```

Mapping chỉ cấp approved_servers cho data source. Tên và ID ở Terraform
không chứng minh owner. Giữ network, subnet, router, SG, FIP, port và volume
ngoài managed scope cho tới khi có quyết định riêng. State local độc lập
cần một writer, quyền 0600 trong thư mục bảo vệ, bản mã hóa age có version
và manifest được xác thực ngoài máy điều khiển trước và sau mỗi thay đổi.
Ưu tiên kho object độc lập ngoài failure domain của trường, kiểm tra retention,
quyền khôi phục và diễn tập restore trước khi nhận làm đích chính thức.

Trước Production phải đối chiếu evidence Staging, recovery, cảnh báo, security và phê duyệt riêng.

## Thu thập từ terminal WSL đã đăng nhập

Chỉ dùng cho project đã duyệt riêng, không chạy
trong shell thiếu OpenRC. Từ root repository chạy

```bash
~/.local/share/pipx/venvs/python-openstackclient/bin/python -B scripts/openstack/discover_project.py
```

Collector kiểm scope, đọc ba UUID cố định và tài nguyên liên kết, ghi dữ liệu
đã lọc ở .git/openstack/discovery-*/report.json. Khi preflight đạt,
hosts.json và mapping.json nằm cùng thư mục để review. Không tự áp dụng.
Kiểm tra rule từng SG và quota từng loại volume trước khi dùng. HTTP 200
khi liệt kê backup chỉ xác nhận quyền đọc danh sách. Cần xác minh backend,
retention, failure domain và khả năng restore riêng. Xác minh provider trước discovery theo [deployment](deployment.md).

## Review trước adoption ba server

Giữ alias gitlab, runner, k3s và tên Nova Gitlab, Runner, k3s. Dùng mapping
mapping.json đã đối chiếu. Provider dùng OpenRC trực tiếp. Đối chiếu lại
owner, UUID, flavor, AZ, port, boot volume và delete_on_termination.
Giữ Neutron và Cinder ngoài managed scope. Chuẩn bị resource block theo alias
với prevent_destroy, không dùng ignore_changes toàn bộ. Chỉ sau phê duyệt
state riêng, backup, khóa ghi và import mới tiếp quản từng UUID. Kiểm từng
địa chỉ đã tiếp quản, chặn mọi create/update/delete/replace. Cuối cùng yêu cầu
plan đủ ba VM no-op. Nếu sai dừng, đối chiếu state backup, không sửa cloud.

## Tách adoption và cấp data volume

1. Adoption dùng root terraform/envs/openstack. adoption.tf.example chưa
   được nạp. Xác minh scope OpenRC, delete_on_termination theo từng VM,
   thuộc tính import, port và flavor. Sau phê duyệt riêng mới kích hoạt mẫu
   và import đúng ba UUID vào địa chỉ existing theo alias. Không apply
   plan tạo VM. Sau import yêu cầu no-op và đúng observed_id từng alias.
2. Storage dùng root terraform/envs/openstack/storage, provider OpenRC,
   state riêng. Trước plan xác nhận scope token với Project ID, đọc lại
   discovery bằng script hiện tại. Yêu cầu SSD khả dụng, không có volume
   trùng tên, đủ quota tổng và theo type, không có reservation mới. So
   cinder_zone của boot volume từng máy với cinder_zones đang available,
   xác minh policy cross-AZ với quản trị nếu tên AZ khác Nova. Không suy
   Cinder AZ từ az-03. storage_review gồm project_id, cinder_zones theo
   gitlab và k3s, free_gib mới đo và approved. Đây là input đã review,
   không tự chứng minh quota hay quyền. Chặn khi thiếu 40 GiB trước cấp.
   Script cấp lần đầu luôn truyền existing rỗng. Khi bảo trì phải xây lại
   existing theo alias và UUID đã đối chiếu state với Cinder, size, type,
   AZ và attachment. Không tự khai volume đã tồn tại để bỏ kiểm tra quota.
   Guard HCL tính dung lượng tăng thêm của các alias còn thiếu, đối chiếu
   ID bằng postcondition. Bắt buộc đối chiếu quota với thay đổi thực tế
   trong plan khi có drift. Không tái dùng script cấp lần đầu để bảo trì.
3. Chạy review_plan.py adoption hoặc storage với summary JSON đã lọc qua stdin.
   Dùng format_version, complete, errored, resource_drift, deferred_changes,
   action_invocations và resource_changes như preflight.plan_safe. Adoption
   bổ sung observed_id. Storage chỉ cho phép bốn managed create. Trường
   reviewed_fields của volume gồm size, volume_type. Attachment gồm instance_id
   và volume_reference là địa chỉ resource volume tương ứng, kiểm bằng HCL
   khi ID còn unknown. Đối chiếu tên, AZ, project và liên kết trên saved plan
   trước khi duyệt. Summary không tự xác thực saved plan. Kiểm SHA256 và quota
   ngay trước áp dụng, dừng khi drift. Không lưu raw plan trong Git hay log.
4. Nova chọn device tự động. Sau attach xác minh lại owner, UUID, non-boot,
   size, type, attachment duy nhất và serial ở guest. storage.yml độc lập,
   không gọi từ site.yml. reviewed_data_volumes ánh xạ alias tới UUID Cinder
   đã duyệt. storage_mount_approved mặc định đóng. approved_format_ids chỉ
   cấp riêng sau kiểm tra volume mới, trống và không chứa dữ liệu cần giữ.
   Không dựa vào thiếu signature để kết luận an toàn. Chỉ hỗ trợ virtio có
   serial 20 ký tự đầu của UUID và root vda. Trường hợp khác phải dừng.
   Gỡ quyền format ngay sau lần đầu. Kiểm UUID ext4, fstab, mount, chạy lại
   changed=0 trước khi bàn giao. Không mount che dữ liệu, không reboot.
5. Nếu cấp lỗi một phần, giữ nguyên volume, đối chiếu state và attachment,
   dừng trước retry. Sau mount lỗi, dừng dịch vụ theo phê duyệt, xác minh
   không còn ghi, phục hồi fstab đã sao lưu và unmount có kiểm soát trước
   khi xin phép detach. Không xóa volume. Format không thể rollback tại chỗ.

## Bảo toàn truy cập quản trị và khôi phục

Nguồn SSH quan sát 203.0.113.8/32 có thể là NAT chung hoặc IP động.
Dùng admin_cidrs theo network-hardening.md sau khi xác minh VPN và Horizon Console. Lưu
rule ID và cấu hình cũ. Thêm allow TCP 22 từ nguồn đã duyệt trước. Giữ
phiên hiện tại, thử phiên mới, thu hẹp từng host một sau phê duyệt, thử
lại từ phiên độc lập ngay sau bỏ rule rộng. Khi rule rộng còn hiệu lực,
SSH thành công chưa chứng minh rule hẹp. Nếu lỗi phục hồi rule cũ từ
console theo phương án rollback đã duyệt. Dùng SSH quản trị K3s, không mở 6443 ngoài mạng. Kiểm nhu cầu TCP 53 inbound, giới hạn 443 theo client và SG nội bộ.
Đánh giá egress cộng gộp trước khi giới hạn Runner, giữ DNS/NTP/Registry.

Mỗi state có một writer, khóa riêng, thư mục 0700, file 0600, ngoài Git.
Trước và sau import hoặc thay đổi, đóng băng writer, mã hóa age bản state
và lockfile, lưu manifest ký độc lập kèm hash, thời gian, lineage và serial
qua công cụ đã duyệt. Giữ nhiều phiên bản ở kho độc lập ngoài trường, khóa
giải mã ngoài VM. Thử decrypt, xác thực manifest và khôi phục cô lập trước
khi tin cậy. Không ghi đè state khi có serial mới. Khi sai mapping dừng
writer, đối chiếu thực tế và bản trước, xin duyệt sửa state, không destroy.
Đề xuất backup ứng dụng hàng ngày gồm GitLab data/config/secrets, Registry
và PostgreSQL dump nhất quán, retention 7 ngày và 4 tuần nếu đủ quota.
Cinder Backup chỉ bổ trợ. Đích ngoài VM chưa xác nhận. Thử restore và đo
RTO/RPO trước Production.

## Chạy lại plan trên state đã import

Ba instance đã import. Từ root repository trong shell WSL đã nạp OpenRC chạy

```bash
~/.local/share/pipx/venvs/python-openstackclient/bin/python -B scripts/openstack/adopt_servers.py --resume-plan
```

Không import lại. Chế độ này đối chiếu discovery, Nova, boot policy, SSH,
bản HCL và lockfile trong workspace với source. Terraform state list -id
phải trả đúng cặp managed và data cho từng UUID. Giữ prevent_destroy.
Importer 3.6.0 để trống network.port và không điền config_drive trong lần
import này. Khai báo network UUID và fixed IPv4, kiểm port qua Neutron và
precondition, từ chối config drive bật. Không bỏ kiểm tra boot volume.

Root thực thi duy nhất là .git/openstack/adoption. Giữ nguyên state,
backup và review.plan cũ. Plan mới tạm thời chỉ dùng để kiểm tra. Khi có
replace_paths, script hiển thị đường dẫn thuộc tính, không in giá trị.
Nếu lỗi hoặc có thay đổi, dừng và điều tra. Không gửi state, plan hoặc OpenRC.
Chỉ sau exit 0, guard đúng UUID, ACTIVE và SSH mới ghi evidence-*.json.
State local chưa mã hóa, chưa phải DR.

## Tạo saved plan storage lần đầu

Trong WSL đã nạp OpenRC cho đúng project, chạy ở root repository:

```bash
~/.local/share/pipx/venvs/python-openstackclient/bin/python -B scripts/openstack/plan_storage.py
```

Script xác minh evidence adoption, quyền file state và UUID bằng state list.
Dùng .git/openstack/storage riêng, quyền 0700 và umask 077. Dừng nếu
đã có storage state. Kiểm tra discovery và quota trước và sau plan.
HCL và lockfile được khóa theo SHA256, bao gồm liên kết volume theo each.key.
Khi tạo mới, Terraform chưa biết UUID volume nên guard dựa vào cấu hình đã
khóa và kiểm tra volume_id còn unknown. Chỉ giữ storage.plan khi đúng bốn
create. Mỗi lần có thư mục review riêng với summary.json và SHA256.
Không gửi saved plan, state hoặc biến xác thực. Các file local không thay
thế backup ngoài máy. Không apply khi chưa duyệt. Trước khi apply sau này
phải kiểm tra lại hash, quota, ownership và độ mới của plan.

## Áp dụng đúng saved plan đã được duyệt

Từ root repository với OpenRC đúng project, dùng Python của pipx.

```bash
~/.local/share/pipx/venvs/python-openstackclient/bin/python -B scripts/openstack/apply_storage.py --check-local
~/.local/share/pipx/venvs/python-openstackclient/bin/python -B scripts/openstack/apply_storage.py --apply-approved
```

Script chỉ chấp nhận checksum đã duyệt. Kiểm tra lại discovery, quota,
ownership và SSH trước khi đánh dấu bắt đầu trong execution. Không có
storage state trước lần cấp đầu. Bản sao adoption và storage state nằm
cục bộ, quyền riêng tư, chưa mã hóa và chưa thay thế backup ngoài máy.
Không thay đổi tài nguyên song song. Nếu API hoặc Terraform lỗi, giữ nguyên
thư mục execution. Không xóa marker, không tự apply lại. Kiểm tra trạng thái
từng volume và attachment trước bất kỳ quyết định khôi phục nào.

Nếu đã cấp đủ nhưng kiểm tra bị gián đoạn, chỉ chạy

```bash
~/.local/share/pipx/venvs/python-openstackclient/bin/python -B scripts/openstack/apply_storage.py --verify-only
```

Kiểm tra UUID từ Terraform output với Nova/Cinder, đúng server, tên, dung
lượng, SSD, AZ, quota, ACTIVE, SSH và plan bảo trì exit 0. Ghi evidence
trong execution/verification-*/evidence.json.
Không đánh dấu storage hoàn tất trước khi xác minh backup ngoài failure domain.
Chưa phê duyệt format, mount hoặc thay đổi SG. Không gửi state hay plan thô.

## Sau khi mount ext4

Hai volume đã có filesystem. Không cấp lại approved_format_ids hoặc bật
require_blank_disk. Đối chiếu findmnt với UUID trong biên bản mount riêng và fstab
trước khi chạy dịch vụ. Không dùng UUID root chung của image làm danh tính
host. Dùng DMI, Cinder UUID, serial và mountpoint. Không tự format lại khi
mount lỗi hoặc đổi device.

WSL có age và age-keygen. Đề xuất pull artifact đã mã hóa bằng public key
age theo tài khoản chỉ đọc vào thư mục riêng 0700 ngoài repository. Chỉ giữ
khóa giải mã trên thiết bị độc lập. Kiểm tra dung lượng vật lý ổ Windows,
tình trạng WSL khi máy ngủ và cảnh báo backup trễ. Giữ bản thứ hai ở kho
độc lập có versioning, xác thực manifest trước giải mã. Diễn tập restore
tách biệt, đo RTO/RPO rồi mới nghiệm thu. Chưa thiết lập backup live.

## Kho backup WSL trên ổ D

Đích /mnt/d/OpenStackLabBackups nằm ngoài Git. ACL NTFS chỉ cho tài khoản
Windows hiện tại và SYSTEM. Kiểm ACL Windows thay vì dựa vào mode giả lập
DrvFS. Không dùng thư mục này để chứa khóa hoặc plaintext. WSL chạy dưới
cùng tài khoản Windows vẫn có quyền truy cập. Giữ tối thiểu 5 GiB trống.

### Tạo khóa thật trên máy tin cậy

Dừng Terraform writer. Từ root repo trong WSL tương tác, chạy
`scripts/openstack/backup-state.sh`. Chỉ gõ CREATE nếu chưa có khóa thật ở nơi khác.
Nhập passphrase dài qua prompt age, giữ riêng ngoài laptop. Khóa mã hóa nằm tại
~/.local/share/gitlab-devsecops-openstack/openstack-lab.age. Public recipient ở
~/.config/gitlab-devsecops-openstack/backup-recipients.txt. Không gửi khóa hay
passphrase. Nếu đã có khóa ở nơi khác, giữ nguyên và dùng quy trình bên dưới
với public recipient tương ứng. Không tạo khóa thay thế để xử lý lỗi.

Script gọi backup_destination.py cho hai state, audit checksum riêng từng loại,
giải mã trực tiếp vào cmp. Cần đủ hai dòng verified against source. Nếu bị
ngắt khi tạo khóa, kiểm tra creating.age trước khi tiếp tục. Lưu thêm bản khóa
mã hóa ở nơi độc lập khi có thể. Mất laptop có thể mất cả khóa và hai backup.
Đối chiếu byte chưa chứng minh khôi phục hạ tầng hoặc dịch vụ.

### State và giám sát

Dừng mọi Terraform writer, kể cả lệnh ngoài loop. Sau kiểm tra khóa, từ
root repo chạy trước và sau mỗi lần thay đổi state và hằng ngày nếu áp dụng
ngưỡng 26 giờ. State được age đọc trực tiếp, không xuất plaintext ra terminal.

```bash
python3 -B scripts/openstack/backup_destination.py state adoption
python3 -B scripts/openstack/backup_destination.py state storage
python3 -B scripts/openstack/backup_destination.py audit adoption
python3 -B scripts/openstack/backup_destination.py audit storage
```

Audit trả 0 khi đạt, 2 nếu thiếu hoặc quá 26 giờ, 1 khi lỗi integrity,
ACL, dung lượng hoặc bundle dở. Lịch riêng cho audit Terraform state chưa được xác nhận. Giữ bản mới nhất của 7 ngày
và 4 tuần có backup gần nhất theo UTC. review_only chỉ đề xuất, không xóa.
Lưu receipt ở ~/.local/state/gitlab-devsecops-openstack/receipts riêng với
ciphertext. Bảo vệ thêm bản manifest hash ở kho độc lập hoặc dùng chữ ký.
Checksum không chống người có quyền ghi cả hai nơi. Dừng khi ổ đầy, không
tự xóa backup. Diễn tập lại bằng backup_destination.py drill. Khóa tạm trong
tmpfs chỉ tồn tại trong lượt thử, dữ liệu synthetic không tính vào audit.

### Thiết kế pull sau khi cài dịch vụ

GitLab chuẩn bị data.tar, gitlab.rb, gitlab-secrets.json và tính riêng
Registry theo backend thực tế. PostgreSQL tạo database.dump bằng pg_dump.
Dùng recovery_bundle.py export ngay trên host với public recipient, thư mục
mới mỗi lượt, chỉ công bố manifest sau cùng. WSL pull qua SFTP TCP 22 tới
198.51.100.11 hoặc 198.51.100.13. Mỗi nguồn có user chỉ đọc, chroot,
khóa riêng, không shell, không forwarding, host key ghim từ kênh độc lập.
VM không có quyền ghi vào WSL. Tải vào .partial-<UTC> đúng danh sách file
PARTS, chặn symlink và vượt dung lượng, xác thực manifest qua chữ ký hoặc
hash tin cậy ngoài phiên tải, gọi publish() để verify rồi đổi tên và ghi
receipt. Giữ timestamp nguồn để phát hiện replay. Chưa triển khai producer,
transport hay scheduler. Restore vào môi trường độc lập, kiểm dữ liệu,
dịch vụ và đo RTO/RPO trước khi nghiệm thu DR.

## Chuẩn bị OS và TLS OpenStack

Dùng inventory OpenStack và site.yml với --tags prepare để giới hạn ở OS,
swap và DNS host. Giữ gate đầu play, approved_swap_mib=4096, openstack_resolver
theo DNS đã xác minh. internal_dns_listener chỉ nghe loopback ở giai đoạn này.
Sau khi xác minh SG chặn TCP/UDP 53 từ ngoài, bỏ override listener cho Runner
và K3s để role dùng cả IP riêng, kiểm lại từ container trước nghiệm thu.
Ưu tiên CA dùng chung. Người vận hành chạy từ root repo trong WSL.

```bash
DEVSECOPS_PROFILE=openstack ./scripts/issue-cert.sh --shared-ca
```

Trước khi nhập SIGN, đối chiếu fingerprint SHA256 với CA đã tin cậy và kiểm
hạn dùng, subject, quyền ký cùng giới hạn DNS. Nếu chưa xác nhận được, dừng.
OpenSSL kiểm cặp khóa trên máy quản trị. Không nhập mật khẩu qua đối số.
Chế độ này chỉ cấp lần đầu, từ chối --renew và leaf đã tồn tại. Chỉ public
root-ca.crt được xuất sang profile OpenStack. Giữ riêng key và cert dịch vụ.
Không chạy create-ca.sh. Khi thiếu flag, issuer mặc định theo profile.
Cùng CA và cùng tên miền khiến máy tin CA có thể chấp nhận leaf của cả hai
môi trường. Kiểm tra DNS đích và fingerprint leaf khi nghiệm thu.
Không chạy site.yml không giới hạn khi chưa phê duyệt K3s.

## GitLab và Registry trên OpenStack

Cài trust store bằng site.yml với --tags trust trên ba máy. Giữ gate đầu play.
Chạy site.yml --limit gitlab với inventory và biến OpenStack đã xác minh.
Khi Puma khởi động lần đầu có thể gặp 502. Theo dõi readiness, RAM, swap
và kernel OOM trước khi xử lý. Đối chiếu fingerprint từng hostname với
certs/gitlab.crt và certs/registry.crt trong profile OpenStack. Kiểm login
200, Registry /v2/ 401 khi ẩn danh, kiểm lại role không drift.

Sau khi nghiệm thu GitLab, chạy python3 -B scripts/openstack/configure_registry.py
để cấu hình group và project riêng tư, bảo vệ repository image backend và
frontend và kiểm scope deploy token. Không chạy gitlab-setup.py trực tiếp
vì workflow legacy còn tạo tài khoản demo, group runner và S3 relay.
Chưa đẩy mã hoặc image khi tạo project. Cần kiểm pull theo digest từ K3s
sau khi có image thật và bảo vệ main trước khi bật pipeline.

Trước khi mở DNS trên IP riêng hoặc cài K3s, từ root repo trong phiên WSL
đã xác thực, giữ SSH mở và xác nhận Horizon Console. Chạy
`~/.local/share/pipx/venvs/python-openstackclient/bin/python -B scripts/openstack/restrict_ingress.py`.
Chỉ xác nhận nếu pending khớp TCP 53 sg-default và TCP 6443 sg-k3s
hoặc phần còn lại của hai rule đó. Dừng khi có drift. Đối chiếu before.json
với pending và kiểm tra kết nối trước mọi khôi phục. Không mở lại API rộng.

## Runner và cơ sở dữ liệu

Sau xác nhận ingress, site.yml --limit runner,k3s --tags container_dns
phục vụ DNS trên IP riêng. Tách --tags cluster và --tags database với
--limit k3s. Giữ kiểm tra mount và xác minh NetworkPolicy trước ứng dụng.
PostgreSQL 17 có ExecStartPre chặn kết nối 5432 từ pod chưa có verdict
cho phép của kube-router. Khi nâng cấp K3s phải kiểm lại thứ tự INPUT
và test từ cả ba namespace. Không suy diễn từ NetworkPolicy YAML.

register_runners.py build và deploy dùng project riêng, không thay token
khi thiếu mapping. Chỉ sau kiểm tra scope và isolation, chạy integrations.yml
--limit runner cho Docker, --limit k3s --tags deploy_runners cho ba runner
Kubernetes. Xác minh trạng thái GitLab, RBAC và kiểm tra idempotency.

## Điều tra phát hành và khôi phục ngoài cụm

Đối chiếu Jobs API với correlation_id trong graphql_json.log và
production_json.log. So sánh thời gian UTC, job ID, pipeline ID và tài khoản.
Không suy ra người bấm từ chủ pipeline. Không chạy demo, verify hoặc drill
legacy trên Production. Giữ bản mã hóa trace ngoài Git, kể cả khi job thất bại.

Dùng --tags exporters cho gitlab,k3s, --tags observability cho k3s với
integrations.yml và các gate hiện có. Phạm vi app hiện chỉ có staging.
Khi được duyệt gửi heartbeat, cấu hình HEARTBEAT_URL_GITLAB và
HEARTBEAT_URL_STAGING trong secrets.env của profile OpenStack ngoài Git
(mode 0600). Không ghi URL vào evidence. Không có receipt DOWN và recovery
thì chưa nghiệm thu cảnh báo bên ngoài.

Từ root repository chạy python3 -B scripts/openstack/pull_backup.py với
đối số postgresql hoặc gitlab sau phê duyệt. Dừng khi có writer khác.
SSH xác minh DMI, mã hóa age trước khi chuyển, publish và audit receipt
trên WSL. GitLab giữ tar gốc trong /var/opt/gitlab/backups, phải theo dõi
dung lượng. PostgreSQL dùng pg_dump custom của event_registration, không
gồm role toàn cluster. GitLab archive, gitlab.rb và gitlab-secrets.json
không thay thế backup CA, certificate, khóa recovery hoặc cấu hình WSL.
Không gửi khóa lên VM. Review thư mục .partial nếu bị ngắt, không xóa tự động.
Dùng bản sao cô lập khi thử khôi phục. Không restore đè VM hay DB đang chạy.

## Theo dõi backup và thử khôi phục trên WSL
pull_backup.py cập nhật timestamp sau khi audit. Nếu chỉ gửi lại số liệu,
chạy python3 -B scripts/openstack/pull_backup.py gitlab --metrics-only và lặp
với postgresql. Nếu SSH báo lỗi sau khi đã lưu receipt, audit trước khi thử lại.
Đặt HEARTBEAT_URL_GITLAB, HEARTBEAT_URL_RUNNER và HEARTBEAT_URL_STAGING riêng
trong ~/.config/gitlab-devsecops-openstack/secrets.env (0600), mỗi dòng KEY=value.
Kiểm tra DOWN và recovery trên dịch vụ ngoài bằng check thử riêng.
Chạy bash scripts/openstack/restore-postgresql.sh --fixture trước, rồi bỏ
--fixture để tự nhập passphrase age trong terminal WSL. Dùng Docker local
postgres:17.12-alpine, network none, tmpfs 384 MiB. Kiểm tra pg_restore và
pg_dump lại. Đo riêng thời gian thao tác, chưa chứng minh tính đúng dữ liệu
ứng dụng. Không dùng nếu dump vượt dung lượng. GitLab cần CE đúng 19.6.4,
container cô lập không mạng, thư mục dữ liệu mới, không bind mount dịch vụ
đang chạy, kiểm tra repo, DB và secrets sau restore trước khi nghiệm thu.

## Điều kiện phát hành sau kiểm thử TLS
Chỉ tích hợp thay đổi ci/promote.sh của 3736011 qua review riêng sau phê duyệt.
Không tích hợp cấu hình CI nhánh thử. Pipeline main mới phải qua Gitleaks, unit,
BuildKit, Trivy, publish và Staging. So lại images.env, validated-release.txt, HEAD,
Registry và Deployment. Không dùng pipeline 1 hoặc 5 để phát hành.
Dùng Maintainer định danh và MFA, tránh root. Manual job CE không chứng minh duyệt độc lập.
Xác nhận dữ liệu mẫu 002_sample_events.sql được phép trong lab trước lần cài đầu.
Kiểm tra backup mới và tài nguyên cho surge. Chỉ play sau phê duyệt riêng.
Helm rollback-on-failure xử lý lỗi rollout. Smoke sau Helm cần quyết định rollback riêng.
Lần đầu không có revision trước. Dừng và điều tra nếu thất bại. Các lần sau ghi trước
revision ổn định, digest, số dòng và thời điểm. Kiểm tra tương thích schema trước rollback,
đối chiếu lại digest, readiness, HTTPS, dữ liệu và thời gian sau khôi phục. Helm không hoàn tác SQL.

## Heartbeat và recovery
HEARTBEAT_URL_DB_BACKUP và HEARTBEAT_URL_GITLAB_BACKUP chỉ dùng từ WSL
sau pull mới và audit checksum, không gửi khi --metrics-only. Đối chiếu timer, nhật ký service, receipt và checksum theo [chu kỳ đã nghiệm thu](portfolio.md#backup-theo-lịch-ngày-02012027). Kiểm riêng heartbeat Production sau khi ứng dụng đã sẵn sàng.
Chạy python3 -B scripts/openstack/verify_gitlab_archive.py trong terminal WSL tin cậy.
age hỏi passphrase tại máy quản trị. Chỉ kiểm tra cấu trúc archive trong tmpfs,
không phục hồi ứng dụng. tmpfs có thể dùng swap, cần bảo vệ ổ đĩa và swap máy quản trị.
Kiểm tra dọn dữ liệu khi bị ngắt bất thường. Full restore cần CE đúng phiên bản,
network none, không publish port, dữ liệu hoàn toàn mới, kiểm tra clone/HEAD, DB,
artifact và pull Registry trước khi ghi nhận DR.

## Lịch backup WSL và GitLab DR
Hai unit trong scripts/openstack/systemd được cài vào ~/.config/systemd/user.
Timer openstack-backup.timer chạy lúc 20:00 UTC, tương ứng 03:00 hôm sau giờ Việt Nam.
Kiểm tra bằng systemctl --user list-timers openstack-backup.timer và
journalctl --user -u openstack-backup.service. Persistent chỉ bù lần chạy bị lỡ
khi user manager hoạt động trở lại. WSL không tự đánh thức laptop. Cần kết nối
mạng trường, Windows interop, ổ D và SSH. Không xóa archive nguồn tự động.
Theo dõi dung lượng /var/opt/gitlab/backups và ổ D trước khi đầy.

Chạy bash scripts/openstack/restore-gitlab.sh từ terminal WSL có Docker Desktop
local. Chỉ dùng backup 20270101T192445Z, CE 19.6.4. Nhập passphrase tại terminal.
Môi trường thử không có mạng ngoài, sử dụng tmpfs và cấu hình lab thay cho
gitlab.rb đang phục vụ. Không nạp khóa recovery vào container. Cần chờ readiness.
Nếu thất bại, không chuyển sang restore VM thật. Kết quả Rails và repository HEAD
không thay cho thử tải artifact, clone qua HTTPS hoặc pull Registry.

## Chẩn đoán Gitaly khi thử restore
Chạy bash scripts/openstack/restore-gitlab.sh --preflight để kiểm tra mount,
chạy binary bằng user git và truy vấn gRPC Health qua socket với cấu hình thử.
Dùng --check-startup để kiểm tra thêm khởi động GitLab CE, không giải mã.
Chỉ runtime /var/opt/gitlab/gitaly/run dùng tmpfs exec 512 MiB, uid git, 0700.
Ba vùng cấu hình, log và dữ liệu dùng noexec. Giới hạn data 3 GiB, container 5 GiB.
Chờ cleanup xong trước khi chạy phiên tiếp. Nếu Docker mất kết nối hoặc SIGKILL,
kiểm tra ID container đã tạo trước khi can thiệp, không cleanup toàn Docker host.
Không sửa trực tiếp file script trong lúc Bash đang đọc script.

## Runbook theo release

Các release lịch sử chỉ dùng để đối chiếu kết quả. Luôn kiểm HEAD, thời hạn artifact, hai digest, migration và backup trước một lần phát hành mới. Tham khảo [kịch bản rollback](architecture.md).

### Điều kiện chạy lịch WSL và đối chiếu mã phát hành

Ngày 02/01/2027, openstack-backup.timer là user timer enabled, active,
Persistent=yes và Linger=no. Để đo đúng lần 03:00 UTC+7, giữ laptop thức,
WSL hoạt động, phiên người dùng còn mở và ổ D truy cập được. Persistent
có thể chạy bù khi timer hoạt động trở lại, không bảo đảm chạy đúng giờ.
Không bật linger hoặc đổi cấu hình nguồn điện riêng để hợp thức hóa evidence.

Khi xét job 114, dùng commit GitLab 899e835a, không dùng cây làm việc
fix/production-data-policy. Trên GitLab, ci/promote.sh đặt GIT_SSL_CAINFO
cho ls-remote, gọi ci/rollout.sh để lưu revision và khôi phục khi smoke lỗi.
backend/app/migrate.py ghi skipped=true cho 002_sample_events.sql khi bật
SKIP_SAMPLE_EVENTS để bản cũ vẫn thấy tên migration. Khi nghiệm thu, kiểm tra
bản ghi này và xác nhận dữ liệu mẫu không được thêm. Không xóa bản ghi migration.

### Sau lần phát hành đầu tiên trên OpenStack

K3s dùng self-check.timer chung. Cấu hình HEARTBEAT_URL_PRODUCTION ngoài Git
chỉ sau nghiệm thu ứng dụng. Kiểm tra HTTPS /api/events độc lập cho hai môi
trường, cùng phụ thuộc PostgreSQL, K3s và disk. Không coi ping là email.
Muốn scrape Pod Production cần duyệt mở rộng monitoring_app_namespaces
của OpenStack, Role đọc Pod và NetworkPolicy allow-metrics trước khi áp dụng.

Revision 1 là baseline. Không chạy job rollback 115 khi chưa có revision
trước. Chỉ thử sau duyệt riêng, với bản B khác digest qua đầy đủ gate,
schema tương thích hai chiều và backup mới. Ghi revision, digest, version,
số bản ghi và snapshot kiểm tra trước thử. Tách rollout không Ready khỏi
smoke lỗi sau Ready. Sau mỗi lần kiểm tra revision mới phục hồi đúng hai
digest A, HTTPS, readiness, dữ liệu và thời gian. Dừng nếu có drift, không
rollback SQL tự động. Ưu tiên thử trên Review App trước Production.

### Đo hai lần thử rollback A và B

Đã render Helm 4.3.2 ở nhánh feat/event-list-feedback, dùng digest A để
kiểm cấu trúc. Cả hai Deployment đặt maxUnavailable=0, maxSurge=1.
Backend probe /readyz:8080, frontend /healthz:8080, chu kỳ 5 giây.
Không suy ra thời gian gián đoạn từ thông số này. MR !5 chỉ sửa frontend,
không có tham số gây lỗi trong ci/promote.sh. Merge riêng MR này không
tự tạo lỗi. Không sửa biến định danh commit hoặc bỏ kiểm tra release.

* Trước mỗi lượt, ghi UTC, revision đang deployed, hai imageID, bản ghi
  kiểm thử và hash theo cùng truy vấn baseline. Đối chiếu cả khả năng
  tải digest A. Dừng nếu không khớp. Chỉ dùng digest B từ main sau Staging.
* Ghi mốc bắt đầu nâng cấp, lần đầu probe báo lỗi hoặc smoke trả khác 0,
  lúc Helm bắt đầu rollback và khi A Ready kèm smoke thành công. Dùng
  cùng nguồn thời gian. Nếu không quan sát được mốc thì ghi chưa đo.
* Lấy mẫu HTTPS mỗi giây từ trước nâng cấp tới sau phục hồi, chỉ lưu
  thời điểm, mã HTTP, độ trễ, version và kết quả kiểm tra dữ liệu.
  Báo số mẫu lỗi, khoảng trống lấy mẫu lớn nhất và khoảng từ lỗi đầu
  tới lần thành công tiếp theo. Không gọi 0 mẫu lỗi là zero downtime.
* Với readiness, kiểm tra lỗi Helm và revision phục hồi riêng vì shell
  dừng ở helm upgrade. Với smoke, xác minh B đã Ready trước khi smoke
  thất bại, restore_release chạy và job vẫn failed. Đối chiếu revision
  thực tế, không giả định revision liền trước luôn là bản ổn định.

### Chẩn đoán sau diễn tập

| Triệu chứng | Kiểm tra | Cách xử lý |
|---|---|---|
| Build frontend exit 99 | Xem bước apk và kiểm tra tải chỉ mục Alpine từ Runner | Chỉ retry job build sau khi nguồn hoạt động. Không bật force-missing-repositories |
| Job lỗi sau upgrade | So lịch sử Helm với trace, imageID và version qua HTTPS | Không bấm rollback tay khi A đã phục hồi. Dừng nếu revision hoặc dữ liệu khác baseline |
| Health check tốt nhưng API lỗi ngắt quãng | Đối chiếu mẫu HTTP theo từng Pod, thời điểm endpoint thay đổi và log proxy đã lọc | Kiểm tra connection draining và cập nhật DNS upstream ở lab trước lần phát hành sau |
| Digest khác giữa hai build cùng SHA | So artifact theo từng pipeline với Registry và imageID | Bỏ candidate không còn khớp. Giữ digest bản ổn định và backup trước dọn Registry |
| Timer không chạy | Kiểm tra WSL, ổ D, systemctl --user và receipt | Phân biệt chạy bù với chạy đúng giờ. Không gửi heartbeat thủ công |

Cấu hình thử minReadySeconds=20 chỉ áp dụng tạm cho Deployment frontend.
Lỗi được tạo trong emptyDir của Pod B. Xác minh lại không còn cấu hình tạm
và chỉ còn hai frontend A sau khi phục hồi. Không tái sử dụng dữ liệu đăng ký
thật trong diễn tập. Không tự động xóa fixture.

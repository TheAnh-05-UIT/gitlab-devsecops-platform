# Đề xuất giới hạn Security Groups

Ma trận traffic-policy.json ban đầu chỉ là lịch sử. Bỏ quyền
6443 ngoài mạng trong ma trận đó. Dùng SSH vào K3s và sudo k3s kubectl.
Đã xử lý ingress rộng TCP 53 trên sg-default và TCP 6443 trên sg-k3s ở mốc nghiệm thu. Bảng dưới là kế hoạch ban đầu, không áp lại rule đã xử lý. Chưa nghiệm thu việc thu hẹp toàn bộ SSH, HTTPS và egress.
Xem trước bằng terraform -chdir=terraform/envs/openstack/ingress plan
-var-file=/đường/dẫn/ngoài/git.tfvars với admin_cidrs và user_cidrs là hai
tập CIDR IPv4. Đây là đầu ra review, không apply. Tập trống không cấp quyền
mới, giữ SSH lab hiện tại khi chưa biết nguồn quản trị. user_cidrs chỉ cấp
HTTPS trên GitLab và K3s. Cập nhật rule riêng, không thay đổi instance.
Giữ cả bốn SG và attachment hiện có. admin_cidrs là danh sách còn chờ xác minh.
Dùng dải nguồn quản trị do trường hoặc VPN xác nhận, một rule cho mỗi CIDR
và port. Không suy dải từ địa chỉ SSH quan sát được hoặc subnet Floating IP.
Nếu đổi mạng, ưu tiên kết nối lại qua cùng VPN. Không mở thêm toàn mạng
trường hoặc Internet. Loại trừ đường truy cập của Runner, kể cả qua NAT.
Kiểm tra nguồn trên từng mạng, Horizon Console, rule ID và drift trước khi đổi.

| SG | Ingress thêm trước | Ingress loại bỏ sau kiểm tra |
|---|---|---|
| sg-default | Không | TCP 53 từ 0.0.0.0/0 |
| sg-gitlab | TCP 22 từ admin_cidrs, 443 từ cả hai tập | TCP 22, 443 từ 0.0.0.0/0 |
| sg-build-runner | TCP 22 từ admin_cidrs | TCP 22 từ 0.0.0.0/0 |
| sg-k3s | TCP 22 từ admin_cidrs, 443 từ cả hai tập | TCP 22, 443, 6443 từ 0.0.0.0/0 |

Mỗi port là rule riêng. Giữ TCP 443 vào sg-gitlab từ sg-build-runner và
sg-k3s. Không mở PostgreSQL, Registry port khác, DNS inbound hay SSH liên VM.
Phê duyệt CIDR trước khi mở web. Không coi floating IP private là bằng chứng Internet public.

Egress đề xuất vòng đầu, tách khỏi ingress vì SG cộng gộp:

- Thêm TCP 443 đích sg-gitlab ở sg-build-runner và sg-k3s để thể hiện
  dependency. Chưa giới hạn thêm khi còn HTTPS chung.
- Giữ ở sg-default IPv4 TCP 80,443,53 và UDP 53,123 tới 0.0.0.0/0.
  Xác minh DNS, NTP, package, Registry, SSH return traffic, DHCP, metadata,
  ICMP/PMTU và nhu cầu IPv6 trước khi bỏ allow-all.
- Khi đã test và có duyệt riêng, bỏ ở mỗi SG đúng hai rule egress any
  IPv4 và IPv6. Nếu cần IPv6 hoặc ngoại lệ phải lập lại danh sách trước.
  Rule HTTPS chung vẫn cho phép đích bất kỳ. Kiểm tra ingress đối ứng,
  đường hairpin Floating IP và cô lập pod riêng.
- Vòng sau chỉ thay DNS/NTP toàn IPv4 bằng resolver và NTP đã xác minh.
  Chưa đề xuất địa chỉ khi thiếu evidence. Chưa áp dụng egress ở vòng này.

Lưu snapshot rule cũ, có console dự phòng, giữ SSH hiện tại, thay từng máy.
Thử SSH mới sau khi bỏ rule rộng, kiểm HTTPS khi dịch vụ sẵn sàng, kiểm
deny Runner tới K3s và nguồn ngoài CIDR được duyệt. Khôi phục đúng rule cũ
qua console khi mất kết nối. Không xóa SG. Không đổi đồng thời ingress và egress.

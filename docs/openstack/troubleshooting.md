# Chẩn đoán theo triệu chứng

Các trường hợp dưới đây là tóm tắt sự cố lab. Phân biệt lỗi đã tái hiện với giả thuyết. Thu thập log đã lọc, thời gian UTC và ID job trước thay đổi. Không replay thao tác Production để chẩn đoán. Xem [trình tự vận hành](operations.md).

| Triệu chứng | Ảnh hưởng | Chẩn đoán | Nguyên nhân và độ chắc chắn | Xử lý | Xác minh | Bài học |
|---|---|---|---|---|---|---|
| Stub resolver timeout sau DHCP | Host không tải được gói | So resolver theo interface, route mặc định, truy vấn stub và upstream cùng tên | Có báo cáo DNS DHCP sai. Không có capture đủ xác định route nào gây từng timeout | Giữ 99-dns.yaml đã được người vận hành sửa. Tách DNS nội bộ qua resolved và dnsmasq | Lặp phân giải và HTTPS trên cả ba host rồi kiểm container | Một truy vấn thành công không chứng minh đường DNS ổn định |
| Plan sau import bị prevent_destroy chặn | Không thể nghiệm thu adoption | Đối chiếu state list theo UUID, replace_paths và Neutron | Importer 3.6.0 không điền network.port và config_drive như HCL cũ. Không suy mọi exit 1 đều là replace | Dùng network UUID và fixed IPv4. Guard kiểm port, boot và config drive qua API | No-op ba instance, ACTIVE và SSH | Không tắt prevent_destroy hoặc apply để ép hết drift |
| Job 10 thoát 128 tại git ls-remote | Không promote được | Tách checkout của Runner và Git trong container, kiểm SAN, chain và đường CA | Git của job không tin CA nội bộ | MR !3 đặt GIT_SSL_CAINFO cho ls-remote | Job 114 qua kiểm HEAD và deploy | Không tắt TLS và không suy người kích hoạt từ chủ pipeline |
| BuildKit không lấy được manifest hoặc apk exit 99 | Mất image, scan và publish bị chặn | So DNS host với container, A/AAAA, route IPv6, HTTPS tới index | Runner thiếu default route IPv6. Timeout Alpine riêng job 130 không đủ để kết luận cùng nguyên nhân | Lọc AAAA và fast-dns-retry riêng Runner. Chỉ retry job 130 khi index đã trả 200 | Job 137 thành công, Trivy và publish đạt | Không bỏ qua repository lỗi hoặc tắt scan |
| Gitaly khởi động lặp | Restore bị kẹt | So findmnt với runtime_dir, kiểm owner và chạy binary thử | noexec được xác nhận trên tmpfs cha | Mount runtime riêng exec, nosuid, nodev và mode 0700. Giữ noexec vùng dữ liệu | PID ổn định và gRPC SERVING trước restore, kiểm HEAD sau restore | Kiểm mount thực trong container |
| Bash báo unexpected token gần dấu ngoặc | Restore dừng trước xác minh | So phiên bản script, bash -n, ShellCheck và fixture docker exec | Bản lưu có fi ở dòng được báo. Không xác định chính xác ký tự lỗi cũ | Đưa Ruby qua stdin bằng heredoc literal, tránh parse nhiều lớp | Fixture và restore thật kết thúc thành công | Lưu hash script cùng lỗi |
| Preflight restore từ chối chạy | Không bắt đầu giải mã | Kiểm MemAvailable, giới hạn Docker và tmpfs | Script yêu cầu trên 5 GiB khả dụng. Đây là ngưỡng bảo vệ, không chứng minh từng có OOM | Dùng WSL đủ RAM, giữ giới hạn 5 GiB và kiểm kích thước backup | Kiểm preflight và lần chạy cô lập hoàn tất | Không dùng RAM danh nghĩa thay RAM khả dụng |
| Docker còn thấy container ngay sau stop | Báo sót dữ liệu tạm | So ID do phiên tạo, inspect sau khi --rm hoàn tất | Đã quan sát race khi kiểm quá sớm | Trap EXIT, kiểm tra lại có giới hạn 15 lần | Test dọn trễ, SIGTERM và đối chiếu ID sau restore | SIGKILL cần kiểm thủ công, không prune cả host |
| Bản cũ thêm ba sự kiện sau rollback | Production có dữ liệu mẫu | So ledger trước và sau khi chạy migration cũ trên DB cô lập | Bỏ qua SQL nhưng chưa ghi tên, phiên bản cũ xem là migration mới | Ghi tên và skipped=true cho migration 002 | Test chạy lại logic cũ vẫn giữ 0 sự kiện | Rollback image không đảo DB |
| HTTP 502 khi validation | Không xác nhận được release | So endpoints, log Nginx, readiness và thời điểm scale | Pipeline 9 gặp 502 sau upgrade. Chưa chứng minh nguyên nhân duy nhất. Workhorse chờ Puma sau reboot là ca khác | Giới hạn retry GET, bảo toàn baseline và xác minh lại sau rollback | Review job 104 so hai digest và hash events | Không gán mọi HTTP khác 200 trong drill cho 502 |
| Probe frontend B trả 503 | Rollout đứng ở revision 2 | Kiểm Pod B, events và số replica A còn phục vụ | Lỗi chủ động tại Nginx của Pod B | Helm rollback-on-failure | Job 135 failed, revision 3 trở lại A, checksum không đổi | Tách thời gian phát hiện và thời gian thay Pod |
| B Ready nhưng tiêu đề HTML khác | Smoke không đạt dù HTTP 200 | So HTML với điều kiện trong ci/smoke.sh | Chủ động thêm thuộc tính vào h1 trong phản hồi B | Kiểm revision và digest rồi restore_release | Job 147 failed, revision 5, smoke A đạt | Kiểm HTML literal nhạy với thay đổi trình bày |

## Grafana trả no available server

Pod Running 0/1 và EndpointSlice ready=false. Cả localhost trong Pod cũng
timeout, vì vậy kiểm tra cgroup trước khi sửa Traefik. Quan sát 268161024
trên 268435456 byte, memory.events max 9785, full avg60 54,27%, không có
OOM kill. Đây là bằng chứng mạnh về áp lực reclaim. Việc thay Pod đồng thời
với tăng RAM không cho phép loại trừ hoàn toàn nguyên nhân khác.

Trước thay Pod, kiểm mount, SQLite journal và nguồn provisioning. Lần này
hai lần đọc SQLite trùng nhau, kiểm integrity_check trong RAM đạt, không có
dashboard cá nhân trong DB, đã mã hóa snapshot bằng age ngoài Git trước
rollout. Chưa thử restore snapshot này. Không sao chép file đơn lẻ nếu có
WAL hoặc DB đang thay đổi. Hãy dùng snapshot nhất quán của SQLite.

Chỉ sau phê duyệt, dùng integrations.yml giới hạn k3s, tag observability
và monitoring_grafana_only=true kèm vars đã duyệt. Chế độ này chỉ apply
Deployment Grafana, không cập nhật Secret, ConfigMap hay Prometheus. Chỉ
dùng khi provisioning đã tồn tại và đồng nhất. Readiness timeout giữ nguyên.
Kiểm EndpointSlice, HTTPS /login, /api/health, dashboard UID platform và
datasource UID prometheus. Theo dõi memory.stat, memory.events và
memory.pressure cùng nhau. Phân biệt file cache với anonymous memory.

# Kế hoạch bước 6: giám sát

Hai lớp độc lập:

1. **VM tự kiểm, bên ngoài báo động.** Mỗi phút `self-check` trên gitlab và k3s-1 gọi
   dịch vụ của chính nó như người dùng. Đạt hết mới gửi heartbeat. VM chết, mất mạng hay
   dịch vụ hỏng đều làm heartbeat im lặng, và dịch vụ bên ngoài báo qua email hoặc Telegram. Lớp này
   không phụ thuộc Prometheus hay K3s.
2. **Prometheus và Grafana trong K3s**, để xem số liệu và lịch sử. Không có
   Alertmanager: pod không được ra internet, và lớp 1 đã lo việc báo động.

| Nguồn số liệu | Đường đi |
|---|---|
| k3s-1 | node_exporter ở IP riêng, cổng không mở trong security group |
| gitlab | `https://gitlab.../-/platform/node-metrics`, nginx chỉ cho k3s-1 đọc |
| App | Pod có nhãn `platform/metrics`, cổng nội bộ |

build-runner không có số liệu: K3s không có đường mạng tới nó, và không mở thêm cổng.

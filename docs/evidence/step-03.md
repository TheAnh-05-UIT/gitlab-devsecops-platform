# Bằng chứng bước 3: K3s và runner

Nghiệm thu `scripts/verify/step-03.py`: [verify-latest.txt](verify-latest.txt). Test mở MR và
chạy pipeline thật trong project `platform/smoke-test`.

| Loại test | Cách thử | Kết quả |
|---|---|---|
| Chức năng | Pipeline trên `main` | Build bằng BuildKit rootless, đẩy image, Deploy Runner chạy trong K3s |
| Chức năng | Pod trong staging chạy image theo digest | Kéo được từ Registry nội bộ |
| Bị chặn | Job MR | Không đọc được biến protected, không có Docker socket, không lấy được danh tính AWS, không thấy cache của job khác |
| Bị chặn | Nhánh thường xin runner `deploy` và `build-protected` | Nằm chờ 45 giây dù runner đang rảnh |
| Bị chặn | Deploy Runner làm việc ngoài hai namespace | 15 quyền bị từ chối, 4 quyền được giao dùng được |
| Bị chặn | Pod privileged trong production | Pod Security từ chối |
| Chạy lại | `make configure` lần hai | `changed=0` |

## Lỗ hổng tìm thấy và đã bịt

NetworkPolicy của K3s chỉ có hiệu lực **1 đến 2 giây sau** khi pod chạy. Đo bằng một pod
gọi ra ngoài mỗi 2 giây: lần đầu ra được internet, từ lần thứ hai thì bị chặn. Với review
app chạy mã của MR, khe đó đủ để gửi dữ liệu ra ngoài.

Đã sửa bằng `pod-egress.service` trên k3s-1: một luật iptables cố định, có trước khi K3s
khởi động, chặn pod mở kết nối mới ra ngoài 10.0.0.0/8. Test cũ giữ nguyên và nay đạt.

Còn lại: trong 1 đến 2 giây đó, pod vẫn có thể gọi địa chỉ nội bộ, ví dụ cổng 5432 của
database production. Lớp chặn lúc này là mật khẩu và `pg_hba.conf`.

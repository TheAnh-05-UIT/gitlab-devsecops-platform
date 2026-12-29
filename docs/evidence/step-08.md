# Bằng chứng bước 8: review app

Nghiệm thu `scripts/verify/step-08.py`: [verify-latest.txt](verify-latest.txt). Mỗi lần chạy mở hai
MR thật bằng tài khoản `dev-test`.

| Loại test | Cách thử | Kết quả |
|---|---|---|
| Chức năng | Mở hai MR | Hai link riêng, mỗi link chạy đúng commit của MR đó |
| Chức năng | Đăng ký ở MR thứ nhất | Số chỗ ở MR thứ hai không đổi: hai database riêng |
| Tự xóa | Đóng MR | Release, database và đĩa biến mất sau 11 tới 12 giây, MR kia còn nguyên |
| Tự xóa | Đặt hạn 1 phút, chạy đúng tác vụ quét của GitLab | Bị xóa sau 12 giây, MR vẫn mở |
| Bị chặn | Danh tính của Review Runner ở 5 namespace khác | 22 quyền bị từ chối; thử xóa thật Deployment production: `Forbidden` |
| Bị chặn | Pod review gọi database production, staging, internet, IMDS | Đều bị chặn |
| Giới hạn | ResourceQuota | Hai MR dùng 896 MiB trên trần 3 GiB |

Tác vụ quét hạn của GitLab chạy mỗi giờ một lần, nên trên thực tế review app có thể sống
quá hạn tối đa khoảng một giờ. Test gọi thẳng tác vụ đó để không phải chờ.

Giới hạn: các review app dùng chung một namespace, nên pod của MR này có đường mạng tới
pod của MR kia. Mật khẩu database của mỗi release là ngẫu nhiên và riêng.

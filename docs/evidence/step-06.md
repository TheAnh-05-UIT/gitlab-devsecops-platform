# Bằng chứng bước 6: giám sát

Nghiệm thu `scripts/verify/step-06.py`: [verify-latest.txt](verify-latest.txt).

## Dừng dịch vụ thật: `scripts/drills/step-06.py`

| Dừng | Cảnh báo bật sau | Báo hết sau khi bật lại |
|---|---|---|
| Production, hạ về 0 pod | 99 giây | 181 giây |
| GitLab, `gitlab-ctl stop` | 72 giây | 234 giây |

Lần chạy đầu, cảnh báo GitLab báo hết chỉ sau 4 giây trong khi GitLab vẫn trả 502: số liệu
tự kiểm cũ còn ghi "ổn". Đã thêm `keep_firing_for: 2m`, và bài thử nay đòi dịch vụ phải
trả lời thật tại lúc báo hết. Vì vậy thời gian báo hết dài hơn nhưng đúng.

## Cảnh báo ra ngoài: người dùng thử tay

**Người dùng tự thử ngày 2026-12-30 (giờ +07)**, không phải script. Dịch vụ nhận là
healthchecks.io, báo bằng email. Giờ dừng và bật là giờ người dùng ghi.

| Dịch vụ | Dừng | Bật lại | DOWN | UP | Email DOWN |
|---|---|---|---|---|---|
| GitLab | khoảng 12:48 | 12:50:55 | không ghi lại | không ghi lại | Đến trước 12:51 |
| Production | 12:55:19 | 13:00:22 | không ghi lại | không ghi lại | Đến trước 13:00 |

- Không có giờ DOWN nên **không tính được thời gian từ lúc dừng tới lúc DOWN**.
- GitLab: giữa chừng có bật lên từ 12:48:58 đến 12:49:33 rồi dừng tiếp.
- Production: trước đó có một lần dừng ngắn 12:52:19 đến 12:53:10, không tính là lần thử.
- db-backup: chạy backup và relay lúc 13:04:37. Bản `20261230T060441Z` đã lên S3, tải về đúng
  SHA-256. Chỉ thử chiều gửi, **chưa thử để quá 26 giờ cho báo DOWN**.
- Chưa thử tắt hẳn cả VM khi heartbeat đang bật.

Đối chiếu với log trên VM:

| Việc | Người dùng ghi | Log trên VM |
|---|---|---|
| GitLab dừng | khoảng 12:48 | 12:48:04 |
| GitLab bật lên giữa chừng, rồi dừng tiếp | 12:48:58, 12:49:33 | 12:49:01, 12:49:37 |
| GitLab bật lại hẳn | 12:50:55 | 12:50:59; tự kiểm còn hỏng lúc 12:51:41, đạt lúc 12:52:46 |
| Production dừng ngắn, bật lại | 12:52:19, 12:53:10 | 12:52:22, 12:53:14 |
| Production dừng, bật lại | 12:55:19, 13:00:22 | 12:55:22, 13:00:26; tự kiểm đạt lúc 13:01:27 |
| Chạy backup | 13:04:37 | 13:04:41 |

Log trễ hơn 3 tới 4 giây ở mọi dòng. Đồng hồ hai bên khớp nhau, còn mở một phiên SSH mất
khoảng 3,3 giây, nên đây là độ trễ của lệnh chứ không phải ghi nhầm.

## URL sai mà vẫn báo "đã gửi"

healthchecks.io trả HTTP 200 kèm `OK (not found)` khi không có check nào ứng với URL (thử bằng
một mã ngẫu nhiên). Script cũ chỉ xem mã HTTP nên sẽ báo "đã gửi" với cả URL gõ sai. Nay script
đọc nội dung trả lời, và ghi kết quả từng lần gửi vào log.

`make verify` kiểm thật cả ba heartbeat:

- `gitlab`, `production`: chạy đúng dịch vụ tự kiểm trên VM rồi đọc log, bên nhận phải xác nhận.
- `db-backup`: đọc log của lần chuyển backup gần nhất. Không tự gửi, vì như vậy là báo khống.
- Máy nhận giả: dịch vụ hỏng thì không gửi; bên nhận trả lời "not found" thì phải báo lỗi.

`make verify` không kiểm được email có tới hay không; phần đó dựa vào lần thử tay ở trên.

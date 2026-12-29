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

## CHỜ

Cảnh báo ra Telegram và heartbeat bên ngoài: chưa có `secrets.env`. Phần gửi đã được thử
bằng một máy nhận giả ngay trên VM: dịch vụ ổn thì gửi, hỏng thì im lặng. Khi có URL:

```bash
cp secrets.env.example ~/.config/gitlab-devsecops-platform/secrets.env   # rồi điền
scripts/check-secrets.sh --send
make configure && make verify
```

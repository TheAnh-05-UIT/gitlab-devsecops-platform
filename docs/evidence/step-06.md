# Bằng chứng bước 6: giám sát

Nghiệm thu `scripts/verify/step-06.py`: [verify-final.txt](verify-final.txt).

## Dừng dịch vụ thật: `scripts/drills/step-06.py`

(bảng điền từ lần chạy cuối)

## CHỜ

Cảnh báo ra Telegram và heartbeat bên ngoài: chưa có `secrets.env`. Phần gửi đã được thử
bằng một máy nhận giả ngay trên VM: dịch vụ ổn thì gửi, hỏng thì im lặng. Khi có URL:

```bash
cp secrets.env.example ~/.config/gitlab-devsecops-platform/secrets.env   # rồi điền
scripts/check-secrets.sh --send
make configure && make verify
```

# Nghiệm thu bước 1

## Mục 1 đến 10: `make verify`

- Ngày giờ:
- Commit:
- Kết quả:

```
(dán kết quả vào đây)
```

## Mục 11: reboot từng VM

Trên mỗi VM ghi lại trước khi reboot, rồi `sudo reboot` và chạy lại:

```bash
hostname -I; findmnt -no TARGET,SOURCE,UUID /var/opt/gitlab /var/lib/postgresql
```

| VM | IP riêng trước | IP riêng sau | Mount trước (UUID) | Mount sau (UUID) | Đạt |
|---|---|---|---|---|---|
| gitlab | | | | | |
| build-runner | | | không có đĩa dữ liệu | không có đĩa dữ liệu | |
| k3s-1 | | | | | |

## Mục 12: dựng lại từ đầu

Destroy xóa cả đĩa dữ liệu. Chạy lần lượt `time make destroy`, `time make apply`,
`make inventory`, `time make configure`, `make verify`.

| Việc | Thời gian |
|---|---|
| destroy | |
| apply | |
| configure | |
| Tổng | |

- Kết quả `make verify` sau khi dựng lại:

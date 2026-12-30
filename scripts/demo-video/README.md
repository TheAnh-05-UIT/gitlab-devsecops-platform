# Quay video demo

Quay hệ thống thật bằng Playwright, dựng bằng ffmpeg. Kết quả ở `~/demo-output/`, không commit.

```bash
scripts/demo-video/setup.sh                                  # một lần, không cần sudo
P=~/.local/share/demo-video-tools/venv/bin/python
$P scripts/demo-video/record.py                              # khoảng 15 phút
$P scripts/demo-video/edit.py                                # ra ~/demo-output/demo.mp4
$P scripts/demo-video/record.py --restore                    # nếu bị ngắt giữa cảnh bản lỗi
```

- **Thật:** nút Merge, Run job và form đăng ký được bấm trên giao diện. Commit, MR và bản lỗi do
  script tạo qua API. Script chờ trạng thái thật của GitLab rồi mới sang bước sau.
- **Tua nhanh:** chỉ ở đoạn chờ, luôn có nhãn và thời gian thật.
- **Chứng chỉ:** trình duyệt dùng kho chứng chỉ tạm có CA nội bộ, không bỏ qua lỗi chứng chỉ. Tên
  miền phân giải bằng `--host-resolver-rules`, không sửa file hosts.
- **Đăng nhập trước khi quay** bằng `dev-test`, `maintainer-test` và một tài khoản Grafana chỉ xem,
  xóa sau khi quay. Mật khẩu ngẫu nhiên, chỉ nằm trong RAM. Đừng chạy script khác dùng hai tài khoản
  GitLab này cùng lúc: đổi mật khẩu làm token của chúng tạm bị từ chối.
- **Che:** email, IP công khai, Account ID, ARN, token và tên bucket bị làm mờ trước khi trang vẽ ra.
  Vẫn phải tự xem lại video trước khi đăng.

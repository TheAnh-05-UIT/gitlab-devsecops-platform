# Lộ trình

Tóm tắt từ [run-all.md](prompts/run-all.md); khi khác nhau thì theo file đó.
Tiến độ thật ở [status.md](status.md).

| Bước | Nội dung | Xong khi |
|---|---|---|
| 1. Hạ tầng | Mạng, security group, 3 VM đầu tiên, đĩa, DNS, CA, baseline | Mục 1 đến 11 của [step-01.md](prompts/step-01.md); IMDS từ chối yêu cầu không token; SSH từ chối mật khẩu và root; stop rồi start giữ Elastic IP, IP riêng và dữ liệu |
| 2. GitLab | GitLab CE, Registry, TLS, khóa main, backup ra S3 | Push được code và image; không push thẳng được main; S3 có đủ ba phần: dữ liệu, `gitlab-secrets.json`, `gitlab.rb` |
| 3. K3s và runner | K3s, RBAC, NetworkPolicy, Build Runner, Deploy Runner | K3s kéo được image từ Registry; job MR không chạy trên Deploy Runner, không đọc được biến protected; Deploy Runner không có quyền ngoài namespace được giao |
| 4. Staging | App event-registration và pipeline | Merge vào main thì staging tự cập nhật; MR có secret giả và image có lỗ hổng nghiêm trọng bị chặn, không publish |
| 5. Production | PostgreSQL trên k3s-1, duyệt tay, rollback | Pod không sẵn sàng thì tự quay lại; app trả lỗi thì quay lại bằng tay; bản cũ chạy được với schema mới; có đo thời gian hai lần rollback; backup database đạt mọi điều kiện trong [backup.md](backup.md) |
| 6. Giám sát | Prometheus, Grafana, heartbeat báo qua email (Telegram tùy chọn) | Dừng GitLab, dừng production đều có cảnh báo; bật lại thì báo hết |
| 7. Khôi phục | VM GitLab mới ở 10.20.10.20, dựng lại từ S3 | Dữ liệu khớp máy cũ; có RTO và RPO đo thật; máy cũ stop, không xóa |
| 8. Review app | Review Runner, mỗi MR một release và database | Hai MR có hai link; đóng MR thì xóa hết; Review Runner không chạm staging và production |
| Kết thúc | Kịch bản demo, README, FINAL-REPORT | `make verify` đạt toàn bộ, sau đó `make stop` |

Mỗi bước: kế hoạch ở `docs/plans/step-NN.md`, test bốn loại (chức năng, bị chặn,
chạy lại, sự cố), bằng chứng ở `docs/evidence/step-NN.md`. `make verify` tích lũy qua
các bước.

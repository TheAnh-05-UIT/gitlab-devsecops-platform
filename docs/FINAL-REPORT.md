# Báo cáo cuối

Ngày 2026-12-30. Lệnh kiểm lại toàn bộ: `make verify`.

Nghiệm thu cuối ngày 2026-12-30: `make verify` có 106 mục PASS, 0 FAIL, 0 CHỜ (chạy lại lúc 13:15
sau khi bật heartbeat); demo đạt đủ 5 cảnh; `make plan` không có thay đổi; Gitleaks sạch ở cả hai repo.

Cảnh báo ra ngoài đã bật qua healthchecks.io và email; người dùng đã thử tay với GitLab và
production. Còn một việc CHỜ người dùng: destroy rồi dựng lại, vì sẽ xóa dữ liệu.

## Kết quả

| Bước | Kết quả | Bằng chứng |
|---|---|---|
| 1. Hạ tầng | ĐẠT; CHỜ: destroy rồi dựng lại | [step-01](evidence/step-01.md) |
| 2. GitLab | ĐẠT | [step-02](evidence/step-02.md) |
| 3. K3s và runner | ĐẠT | [step-03](evidence/step-03.md) |
| 4. Pipeline tới staging | ĐẠT | [step-04](evidence/step-04.md) |
| 5. Production và rollback | ĐẠT | [step-05](evidence/step-05.md) |
| 6. Giám sát | ĐẠT | [step-06](evidence/step-06.md) |
| 7. Khôi phục | ĐẠT | [step-07](evidence/step-07.md) |
| 8. Review app | ĐẠT | [step-08](evidence/step-08.md) |

Output đầy đủ của lần nghiệm thu cuối: [verify-latest.txt](evidence/verify-latest.txt). Kịch bản
demo: [demo.txt](evidence/demo.txt).

## Số đo thật

| Việc | Kết quả |
|---|---|
| Tạo hạ tầng lần đầu | 1 phút 22 giây |
| Pipeline MR, có review app | 132 tới 144 giây |
| Merge tới khi staging xong | 127 tới 147 giây |
| Deploy production, sau khi duyệt | 11 tới 21 giây |
| Rollback tự động, pod không sẵn sàng | 91 giây, không gián đoạn |
| Rollback bằng tay, app trả lỗi | 24 tới 25 giây từ lúc bấm |
| Prometheus phát hiện GitLab chết, production chết | 72 giây, 99 giây. Đo bằng script |
| Email cảnh báo ra ngoài, người dùng thử tay | Có nhận khi dừng GitLab và khi dừng production; giờ DOWN không ghi lại nên không có số đo |
| Backup GitLab, 2,0 tới 2,5 GB | 189 tới 271 giây; lần lâu nhất chạy cùng lúc với demo |
| Khôi phục database từ S3 | 33 tới 37 giây |
| RTO GitLab, VM thay thế đã cài sẵn | 19 phút 49 giây |
| RTO GitLab từ con số không | Khoảng 30 phút, ước tính, chưa đo liền một mạch |
| RPO khi mất máy đột ngột | Tối đa 24 giờ theo lịch backup hằng ngày, cộng thời gian VM bị tắt |
| RPO ở lần diễn tập | 0, chỉ vì đã dừng runner và tạo backup cuối trước khi chuyển |

## Quyết định đã tự đưa ra

Danh sách đủ ở [status.md](status.md). Quan trọng nhất:

- **BuildKit rootless, không privileged.** Build Runner chạy mã của bất kỳ ai mở MR.
- **Runner của MR tách khỏi runner của nhánh bảo vệ**, kể cả cache và mạng của từng job.
- **Digest thay cho tag** từ lúc publish. Production chạy đúng thứ staging đã chạy.
- **Migration chỉ thêm**, nên rollback app không cần rollback schema.
- **Heartbeat ra ngoài thay cho Alertmanager**: đã bật, báo qua email. Im lặng là báo
  động, nên về thiết kế thì cả VM chết cũng bị phát hiện.
- **Backup mã hóa bằng khóa công khai**: máy chủ bị chiếm cũng không đọc được backup cũ.

## Lỗi đáng nhớ mà test tìm ra

1. NetworkPolicy của K3s có hiệu lực trễ 1 tới 2 giây, pod mới ra được internet trong khe đó.
   Đã bịt bằng luật iptables cố định.
2. Tên `*.apps` trả NXDOMAIN cho truy vấn IPv6, làm image Alpine coi như tên không tồn tại.
3. Cảnh báo GitLab báo hết quá sớm vì dùng số liệu tự kiểm cũ.
4. Trivy chặn đúng image của chính dự án, do `setuptools` đi kèm `pip`.
5. Mật khẩu root không được đặt vì gói GitLab tự cấu hình trước Ansible.
6. healthchecks.io trả HTTP 200 cả khi URL sai, nên heartbeat báo "đã gửi" mà không ai canh. Nay
   script đọc nội dung trả lời.

## Rủi ro và giới hạn còn lại

- Cảnh báo ra ngoài dựa vào một dịch vụ và một hộp thư. Đã thử dừng GitLab và production, chưa
  thử tắt hẳn VM hay để backup quá 26 giờ. `make stop` cũng gây email DOWN nếu không Pause check.
- Mất máy GitLab hoặc k3s-1 đột ngột có thể mất tới 24 giờ dữ liệu.
- Mỗi lần Start Lab, AWS Academy bật lại mọi VM, kể cả máy cũ `gitlab`. Timer backup trên đó đã
  tắt, nhưng vẫn phải stop máy bằng tay.
- VM gitlab có LabInstanceProfile, quyền rất rộng trên tài khoản lab. Người dùng đã chấp nhận.
- K3s, production và PostgreSQL chung một VM: hỏng VM đó là production ngừng.
- S3 không khóa chống xóa được vì lab cấm Object Lock; ai chiếm được credentials có thể xóa backup.
- Backup không được ký: phát hiện được file hỏng, không phát hiện được file bị cố ý thay.
- Review app của các MR có đường mạng tới nhau.
- build-runner không có số liệu giám sát.
- S3 chưa tự dọn bản cũ, dung lượng sẽ tăng dần.

## Việc bạn phải làm tay

Xem danh sách trong [status.md](status.md). Gấp nhất: sao lưu lại
`~/.config/gitlab-devsecops-platform`, vì có thêm secret mới từ hôm nay.

## 10 thứ nên tự kiểm tra

Chạy `make start` trước. `<repo>` là thư mục này.

| # | Kiểm gì | Cách |
|---|---|---|
| 1 | Toàn bộ nghiệm thu | `make verify` |
| 2 | Hạ tầng không lệch khai báo | `make plan`, phải ra "No changes" |
| 3 | Đăng nhập GitLab bằng root | `https://gitlab.devsecops.internal`, mật khẩu `GITLAB_ROOT_PASSWORD` trong `generated.env` |
| 4 | Xem một MR bị chặn vì secret | GitLab, project event-registration, Merge requests, tab Closed, tìm "Demo" |
| 5 | Dùng thử app | `https://event-registration.apps.devsecops.internal` |
| 6 | Bảng số liệu | `https://grafana.apps.devsecops.internal`, user admin, `GRAFANA_ADMIN_PASSWORD` |
| 7 | Backup thật sự mở được | `scripts/restore-db.sh latest thu_khoi_phuc`, xong xóa database đó trên k3s-1 |
| 8 | Backup trên S3 đã mã hóa | Tải một file `.age`, dòng đầu phải là `age-encryption.org/v1` |
| 9 | Security group đúng bảng cổng | AWS Console, so với [network.md](network.md) |
| 10 | Máy GitLab cũ đã tắt | AWS Console, `gitlab-devsecops-platform-gitlab` ở trạng thái Stopped |

## 10 câu hỏi phỏng vấn

1. **Vì sao build-runner không được tới K3s ở bất kỳ cổng nào?** Nó chạy mã từ MR, coi như
   không tin cậy. Deploy Runner nằm trong K3s và tự gọi ra GitLab, nên không cần mở đường vào.
2. **Làm sao build image mà không cần privileged hay Docker socket?** BuildKit rootless với một
   AppArmor profile riêng; runner đó chỉ được chạy đúng image BuildKit.
3. **Vì sao deploy bằng digest?** Tag có thể bị ghi đè. Digest là nội dung, nên thứ đã quét và
   đã chạy ở staging chính là thứ lên production.
4. **Developer có tự đưa được image của mình lên production không?** Không: đường dẫn image
   chính chỉ maintainer đẩy được, Deploy Runner chỉ nhận nhánh bảo vệ, job production chỉ
   người được merge vào `main` bấm được.
5. **Rollback app khi schema đã đổi thì sao?** Migration chỉ thêm. Đã thử: bản cũ chạy với
   schema có migration 003.
6. **Hai người giành chỗ cuối cùng lúc thì sao?** `SELECT ... FOR UPDATE` khóa dòng sự kiện. Có
   test 20 luồng giành 2 chỗ, đúng 2 người được.
7. **GitLab chết đúng lúc backup database thì sao?** Bản mã hóa nằm lại k3s-1, không bị dọn, tự
   gửi bù khi GitLab sống lại. Đã thử với 4 bản.
8. **Vì sao backup dùng khóa công khai?** Máy tạo backup không cần khả năng đọc backup. Khóa
   riêng chỉ ở máy quản trị.
9. **Ai canh hệ thống canh gác?** Một dịch vụ bên ngoài. Mỗi phút VM tự kiểm dịch vụ của mình,
   đạt mới gửi heartbeat tới healthchecks.io; im lặng quá hạn thì có email. Vì vậy không cần
   Prometheus còn sống, dù nó nằm cùng VM với production. Đã thử dừng GitLab và production, đều có
   email; chưa thử tắt hẳn VM. Mắt xích cuối không ai canh là chính healthchecks.io và hộp thư.
10. **Nếu làm tiếp thì đổi gì trước?** Tách PostgreSQL sang VM riêng, thêm node K3s, ký image và
    ký backup, thu hẹp quyền AWS của VM gitlab.

# CHẠY LIÊN TỤC BƯỚC 1 ĐẾN 8

Đưa dự án tới khi hoàn thành cả 8 bước, tự deploy và tự test. Tôi chỉ có mặt ở
Chặng A. Ở Chặng B, không dừng hỏi tôi: chọn phương án an toàn hơn, ghi lại quyết
định rồi làm tiếp. Kiến trúc đã chốt, không thiết kế lại.

File này thay các quy tắc cũ trong CLAUDE.md về việc chờ tôi duyệt kế hoạch, hỏi
trước khi push và không tự chạy make apply, start, stop. Mọi quy tắc khác giữ nguyên.

## Quyền

Được tự làm, chỉ với tài nguyên có tag Project của dự án này:
- make plan, apply, inventory, configure, verify, start, stop.
- SSH, reboot VM, dừng và bật dịch vụ để test.
- Cấu hình GitLab, K3s, runner; tạo dữ liệu, user, project, MR để test.
- Push nhánh main của repo này lên GitHub private, sau khi Gitleaks đạt.

Không được, trong mọi trường hợp:
- terraform destroy, make destroy; xóa VM, đĩa, bucket, backup.
- Gọi terraform apply trực tiếp, hoặc lách luật deny trong .claude/settings.json.
- Mở thêm cổng, nới admin_cidr, tạo IAM, đưa repo lên public, force push.
- Đọc hoặc in secret. Script tự nạp secret từ file, không in ra log.
- Đụng tài nguyên của dự án khác.
- Bỏ test, nới điều kiện nghiệm thu, hoặc ghi số liệu không đo thật.

## CHẶNG A: chuẩn bị, có tôi ở đó

1. Kiểm hiện trạng: git, công cụ, AWS, Elastic IP còn trống, make plan.
2. Sửa make apply: chạy plan ra file, dừng nếu plan có resource bị xóa hoặc thay
   thế, sau đó apply đúng file plan đó, không hỏi yes. Viết test cho phần chặn này.
3. Viết scripts/issue-cert.sh: dùng CA cấp chứng chỉ máy chủ cho gitlab, registry
   và *.apps.devsecops.internal, lưu trong
   ~/.config/gitlab-devsecops-platform/certs/, quyền 0600. Tôi tự chạy vì cần mật
   khẩu CA.
4. Viết secrets.env.example, kèm hướng dẫn lấy từng giá trị: Telegram bot token,
   chat ID, URL dịch vụ heartbeat. File thật ở
   ~/.config/gitlab-devsecops-platform/secrets.env. Mật khẩu và token khác thì
   script tự sinh ngẫu nhiên, lưu cùng thư mục.
5. Cập nhật CLAUDE.md theo mục Quyền. Tạo docs/roadmap.md từ các bước bên dưới và
   docs/status.md.
6. Đưa MỘT danh sách mọi việc tôi phải làm tay cho cả 8 bước, rồi chờ.

Khi tôi nhắn "BẮT ĐẦU": kiểm lại danh sách đó. Đủ thì sang Chặng B. Thiếu giá trị
Telegram hoặc heartbeat thì vẫn chạy, ghi phần đó là CHỜ.

## CHẶNG B: chạy liên tục

Với mỗi bước:
1. Viết kế hoạch ngắn vào docs/plans/step-NN.md. Tra tài liệu chính thức cho phiên
   bản và cấu hình, ghim phiên bản cụ thể.
2. Viết code, chạy lint, Gitleaks và test tại máy.
3. Deploy qua Makefile.
4. Test bốn loại:
   - Chức năng: đúng mục "Xong khi".
   - Bị chặn: thử điều không được phép, chứng minh nó thất bại đúng lý do.
   - Chạy lại: configure lần hai changed=0, plan không có thay đổi.
   - Sự cố: reboot, dừng dịch vụ, kiểm tra tự phục hồi.
5. Có FAIL: đọc log, tìm nguyên nhân gốc, sửa, chạy lại toàn bộ make verify.
6. Đạt hết: ghi docs/evidence/step-NN.md gồm lệnh, kết quả thật, thời gian đo;
   cập nhật docs/status.md; commit; push; sang bước kế tiếp.

make verify tích lũy: test của bước trước vẫn phải đạt ở bước sau.

### Bước 1: Hạ tầng
Theo docs/prompts/step-01.md. Bỏ qua phần destroy rồi dựng lại, ghi là CHỜ.
Test thêm: IMDS từ chối yêu cầu không có token; SSH từ chối mật khẩu và root; stop
rồi start vẫn giữ Elastic IP, IP riêng và dữ liệu.

### Bước 2: GitLab
GitLab CE, Registry, TLS, cấu hình cho máy 8 GB RAM; tắt đăng ký tự do; khóa main;
bật "Pipelines must succeed". Backup hằng ngày ra S3, có chạy bù khi VM tắt.
gitlab-secrets.json và gitlab.rb mã hóa, cất tách khỏi dữ liệu. Bucket backup tách
khỏi bucket state. Chỉ VM gitlab được gắn LabInstanceProfile.
Xong khi: push được code và image; không push thẳng được main; S3 có đủ ba phần.

### Bước 3: K3s và runner
K3s, namespace, RBAC, NetworkPolicy, Build Runner, Deploy Runner (protected).
Container và pod phân giải được devsecops.internal và tên internet mà không mở
cổng 53 trên security group: dnsmasq nghe thêm trên IP riêng, Docker và K3s trỏ
DNS về đó. Build Runner không mount Docker socket, không dùng chung cache giữa MR
và nhánh bảo vệ, không có quyền AWS.
Xong khi: K3s kéo được image từ Registry; job MR không chạy được trên Deploy
Runner và không đọc được biến protected; Deploy Runner không có quyền ngoài
namespace được giao.

### Bước 4: Pipeline tới staging
Viết app event-registration tối giản trong repo riêng ở thư mục
~/event-registration, push lên GitLab tự dựng: xem sự kiện, đăng ký, giới hạn số
chỗ; frontend, backend, PostgreSQL, migration, unit test, Helm chart. PostgreSQL
test chạy trong K3s. Pipeline: Gitleaks, Unit Test, Build, Trivy, publish, staging,
smoke test. Image MR tách đường dẫn riêng.
Xong khi: merge vào main thì staging tự cập nhật; MR chứa secret giả và image có
lỗ hổng nghiêm trọng đều bị chặn, không publish.

### Bước 5: Production và rollback
PostgreSQL production trên k3s-1, đĩa riêng, backup ra S3. Production chạy sau nút
duyệt tay, digest lấy từ chính pipeline của nhánh bảo vệ. Khi test, dùng tài khoản
maintainer thử nghiệm bấm duyệt qua API và ghi rõ đây là duyệt để test.
Xong khi: Pod không sẵn sàng thì tự quay lại; app trả lỗi thì quay lại bằng tay;
bản cũ vẫn chạy với schema mới; có đo thời gian hai lần rollback.

### Bước 6: Giám sát
Prometheus và Grafana gọn nhẹ, vừa với RAM hiện có. VM tự kiểm dịch vụ rồi gửi
heartbeat ra ngoài, mất tín hiệu thì báo Telegram.
Xong khi: dừng GitLab, rồi dừng production, đều nhận cảnh báo; bật lại thì báo hết.

### Bước 7: Khôi phục
Dựng VM GitLab mới, IP riêng 10.20.10.20, cùng phiên bản GitLab. Tạm dừng runner.
Khôi phục từ S3, so số repo, commit, user, MR, image và biến CI/CD với máy cũ. Chạy
một pipeline trên máy mới. Đạt hết mới stop máy cũ, KHÔNG xóa. Khôi phục database
production sang một database tạm, so dữ liệu.
Xong khi: dữ liệu khớp, có RTO và RPO đo thật.

### Bước 8: Review app
Review Runner chỉ có quyền ở namespace review. Mỗi MR một Helm release, database
riêng, giới hạn tài nguyên, tự xóa khi đóng MR và khi hết hạn.
Xong khi: mở hai MR có hai link riêng; đóng MR thì release và database bị xóa;
Review Runner không chạm được staging và production.

### Kết thúc
Chạy kịch bản demo: MR có secret giả bị chặn; sửa, có review app; merge, staging
cập nhật; duyệt production; bản lỗi, rollback. Chạy lại toàn bộ make verify. Viết
README và docs/FINAL-REPORT.md, sau đó make stop.

## Khi bị kẹt

- Một lỗi sửa 5 lần chưa được: ghi vào docs/status.md nguyên nhân, đã thử gì, đề
  xuất. Làm tiếp phần không phụ thuộc vào nó. Không đánh dấu bước đó là xong.
- Credentials AWS hết hạn, lab tắt, IP nhà đổi hoặc hết ngân sách: làm nốt việc
  không cần AWS, commit, cập nhật docs/status.md rồi dừng.
- Việc cần quyền bị cấm: ghi là CHỜ, không lách.
- Bắt đầu lại phiên: đọc CLAUDE.md, file này và docs/status.md, kiểm hiện trạng
  thật, rồi làm tiếp từ chỗ dở, không làm lại từ đầu.

## Báo cáo cuối: docs/FINAL-REPORT.md

- Bảng 8 bước: ĐẠT, KHÔNG ĐẠT hoặc CHỜ, kèm link bằng chứng.
- Số đo thật: thời gian pipeline, rollback, RTO, RPO.
- Quyết định bạn đã tự đưa ra và lý do.
- Rủi ro, giới hạn còn lại, việc tôi phải làm tay.
- 10 thứ tôi nên tự kiểm tra, kèm lệnh hoặc đường dẫn, và 10 câu hỏi phỏng vấn có
  thể gặp về chính dự án này.

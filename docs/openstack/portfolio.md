# GitLab DevSecOps Platform trên OpenStack

## Bài toán

Vận hành Event Registration với 8 vCPU, 10 GiB RAM và 140 GiB Cinder.
GitLab nằm ngoài cluster để còn truy cập mã nguồn khi K3s gặp sự cố.
Tách Build Runner sang VM riêng, dùng protected refs và runner theo môi trường.
Đổi lại, GitLab và Registry vẫn cùng máy. Các job build cùng chia sẻ Docker host.
K3s, ứng dụng và PostgreSQL cùng failure domain.

## Đọc kết quả

| Bằng chứng | Phạm vi |
|---|---|
| MR !5, pipeline 12 | Review App HTTPS hiển thị bản 0ef0b47. CI kiểm Gitleaks, unit, release policy, BuildKit, Trivy và publish |
| Pipeline 11, job 114 | 899e835a, lần cài đầu 14,48 giây, Helm revision 1. Mốc này đo cả job |
| Backup GitLab 20270101T192445Z | GitLab 19.6.4 phục hồi cô lập 497 giây, kiểm HEAD, secrets, artifact HTTP và Registry. Cấu hình mạng cô lập |
| Backup PostgreSQL 20270101T192443Z | Restore và re-export 9 giây. Bản này có trước dữ liệu thử Production |
| Thử mất dữ liệu | Mất một ghi sau dump trong cửa sổ 0,543129 giây của bài thử cô lập. Không xác lập RPO toàn hệ thống |
| Healthchecks.io Runner | Người vận hành xác nhận email DOWN 02:51:25 và UP 02:52:40 ngày 02/01/2027 UTC+7. Email ghi 74 giây |
| Monitoring | Hai Pod backend Production và một Pod Staging được scrape. 12 rule healthy, Grafana có 11 panel. Chưa nghiệm thu trực quan từng panel |

## Bảo mật và giới hạn

- Main chỉ cho Maintainer merge, không push trực tiếp hay force push. Cả bảy
  runner locked, không nhận untagged. Runner 3, 4, 6, 7 chỉ nhận protected ref.
  Không có project access token active tại lần kiểm. Vẫn cần kiểm hạn token
  cá nhân ngoài Git và thay root bằng tài khoản phát hành tối thiểu.
- SSH ba máy chỉ cho phép public key trong các phương thức đã kiểm.
  Bốn Docker executor không privileged, không gắn docker.sock. Không coi
  đây là cách ly tuyệt đối giữa workload tin cậy và MR.
- Không mở rộng SG trong bài thử. Chính sách SSH tạm cho laptop di động cần
  rà soát khi có CIDR VPN đã xác minh. Egress vẫn rộng. Metrics chỉ được
  phép từ Pod Prometheus trong monitoring tới TCP 8080 của Pod có nhãn.
- Hai thư mục state local mode 0700, secrets.env 0600. Backup age trên
  laptop vẫn chịu rủi ro mất máy và ransomware. Cần WSL hoạt động.
- Chưa thử mất toàn vùng, dựng lại từ trắng, HA hoặc DR toàn tuyến.
  AWS Academy đã hết hạn. Chỉ có hồi quy offline, không có xác minh live AWS.
- Gitleaks kiểm tra template Secret trong
  ansible/roles/postgresql/tasks/main.yml. DATABASE_URL là biểu thức Jinja
  b64encode của biến runtime. Ngoại lệ chỉ khớp mẫu Jinja đã review tại đúng đường dẫn. Test đối chứng thay biểu thức bằng literal và đổi đường dẫn phải phát hiện lại finding.

## Backup theo lịch ngày 02/01/2027

Đã xác nhận một chu kỳ tự động trên lab OpenStack. Giờ dưới đây là UTC+7.
LastTriggerUSec của openstack-backup.timer và journal của user service cùng ghi nhận bắt đầu lúc 03:00:09. Service hoàn tất lúc 03:03:27.

| Nguồn | Backup ID theo UTC | Giờ xác nhận receipt | Kiểm tra lại |
|---|---|---|---|
| PostgreSQL | 20270101T200010Z | 03:00:11 | SHA-256 manifest và bản dump mã hóa khớp |
| GitLab | 20270101T200016Z | 03:03:19 | SHA-256 manifest và ba file mã hóa khớp |

Đối chiếu manifest với receipt lưu riêng rồi tính lại SHA-256 từng file age tại đích. Hai lần restore ở bảng trên dùng các backup khác. Chưa thử restore chính hai bản theo lịch này. Một chu kỳ không chứng minh lịch chạy liên tục, RPO, hay backup Terraform state tự động.

## Release và rollback thực tế ngày 02/01/2027

MR !5 chỉ sửa thông báo danh sách trống. Merge commit B là
`9b5249a2087215aabae45bee1ba850f014615227`. Production quay về A
`899e835aa739a0ef60288b17a4495457f03ef096`. Staging giữ B của pipeline 14.
Cả hai pipeline mới đều qua Gitleaks, test, release policy, Rootless BuildKit,
Trivy, Registry và Staging. Job build 130 gặp timeout Alpine và được thử lại
thành 137 sau khi xác minh chỉ mục truy cập được. Không nới scan policy.

| Pipeline | Backend SHA256 | Frontend SHA256 |
|---|---|---|
| 11 A | `4f660170394a27a9d6eb94c1f5e440efe3881e99b6e24b30d66bfb5ae68aa27f` | `13dc44f268cd26fbdf26bdf8c5e63e7000206afb801873b1ffa701455c32b96b` |
| 13 B | `846634c2314eb8ea74e1b0838c1c85312110eca9c4fd64f2a45806dffd2db8e4` | `6f163dae4b43a5125bdfb319d40cfe965de58123fa38f6dbfc969b07e94b7ddd` |
| 14 B | `109b3ad0c6ac2e9077bcb518ba7eebb9a864f9293449aacf0a3cadc95722be91` | `3b44a49865aae807d126f8054adc0afe680338c03d8d69914a0453600f82b90e` |

Hai build cùng commit tạo digest khác nhau. Tag SHA không đủ để khẳng định
tính tái lập. Đối chiếu đúng manifest từng pipeline và lưu image còn cần
rollback trước Registry cleanup. Không dùng lại candidate 13 theo tag hiện tại.

### Phép đo

- Job 135 mất 117,99 giây. Đổi riêng /healthz Nginx của một Pod B sang 503.
  Kubernetes bắt đầu scale lúc 00:24:48 UTC, báo probe lỗi 00:24:56,
  đảo chiều lúc 00:26:21, thu hồi replica B cuối lúc 00:26:27. Từ lỗi đầu
  tới kết thúc khoảng 91 giây, trong đó quá trình thay replica về A khoảng
  6 giây. Helm 1 → 2 failed → 3 deployed. Cả 138 vòng HTTPS đều đạt,
  khoảng cách mẫu tối đa 1,145 giây.
- Job 147 mất 96,55 giây. Thêm thuộc tính vào thẻ h1 chỉ trong phản hồi
  Nginx hai Pod B. Rollout bắt đầu 00:33:02 UTC, sẵn sàng sau khoảng
  44 giây. Trace báo smoke lỗi cùng giây Helm hoàn tất. Sau 43,06 giây
  job xác minh smoke A thành công và vẫn trả failed. Helm 3 → 4 deployed
  rồi superseded → 5 deployed. Không bấm job rollback tay.
- Trong 117 vòng smoke, 38 trang trả 200 nhưng tiêu đề không khớp do lỗi
  chủ động. Hai vòng version trả khác 200, một trong số đó đọc dữ liệu
  cũng trả khác 200. Khoảng từ đầu mẫu lỗi tới đầu mẫu tốt kế tiếp là
  1,00 và 1,93 giây. Đây là khoảng lấy mẫu, không phải số giây downtime
  chính xác. Không lưu mã lỗi HTTP cụ thể. Không cộng hai khoảng để suy ra SLA.
- Số đo dựa trên event K3s, trace GitLab và mẫu WSL riêng. Đồng hồ không
  đồng bộ tuyệt đối. Frontend tạm dùng minReadySeconds=20 cho mỗi thử nghiệm,
  đã bỏ sau từng lượt. Không sửa image hoặc ứng dụng chạy trên A.
- Đã so bốn imageID, phiên bản, HTTPS, checksum cặp event/registration ID 1
  và Staging sau mỗi lượt. Không đổi migration. Không thử đảo schema.
  Một fixture không đại diện cho toàn bộ giao dịch đồng thời.
  Sau thử nghiệm, 2/2 backend và 2/2 frontend Ready, heartbeat đã gửi,
  Prometheus có đủ hai target Production. Hai pipeline failed là chủ đích.

## Đối chiếu với evidence

| Chỉ số | Phương pháp | Giới hạn |
|---|---|---|
| 42/42 AWS | Đếm dòng ok của regression cho guard apply, bucket, restore-latest | Offline, không gọi cloud AWS |
| GitLab 488 giây | Lần đầu restore backup 20270101T192445Z, kiểm readiness và HEAD | Lần 497 giây ở trên mở rộng kiểm HTTP. Không cộng hai thời gian |
| PostgreSQL 9 giây | Receipt operator của restore và re-export backup 20270101T192443Z | Không đo khôi phục VM hoặc toàn ứng dụng |
| Review App 9 giây | Job 104, revision 6 → 7 → 8, ce135878 → faf5fb20 → ce135878, từ lỗi smoke tới đối chiếu API và digest | Không dùng cho dự báo Production |
| Phát hiện mất ping 180 giây | Runner ping cuối 02:48:25, báo DOWN 02:51:25 giờ UTC+7. Period 60 giây, grace 120 giây | Không đo độ trễ giao email. Chênh DOWN đến UP hiển thị 75 giây, email báo 74 giây |
| Hai backend và 12 rules | API targets và rules sau rollback, health up và ok | Một thời điểm, không chứng minh mọi alert gửi được email |
| Audit archive GitLab 35 giây | Giải mã và xem mục DB, repository, artifact, Registry khác rỗng | Không phải restore. Dùng hai bài restore ở trên để đánh giá khả năng truy xuất |

Evidence gốc lưu riêng ở máy quản trị. Các lần chạy được liên kết bằng job ID,
SHA, revision và manifest. Không phát hành log thô. Độ trễ nhận bản backup
và thời gian restore không cho biết số giao dịch đã mất.

## Hậu kiểm vận hành sau bàn giao

Sau rollout riêng Grafana, quan sát ở tuổi Pod 5 phút 22 giây. Ready 1/1,
0 restart, EndpointSlice ready, API health database ok, dashboard platform
11 panel, datasource Prometheus OK và hai target Production up qua proxy.
memory.current 499781632 byte gồm file 268705792 byte. max và oom_kill
trong memory.events đều 0, full avg60 0,01%. Chưa phải thử tải dài hạn.
Ansible chạy lại changed=0. Backup SQLite mã hóa chưa thử restore.

Không chạy lại pipeline live. Kiểm thử code guard DB trong container tạm
trên snapshot backend của GitLab main với ba file test đã sửa đạt 34 test,
coverage 91,67%. Cần review trước khi merge.

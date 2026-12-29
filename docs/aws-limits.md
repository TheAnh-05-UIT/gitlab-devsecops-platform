# Giới hạn của Learner Lab

Kiểm ngày 2026-12-30, vùng us-east-1. "Mô phỏng" là kết quả của
`aws iam simulate-principal-policy`, chưa phải lần gọi thật.

## S3

`voclabs` là role của người dùng và Terraform. `LabRole` là role mà VM gitlab nhận qua
LabInstanceProfile. Hai role cho kết quả giống nhau.

| Nhóm quyền | Dùng ở bước | Kết quả |
|---|---|---|
| Tạo, liệt kê bucket, đọc vùng | 1, 2 | Được |
| Đọc, ghi versioning, mã hóa, chặn public, tag | 1, 2 | Được |
| Đọc, ghi lifecycle và bucket policy | 2, 5 | Được |
| Đọc, ghi, xóa object; đọc và xóa phiên bản cũ; tag object | 1, 2, 5, 7 | Được |
| Upload nhiều phần, đọc checksum (`GetObjectAttributes`) | 2, 5, 7 | Được |
| `GetBucketObjectLockConfiguration` | Không cần | **Bị SCP cấm**, đã gặp thật |
| `PutBucketObjectLockConfiguration` | Không cần | **Bị SCP cấm** |

Không bước nào thiếu quyền bắt buộc. Hai hệ quả:

- AWS provider đọc Object Lock mỗi khi refresh `aws_s3_bucket`, nên resource này luôn
  lỗi 403. Bucket được tạo bằng `scripts/ensure-bucket.sh`. Backend S3 của Terraform
  không dùng Object Lock nên vẫn chạy.
- Không khóa chống xóa được cho backup. Versioning cứu được khi xóa nhầm, nhưng không
  chặn được người có quyền xóa cả phiên bản cũ.

## Dịch vụ khác

| Việc | Kết quả |
|---|---|
| 52 quyền EC2 mà Terraform cần (VPC, security group, VM, EBS, Elastic IP) | Được, theo mô phỏng |
| Gắn LabInstanceProfile vào VM | Được, theo mô phỏng và dry run |
| Tạo Route 53 zone và bản ghi | Bị từ chối, dùng dnsmasq thay |
| Tạo IAM user | Bị từ chối, và dự án cũng không dùng |

## Rủi ro LabInstanceProfile (đã chấp nhận)

VM gitlab cần ghi backup ra S3. Lab không cho tạo role hẹp hơn, nên VM này nhận
LabRole với quyền rất rộng, gồm cả xóa EC2 và object S3 của mọi dự án trong account.

**Nếu VM gitlab bị chiếm quyền,** kẻ tấn công có thể xóa VM và backup, kể cả của dự án
khác. Người dùng đã chấp nhận rủi ro này ngày 2026-12-30.

Giảm nhẹ:

- Chỉ VM gitlab được gắn. build-runner và k3s-1 không có quyền AWS nào.
- IMDSv2 bắt buộc, hop limit 1, nên container trên VM không lấy được credentials.
- GitLab chỉ mở cổng 443 cho admin_cidr và hai security group nội bộ.
- Backup mã hóa bằng khóa công khai, nên lấy được file cũng không đọc được.

Còn lại: không ngăn được việc xóa backup. Muốn chắc hơn thì chép định kỳ một bản
backup về máy cá nhân.

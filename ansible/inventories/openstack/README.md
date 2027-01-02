# Inventory OpenStack

Chỉ sau khi đối chiếu UUID với project được duyệt, dùng báo cáo JSON đã lọc
theo fixture tổng hợp trong scripts/openstack/tests/test_preflight.py.
Không dùng bản xuất thô, credential, user-data hoặc state. Từ root repo chạy
`python3 -B scripts/openstack/preflight.py inventory --project "$PROJECT_UUID" < "$REPORT"`.
Xem kết quả trước khi lưu cục bộ vào hosts.json (Git ignore, umask 077).
Nếu kiểm tra thất bại giữ nguyên inventory cũ. Không redirect trực tiếp đè file cũ.
Tên host gitlab, runner, k3s thuộc profile mới. Chỉ dùng -i tường minh và playbook
OpenStack đã duyệt. Không chạy site.yml hoặc integrations.yml AWS trên inventory này.
Bộ kiểm tra yêu cầu sg-default cùng SG theo vai trò. Đây là giả định cần xác nhận
với quản trị mạng, chưa chứng minh nội dung rule, owner thực hay kết nối SSH.

Xem [inventory minh họa](hosts.example.yml) để kiểm tra cấu trúc. File mẫu không chứa khóa SSH và không cấp quyền triển khai.

# Kế hoạch bước 8: review app

- Mỗi MR một Helm release `mr-<số>` trong namespace `review`, có PostgreSQL riêng, link
  `https://mr-<số>.apps.devsecops.internal`.
- Runner `review` ở namespace `review-runner`, danh tính riêng, chỉ có Role trong
  `review`. Token kéo image cũng riêng, chỉ đọc được image của app.
- ResourceQuota và LimitRange: tối đa 16 pod, 3 GiB RAM, 5 đĩa.
- Xóa: `on_stop` khi MR đóng hoặc merge, `auto_stop_in` 2 ngày khi hết hạn.
- Pod review không ra internet, không tới được database production và staging.

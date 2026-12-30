# shellcheck shell=bash
# Chọn bản backup GitLab. Chỉ để source.

# latest_gitlab_backup <s3://bucket> <máy>: in id bản mới nhất do đúng máy đó tạo.
# Máy cũ bị bật lại có thể đẩy dữ liệu cũ lên S3 với giờ mới hơn, nên giờ mới nhất chưa đủ.
# Bản không ghi máy tạo (trước 2026-12-30) bị bỏ qua: muốn dùng thì chỉ đích danh id.
latest_gitlab_backup() {
  local ids id manifest host
  # Chỉ tính bản có manifest: đã tải lên đủ và đã kiểm checksum.
  ids="$(aws s3 ls --recursive "$1/gitlab-config/")" || return 1
  ids="$(grep -oE '[0-9]{8}T[0-9]{6}Z/manifest\.json' <<<"$ids" | cut -d/ -f1 | sort -r)"
  for id in $ids; do
    # Không đọc được thì dừng, không âm thầm lùi về bản cũ hơn.
    manifest="$(aws s3 cp --only-show-errors "$1/gitlab-config/$id/manifest.json" -)" || return 1
    host="$(jq -r '.host // "không rõ"' <<<"$manifest")" || return 1
    if [[ "$host" == "$2" ]]; then
      echo "$id"
      return 0
    fi
    echo "Bỏ qua $id: máy tạo là $host, không phải $2" >&2
  done
  echo "Không có backup nào do $2 tạo. Muốn dùng bản khác thì ghi rõ id." >&2
  return 1
}

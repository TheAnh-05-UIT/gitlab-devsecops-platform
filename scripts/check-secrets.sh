#!/usr/bin/env bash
# Kiểm secrets.env mà không in giá trị.
#   scripts/check-secrets.sh            chỉ kiểm có điền và đúng dạng
#   scripts/check-secrets.sh --send     gửi thử heartbeat, và tin Telegram nếu có điền
#   scripts/check-secrets.sh --chat-id  in chat ID của người vừa nhắn cho bot
set -uo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/lib/secrets.sh"

mode="${1:-}"
case "$mode" in
  "" | --send | --chat-id) ;;
  *) echo "Dùng: $0 [--send|--chat-id]" >&2; exit 2 ;;
esac

if [[ ! -r "$user_secrets" ]]; then
  echo "THIẾU  $user_secrets, xem secrets.env.example"
  exit 1
fi

failures=0
fail() { echo "THIẾU  $1"; failures=$((failures + 1)); }

mode_bits="$(stat -c %a "$user_secrets")"
if [[ "$mode_bits" == 600 ]]; then echo "OK     quyền file 0600"; else fail "quyền file là $mode_bits, cần 600"; fi

# URL chứa token nên truyền qua stdin, tránh lộ trong danh sách tiến trình.
fetch() { printf 'url = "%s"\n' "$1" | curl -sS --max-time 15 --config - "${@:2}" 2>/dev/null; }

token="$(secret "$user_secrets" TELEGRAM_BOT_TOKEN)"
api="https://api.telegram.org/bot$token"

if [[ "$mode" == --chat-id ]]; then
  chats="$(fetch "$api/getUpdates" |
    jq -r '[.result[]? | (.message // .my_chat_member // empty) | .chat | "\(.id)  \(.title // .first_name // "")"] | unique[]' 2>/dev/null)"
  if [[ -n "$chats" ]]; then
    echo "$chats"
    exit 0
  fi
  echo "Không thấy tin nào. Kiểm lại token, nhắn cho bot một tin rồi chạy lại." >&2
  exit 1
fi

# check <TÊN> <regex>
check() {
  local value
  value="$(secret "$user_secrets" "$1")"
  if [[ -z "$value" ]]; then fail "$1 chưa điền"
  elif [[ "$value" =~ $2 ]]; then echo "OK     $1 đúng dạng"
  else fail "$1 sai dạng"; fi
}
# Telegram là tùy chọn: dịch vụ heartbeat tự gửi email. Đã điền một thì phải đủ cả hai.
telegram=""
if [[ -n "$token$(secret "$user_secrets" TELEGRAM_CHAT_ID)" ]]; then
  telegram=1
  check TELEGRAM_BOT_TOKEN '^[0-9]+:[A-Za-z0-9_-]{30,}$'
  check TELEGRAM_CHAT_ID '^-?[0-9]+$'
else
  echo "BỎ QUA Telegram chưa điền, cảnh báo đi qua email của dịch vụ heartbeat"
fi
heartbeats=(HEARTBEAT_URL_GITLAB HEARTBEAT_URL_PRODUCTION HEARTBEAT_URL_DB_BACKUP)
for name in "${heartbeats[@]}"; do check "$name" '^https://[^[:space:]\"\\]+$'; done

repeated="$(for name in "${heartbeats[@]}"; do secret "$user_secrets" "$name"; done | grep . | sort | uniq -d)"
[[ -z "$repeated" ]] || fail "có HEARTBEAT_URL giống nhau, mỗi tên cần một check riêng"

if [[ "$mode" == --send && "$failures" -eq 0 ]]; then
  if [[ -n "$telegram" ]]; then
    reply="$(fetch "$api/sendMessage" --data-urlencode "chat_id=$(secret "$user_secrets" TELEGRAM_CHAT_ID)" \
      --data-urlencode "text=gitlab-devsecops-platform: tin thử")"
    if [[ "$(jq -r '.ok' <<<"$reply" 2>/dev/null)" == true ]]; then
      echo "OK     đã gửi tin Telegram thử"
    else
      fail "Telegram từ chối: $(jq -r '.description // "không rõ"' <<<"$reply" 2>/dev/null || echo "không kết nối được")"
    fi
  fi
  for name in "${heartbeats[@]}"; do
    # healthchecks.io trả HTTP 200 kèm "not found" khi URL sai.
    if reply="$(fetch "$(secret "$user_secrets" "$name")" --fail)" &&
      [[ "$reply" != *"not found"* && "$reply" != *"rate limited"* ]]; then
      echo "OK     $name nhận tín hiệu"
    else
      fail "$name không trả lời thành công"
    fi
  done
fi

[[ "$failures" -eq 0 ]]

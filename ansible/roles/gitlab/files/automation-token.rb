# Mật khẩu root và token quản trị cho scripts/gitlab-setup.py. Cả hai giá trị do
# generate-secrets.sh sinh.
user = User.find_by_username!('root')
user.password = user.password_confirmation = ENV.fetch('ROOT_PASSWORD')
user.password_automatically_set = false
user.save!

# Xóa hẳn bản cũ: bản đã thu hồi vẫn giữ chỗ của cùng giá trị token.
user.personal_access_tokens.where(name: 'automation').delete_all
token = user.personal_access_tokens.build(
  name: 'automation',
  scopes: %w[api admin_mode sudo],
  expires_at: 180.days.from_now
)
token.organization = user.organization if token.respond_to?(:organization=)
token.set_token(ENV.fetch('AUTOMATION_TOKEN'))
token.save!

# Kiểm tra từ checkout sạch

## Chuẩn bị có Internet

Dùng Linux x86-64, Bash và hai checkout cùng cấp. Các test hợp đồng đọc trực tiếp ../event-registration/ci và check-source.sh render chart của ứng dụng. Ref dưới đây trùng với bản cố định trong [workflow](../.github/workflows/validate.yml).

    git clone https://github.com/TheAnh-05-UIT/gitlab-devsecops-platform.git
    git clone https://github.com/TheAnh-05-UIT/event-registration.git
    git -C event-registration switch --detach 1895b90f908393b5806eab7b8cd32a724c927d35
    cd gitlab-devsecops-platform

Trên Ubuntu 26.04 với Python 3.14 có venv bên cạnh Python hệ thống, chuẩn bị môi trường riêng. GitHub Actions dùng setup-python cho Python 3.14. Bubblewrap dùng /usr/bin/python3 từ 3.11 trở lên với module hệ thống, không dùng venv.

    sudo apt-get update
    sudo apt-get install -y git make curl unzip jq shellcheck age bubblewrap python3-yaml python3-jinja2
    python3.14 -m venv "$HOME/.venvs/platform"
    source "$HOME/.venvs/platform/bin/activate"
    python -m pip install ansible-core==2.22.0 ansible-lint==26.11.1 PyYAML Jinja2
    ansible-galaxy collection install -r ansible/requirements.yml

Dùng Terraform 1.17.2, Helm 4.3.2 và Gitleaks 8.30.1. Xem [workflow](../.github/workflows/validate.yml) để đối chiếu checksum.

    export RUNNER_TEMP=$(mktemp -d)
    (
      set -eu
      mkdir "$RUNNER_TEMP/bin"
      cd "$RUNNER_TEMP/bin"
      curl -fsSLo helm.tgz https://get.helm.sh/helm-v4.3.2-linux-amd64.tar.gz
      echo 'd1c0278d46beab79582d7e50f5b3dc206944ba8e577cde618513fd07daa53983  helm.tgz' | sha256sum -c -
      tar -xzf helm.tgz --strip-components=1 linux-amd64/helm
      curl -fsSLo leaks.tgz https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz
      echo '551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb  leaks.tgz' | sha256sum -c -
      tar -xzf leaks.tgz gitleaks
      curl -fsSLo terraform.zip https://releases.hashicorp.com/terraform/1.17.2/terraform_1.17.2_linux_amd64.zip
      echo 'e6f16b2f0b137ee5729caa8c4e79a3bae4ee261acd198a1fcfa8584a6296605b  terraform.zip' | sha256sum -c -
      unzip terraform.zip terraform
    ) && export PATH="$RUNNER_TEMP/bin:$PATH"

## Preflight và kiểm tra offline

    export CHECKPOINT_DISABLE=1
    make -f Makefile.openstack preflight
    make -f Makefile.openstack check
    make -f Makefile.openstack regression
    gitleaks dir --redact .
    gitleaks git --redact --log-opts=--all .

Check tự chạy preflight, unittest, các hợp đồng trong Bubblewrap, syntax và lint Ansible, ShellCheck, render Helm, fmt, link Markdown nội bộ và kiểm tra source. Preflight thử tạo namespace thật. Workflow dùng profile bwrap-userns-restrict từ gói AppArmor của Ubuntu 26.04 để Bubblewrap có thể cấu hình loopback trong namespace riêng. Nếu host chặn unshare, dùng máy Linux có chính sách cho phép Bubblewrap. Không bỏ sandbox. Regression chạy các fixture AWS với lệnh thay thế và plan Terraform local. Không cần AWS CLI, OpenRC, Docker hoặc SSH cho hai target này.

## Terraform

    bash scripts/openstack/check-terraform.sh

Script chỉ sao chép file cấu hình và lockfile vào thư mục tạm, init không backend, validate ba root OpenStack và chạy mock plan cho ingress và storage. Mặc định init tải provider từ Internet. Để chạy ngắt mạng, chuẩn bị mirror trước với Terraform trên cùng kiến trúc.

    mirror=$(mktemp -d)
    terraform -chdir=terraform/envs/openstack providers mirror "$mirror"
    # Sau khi ngắt mạng
    TF_CLI_ARGS_init="-plugin-dir=$mirror" bash scripts/openstack/check-terraform.sh

## Application và live

Để kiểm thử PostgreSQL disposable, clone main ứng dụng mới vào thư mục khác và theo [hướng dẫn ứng dụng](https://github.com/TheAnh-05-UIT/event-registration/blob/main/docs/testing.md) sau khi hai bản cập nhật được công bố. Ref cố định phía trên phục vụ kiểm tra tương thích Platform.

GitHub Actions chỉ kiểm tra source. GitLab CI/CD quản lý triển khai. Xem [runbook](openstack/operations.md) cho kiểm tra dịch vụ có quyền truy cập. Makefile mặc định và scripts/verify* thuộc AWS legacy, có thể ghi dữ liệu thật. Không chạy make verify trên checkout offline.

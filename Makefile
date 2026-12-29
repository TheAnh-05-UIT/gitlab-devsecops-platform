SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help
MAKEFLAGS += --no-print-directory

LAB       := terraform/envs/lab
BOOTSTRAP := terraform/bootstrap
TF        := terraform -chdir=$(LAB)
PLANFILE  := lab.tfplan
PLAYBOOK  := cd ansible && ansible-playbook site.yml

.PHONY: help bootstrap plan apply inventory configure verify stop start destroy

help: ## Liệt kê các lệnh
	@grep -hE '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

$(LAB)/terraform.tfvars:
	@echo "Thiếu $@. Hãy chép từ $@.example rồi sửa." >&2; exit 1

$(LAB)/backend.hcl:
	@echo "Thiếu $@. Hãy chạy make bootstrap." >&2; exit 1

# Dùng chung tfvars với envs/lab nên Terraform cảnh báo về biến thừa, bỏ qua được.
bootstrap: | $(LAB)/terraform.tfvars ## Tạo bucket chứa state (một lần), cấu hình backend
	terraform -chdir=$(BOOTSTRAP) init -input=false
	terraform -chdir=$(BOOTSTRAP) apply -compact-warnings -var-file=$(CURDIR)/$(LAB)/terraform.tfvars
	terraform -chdir=$(BOOTSTRAP) output -raw backend_config > $(LAB)/backend.hcl.tmp
	mv $(LAB)/backend.hcl.tmp $(LAB)/backend.hcl
	$(TF) init -input=false -backend-config=backend.hcl

plan: | $(LAB)/terraform.tfvars $(LAB)/backend.hcl ## Xem thay đổi hạ tầng
	$(TF) plan

# Lập plan ra file, chặn nếu có xóa hay thay thế, rồi apply đúng file đó.
# $(1): tham số thêm cho terraform plan. File plan có thể chứa dữ liệu nhạy cảm.
define guarded_apply
	@umask 077; trap 'rm -f $(LAB)/$(PLANFILE)' EXIT; \
	$(TF) plan -input=false $(1) -out=$(PLANFILE); \
	$(TF) show -json $(PLANFILE) | scripts/check-plan.sh; \
	$(TF) apply -input=false $(PLANFILE)
endef

apply: | $(LAB)/terraform.tfvars $(LAB)/backend.hcl ## Tạo hoặc cập nhật hạ tầng, dừng nếu có xóa hay thay thế
	$(call guarded_apply)

inventory: ## Sinh inventory cho Ansible từ terraform output
	@scripts/generate-inventory.sh

configure: ## Chạy playbook baseline trên 3 VM
	$(PLAYBOOK)

verify: ## Nghiệm thu mục 1 đến 10
	@scripts/verify.sh

stop: ## Tắt 3 VM để tiết kiệm, giữ đĩa và Elastic IP
	@eval "$$($(TF) output -json | jq -r '@sh "p=\(.aws.value.profile) r=\(.aws.value.region) ids=\([.vms.value[].instance_id] | join(" "))"')"; \
	aws ec2 stop-instances --profile "$$p" --region "$$r" --instance-ids $$ids --query 'StoppingInstances[].[InstanceId,CurrentState.Name]' --output text; \
	aws ec2 wait instance-stopped --profile "$$p" --region "$$r" --instance-ids $$ids; \
	echo "Đã tắt."

# IP public của build-runner đổi sau mỗi lần tắt, nên phải cập nhật state và inventory.
start: ## Bật 3 VM, cập nhật IP public và inventory
	@eval "$$($(TF) output -json | jq -r '@sh "p=\(.aws.value.profile) r=\(.aws.value.region) ids=\([.vms.value[].instance_id] | join(" "))"')"; \
	aws ec2 start-instances --profile "$$p" --region "$$r" --instance-ids $$ids --query 'StartingInstances[].[InstanceId,CurrentState.Name]' --output text; \
	aws ec2 wait instance-status-ok --profile "$$p" --region "$$r" --instance-ids $$ids
	$(call guarded_apply,-refresh-only)
	@$(MAKE) inventory

destroy: ## Xóa hạ tầng và dữ liệu trên đĩa, giữ bucket state
	$(TF) destroy
	rm -f ansible/inventory/hosts.json ansible/.known_hosts

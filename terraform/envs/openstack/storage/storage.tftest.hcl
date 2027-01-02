mock_provider "openstack" {}
override_data {
  target = data.openstack_compute_instance_v2.target["gitlab"]
  values = { name = "Gitlab", availability_zone = "az-03" }
}
override_data {
  target = data.openstack_compute_instance_v2.target["k3s"]
  values = { name = "k3s", availability_zone = "az-03" }
}
variables {
  storage_review = {
    project_id   = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    approved     = true
    free_gib     = 40
    cinder_zones = { gitlab = "az-03", k3s = "az-03" }
  }
}
run "approved_storage" {
  command = plan
  assert {
    condition = (
      length(openstack_blockstorage_volume_v3.data) == 2 &&
      openstack_blockstorage_volume_v3.data["gitlab"].size == 20 &&
      openstack_blockstorage_volume_v3.data["k3s"].size == 10 &&
      alltrue([for v in openstack_blockstorage_volume_v3.data : v.volume_type == "ssd"]) &&
      openstack_compute_volume_attach_v2.data["gitlab"].instance_id == "00000066-0000-4000-8000-000000000000" &&
      openstack_compute_volume_attach_v2.data["k3s"].instance_id == "0000006c-0000-4000-8000-000000000000"
    )
    error_message = "Incorrect data disk or attachment target."
  }
}
run "reject_insufficient_reserve" {
  command = plan
  variables {
    storage_review = {
      project_id   = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      approved     = true
      free_gib     = 39
      cinder_zones = { gitlab = "az-03", k3s = "az-03" }
    }
  }
  expect_failures = [openstack_blockstorage_volume_v3.data]
}

run "maintenance_reserve" {
  command = plan
  variables {
    storage_review = {
      project_id   = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      approved     = true
      free_gib     = 10
      existing     = { gitlab = "fixture-gitlab", k3s = "fixture-k3s" }
      cinder_zones = { gitlab = "az-03", k3s = "az-03" }
    }
  }
  assert {
    condition     = local.additional_gib == 0
    error_message = "Existing allocations must not consume quota twice."
  }
}
run "partial_reserve" {
  command = plan
  variables {
    storage_review = {
      project_id   = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      approved     = true
      free_gib     = 19
      existing     = { gitlab = "fixture-gitlab" }
      cinder_zones = { gitlab = "az-03", k3s = "az-03" }
    }
  }
  expect_failures = [openstack_blockstorage_volume_v3.data]
}

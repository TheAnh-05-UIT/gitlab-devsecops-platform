"""Chạy lệnh trên VM từ script Python, qua scripts/lib/vm.sh."""

import subprocess

from gitlab import REPO


def vm(host, script, check=True, timeout=300):
    """Đưa script qua stdin nên không phải lo dấu nháy. Trả về stdout."""
    result = subprocess.run(
        ["bash", "-c", f'source "{REPO}/scripts/lib/vm.sh"; vm_ssh "$0" sudo bash -s', host],
        input=script, capture_output=True, text=True, timeout=timeout,
    )
    if check and result.returncode != 0:
        raise AssertionError(f"{host}: mã {result.returncode}\n{result.stdout}{result.stderr}")
    return result.stdout


def kubectl(arguments, stdin="", check=True, timeout=300):
    script = f"k3s kubectl {arguments}"
    if stdin:
        script += f" <<'MANIFEST'\n{stdin}\nMANIFEST\n"
    return vm("k3s-1", script, check, timeout)

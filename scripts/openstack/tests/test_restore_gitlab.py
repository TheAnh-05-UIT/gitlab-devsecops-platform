"""Offline regression for Bash/Ruby boundaries. No daemon, keys or live restore."""
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'restore-gitlab.sh'


class RestoreGitLab(unittest.TestCase):
    def test_quoting(self):
        broken = "run gitlab-rails runner project=Project.find_by_full_path('platform/event-registration')"
        result = subprocess.run(['bash', '-n'], input=broken, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('(', result.stderr)
        subprocess.run(['bash', '-n', SCRIPT], check=True)

    def test_restore_and_cleanup(self):
        source = SCRIPT.read_text()
        cleanup = source[source.index('cleanup()'):source.index('mount_check()')]
        tail = source[source.index("echo 'Waiting for isolated GitLab'"):]
        run = source[source.index('\nrun()'):source.index('\nready()')]
        mock = r"""
set -Eeuo pipefail
cid=$(printf '%064d' 1)
mode='' key=fixture source_dir=fixture stamp=20270101T192445Z
ready() { :; }
age() { echo fixture; }
sleep() { :; }
docker() {
    echo "$*" >> calls
    case $1 in
        stop) return 0 ;;
        ps)
            if [[ ! -e removing ]]; then touch removing; echo "$cid"; fi
            return 0 ;;
        exec) shift ;;
        *) return 9 ;;
    esac
    if [[ $1 == -i ]]; then shift; fi
    [[ $1 == "$cid" ]] || return 10
    shift
    case $1 in
        sh) sh -n -c "$3" && cat >/dev/null ;;
        gitlab-backup) [[ $fail != backup ]] ;;
        gitlab-rails)
            [[ $# == 3 && $2 == runner && $3 == - ]] || return 11
            cat > payload
            [[ $fail != rails ]] ;;
        /opt/gitlab/embedded/bin/ruby) cat > blobs; [[ $fail != blobs ]] ;;
        gitlab-ctl|gitlab-rake|mkdir|chown) return 0 ;;
        *) return 12 ;;
    esac
}
"""
        for failure in ('none', 'backup', 'rails', 'blobs'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                logs = root / '.git/openstack'
                logs.mkdir(parents=True)
                result = subprocess.run(['bash', '-c', 'fail='+failure+'\n'+mock+cleanup+run+"\n"+tail],
                                        cwd=root, capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, failure == 'none', result.stderr)
                self.assertEqual(bool(list(logs.iterdir())), failure == 'none')
                calls = (root/'calls').read_text()
                self.assertIn('stop -t 10', calls)
                self.assertEqual(calls.count('ps -aq'), 2)
                self.assertIn('gitlab-backup restore BACKUP=20270101T192445Z force=yes', calls)
                if failure != 'backup':
                    self.assertIn("commit('main')", (root/'payload').read_text())

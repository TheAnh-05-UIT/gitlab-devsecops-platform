from datetime import timedelta
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import backup_destination as b


class Destination(unittest.TestCase):
    def test_retention(self):
        current = b.now()
        stamps = [(current-timedelta(days=i)).strftime(b.STAMP) for i in range(40)]
        expired = b.retention(stamps,current)
        self.assertTrue(expired)
        self.assertFalse(set(expired).intersection(stamps[:7]))
        weeks = { (current-timedelta(days=i)).isocalendar()[:2]
                  for i,s in enumerate(stamps) if s not in expired }
        self.assertEqual(len(weeks),4)

    def test_receipts_and_age(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest, receipts = root/'dest', root/'catalog'
            dest.mkdir()
            self.assertTrue(b.audit('storage',dest,receipts)['overdue'])
            key = root/'test-key'
            recipient = root/'recipient'
            subprocess.run(['age-keygen','-o',str(key)],capture_output=True,check=True)
            with recipient.open('wb') as output:
                subprocess.run(['age-keygen','-y',str(key)],stdout=output,check=True)
            for kind in ('storage','adoption'):
                source = b.folder(root,kind)/b.bundle.PARTS[kind][0]
                source.write_bytes(b'fixture only')
                with patch.multiple(b, HOME=root, DEST=dest, RECIPIENT=recipient, CATALOG=receipts, RESERVE=1024):
                    target = b.backup_state(kind)
                self.assertEqual(source.read_bytes(), b'fixture only')
                self.assertFalse(b.audit(kind,dest,receipts)['overdue'])
                self.assertTrue(b.audit(kind,dest,receipts,b.now()+timedelta(hours=27))['overdue'])
                (target/'manifest.json').write_text('{}')
                with self.assertRaises(ValueError):
                    b.audit(kind,dest,receipts)

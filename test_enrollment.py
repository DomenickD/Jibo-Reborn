"""No real device, no microphone, no network. Run with Python 3.13."""
import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import lab_model as m
import lab_checks as checks

def release():
    return dict(tag_name=m.TAG,published_at='2026-11-04',assets=[
        dict(name=m.ARCHIVE.name,size=52943,digest='sha256:'+m.SHA)])

class EnrollmentTests(unittest.TestCase):
    def test_no_write(self):
        for case in ['stock','mismatch','wipe','early']:
            r=m.run(case)
            self.assertEqual((r['outcome'],r['registrations'],r['after']),('Blocked',0,r['before']))
    def test_no_implied_support(self):
        self.assertEqual(m.compatibility('2.0.0')[0],'Unverified')
        self.assertEqual(m.compatibility('3.8.3')[0],'Unknown build')
        self.assertEqual(m.run('success','2.0.1')['outcome'],'Blocked')
    def test_idempotent(self):
        a,b=m.run('success'),m.run('again')
        self.assertEqual((a['after'],a['registrations']),(b['after'],1))
    def test_snapshot(self):
        for case in ['undo','lost','unavailable','change']:
            r=m.run(case)
            self.assertEqual(r['after'],r['before'])
            self.assertEqual(r['mode'],'Stock')
    def test_corruption(self):
        self.assertEqual(m.run('badcopy')['outcome'],'Halted')
    def test_recover_enrolled_checkpoint(self):
        for case in ['power','reboot','wrong','tamper','unsigned']:
            r=m.run(case)
            self.assertEqual(r['after'],r['checkpoint'])
            self.assertEqual(r['mode'],'Enrolled')
            self.assertEqual(r['revision'],0)
    def test_repeat_revision(self):
        self.assertEqual(m.run('retry')['after'],m.run('upgrade')['after'])
        self.assertEqual(m.run('retry')['outcome'],'Rejected')
    def test_all(self):
        self.assertEqual(len(m.suite()),18)
        for r in m.suite():
            self.assertTrue(r['passed'],r['case'])
            self.assertEqual(r['owner_before'],r['owner_after'])
    def test_package(self):
        self.assertEqual(m.verify_server(),14)
        with tempfile.TemporaryDirectory(dir=m.WORK) as tmp:
            p=Path(tmp)/'fixture'
            p.write_bytes(m.ARCHIVE.read_bytes())
            self.assertTrue(m.check_file(p,m.SHA)[0])
            b=bytearray(p.read_bytes());b[-1]^=1;p.write_bytes(b)
            self.assertFalse(m.check_file(p,m.SHA)[0])
            with self.assertRaises(ValueError):m.verify_server(p)
            with self.assertRaises(ValueError):m.check_file(p,'zz')
    def test_metadata(self):
        self.assertEqual(checks.inspect(m.HEAD,[release()])['status'],'Matches baseline')
        self.assertEqual(checks.inspect('c'*40,[release()])['status'],'Review required')
        changed=release();changed.update(tag_name='runtime-preview-99999',published_at='2099-01-01')
        self.assertEqual(checks.inspect(m.HEAD,[changed,release()])['status'],'Review required')
        for key,value in [('size',0),('name','other.zip'),('digest','sha256:'+'0'*64)]:
            modified=release();modified['assets'][0][key]=value
            self.assertEqual(checks.inspect(m.HEAD,[modified])['status'],'Review required')
        with self.assertRaises(ValueError):checks.inspect(m.HEAD,[])
    def test_offline(self):
        with patch.object(checks,'fetch',side_effect=AssertionError('Unexpected remote request')):
            with tempfile.TemporaryDirectory(dir=m.WORK) as tmp,patch.object(checks,'REPORT',Path(tmp)/'report.txt'):
                checks.review(None)
                self.assertIn('NO WRITE',checks.REPORT.read_text(encoding='utf8'))

if __name__=='__main__':unittest.main(verbosity=2)

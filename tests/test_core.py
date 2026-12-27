import os
import tempfile
import unittest
os.environ['ZENXCLOUD_DB']=tempfile.mktemp(suffix='.sqlite3')
os.environ['ZENXCLOUD_ADMIN_PASSWORD']='test-password'
from app.server import parse_ranges,fmt_ranges,overlap
class CoreTests(unittest.TestCase):
    def test_ranges(self): self.assertEqual(fmt_ranges(parse_ranges('25565,25566-25570')),'25565-25570')
    def test_reserved(self):
        with self.assertRaises(ValueError): parse_ranges('7500')
    def test_overlap(self):
        self.assertTrue(overlap([(10,20)],[(20,30)])); self.assertFalse(overlap([(10,19)],[(20,30)]))
if __name__=='__main__': unittest.main()

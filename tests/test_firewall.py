import importlib.util, os, sqlite3, tempfile, unittest
from unittest.mock import patch
from subprocess import CompletedProcess

SPEC=importlib.util.spec_from_file_location("zx_reconciler","scripts/reconcile-firewall.py")
mod=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(mod)

class FirewallRenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.NamedTemporaryFile(delete=False); self.tmp.close()
        mod.DB=self.tmp.name; mod.PUBLIC="203.0.113.10"; mod.WAN="ens3"; mod.WG="wg0"
        c=sqlite3.connect(mod.DB)
        c.executescript("""
        CREATE TABLE nodes(id TEXT, overlay_ip TEXT, enabled INTEGER);
        CREATE TABLE rules(ports TEXT, proto TEXT, local_port INTEGER, node_id TEXT, enabled INTEGER);
        INSERT INTO nodes VALUES('n1','10.77.0.2',1);
        INSERT INTO rules VALUES('40000-40002','tcp',5000,'n1',1);
        INSERT INTO rules VALUES('40100','udp',NULL,'n1',1);
        """)
        c.commit(); c.close()
    def tearDown(self):
        os.unlink(self.tmp.name)
    @patch.object(mod.subprocess,'run')
    def test_render_maps_ranges_and_protocols(self, run):
        run.return_value=CompletedProcess(args=[],returncode=0,stdout="1\n",stderr="")
        text=mod.render()
        self.assertIn("tcp dport 40000 dnat to 10.77.0.2:5000",text)
        self.assertIn("tcp dport 40002 dnat to 10.77.0.2:5002",text)
        self.assertIn("udp dport 40100 dnat to 10.77.0.2:40100",text)
        self.assertIn("masquerade",text)
    @patch.object(mod.subprocess,'run')
    def test_requires_ip_forwarding(self, run):
        run.return_value=CompletedProcess(args=[],returncode=0,stdout="0\n",stderr="")
        with self.assertRaises(RuntimeError): mod.render()

if __name__=="__main__": unittest.main()

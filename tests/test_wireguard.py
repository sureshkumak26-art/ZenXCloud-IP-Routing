import base64
import unittest
from subprocess import CompletedProcess
from unittest.mock import patch
from app.server import Login, NodeIn, ToggleIn, WireGuardRegister, create_node, delete_node, login, register_wireguard, db

class WireGuardLifecycleTests(unittest.TestCase):
    def test_node_peer_registers_and_is_removed_on_revoke(self):
        admin=login(Login(username="admin",password="test-password"))
        created=create_node(NodeIn(name="wg-lifecycle-test",assigned_ports="42000-42005"),authorization="Bearer "+admin["token"])
        token=created["node_token"]
        public_key=base64.b64encode(b"z"*32).decode()
        with patch("app.server.subprocess.run",return_value=CompletedProcess(args=[],returncode=0,stdout="",stderr="")) as run:
            result=register_wireguard(WireGuardRegister(public_key=public_key),authorization="Bearer "+token)
            self.assertTrue(result["ok"])
            self.assertTrue(result["persistent"])
            self.assertEqual(run.call_count,3)
        with db() as c:
            saved=c.execute("SELECT wg_public_key FROM nodes WHERE id=?",(created["node"]["id"],)).fetchone()
            self.assertEqual(saved["wg_public_key"],public_key)
        with patch("app.server.subprocess.run",return_value=CompletedProcess(args=[],returncode=0,stdout="",stderr="")) as run:
            revoked=delete_node(ToggleIn(id=created["node"]["id"]),authorization="Bearer "+admin["token"])
            self.assertTrue(revoked["wireguard_peer_removed"])
            self.assertEqual(run.call_count,3)

if __name__=="__main__": unittest.main()

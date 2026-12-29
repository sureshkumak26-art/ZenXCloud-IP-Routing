import unittest
from app.server import Login, NodeIn, Heartbeat, db, login, create_node, heartbeat

class LocalNodeTests(unittest.TestCase):
    def test_local_vps_node_issues_installer_and_records_heartbeat_inventory(self):
        admin=login(Login(username='admin',password='test-password'))
        created=create_node(NodeIn(name='Local VPS Test',assigned_ports='43000-43010',node_type='local',public_ip='203.0.113.20',region='Delhi, India'),authorization='Bearer '+admin['token'])
        self.assertEqual(created['node']['node_type'],'local')
        self.assertIn('one-click-node.sh',created['install_command'])
        result=heartbeat(Heartbeat(hostname='local-vps-test',public_ip='203.0.113.20',os_info='Ubuntu 22.04',cpu_count=4,ram_mb=8192,disk_gb=80),authorization='Bearer '+created['node_token'])
        self.assertTrue(result['ok'])
        with db() as c:
            row=c.execute('SELECT node_type,public_ip,os_info,cpu_count,ram_mb,disk_gb,last_seen FROM nodes WHERE id=?',(created['node']['id'],)).fetchone()
        self.assertEqual(row['node_type'],'local')
        self.assertEqual(row['public_ip'],'203.0.113.20')
        self.assertEqual(row['os_info'],'Ubuntu 22.04')
        self.assertEqual(row['cpu_count'],4)
        self.assertGreater(row['last_seen'],0)

if __name__=='__main__': unittest.main()
[exit status 0]
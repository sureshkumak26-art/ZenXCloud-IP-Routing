import unittest
import os
from app.server import Login, db, login
from app.customer_portal import CustomerIn, create_customer
from app.transit_ip import ProviderIn, IPIn, AssignIPIn, create_provider, add_transit_ip, assign_transit_ip, customer_transit_ips, list_providers

class TransitIPTests(unittest.TestCase):
    def test_admin_imports_ip_and_customer_sees_assignment(self):
        admin = login(Login(username="admin", password="test-password"))
        auth_admin = "Bearer " + admin["token"]
        provider = create_provider(ProviderIn(name="Manual upstream test", provider_type="manual"), authorization=auth_admin)
        os.environ["ZENXCLOUD_SECRET"] = "test-secret-that-is-long-enough-for-fernet-123456"
        secured = create_provider(ProviderIn(name="API upstream test", provider_type="generic_rest", api_base="https://api.example.test/v1", api_key="provider-secret-value"), authorization=auth_admin)
        providers = list_providers(authorization=auth_admin)["providers"]
        secure_row = next(x for x in providers if x["id"] == secured["provider_id"])
        self.assertTrue(secure_row["credential_configured"])
        self.assertNotIn("credential_enc", secure_row)
        customer_name = "transit_customer_test"
        with db() as c:
            c.execute("DELETE FROM users WHERE username=?", (customer_name,))
        created = create_customer(CustomerIn(username=customer_name, password="long-test-password-456", full_name="Transit Test Customer", plan_id="starter"), authorization=auth_admin)
        ip = add_transit_ip(IPIn(provider_id=provider["provider_id"], address="198.51.100.15", prefix=24, gateway="198.51.100.1"), authorization=auth_admin)
        assign_transit_ip(AssignIPIn(ip_id=ip["ip_id"], customer_id=created["customer"]["id"]), authorization=auth_admin)
        customer = login(Login(username=customer_name, password="long-test-password-456"))
        visible = customer_transit_ips(authorization="Bearer " + customer["token"])
        self.assertEqual(len(visible["ips"]), 1)
        self.assertEqual(visible["ips"][0]["address"], "198.51.100.15")
        self.assertEqual(visible["ips"][0]["status"], "assigned")

if __name__ == "__main__":
    unittest.main()

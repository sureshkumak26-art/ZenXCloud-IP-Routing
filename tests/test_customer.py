import unittest
from app.server import Login, db, login
from app.customer_portal import CustomerIn, create_customer, customer_overview, PublicRegistrationIn, public_register, pending_registrations, RegistrationStatusIn, registration_status

class CustomerPortalTests(unittest.TestCase):
    def test_public_registration_waits_for_admin_approval(self):
        username="public_signup_zenx"
        with db() as c: c.execute("DELETE FROM users WHERE username=?",(username,))
        result=public_register(PublicRegistrationIn(username=username,password="strong-test-password-123",full_name="Public Signup",plan_id="starter"))
        self.assertTrue(result["approval_required"])
        admin=login(Login(username="admin",password="test-password"))
        pending=pending_registrations(authorization="Bearer "+admin["token"])
        row=next(x for x in pending["registrations"] if x["username"]==username)
        approved=registration_status(RegistrationStatusIn(customer_id=row["customer_id"],status="active"),authorization="Bearer "+admin["token"])
        self.assertEqual(approved["status"],"active")
        customer=login(Login(username=username,password="strong-test-password-123"))
        self.assertEqual(customer["role"],"customer")

    def test_customer_can_be_created_and_sign_in_to_scoped_portal(self):
        admin=login(Login(username="admin",password="test-password"))
        username="customer_test_zenx"
        with db() as c:
            c.execute("DELETE FROM users WHERE username=?",(username,))
        created=create_customer(CustomerIn(username=username,password="long-test-password-123",full_name="Test Customer",plan_id="starter"),authorization="Bearer "+admin["token"])
        self.assertTrue(created["ok"])
        customer=login(Login(username=username,password="long-test-password-123"))
        self.assertEqual(customer["role"],"customer")
        overview=customer_overview(authorization="Bearer "+customer["token"])
        self.assertEqual(overview["customer"]["username"],username)
        self.assertEqual(overview["nodes"],[])
        self.assertEqual(overview["rules"],[])

if __name__=="__main__": unittest.main()
[exit status 0]
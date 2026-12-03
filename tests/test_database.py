import tempfile
import unittest
from pathlib import Path

from app.database import Database

class DatabaseWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "test.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_first_run_has_categories_and_default_pin(self):
        self.assertGreaterEqual(len(self.db.categories()), 4)
        self.assertTrue(self.db.verify_pin("1234"))

    def test_sale_expense_and_cash_close(self):
        category = self.db.categories()[0]
        self.db.save_product(None, category["id"], "شاورما دجاج", "Chicken Shawarma", 35000)
        product = self.db.products(category["id"])[0]
        session_id = self.db.open_session(500000)
        self.db.add_sale(session_id, [{
            "id": product["id"], "name": product["name_ar"],
            "price_cents": product["price_cents"], "quantity": 2
        }])
        self.db.add_expense(session_id, "أجور العمال", 20000, "اختبار")
        totals = self.db.session_totals(session_id)
        self.assertEqual(totals["expected"], 550000)
        closed = self.db.close_session(session_id, 549000)
        self.assertEqual(closed["variance"], -1000)
        self.assertIsNone(self.db.current_session())

    def test_historical_sale_keeps_name_and_price_snapshot(self):
        category = self.db.categories()[0]
        self.db.save_product(None, category["id"], "قديم", "Old", 10000)
        product = self.db.products(category["id"])[0]
        session_id = self.db.open_session(0)
        self.db.add_sale(session_id, [{
            "id": product["id"], "name": "Old", "price_cents": 10000, "quantity": 1
        }])
        self.db.save_product(product["id"], category["id"], "جديد", "New", 25000)
        with self.db.connect() as con:
            row = con.execute("SELECT product_name,unit_price_cents FROM sale_items").fetchone()
        self.assertEqual((row["product_name"], row["unit_price_cents"]), ("Old", 10000))

    def test_backup_and_restore_integrity(self):
        self.db.set_setting("restaurant_name", "Test Restaurant")
        backup = Path(self.temp.name) / "backup.sqlite3"
        self.db.backup(backup)
        self.db.set_setting("restaurant_name", "Changed")
        self.db.restore(backup)
        self.assertEqual(self.db.setting("restaurant_name"), "Test Restaurant")

if __name__ == "__main__":
    unittest.main()

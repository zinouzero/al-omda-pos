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

    def test_pin_storage_uses_salted_pbkdf2_and_supports_legacy_upgrade(self):
        stored = self.db.setting("cashier_pin_hash")
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))
        self.assertEqual(len(stored.split("$")[1]), 32)
        with self.db.connect() as con:
            con.execute("UPDATE settings SET value=? WHERE key='cashier_pin_hash'",
                        (__import__("hashlib").sha256(b"2468").hexdigest(),))
        self.assertTrue(self.db.verify_pin("2468"))
        self.assertTrue(self.db.setting("cashier_pin_hash").startswith("pbkdf2_sha256$"))
        self.assertFalse(self.db.verify_pin("wrong"))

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

    def test_void_sale_requires_reason_and_updates_cash_totals(self):
        session_id = self.db.open_session(10000)
        sale_id = self.db.add_sale(session_id, [{
            "id": None, "name": "Shawarma", "price_cents": 25000, "quantity": 2
        }])
        self.assertEqual(self.db.session_totals(session_id)["expected"], 60000)
        with self.assertRaisesRegex(ValueError, "void_reason_required"):
            self.db.void_sale(sale_id, "")
        amount = self.db.void_sale(sale_id, "Customer cancelled")
        self.assertEqual(amount, 50000)
        self.assertEqual(self.db.session_totals(session_id)["expected"], 10000)
        with self.db.connect() as con:
            sale = con.execute("SELECT status FROM sales WHERE id=?", (sale_id,)).fetchone()
            audit = con.execute(
                "SELECT details FROM audit_log WHERE action='sale_voided'"
            ).fetchone()
        self.assertEqual(sale["status"], "voided")
        self.assertIn("Customer cancelled", audit["details"])
        with self.assertRaisesRegex(ValueError, "sale_not_active"):
            self.db.void_sale(sale_id, "Duplicate attempt")

    def test_void_sale_is_rejected_after_session_closes(self):
        session_id = self.db.open_session(10000)
        sale_id = self.db.add_sale(session_id, [{
            "id": None, "name": "Drink", "price_cents": 1000, "quantity": 1
        }])
        self.db.close_session(session_id, 11000)
        with self.assertRaisesRegex(ValueError, "sale_session_not_open"):
            self.db.void_sale(sale_id, "Late correction")

    def test_category_edit_and_safe_deactivation(self):
        category = self.db.categories()[0]
        self.db.update_category(category["id"], "السندويتشات المعدلة", "Updated sandwiches")
        updated = next(x for x in self.db.categories() if x["id"] == category["id"])
        self.assertEqual(updated["name_ar"], "السندويتشات المعدلة")
        self.db.save_product(None, category["id"], "منتج", "Product", 100)
        with self.assertRaisesRegex(ValueError, "category_has_active_products"):
            self.db.deactivate_category(category["id"])
        product = self.db.products(category["id"])[0]
        self.db.deactivate_product(product["id"])
        self.db.deactivate_category(category["id"])
        self.assertNotIn(category["id"], [x["id"] for x in self.db.categories()])

    def test_fixed_amount_discount_and_cash_ledger(self):
        sid = self.db.open_session(10000)
        sale_id = self.db.add_sale(sid, [
            {"id": None, "name": "Cola", "price_cents": 9000, "quantity": 3}
        ], discount_cents=5000)
        self.assertEqual(self.db.session_totals(sid)["sales"], 22000)
        with self.db.connect() as con:
            sale = con.execute("SELECT total_cents,discount_cents FROM sales WHERE id=?", (sale_id,)).fetchone()
        self.assertEqual((sale["total_cents"], sale["discount_cents"]), (22000, 5000))
        self.db.add_expense(sid, "Transport", 2000, "Delivery")
        ledger = self.db.cash_ledger(sid)
        self.assertEqual(len(ledger), 3)
        self.assertEqual(ledger[-1]["transaction_type"], "opening")
        self.assertEqual(ledger[0]["resulting_balance_cents"], 30000)
        self.assertEqual(ledger[-1]["resulting_balance_cents"], 10000)
        self.assertEqual(self.db.integrity_check(), "ok")

    def test_discount_cannot_be_negative_or_exceed_subtotal(self):
        sid = self.db.open_session(0)
        item = [{"id": None, "name": "Cola", "price_cents": 9000, "quantity": 1}]
        for discount in (-1, 9001):
            with self.assertRaisesRegex(ValueError, "invalid_discount"):
                self.db.add_sale(sid, item, discount_cents=discount)
        self.assertEqual(self.db.session_order_count(sid), 0)

    def test_latest_completed_sale_lookup_skips_newer_voided_sales(self):
        sid=self.db.open_session(10000)
        first=self.db.add_sale(sid,[{
            "id":None,"name":"First","price_cents":1000,"quantity":1
        }])
        second=self.db.add_sale(sid,[{
            "id":None,"name":"Second","price_cents":2000,"quantity":1
        }])
        self.db.void_sale(second,"Cancelled after checkout")
        self.assertEqual(self.db.latest_completed_sale_id(),first)

    def test_void_sale_records_reversal_in_cash_ledger(self):
        sid = self.db.open_session(1000)
        sale_id = self.db.add_sale(sid, [{"id": None, "name": "Tea", "price_cents": 500, "quantity": 2}])
        self.db.void_sale(sale_id, "Mistake")
        ledger = self.db.cash_ledger(sid)
        self.assertEqual(ledger[0]["transaction_type"], "sale_void")
        self.assertEqual(ledger[0]["amount_cents"], -1000)
        self.assertEqual(ledger[0]["resulting_balance_cents"], 1000)

    def test_product_sales_report_groups_names_and_excludes_voided_sales(self):
        category = self.db.categories()[0]
        self.db.save_product(None, category["id"], "كولا", "كولا", 9000)
        self.db.save_product(None, category["id"], "شاورما", "شاورما", 35000)
        products = self.db.products(category["id"])
        cola, shawarma = products[0], products[1]
        sid = self.db.open_session(10000)
        first_sale = self.db.add_sale(sid, [
            {"id": cola["id"], "name": "كولا", "price_cents": 9000, "quantity": 3},
            {"id": shawarma["id"], "name": "شاورما", "price_cents": 35000, "quantity": 2},
        ])
        second_sale = self.db.add_sale(sid, [
            {"id": cola["id"], "name": "كولا", "price_cents": 9000, "quantity": 4},
        ])
        self.db.void_sale(second_sale, "Test reversal")
        today = __import__("datetime").date.today().isoformat()
        rows = {row["product_name"]: row for row in self.db.report_product_totals(today, today)}
        self.assertEqual(rows["كولا"]["quantity"], 3)
        self.assertEqual(rows["كولا"]["total"], 27000)
        self.assertEqual(rows["شاورما"]["quantity"], 2)
        self.assertEqual(rows["شاورما"]["total"], 70000)

    def test_current_session_opening_is_not_aggregated_with_previous_sessions(self):
        first = self.db.open_session(7000000)
        self.db.close_session(first, 7000000)
        current = self.db.open_session(500000)
        self.assertEqual(self.db.current_session()["opening_cash_cents"], 500000)
        self.assertEqual(self.db.session_totals(current)["opening"], 500000)
    def test_backup_and_restore_integrity(self):
        self.db.set_setting("restaurant_name", "Test Restaurant")
        backup = Path(self.temp.name) / "backup.sqlite3"
        self.db.backup(backup)
        self.db.set_setting("restaurant_name", "Changed")
        self.db.restore(backup)
        self.assertEqual(self.db.setting("restaurant_name"), "Test Restaurant")

    def test_closed_session_rejects_new_sales_and_expenses(self):
        session_id = self.db.open_session(10000)
        self.db.close_session(session_id, 10000)
        with self.assertRaisesRegex(ValueError, "cash_session_not_open"):
            self.db.add_sale(session_id, [{
                "id": 1, "name": "Test", "price_cents": 100, "quantity": 1
            }])
        with self.assertRaisesRegex(ValueError, "cash_session_not_open"):
            self.db.add_expense(session_id, "Other", 100, "")

    def test_rejects_invalid_sale_and_expense_values(self):
        session_id = self.db.open_session(0)
        with self.assertRaisesRegex(ValueError, "empty_order"):
            self.db.add_sale(session_id, [])
        with self.assertRaisesRegex(ValueError, "invalid_sale_item"):
            self.db.add_sale(session_id, [{
                "id": 1, "name": "Test", "price_cents": -10, "quantity": 1
            }])
        with self.assertRaisesRegex(ValueError, "invalid_expense"):
            self.db.add_expense(session_id, "Other", 0, "")

    def test_closing_session_is_audited_and_cannot_be_repeated(self):
        session_id = self.db.open_session(5000)
        self.db.close_session(session_id, 5000)
        with self.db.connect() as con:
            actions = [r["action"] for r in con.execute(
                "SELECT action FROM audit_log ORDER BY id"
            )]
        self.assertIn("session_opened", actions)
        self.assertIn("session_closed", actions)
        with self.assertRaisesRegex(ValueError, "cash_session_not_open"):
            self.db.close_session(session_id, 5000)

    def test_product_image_is_copied_into_managed_app_data(self):
        category = self.db.categories()[0]
        original = Path(self.temp.name) / "outside-image.jpg"
        original.write_bytes(b"test-image")
        self.db.save_product(None, category["id"], "صورة", "Image", 100, str(original))
        product = self.db.products(category["id"])[0]
        stored = Path(product["image_path"])
        self.assertTrue(stored.exists())
        self.assertEqual(stored.parent, Path(self.temp.name) / "product_images")
        original.unlink()
        self.assertTrue(stored.exists())

    def test_zip_backup_restores_product_images_and_database(self):
        category = self.db.categories()[0]
        original = Path(self.temp.name) / "product.jpg"
        original.write_bytes(b"image-content")
        self.db.save_product(None, category["id"], "منتج", "Product", 500, str(original))
        saved_image = Path(self.db.products(category["id"])[0]["image_path"])
        archive = Path(self.temp.name) / "full-backup.zip"
        self.db.set_setting("restaurant_name", "Archived Restaurant")
        branding = Path(self.temp.name) / "branding"
        branding.mkdir()
        logo = branding / "logo.png"
        logo.write_bytes(b"logo-content")
        self.db.set_setting("logo_path", str(logo))
        self.db.backup(archive)
        self.db.set_setting("restaurant_name", "New Name")
        saved_image.unlink()
        logo.unlink()
        self.db.restore(archive)
        restored = self.db.products(category["id"])[0]
        self.assertEqual(self.db.setting("restaurant_name"), "Archived Restaurant")
        self.assertTrue(Path(restored["image_path"]).exists())
        self.assertEqual(Path(restored["image_path"]).read_bytes(), b"image-content")
        restored_logo = Path(self.db.setting("logo_path"))
        self.assertTrue(restored_logo.exists())
        self.assertEqual(restored_logo.read_bytes(), b"logo-content")
    def test_expense_history_filters_full_calendar_date_range(self):
        sid = self.db.open_session(0)
        first = self.db.add_expense(sid, "Utilities", 1000, "first")
        second = self.db.add_expense(sid, "Cleaning", 2000, "second")
        third = self.db.add_expense(sid, "Maintenance", 3000, "third")
        with self.db.connect() as con:
            con.execute("UPDATE expenses SET created_at=? WHERE id=?", ("2026-12-01T10:00:00", first))
            con.execute("UPDATE expenses SET created_at=? WHERE id=?", ("2026-12-05T10:00:00", second))
            con.execute("UPDATE expenses SET created_at=? WHERE id=?", ("2026-12-10T10:00:00", third))
        rows = self.db.report_expenses("2026-12-03", "2026-12-08")
        self.assertEqual([row["id"] for row in rows], [second])
        self.assertEqual(self.db.report_expenses("2026-12-01", "2026-12-10")[0]["id"], third)

    def test_sales_history_returns_more_than_recent_sales_limit(self):
        sid = self.db.open_session(0)
        created = []
        for index in range(205):
            created.append(self.db.add_sale(sid, [{
                "id": None, "name": f"Order {index}", "price_cents": 100, "quantity": 1
            }]))
        self.assertEqual(len(self.db.recent_sales(200)), 200)
        history = self.db.sales_history()
        self.assertEqual(len(history), 205)
        self.assertEqual(history[0]["id"], created[-1])
        self.assertEqual(history[-1]["id"], created[0])
        self.assertEqual([row["id"] for row in self.db.sales_history(str(created[0]))], [created[0]])


if __name__ == "__main__":
    unittest.main()

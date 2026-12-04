import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QTableWidget

from app.database import Database
from app.main import CheckoutDialog, MainWindow, money


class POSUserInterfaceSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.temp.name) / "ui.sqlite3")
        previous = self.db.open_session(7_000_000)
        self.db.close_session(previous, 7_000_000)
        self.db.open_session(500_000)
        self.window = MainWindow(self.db)
        self.app.processEvents()

    def tearDown(self):
        self.window._switching = True
        self.window.close()
        self.temp.cleanup()

    def test_reports_have_named_separate_tabs_and_readonly_tables(self):
        self.assertEqual(self.window.report_tabs.count(), 4)
        self.assertEqual(
            [self.window.report_tabs.tabText(i) for i in range(4)],
            ["الملخص", "المنتجات المباعة", "جلسات الصندوق", "أرشيف المبيعات"],
        )
        for table in (
            self.window.product_totals_table,
            self.window.sessions_table,
            self.window.sales_table,
        ):
            self.assertFalse(table.verticalHeader().isVisible())
            self.assertEqual(table.editTriggers(), QTableWidget.NoEditTriggers)

    def test_dashboard_shows_only_current_session_opening_amount(self):
        text = self.window.cash_summary.text()
        self.assertIn("5,000.00 DA", text)
        self.assertNotIn("70,000.00 DA", text)
        self.assertIn("الرصيد المتوقع حالياً", text)

    def test_sales_kpi_opens_products_sold_tab(self):
        self.window.sales_metric.click()
        self.assertEqual(self.window.report_tabs.currentIndex(), 1)

    def test_checkout_recalculates_final_total_and_expected_cash(self):
        dialog = CheckoutDialog(
            [{"name": "كولا", "price_cents": 9_000, "quantity": 3}],
            27_000,
            500_000,
            True,
            self.window,
        )
        self.assertEqual(dialog.cash_after.text(), "5,270.00 DA")
        dialog.discount.setValue(50)
        self.assertEqual(dialog.total.text(), "220.00 DA")
        self.assertEqual(dialog.cash_after.text(), "5,220.00 DA")
        dialog.reject()

    def test_da_formatting_uses_integer_cents(self):
        self.assertEqual(money(150_000), "1,500.00 DA")
        self.assertEqual(money(-100_000), "-1,000.00 DA")
        self.assertEqual(self.window.exp_amount.suffix(), "")
        checkout = CheckoutDialog(
            [{"name": "كولا", "price_cents": 9_000, "quantity": 1}],
            9_000, 500_000, True, self.window,
        )
        self.assertEqual(checkout.discount.suffix(), "")
        checkout.reject()


if __name__ == "__main__":
    unittest.main()

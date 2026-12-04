import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QTableWidget, QLabel

from app.database import Database
from app.branding import BRAND_NAME_AR, BRAND_NAME_EN, brand_logo_image
from app.main import (AmountDialog, CheckoutDialog, MainWindow, ReceiptPreviewDialog, WindowsTitleBarFilter, install_windows_titlebar_filter, build_app_icon, money)


class POSUserInterfaceSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        install_windows_titlebar_filter(cls.app)
        cls.app.setWindowIcon(build_app_icon())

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

    def test_fixed_restaurant_identity_and_uploaded_logo_are_loaded(self):
        self.assertEqual(self.window.brand_label.text(), BRAND_NAME_AR)
        self.assertEqual(self.window.windowTitle(), f"{BRAND_NAME_AR} — نظام نقاط البيع")
        self.assertFalse(self.window.brand_logo_label.pixmap().isNull())
        self.assertFalse(brand_logo_image().isNull())

    def test_pos_has_only_real_categories_and_starts_with_first_category(self):
        categories = self.db.categories()
        self.assertEqual(len(self.window.category_buttons), len(categories))
        self.assertTrue(all(button.text() != "الكل" for button in self.window.category_buttons))
        self.assertEqual(self.window.category_id, categories[0]["id"])
        self.assertEqual(
            [button.text() for button in self.window.category_buttons],
            [category["name_ar"] for category in categories],
        )
        self.assertTrue(self.window.category_buttons[0].isChecked())

    def test_product_cards_expand_and_reflow_for_available_width(self):
        category_id = self.db.categories()[0]["id"]
        self.db.save_product(None, category_id, "شاورما دجاج", "Chicken shawarma", 45000)
        self.db.save_product(None, category_id, "شاورما لحم", "Meat shawarma", 55000)
        self.db.save_product(None, category_id, "بطاطا", "Fries", 20000)
        self.window.refresh_products()
        self.assertEqual(len(self.window.product_cards), 3)
        for card in self.window.product_cards:
            self.assertGreaterEqual(card.minimumWidth(), 245)
            self.assertGreaterEqual(card.minimumHeight(), 228)
        self.window.products_scroll.resize(900, 600)
        self.window.relayout_product_cards()
        self.assertEqual(self.window.products_grid.count(), 3)

    def test_receipt_preview_switches_between_58mm_80mm_and_a4(self):
        previews = {
            58: "<html><body>58 mm ticket preview</body></html>",
            80: "<html><body>80 mm ticket preview</body></html>",
            -1: "<html><body>A4 receipt preview</body></html>",
        }
        dialog = ReceiptPreviewDialog(previews, 80, True, brand_logo_image(), self.window)
        self.assertEqual(dialog.paper_width.currentData(), 80)
        self.assertIn("80 mm ticket preview", dialog.preview.toHtml())
        dialog.paper_width.setCurrentIndex(dialog.paper_width.findData(58))
        self.assertEqual(dialog.paper_width.currentData(), 58)
        self.assertIn("58 mm ticket preview", dialog.preview.toHtml())
        dialog.paper_width.setCurrentIndex(dialog.paper_width.findData(-1))
        self.assertEqual(dialog.paper_width.currentData(), -1)
        self.assertIn("A4 receipt preview", dialog.preview.toHtml())
        dialog.reject()

    def test_receipt_html_contains_brand_logo_order_lines_and_totals(self):
        sale = {
            "id": 17,
            "created_at": "2026-12-04T17:35:42",
            "total_cents": 24_000,
            "discount_cents": 3_000,
        }
        items = [{
            "product_name": "شاورما دجاج",
            "quantity": 2,
            "unit_price_cents": 13_500,
            "line_total_cents": 27_000,
        }]
        html_80 = self.window.build_receipt_html(sale, items, 80)
        html_58 = self.window.build_receipt_html(sale, items, 58)
        self.assertIn("brand-logo", html_80)
        self.assertIn(BRAND_NAME_AR, html_80)
        self.assertIn("Receipt #: ", html_80)
        self.assertIn("27,000.00 DA", html_80)
        self.assertIn("24,000.00 DA", html_80)
        self.assertIn("شاورما دجاج", html_58)
        self.assertIn("Unit: ", html_58)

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

    def test_dashboard_shows_four_separate_current_session_amounts(self):
        self.assertIn("رقم 2", self.window.cash_session_heading.text())
        self.assertEqual(self.window.cash_opening_value.text(), "5,000.00 DA")
        self.assertEqual(self.window.cash_sales_value.text(), "0.00 DA")
        self.assertEqual(self.window.cash_expenses_value.text(), "0.00 DA")
        self.assertEqual(self.window.cash_expected_value.text(), "5,000.00 DA")
        self.assertNotIn("70,000.00 DA", self.window.cash_summary.text() if hasattr(self.window.cash_summary, "text") else "")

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

    def test_amount_dialog_has_fixed_currency_badge_outside_input(self):
        dialog = AmountDialog(
            "إغلاق الصندوق",
            "عدّ النقود الموجودة فعلياً في الصندوق",
            rtl=True,
            hint="الرصيد المتوقع: 5,000.00 DA",
        )
        self.assertEqual(dialog.amount.suffix(), "")
        self.assertEqual(dialog.amount.minimumHeight(), 58)
        badge = dialog.findChild(QLabel, "currencyBadge")
        self.assertIsNotNone(badge)
        self.assertEqual(badge.text(), "DA")
        dialog.reject()

    def test_windows_titlebar_filter_is_installed_for_all_top_level_dialogs(self):
        self.assertIsInstance(self.app._windows_titlebar_filter, WindowsTitleBarFilter)
        self.assertFalse(self.app.windowIcon().isNull())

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

import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QTableWidget, QLabel, QTabWidget, QPushButton, QDialog, QMessageBox
from PySide6.QtCore import QUrl
from PySide6.QtGui import QTextDocument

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
        self.current_session = self.db.open_session(500_000)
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
        self.assertGreaterEqual(self.window.category_buttons[0].minimumWidth(),148)
        self.assertEqual(self.window.category_scroll.verticalScrollBarPolicy(),self.window.category_scroll.ScrollBarAlwaysOff)
        self.assertEqual(self.window.category_scroll.horizontalScrollBarPolicy(),self.window.category_scroll.ScrollBarAsNeeded)

    def test_pos_product_search_filters_globally_across_categories(self):
        categories=self.db.categories()
        first,second=categories[0],categories[1]
        self.db.save_product(None,first["id"],"شاورما دجاج","Chicken shawarma",45000)
        self.db.save_product(None,second["id"],"عصير برتقال","Orange juice",20000)
        self.window.product_search.setText("عصير")
        self.app.processEvents()
        self.assertEqual(len(self.window.product_cards),1)
        self.assertIn("عصير برتقال",self.window.product_cards[0].toolTip())
        self.window.product_search.clear()
        self.app.processEvents()
        self.assertGreaterEqual(len(self.window.product_cards),1)

    def test_cart_shows_unit_price_and_supports_direct_quantity_edit(self):
        category=self.db.categories()[0]
        self.db.save_product(None,category["id"],"كولا","Cola",9000)
        product=self.db.products(category["id"])[0]
        self.window.add_to_cart(product)
        self.assertEqual(self.window.cart_table.columnCount(),4)
        self.assertEqual(self.window.cart_table.horizontalHeaderItem(2).text(),"سعر الوحدة")
        self.assertEqual(self.window.cart_table.item(0,2).text(),"90.00 DA")
        with patch("app.main.QInputDialog.getInt",return_value=(3,True)):
            self.window.edit_cart_quantity(0,1)
        self.assertEqual(self.window.cart[product["id"]]["quantity"],3)
        self.assertEqual(self.window.cart_table.item(0,3).text(),"270.00 DA")

    def test_sales_archive_search_filters_by_sale_id_and_date(self):
        self.db.add_sale(self.current_session,[{"id":None,"name":"كولا","price_cents":9000,"quantity":1}])
        self.window.update_report()
        sale_date=self.window.sales_table.item(0,1).text()
        self.window.sales_search.setText(sale_date)
        self.app.processEvents()
        self.assertFalse(self.window.sales_table.isRowHidden(0))
        self.window.sales_search.setText("not-a-sale")
        self.app.processEvents()
        self.assertTrue(self.window.sales_table.isRowHidden(0))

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

    def test_receipt_preview_opens_without_printer_and_disables_print(self):
        html = "<html><body><table><tr><td>Thermal receipt</td></tr></table></body></html>"
        dialog = ReceiptPreviewDialog(
            html, 58, True, brand_logo_image(), self.window,
            printer_name="", printer_available=False,
        )
        self.assertEqual(dialog.paper_width, 58)
        self.assertIn("Thermal receipt", dialog.preview.toHtml())
        logo_resource=dialog.preview.document().resource(QTextDocument.ImageResource,QUrl("brand-logo"))
        self.assertFalse(logo_resource.isNull())
        self.assertFalse(dialog.print_button.isEnabled())
        self.assertIn("لم يتم العثور على طابعة", dialog.printer_label.text())
        dialog.request_print()
        self.assertFalse(dialog.print_requested)
        dialog.reject()

    def test_receipt_preview_print_action_accepts_when_printer_is_available(self):
        html = "<html><body>Receipt ready</body></html>"
        dialog = ReceiptPreviewDialog(
            html, 80, True, brand_logo_image(), self.window,
            printer_name="Thermal POS 80mm", printer_available=True,
        )
        self.assertTrue(dialog.print_button.isEnabled())
        dialog.print_button.click()
        self.assertTrue(dialog.print_requested)
        self.assertEqual(dialog.result(), dialog.Accepted)

    def test_receipt_html_uses_aligned_80mm_table_and_compact_58mm_items(self):
        sale = {
            "id": 17,
            "created_at": "2026-12-04T17:35:42",
            "total_cents": 24_000,
            "discount_cents": 3_000,
            "status": "completed",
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
        self.assertIn("رقم الوصل", html_80)
        self.assertIn("سعر الوحدة", html_80)
        self.assertIn("135.00", html_80)
        self.assertIn("دج", html_80)
        self.assertIn("unicode-bidi:isolate", html_80)
        self.assertIn("270.00", html_80)
        self.assertIn("240.00", html_80)
        self.assertIn("شاورما دجاج", html_58)
        self.assertIn("2</span> ×", html_58)
        self.assertIn("135.00", html_58)
        self.assertNotIn("display:flex", html_58)
        self.assertNotIn("display:flex", html_80)
        self.assertIn("04/12/2026", html_80)
        self.assertIn("17:35:42", html_80)

    def test_voided_sale_receipt_is_visibly_marked(self):
        sale = {
            "id": 9,
            "created_at": "2026-12-04T17:35:42",
            "total_cents": 1000,
            "discount_cents": 0,
            "status": "voided",
        }
        html = self.window.build_receipt_html(sale, [], 80)
        self.assertIn("عملية بيع ملغاة", html)

    def test_archive_print_action_uses_the_selected_sale_id(self):
        sale_id = self.db.add_sale(
            self.current_session,
            [{"id": None, "name": "شاورما", "price_cents": 45000, "quantity": 1}],
        )
        self.window.update_report()
        self.assertEqual(self.window.sales_table.rowCount(), 1)
        self.window.sales_table.setCurrentCell(0, 0)
        self.app.processEvents()
        self.assertEqual(self.window.sales_table.currentRow(), 0)
        with patch.object(self.window, "print_sale_receipt") as print_receipt:
            self.window.print_selected_sale_receipt()
        print_receipt.assert_called_once_with(sale_id)

    def test_last_receipt_skips_newer_voided_sales(self):
        completed_id = self.db.add_sale(
            self.current_session,
            [{"id": None, "name": "شاورما", "price_cents": 45000, "quantity": 1}],
        )
        voided_id = self.db.add_sale(
            self.current_session,
            [{"id": None, "name": "مشروب", "price_cents": 10000, "quantity": 1}],
        )
        self.db.void_sale(voided_id, "Test void")
        with patch.object(self.window, "print_sale_receipt") as print_receipt:
            self.window.print_last_receipt()
        print_receipt.assert_called_once_with(completed_id)

    def test_receipt_preview_still_opens_when_windows_has_no_default_printer(self):
        sale_id=self.db.add_sale(
            self.current_session,
            [{"id":None,"name":"شاورما","price_cents":45000,"quantity":1}],
        )
        class NullPrinterInfo:
            def isNull(self):
                return True
        with patch("app.main.QPrinterInfo.defaultPrinter",return_value=NullPrinterInfo()):
            with patch("app.main.ReceiptPreviewDialog") as preview_dialog:
                preview_dialog.return_value.exec.return_value=QDialog.Rejected
                self.window.print_sale_receipt(sale_id)
        preview_dialog.assert_called_once()
        args,kwargs=preview_dialog.call_args
        self.assertEqual(args[1],80)
        self.assertFalse(kwargs["printer_available"])

    def test_unknown_printer_width_is_reported_as_fallback_not_detected(self):
        html="<html><body>Receipt</body></html>"
        dialog=ReceiptPreviewDialog(
            html,80,True,brand_logo_image(),self.window,
            printer_name="Office printer",printer_available=True,
            paper_width_detected=False,
        )
        self.assertIn("لم يعلن التعريف عرض الرول",dialog.printer_label.text())
        dialog.reject()

    def test_thermal_paper_width_detection_reads_driver_roll_size(self):
        class Size:
            def __init__(self, width, height):
                self._width, self._height = width, height
            def width(self):
                return self._width
            def height(self):
                return self._height
        class Page:
            def size(self, unit):
                return Size(80.0, 180.0)
        class PrinterInfo:
            def isNull(self):
                return False
            def printerName(self):
                return "Generic Thermal Printer"
            def supportedPageSizes(self):
                return [Page()]
        self.assertEqual(self.window.detect_receipt_paper_width(PrinterInfo()), 80)

    def test_settings_are_split_into_focused_tabs(self):
        tabs=self.window.pages["settings"].findChild(QTabWidget)
        self.assertIsNotNone(tabs)
        self.assertEqual(tabs.count(),5)
        self.assertEqual(
            [tabs.tabText(i) for i in range(tabs.count())],
            ["المنتجات","الأصناف","المظهر والألوان","اللغة","النسخ والحماية"],
        )
        self.assertEqual(
            [self.window.product_table.horizontalHeaderItem(i).text() for i in range(3)],
            ["رقم","اسم المنتج","السعر"],
        )
        self.assertEqual(
            [self.window.category_table.horizontalHeaderItem(i).text() for i in range(2)],
            ["رقم","اسم الصنف"],
        )

    def test_language_switch_preserves_current_order_category_and_page(self):
        category_id=self.db.categories()[0]["id"]
        self.db.save_product(None,category_id,"شاورما","Shawarma",45000)
        product=self.db.products(category_id)[0]
        self.window.cart[product["id"]]={
            "id":product["id"],"name":"شاورما","price_cents":45000,"quantity":2
        }
        self.window.category_id=category_id
        self.window.show_page("reports")
        self.window.toggle_language()
        replacements=[
            widget for widget in self.app.topLevelWidgets()
            if isinstance(widget,MainWindow) and widget is not self.window
        ]
        self.assertTrue(replacements)
        replacement=replacements[-1]
        self.assertEqual(self.db.setting("language"),"en")
        self.assertEqual(replacement.cart[product["id"]]["quantity"],2)
        self.assertEqual(replacement.category_id,category_id)
        self.assertIs(replacement.stack.currentWidget(),replacement.pages["reports"])
        replacement._switching=True
        replacement.close()

    def test_checkout_has_three_explicit_paths(self):
        dialog=CheckoutDialog(
            [{"name":"كولا","price_cents":9000,"quantity":1}],
            9000,500000,True,self.window
        )
        self.assertEqual(dialog.print_and_confirm_button.text(),"تأكيد البيع وطباعة الوصل")
        self.assertEqual(dialog.confirm_button.text(),"تأكيد بدون طباعة")
        self.assertEqual(dialog.cancel_button.text(),"إلغاء")
        dialog.print_and_confirm_button.click()
        self.assertTrue(dialog.print_requested)
        self.assertEqual(dialog.result(),dialog.Accepted)

    def _prepare_checkout_cart(self):
        category_id=self.db.categories()[0]["id"]
        self.db.save_product(None,category_id,"شاورما","Shawarma",45000)
        product=self.db.products(category_id)[0]
        self.window.cart[product["id"]]={
            "id":product["id"],"name":product["name_ar"],
            "price_cents":product["price_cents"],"quantity":2
        }
        return product

    def test_manual_clear_cart_requires_confirmation(self):
        self.window.cart[99]={
            "id":99,"name":"منتج تجريبي","price_cents":10000,"quantity":1
        }
        with patch("app.main.QMessageBox.question",return_value=QMessageBox.No) as ask:
            self.window.clear_cart_button.click()
        ask.assert_called_once()
        self.assertIn(99,self.window.cart)
        with patch("app.main.QMessageBox.question",return_value=QMessageBox.Yes):
            self.window.clear_cart_button.click()
        self.assertFalse(self.window.cart)

    def test_confirm_and_print_records_sale_before_opening_receipt(self):
        self._prepare_checkout_cart()
        checkout=MagicMock()
        checkout.exec.return_value=QDialog.Accepted
        checkout.discount_cents=0
        checkout.print_requested=True
        with patch("app.main.CheckoutDialog",return_value=checkout):
            with patch.object(self.window,"print_sale_receipt") as print_receipt:
                self.window.confirm_sale()
        sale=self.db.recent_sales(1)[0]
        self.assertEqual(sale["status"],"completed")
        print_receipt.assert_called_once_with(sale["id"])
        self.assertFalse(self.window.cart)

    def test_confirm_without_print_records_sale_without_opening_receipt(self):
        self._prepare_checkout_cart()
        checkout=MagicMock()
        checkout.exec.return_value=QDialog.Accepted
        checkout.discount_cents=0
        checkout.print_requested=False
        with patch("app.main.CheckoutDialog",return_value=checkout):
            with patch.object(self.window,"print_sale_receipt") as print_receipt:
                self.window.confirm_sale()
        sale=self.db.recent_sales(1)[0]
        self.assertEqual(sale["status"],"completed")
        print_receipt.assert_not_called()
        self.assertFalse(self.window.cart)

    def test_cart_has_no_horizontal_scroll_and_fixed_numeric_columns(self):
        self.assertEqual(self.window.cart_table.horizontalScrollBarPolicy(), Qt.ScrollBarAlwaysOff)
        self.assertEqual(self.window.cart_table.columnWidth(1), 48)
        self.assertEqual(self.window.cart_table.columnWidth(2), 92)
        self.assertEqual(self.window.cart_table.columnWidth(3), 92)
        self.assertTrue(self.window.cart_table.wordWrap())

    def test_report_and_expense_periods_include_calendar_and_common_ranges(self):
        expected = ["اليوم", "أمس", "هذا الأسبوع", "الأسبوع الماضي",
                    "هذا الشهر", "الشهر الماضي", "هذه السنة", "فترة مخصصة"]
        self.assertEqual([self.window.period.itemText(i) for i in range(8)], expected)
        self.assertEqual([self.window.expense_period.itemText(i) for i in range(8)], expected)
        self.assertTrue(self.window.period_start.calendarPopup())
        self.assertTrue(self.window.expense_period_start.calendarPopup())

    def test_pos_cart_controls_have_accessible_tooltips(self):
        buttons=self.window.pages["pos"].findChildren(QPushButton)
        tooltips=[button.toolTip() for button in buttons]
        self.assertIn("زيادة الكمية المحددة",tooltips)
        self.assertIn("إنقاص الكمية المحددة",tooltips)
        self.assertIn("حذف المنتج المحدد من الطلب",tooltips)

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

    def test_cash_session_archive_includes_open_and_close_timestamps(self):
        self.assertEqual(self.window.sessions_table.columnCount(),10)
        self.assertEqual(self.window.sessions_table.horizontalHeaderItem(2).text(),"تاريخ الإغلاق")
        self.assertEqual(self.window.sessions_table.item(0,2).text(),"—")
        closed_at=self.window.sessions_table.item(1,2).text()
        self.assertRegex(closed_at,r"\d{2}/\d{2}/\d{4} — \d{2}:\d{2}:\d{2}")

    def test_dashboard_shows_four_separate_current_session_amounts(self):
        self.assertIn("رقم 2", self.window.cash_session_heading.text())
        self.assertEqual(self.window.cash_opening_value.text(), "5,000.00 DA")
        self.assertEqual(self.window.cash_sales_value.text(), "0.00 DA")
        self.assertEqual(self.window.cash_expenses_value.text(), "0.00 DA")
        self.assertEqual(self.window.cash_expected_value.text(), "5,000.00 DA")
        displayed_cash_values=" ".join(value.text() for value in self.window.cash_metric_values.values())
        self.assertNotIn("70,000.00 DA",displayed_cash_values)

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

from __future__ import annotations
import sys
import ctypes
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSize, QSizeF, QMarginsF, QUrl, QObject, QEvent, QDate
from PySide6.QtGui import QFont, QIcon, QTextDocument, QColor, QPainter, QPen, QPixmap, QPageSize, QPageLayout
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
import html
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QColorDialog,
    QLabel, QPushButton, QFrame, QStackedWidget, QLineEdit, QDialog, QDialogButtonBox,
    QSpinBox, QComboBox, QMessageBox, QInputDialog, QFileDialog, QScrollArea,
    QTableWidget, QTableWidgetItem, QFormLayout, QTabWidget, QToolButton, QHeaderView, QSizePolicy, QTextBrowser, QDateEdit, QTextEdit
)
from .database import Database
from .branding import BRAND_NAME_AR, BRAND_NAME_EN, brand_logo_image, brand_logo_pixmap

ORANGE = "#F28C28"
BG = "#191A1E"
PANEL = "#292A2F"
TEXT = "#F3F3F3"


def build_app_icon():
    pixmap=QPixmap(64,64)
    pixmap.fill(Qt.transparent)
    painter=QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor("#F28C28"),3))
    painter.setBrush(QColor("#292A2F"))
    painter.drawRoundedRect(4,4,56,56,13,13)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#F28C28"))
    painter.drawRoundedRect(15,15,34,13,4,4)
    painter.setBrush(QColor("#F3F3F3"))
    painter.drawRoundedRect(19,19,26,5,2,2)
    painter.setBrush(QColor("#F28C28"))
    painter.drawRoundedRect(13,34,38,5,2,2)
    painter.drawRoundedRect(15,43,11,8,2,2)
    painter.drawRoundedRect(38,43,11,8,2,2)
    painter.end()
    return QIcon(pixmap)

def _colorref(hex_color):
    value=int(hex_color.lstrip("#"),16)
    red=(value>>16)&255; green=(value>>8)&255; blue=value&255
    return red | (green<<8) | (blue<<16)

def apply_windows_titlebar(widget):
    """Apply the application's dark palette to the native Windows caption."""
    if sys.platform!="win32": return False
    try:
        hwnd=int(widget.winId())
        dwm=ctypes.WinDLL("dwmapi")
        dwm.DwmSetWindowAttribute.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_void_p,ctypes.c_uint]
        dwm.DwmSetWindowAttribute.restype=ctypes.c_long
        def set_attribute(attribute,value):
            native=ctypes.c_uint(value)
            return dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd),attribute,ctypes.byref(native),ctypes.sizeof(native))==0
        if not set_attribute(20,1):
            set_attribute(19,1)
        set_attribute(35,_colorref(BG))
        set_attribute(36,_colorref(TEXT))
        set_attribute(34,_colorref("#383A40"))
        return True
    except (AttributeError,OSError,TypeError,ValueError):
        return False

class WindowsTitleBarFilter(QObject):
    def eventFilter(self,watched,event):
        if event.type()==QEvent.Show and isinstance(watched,QWidget) and watched.isWindow():
            QTimer.singleShot(0,lambda target=watched: apply_windows_titlebar(target))
        return super().eventFilter(watched,event)

def install_windows_titlebar_filter(app):
    existing=getattr(app,"_windows_titlebar_filter",None)
    if existing is not None: return existing
    title_filter=WindowsTitleBarFilter(app)
    app.installEventFilter(title_filter)
    app._windows_titlebar_filter=title_filter
    return title_filter


def money(cents: int) -> str:
    value=int(cents)
    sign="-" if value<0 else ""
    whole,fraction=divmod(abs(value),100)
    return f"{sign}{whole:,}.{fraction:02d} DA"

def display_timestamp(value: str) -> str:
    try:
        return __import__("datetime").datetime.fromisoformat(value).strftime("%d/%m/%Y — %H:%M:%S")
    except (TypeError, ValueError):
        return str(value or "")

class PinDialog(QDialog):
    def __init__(self, db: Database):
        super().__init__(); self.db=db
        self.rtl=db.setting("language","ar")=="ar"
        tr=lambda ar,en: ar if self.rtl else en
        self.setLayoutDirection(Qt.RightToLeft if self.rtl else Qt.LeftToRight)
        self.setWindowTitle(tr("تسجيل الدخول","Login")); self.setMinimumWidth(360)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel(tr("أدخل الرقم السري للصندوق","Enter cashier PIN")))
        self.pin=QLineEdit(); self.pin.setEchoMode(QLineEdit.Password); self.pin.setMaxLength(12)
        self.pin.setPlaceholderText(tr("الرقم السري","PIN")); self.pin.returnPressed.connect(self.accept); layout.addWidget(self.pin)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("دخول","Login")); buttons.button(QDialogButtonBox.Cancel).setText(tr("إلغاء","Cancel"))
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
    def accept(self):
        if self.db.verify_pin(self.pin.text()): super().accept()
        else: QMessageBox.warning(self,"الرقم السري" if self.rtl else "PIN","الرمز غير صحيح" if self.rtl else "Incorrect PIN"); self.pin.clear()
class AmountDialog(QDialog):
    def __init__(self,title,label,default=0,rtl=True,hint=""):
        super().__init__()
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        self.setMinimumWidth(520); self.resize(580,350)
        root=QVBoxLayout(self); root.setContentsMargins(24,22,24,22); root.setSpacing(14)
        description=QLabel(label); description.setObjectName("dialogDescription"); description.setWordWrap(True); root.addWidget(description)
        if hint:
            hint_card=QFrame(); hint_card.setObjectName("dialogHintCard")
            hint_layout=QVBoxLayout(hint_card); hint_layout.setContentsMargins(14,10,14,10)
            hint_label=QLabel(hint); hint_label.setObjectName("dialogHint"); hint_label.setWordWrap(True); hint_layout.addWidget(hint_label)
            root.addWidget(hint_card)
        amount_label=QLabel("المبلغ النقدي" if rtl else "Cash amount"); amount_label.setObjectName("fieldLabel"); root.addWidget(amount_label)
        amount_row=QHBoxLayout(); amount_row.setSpacing(10)
        self.amount=QSpinBox(); self.amount.setRange(0,100000000); self.amount.setValue(default)
        self.amount.setAlignment(Qt.AlignCenter); self.amount.setMinimumHeight(58); self.amount.setMinimumWidth(260)
        self.amount.setObjectName("cashAmountInput")
        currency=QLabel("DA"); currency.setObjectName("currencyBadge"); currency.setAlignment(Qt.AlignCenter); currency.setMinimumSize(72,58)
        amount_row.addWidget(self.amount,1); amount_row.addWidget(currency)
        root.addLayout(amount_row)
        root.addStretch(1)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("تأكيد" if rtl else "Confirm")
        buttons.button(QDialogButtonBox.Cancel).setText("إلغاء" if rtl else "Cancel")
        buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

class ProductDialog(QDialog):
    def __init__(self,db,product=None,rtl=True):
        super().__init__(); self.db=db; self.product=product; self.image=""; self.rtl=rtl
        self.tr=lambda ar,en: ar if self.rtl else en
        self.setWindowTitle(self.tr("بيانات المنتج","Product details")); self.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        form=QFormLayout(self); self.cat=QComboBox(); self.cats=db.categories()
        for c in self.cats: self.cat.addItem(c["name_ar"],c["id"])
        self.ar=QLineEdit(); self.price=QSpinBox(); self.price.setRange(0,10000000)
        self.image_label=QLabel(self.tr("لم تُحدد صورة","No image selected")); self.image_label.setMinimumHeight(28)
        self.image_preview=QLabel(); self.image_preview.setFixedSize(190,120); self.image_preview.setAlignment(Qt.AlignCenter)
        self.image_preview.setStyleSheet("background:#202228;border:1px solid #454851;border-radius:8px;")
        pick=QPushButton(self.tr("اختيار صورة","Choose image")); pick.clicked.connect(self.pick_image)
        if product:
            self.ar.setText(product["name_ar"]); self.price.setValue(product["price_cents"]//100); self.image=product["image_path"]
            ix=self.cat.findData(product["category_id"])
            if ix>=0: self.cat.setCurrentIndex(ix)
            self.image_label.setText(Path(self.image).name if self.image else self.tr("لم تُحدد صورة","No image selected"))
            if self.image and Path(self.image).exists(): self.image_preview.setPixmap(QIcon(self.image).pixmap(QSize(180,110)))
        self.ar.setPlaceholderText(self.tr("أدخل اسم المنتج","Enter product name"))
        price_row=QHBoxLayout(); price_row.addWidget(self.price); price_row.addWidget(QLabel("DA")); price_row.addStretch()
        form.addRow(self.tr("الصنف","Category"),self.cat); form.addRow(self.tr("اسم المنتج","Product name"),self.ar); form.addRow(self.tr("السعر","Price"),price_row); form.addRow(self.tr("صورة المنتج","Product image"),self.image_preview); form.addRow(self.image_label,pick)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(self.tr("حفظ","Save")); buttons.button(QDialogButtonBox.Cancel).setText(self.tr("إلغاء","Cancel"))
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); form.addRow(buttons)
    def pick_image(self):
        p,_=QFileDialog.getOpenFileName(self,self.tr("صورة المنتج","Product image"),"","Images (*.png *.jpg *.jpeg *.webp)")
        if p:
            self.image=p
            self.image_label.setText(Path(p).name)
            self.image_preview.setPixmap(QIcon(p).pixmap(QSize(180,110)))
class CheckoutDialog(QDialog):
    def __init__(self, items, subtotal_cents, expected_cash_cents, rtl=False, parent=None):
        super().__init__(parent)
        self.rtl=rtl
        self.subtotal_cents=subtotal_cents
        self.expected_cash_cents=expected_cash_cents
        self.print_requested=False
        self.tr=lambda ar,en: ar if self.rtl else en
        self.setWindowTitle(self.tr("تأكيد البيع","Confirm sale"))
        self.setMinimumWidth(660); self.resize(720,520)
        self.setLayoutDirection(Qt.RightToLeft if self.rtl else Qt.LeftToRight)
        root=QVBoxLayout(self); root.setSpacing(12)
        root.addWidget(QLabel(self.tr("مراجعة محتويات الطلب قبل تسجيل البيع","Review order before recording the sale")))
        table=QTableWidget(len(items),4)
        table.setHorizontalHeaderLabels([self.tr("المنتج","Product"),self.tr("الكمية","Quantity"),self.tr("سعر الوحدة","Unit price"),self.tr("الإجمالي","Line total")])
        table.verticalHeader().setVisible(False); table.setEditTriggers(QTableWidget.NoEditTriggers); table.setSelectionMode(QTableWidget.NoSelection)
        table.horizontalHeader().setStretchLastSection(True)
        for i,item in enumerate(items):
            values=(item["name"],str(item["quantity"]),money(item["price_cents"]),money(item["price_cents"]*item["quantity"]))
            for j,value in enumerate(values): table.setItem(i,j,QTableWidgetItem(value))
        root.addWidget(table,1)
        form=QFormLayout()
        self.subtotal=QLabel(money(subtotal_cents))
        self.discount=QSpinBox(); self.discount.setRange(0,subtotal_cents//100)
        discount_row=QHBoxLayout(); discount_row.addWidget(self.discount); discount_row.addWidget(QLabel("DA")); discount_row.addStretch()
        self.total=QLabel(money(subtotal_cents))
        self.cash_before=QLabel(money(expected_cash_cents))
        self.cash_after=QLabel(money(expected_cash_cents+subtotal_cents))
        form.addRow(self.tr("المجموع الفرعي","Subtotal"),self.subtotal)
        form.addRow(self.tr("التخفيض الثابت","Fixed discount"),discount_row)
        form.addRow(self.tr("المبلغ النهائي","Final amount"),self.total)
        form.addRow(self.tr("رصيد الصندوق قبل البيع","Cash before sale"),self.cash_before)
        form.addRow(self.tr("الرصيد المتوقع بعد البيع","Expected cash after sale"),self.cash_after)
        root.addLayout(form)
        self.discount.valueChanged.connect(self.refresh_total)
        actions=QHBoxLayout()
        self.print_and_confirm_button=QPushButton(self.tr("تأكيد البيع وطباعة الوصل","Confirm sale & print receipt"))
        self.print_and_confirm_button.setObjectName("primary")
        self.confirm_button=QPushButton(self.tr("تأكيد بدون طباعة","Confirm without printing"))
        self.cancel_button=QPushButton(self.tr("إلغاء","Cancel"))
        self.print_and_confirm_button.clicked.connect(self.accept_with_print)
        self.confirm_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)
        actions.addWidget(self.print_and_confirm_button)
        actions.addWidget(self.confirm_button)
        actions.addWidget(self.cancel_button)
        root.addLayout(actions)
    def accept_with_print(self):
        self.print_requested=True
        self.accept()
    def refresh_total(self):
        final=self.subtotal_cents-self.discount.value()*100
        self.total.setText(money(final))
        self.cash_after.setText(money(self.expected_cash_cents+final))
    @property
    def discount_cents(self):
        return self.discount.value()*100
class ReceiptPreviewDialog(QDialog):
    def __init__(self, receipt_html, paper_width=80, rtl=True, logo_image=None,
                 parent=None, printer_name="", printer_available=True, paper_width_detected=True):
        super().__init__(parent)
        self.rtl=rtl
        self.paper_width=int(paper_width)
        self.printer_name=str(printer_name or "")
        self.print_available=bool(printer_available)
        self.logo_image=logo_image
        self.print_requested=False
        tr=lambda ar,en: ar if rtl else en
        self.setWindowTitle(tr("معاينة الوصل","Receipt preview"))
        self.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        self.resize(560,720)
        self.setMinimumSize(430,500)

        root=QVBoxLayout(self)
        root.setContentsMargins(18,16,18,16)
        root.setSpacing(12)

        top=QFrame()
        top.setObjectName("receiptPreviewHeader")
        top_layout=QVBoxLayout(top)
        top_layout.setContentsMargins(14,10,14,10)
        top_layout.setSpacing(5)
        title=QLabel(tr("معاينة الوصل قبل الطباعة","Receipt preview"))
        title.setObjectName("receiptPreviewTitle")
        top_layout.addWidget(title)
        if self.printer_name and paper_width_detected:
            printer_text=tr(
                f"الطابعة: {self.printer_name}  •  المقاس المكتشف تلقائياً: {self.paper_width}mm",
                f"Printer: {self.printer_name}  •  Auto-detected width: {self.paper_width}mm"
            )
        elif self.printer_name:
            printer_text=tr(
                f"الطابعة: {self.printer_name}  •  لم يعلن التعريف عرض الرول؛ استُخدم {self.paper_width}mm افتراضياً",
                f"Printer: {self.printer_name}  •  Driver did not report roll width; using {self.paper_width}mm fallback"
            )
        else:
            printer_text=tr(
                f"معاينة على مقاس {self.paper_width}mm — لم يتم العثور على طابعة افتراضية",
                f"{self.paper_width}mm preview — no default printer detected"
            )
        self.printer_label=QLabel(printer_text)
        self.printer_label.setObjectName("receiptPreviewNote")
        self.printer_label.setWordWrap(True)
        top_layout.addWidget(self.printer_label)
        root.addWidget(top)

        self.preview_scroll=QScrollArea()
        self.preview_scroll.setWidgetResizable(True)
        self.preview_scroll.setAlignment(Qt.AlignHCenter|Qt.AlignTop)
        self.preview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.preview_host=QWidget()
        self.preview_layout=QHBoxLayout(self.preview_host)
        self.preview_layout.setContentsMargins(8,8,8,8)
        self.preview_layout.addStretch(1)
        self.preview=QTextBrowser()
        self.preview.setObjectName("receiptPreview")
        self.preview.setOpenExternalLinks(False)
        self.preview.setReadOnly(True)
        self.preview.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.preview.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.preview.setLineWrapMode(QTextEdit.WidgetWidth)
        self.preview.setFrameShape(QFrame.NoFrame)
        self.preview.document().setDocumentMargin(8)
        if logo_image is not None:
            self.preview.document().addResource(
                QTextDocument.ImageResource,QUrl("brand-logo"),logo_image
            )
        self.preview_layout.addWidget(self.preview,0,Qt.AlignTop)
        self.preview_layout.addStretch(1)
        self.preview_scroll.setWidget(self.preview_host)
        root.addWidget(self.preview_scroll,1)

        self.note=QLabel(
            tr("تصميم حراري تلقائي؛ طول الوصل يتحدد حسب عدد المنتجات.",
               "Automatic thermal layout; receipt length follows the item count.")
            if self.print_available else
            tr("المعاينة متاحة الآن. فعّل طابعة حرارية كطابعة افتراضية في Windows لتتمكن من الطباعة.",
               "Preview is available. Set a thermal printer as the Windows default to enable printing.")
        )
        self.note.setObjectName("receiptPreviewNote")
        self.note.setWordWrap(True)
        root.addWidget(self.note)

        actions=QHBoxLayout()
        self.print_button=QPushButton(tr("طباعة الوصل","Print receipt"))
        self.print_button.setObjectName("primary")
        self.print_button.setEnabled(self.print_available)
        self.close_button=QPushButton(tr("إغلاق","Close"))
        self.print_button.clicked.connect(self.request_print)
        self.close_button.clicked.connect(self.reject)
        actions.addWidget(self.print_button,1)
        actions.addWidget(self.close_button,1)
        root.addLayout(actions)

        self.set_receipt_html(receipt_html)

    def set_receipt_html(self,receipt_html):
        preview_width=236 if self.paper_width==58 else 318
        self.preview.setFixedWidth(preview_width)
        self.preview.setHtml(receipt_html)
        document=self.preview.document()
        if self.logo_image is not None:
            document.addResource(QTextDocument.ImageResource,QUrl("brand-logo"),self.logo_image)
        document.setTextWidth(preview_width-22)
        document.adjustSize()
        content_height=max(280,int(document.size().height())+26)
        self.preview.setFixedHeight(content_height)

    def request_print(self):
        if not self.print_available:
            return
        self.print_requested=True
        self.accept()

class MainWindow(QMainWindow):
    def __init__(self,db):
        super().__init__(); self.db=db; self.lang=db.setting("language","ar"); self.rtl=self.lang=="ar"; self.cart={}; self.category_id=None; self.last_sale_id=None
        self.setWindowTitle(self.tr(f"{BRAND_NAME_AR} — نظام نقاط البيع",f"{BRAND_NAME_EN} — Point of Sale")); self.resize(1360,820); self.setMinimumSize(1050,650)
        root=QWidget(); self.setCentralWidget(root); outer=QHBoxLayout(root); outer.setContentsMargins(14,14,14,14); outer.setSpacing(12)
        self.nav=QFrame(); self.nav.setObjectName("panel"); self.nav.setFixedWidth(190); navl=QVBoxLayout(self.nav)
        self.brand_logo_label=QLabel()
        self.brand_logo_label.setObjectName("brandLogo")
        self.brand_logo_label.setAlignment(Qt.AlignCenter)
        self.brand_logo_label.setPixmap(brand_logo_pixmap(172,62))
        self.brand_logo_label.setMinimumHeight(68)
        navl.addWidget(self.brand_logo_label)
        self.brand_label=QLabel(self.tr(BRAND_NAME_AR,BRAND_NAME_EN))
        self.brand_label.setObjectName("brand"); self.brand_label.setWordWrap(True); self.brand_label.setAlignment(Qt.AlignCenter)
        navl.addWidget(self.brand_label)
        self.nav_buttons=[]
        for key,ar,en in [("pos","البيع","Sales"),("expenses","المصاريف","Expenses"),("reports","التقارير","Reports"),("settings","الإعدادات","Settings")]:
            b=QPushButton(ar if self.rtl else en); b.setCheckable(True); b.clicked.connect(lambda checked=False,k=key:self.show_page(k)); navl.addWidget(b); self.nav_buttons.append((key,b))
        navl.addStretch(); self.session_label=QLabel(); navl.addWidget(self.session_label)
        self.open_session_btn=QPushButton(self.tr("فتح الصندوق","Open cash session")); self.open_session_btn.clicked.connect(self.opening_session_dialog); navl.addWidget(self.open_session_btn)
        self.close_session_btn=QPushButton(self.tr("إغلاق الصندوق","Close cash session")); self.close_session_btn.clicked.connect(self.close_cash_session); navl.addWidget(self.close_session_btn)
        outer.addWidget(self.nav)
        self.stack=QStackedWidget(); outer.addWidget(self.stack,1)
        self.pages={}
        for key,builder in [("pos",self.build_pos),("expenses",self.build_expenses),("reports",self.build_reports),("settings",self.build_settings)]:
            page=builder(); self.pages[key]=page; self.stack.addWidget(page)
        self.last_sale_id=self.latest_completed_sale_id()
        self.apply_language_direction(); self.refresh_session(); self.refresh_products(); self.show_page("pos")
        self.print_receipt_btn.setEnabled(self.last_sale_id is not None)

    def card(self):
        f=QFrame(); f.setObjectName("panel"); return f
    def title(self,text):
        l=QLabel(text); l.setObjectName("pageTitle"); return l
    def tr(self,ar,en): return ar if self.rtl else en

    def selected_period_dates(self,combo,start_picker,end_picker):
        today=date.today()
        index=combo.currentIndex()
        if index==0: start=end=today
        elif index==1: start=end=today-timedelta(days=1)
        elif index==2:
            start=today-timedelta(days=today.weekday()); end=today
        elif index==3:
            this_monday=today-timedelta(days=today.weekday())
            start=this_monday-timedelta(days=7); end=this_monday-timedelta(days=1)
        elif index==4: start=today.replace(day=1); end=today
        elif index==5:
            first=today.replace(day=1); end=first-timedelta(days=1); start=end.replace(day=1)
        elif index==6: start=today.replace(month=1,day=1); end=today
        else:
            start=date.fromisoformat(start_picker.date().toString("yyyy-MM-dd"))
            end=date.fromisoformat(end_picker.date().toString("yyyy-MM-dd"))
            if end<start: start,end=end,start
        return start.isoformat(),end.isoformat()

    def setup_period_picker(self,combo,start_picker,end_picker):
        combo.addItems([
            self.tr("اليوم","Today"),self.tr("أمس","Yesterday"),
            self.tr("هذا الأسبوع","This week"),self.tr("الأسبوع الماضي","Last week"),
            self.tr("هذا الشهر","This month"),self.tr("الشهر الماضي","Last month"),
            self.tr("هذه السنة","This year"),self.tr("فترة مخصصة","Custom range")
        ])
        for picker in (start_picker,end_picker):
            picker.setCalendarPopup(True)
            picker.setDisplayFormat("dd/MM/yyyy")
            picker.setDate(QDate.currentDate())
            picker.setMinimumWidth(125)
        start_picker.setToolTip(self.tr("من تاريخ","Start date"))
        end_picker.setToolTip(self.tr("إلى تاريخ","End date"))
        start_picker.hide(); end_picker.hide()
        combo.currentIndexChanged.connect(lambda index: (
            start_picker.setVisible(index==7),
            end_picker.setVisible(index==7)
        ))

    def notify(self,message,timeout=4500):
        self.statusBar().showMessage(str(message),timeout)

    def build_pos(self):
        page=QWidget(); row=QHBoxLayout(page); row.setSpacing(12)
        left=QWidget(); ll=QVBoxLayout(left); ll.addWidget(self.title(self.tr("نقطة البيع","Point of Sale")))
        self.daily_stats=QLabel(); self.daily_stats.setObjectName("report"); ll.addWidget(self.daily_stats)
        self.category_scroll=QScrollArea()
        self.category_scroll.setWidgetResizable(True)
        self.category_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.category_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.category_scroll.setFixedHeight(64)
        self.category_host=QWidget()
        self.catrow=QHBoxLayout(self.category_host)
        self.catrow.setContentsMargins(2,2,2,2)
        self.catrow.setSpacing(10)
        self.catrow.setAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        self.category_scroll.setWidget(self.category_host)
        ll.addWidget(self.category_scroll)
        self.category_buttons=[]
        self.product_search=QLineEdit()
        self.product_search.setPlaceholderText(self.tr("ابحث في جميع المنتجات...","Search all products..."))
        self.product_search.setClearButtonEnabled(True)
        self.product_search.setMinimumHeight(42)
        self.product_search.textChanged.connect(lambda *_: self.refresh_product_search())
        ll.addWidget(self.product_search)
        self.products_scroll=QScrollArea()
        self.products_scroll.setWidgetResizable(True)
        self.products_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.products_host=QWidget()
        self.products_host.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        self.products_grid=QGridLayout(self.products_host)
        self.products_grid.setContentsMargins(12,12,12,12)
        self.products_grid.setHorizontalSpacing(14); self.products_grid.setVerticalSpacing(14)
        self.products_scroll.setWidget(self.products_host)
        self.product_cards=[]
        self.search_empty_label=QLabel(self.tr("لا توجد نتائج مطابقة","No matching products"))
        self.search_empty_label.setObjectName("emptyProducts")
        self.search_empty_label.setAlignment(Qt.AlignCenter)
        self.search_empty_label.setMinimumHeight(150)
        ll.addWidget(self.products_scroll,1)
        row.addWidget(left,3)
        cartpanel=self.card(); cartpanel.setMinimumWidth(310); cartpanel.setMaximumWidth(390); cl=QVBoxLayout(cartpanel)
        cl.addWidget(self.title(self.tr("الطلب الحالي","Current order")))
        self.cart_table=QTableWidget(0,4); self.cart_table.setHorizontalHeaderLabels([self.tr("المنتج","Product"),self.tr("الكمية","Qty"),self.tr("سعر الوحدة","Unit price"),self.tr("المجموع","Total")]); cart_header=self.cart_table.horizontalHeader(); cart_header.setSectionResizeMode(0,QHeaderView.Stretch); cart_header.setSectionResizeMode(1,QHeaderView.Fixed); cart_header.setSectionResizeMode(2,QHeaderView.Fixed); cart_header.setSectionResizeMode(3,QHeaderView.Fixed); self.cart_table.setColumnWidth(1,48); self.cart_table.setColumnWidth(2,92); self.cart_table.setColumnWidth(3,92); self.cart_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.cart_table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded); self.cart_table.setWordWrap(True); self.cart_table.setTextElideMode(Qt.ElideNone); self.cart_table.setSelectionBehavior(QTableWidget.SelectRows); self.cart_table.setSelectionMode(QTableWidget.SingleSelection); self.cart_table.setEditTriggers(QTableWidget.NoEditTriggers); self.cart_table.verticalHeader().setVisible(False); self.cart_table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); self.cart_table.setCornerButtonEnabled(False); cl.addWidget(self.cart_table,1); self.cart_table.cellDoubleClicked.connect(self.edit_cart_quantity)
        controls=QHBoxLayout()
        for label,tooltip,fn in [
            ("−",self.tr("إنقاص الكمية المحددة","Decrease selected quantity"),self.decrease_item),
            ("+",self.tr("زيادة الكمية المحددة","Increase selected quantity"),self.increase_item),
            ("×",self.tr("حذف المنتج المحدد من الطلب","Remove selected item"),self.remove_item)
        ]:
            b=QPushButton(label); b.setToolTip(tooltip); b.setMinimumHeight(42); b.setMinimumWidth(54)
            b.setAccessibleName(tooltip); b.clicked.connect(fn); controls.addWidget(b)
        cl.addLayout(controls)
        self.total_label=QLabel("0.00 DA"); self.total_label.setObjectName("total"); cl.addWidget(self.total_label)
        self.checkout=QPushButton(self.tr("تأكيد البيع","Confirm sale")); self.checkout.setObjectName("primary"); self.checkout.clicked.connect(self.confirm_sale); cl.addWidget(self.checkout)
        self.print_receipt_btn=QPushButton(self.tr("إعادة طباعة آخر وصل","Reprint last receipt")); self.print_receipt_btn.setEnabled(False); self.print_receipt_btn.clicked.connect(self.print_last_receipt); cl.addWidget(self.print_receipt_btn)
        self.clear_cart_button=QPushButton(self.tr("إفراغ الطلب","Clear order"))
        self.clear_cart_button.clicked.connect(lambda *_: self.clear_cart())
        cl.addWidget(self.clear_cart_button)
        row.addWidget(cartpanel,2); return page

    def build_expenses(self):
        page=QWidget(); l=QVBoxLayout(page); l.addWidget(self.title(self.tr("المصاريف","Expenses")))
        form=self.card(); fl=QFormLayout(form)
        self.exp_cat=QComboBox()
        expense_categories=[("أجور العمال","Staff wages"),("مشتريات ولوازم","Purchases and supplies"),("كهرباء وماء","Utilities"),("تنظيف","Cleaning"),("صيانة","Maintenance"),("أخرى","Other")]
        for ar,en in expense_categories: self.exp_cat.addItem(self.tr(ar,en),ar)
        self.exp_amount=QSpinBox(); self.exp_amount.setRange(1,100000000)
        expense_amount_row=QHBoxLayout(); expense_amount_row.addWidget(self.exp_amount); expense_amount_row.addWidget(QLabel("DA")); expense_amount_row.addStretch()
        self.exp_note=QLineEdit()
        self.exp_amount.setAlignment(Qt.AlignCenter)
        self.exp_note.setPlaceholderText(self.tr("ملاحظة اختيارية عن المصروف","Optional expense note"))
        self.exp_note.setClearButtonEnabled(True)
        fl.setContentsMargins(18,16,18,16); fl.setHorizontalSpacing(14); fl.setVerticalSpacing(12)
        fl.addRow(self.tr("نوع المصروف","Expense category"),self.exp_cat)
        fl.addRow(self.tr("المبلغ","Amount"),expense_amount_row)
        fl.addRow(self.tr("ملاحظة","Note"),self.exp_note)
        add=QPushButton(self.tr("تسجيل المصروف","Record expense")); add.setObjectName("primary"); add.setMinimumHeight(46); add.clicked.connect(self.add_expense); fl.addRow(add)
        l.addWidget(form)
        l.addWidget(QLabel(self.tr("سجل المصاريف","Expense history")))
        self.expenses_table=QTableWidget(0,5)
        self.expenses_table.setHorizontalHeaderLabels([self.tr("رقم","ID"),self.tr("التاريخ والوقت","Date & time"),self.tr("الصنف","Category"),self.tr("المبلغ","Amount"),self.tr("ملاحظة","Note")])
        self.configure_readonly_table(self.expenses_table)
        self.expenses_table.setColumnWidth(0,70)
        l.addWidget(self.expenses_table,1)
        period_bar=QHBoxLayout()
        self.expense_period=QComboBox()
        self.expense_period_start=QDateEdit()
        self.expense_period_end=QDateEdit()
        self.setup_period_picker(self.expense_period,self.expense_period_start,self.expense_period_end)
        self.expense_period.currentIndexChanged.connect(lambda *_: self.refresh_expenses())
        self.expense_period_start.dateChanged.connect(lambda *_: self.refresh_expenses())
        self.expense_period_end.dateChanged.connect(lambda *_: self.refresh_expenses())
        period_bar.addWidget(QLabel(self.tr("عرض المصاريف حسب الفترة","Expense date range")))
        period_bar.addWidget(self.expense_period)
        period_bar.addWidget(self.expense_period_start)
        period_bar.addWidget(self.expense_period_end)
        period_bar.addStretch(1)
        l.addLayout(period_bar)
        self.refresh_expenses()
        return page

    def build_reports(self):
        page=QWidget(); root=QVBoxLayout(page); root.setSpacing(12)
        root.addWidget(self.title(self.tr("التقارير والأرشيف","Reports & archive")))
        bar=QHBoxLayout(); self.period=QComboBox()
        self.period_start=QDateEdit(); self.period_end=QDateEdit()
        self.setup_period_picker(self.period,self.period_start,self.period_end)
        run=QPushButton(self.tr("تحديث التقرير","Refresh report")); run.clicked.connect(lambda *_: self.update_report())
        self.period.currentIndexChanged.connect(lambda *_: self.update_report())
        self.period_start.dateChanged.connect(lambda *_: self.update_report())
        self.period_end.dateChanged.connect(lambda *_: self.update_report())
        bar.addWidget(QLabel(self.tr("الفترة","Period"))); bar.addWidget(self.period)
        bar.addWidget(self.period_start); bar.addWidget(self.period_end); bar.addWidget(run); bar.addStretch(); root.addLayout(bar)
        self.report_tabs=QTabWidget(); self.report_tabs.setDocumentMode(True); root.addWidget(self.report_tabs,1)

        summary_page=QWidget(); summary=QVBoxLayout(summary_page); summary.setSpacing(14)
        summary.addWidget(QLabel(self.tr("ملخص النشاط المالي للفترة المحددة","Financial overview for selected period")))
        self.report_cards_grid=QGridLayout(); self.report_cards_grid.setSpacing(12); summary.addLayout(self.report_cards_grid)
        self.sales_metric=QPushButton(); self.sales_metric.setObjectName("metricClickable"); self.sales_metric.clicked.connect(lambda:self.report_tabs.setCurrentIndex(1))
        self.expenses_metric=QLabel(); self.expenses_metric.setObjectName("metric")
        self.orders_metric=QLabel(); self.orders_metric.setObjectName("metric")
        self.net_metric=QLabel(); self.net_metric.setObjectName("metric")
        for widget in (self.sales_metric,self.expenses_metric,self.orders_metric,self.net_metric): widget.setMinimumHeight(94)
        self.report_cards_grid.addWidget(self.sales_metric,0,0); self.report_cards_grid.addWidget(self.expenses_metric,0,1)
        self.report_cards_grid.addWidget(self.orders_metric,1,0); self.report_cards_grid.addWidget(self.net_metric,1,1)
        cash_card=QFrame(); cash_card.setObjectName("cashSummaryCard")
        cash_layout=QVBoxLayout(cash_card); cash_layout.setContentsMargins(16,14,16,16); cash_layout.setSpacing(12)
        self.cash_session_heading=QLabel(); self.cash_session_heading.setObjectName("cashSummaryHeading"); cash_layout.addWidget(self.cash_session_heading)
        self.cash_session_note=QLabel(); self.cash_session_note.setObjectName("cashSummaryNote"); self.cash_session_note.setWordWrap(True); cash_layout.addWidget(self.cash_session_note)
        cash_grid=QGridLayout(); cash_grid.setSpacing(10)
        self.cash_metric_values={}
        for column,(key,ar,en) in enumerate([
            ("opening","المبلغ الافتتاحي","Opening cash"),
            ("sales","المبيعات","Sales"),
            ("expenses","المصاريف","Expenses"),
            ("expected","الرصيد المتوقع","Expected balance")
        ]):
            metric=QFrame(); metric.setObjectName("cashMetricCard")
            metric_layout=QVBoxLayout(metric); metric_layout.setContentsMargins(12,10,12,10); metric_layout.setSpacing(5)
            title=QLabel(self.tr(ar,en)); title.setObjectName("cashMetricTitle")
            value=QLabel("—"); value.setObjectName("cashMetricValue"); value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            metric_layout.addWidget(title); metric_layout.addWidget(value)
            cash_grid.addWidget(metric,0,column); self.cash_metric_values[key]=value
        cash_layout.addLayout(cash_grid)
        self.cash_opening_value=self.cash_metric_values["opening"]
        self.cash_sales_value=self.cash_metric_values["sales"]
        self.cash_expenses_value=self.cash_metric_values["expenses"]
        self.cash_expected_value=self.cash_metric_values["expected"]
        self.cash_summary=cash_card
        summary.addWidget(cash_card)
        self.cash_session_note.hide()
        summary.addStretch(1)
        self.report_tabs.addTab(summary_page,self.tr("الملخص","Overview"))

        products_page=QWidget(); products_layout=QVBoxLayout(products_page)
        products_layout.addWidget(QLabel(self.tr("الكميات المباعة لكل منتج خلال الفترة المحددة","Units sold by product for the selected period")))
        self.product_totals_table=QTableWidget(0,3); self.product_totals_table.setHorizontalHeaderLabels([self.tr("المنتج","Product"),self.tr("الكمية المباعة","Quantity sold"),self.tr("إجمالي المبيعات","Sales total")])
        self.configure_readonly_table(self.product_totals_table); products_layout.addWidget(self.product_totals_table,1)
        self.report_tabs.addTab(products_page,self.tr("المنتجات المباعة","Products sold"))

        sessions_page=QWidget(); sessions_layout=QVBoxLayout(sessions_page)
        sessions_layout.addWidget(QLabel(self.tr("سجل جلسات فتح وإغلاق الصندوق","Cash session opening and closing history")))
        self.sessions_table=QTableWidget(0,10)
        self.sessions_table.setHorizontalHeaderLabels([
            self.tr("رقم","ID"),self.tr("تاريخ الفتح","Opened at"),self.tr("تاريخ الإغلاق","Closed at"),
            self.tr("الحالة","Status"),self.tr("المبلغ الافتتاحي","Opening cash"),self.tr("المبيعات","Sales"),
            self.tr("المصاريف","Expenses"),self.tr("المتوقع","Expected"),
            self.tr("المعدود","Counted"),self.tr("الفارق","Variance")
        ])
        self.configure_readonly_table(self.sessions_table); sessions_layout.addWidget(self.sessions_table,1)
        self.report_tabs.addTab(sessions_page,self.tr("جلسات الصندوق","Cash sessions"))

        sales_page=QWidget(); sales_layout=QVBoxLayout(sales_page)
        sales_layout.addWidget(QLabel(self.tr("أرشيف عمليات البيع؛ ابحث برقم العملية أو التاريخ أو الحالة","Sales archive; search by sale number, date or status")))
        self.sales_search=QLineEdit()
        self.sales_search.setPlaceholderText(self.tr("بحث في الأرشيف... مثال: 125 أو 05/12/2026","Search archive... e.g. 125 or 05/12/2026"))
        self.sales_search.setClearButtonEnabled(True)
        self.sales_search.textChanged.connect(self.filter_sales_archive)
        sales_layout.addWidget(self.sales_search)
        self.sales_table=QTableWidget(0,4); self.sales_table.setHorizontalHeaderLabels([self.tr("رقم العملية","Sale ID"),self.tr("التاريخ والوقت","Date & time"),self.tr("المبلغ","Amount"),self.tr("الحالة","Status")])
        self.configure_readonly_table(self.sales_table,select_rows=True); sales_layout.addWidget(self.sales_table,1)
        actions=QHBoxLayout()
        details_btn=QPushButton(self.tr("عرض تفاصيل العملية","View sale details")); details_btn.clicked.connect(self.show_sale_details)
        print_btn=QPushButton(self.tr("طباعة الوصل المحدد","Print selected receipt")); print_btn.clicked.connect(self.print_selected_sale_receipt)
        void_btn=QPushButton(self.tr("إلغاء البيع المحدد","Void selected sale")); void_btn.clicked.connect(self.void_selected_sale)
        actions.addWidget(details_btn); actions.addWidget(print_btn); actions.addWidget(void_btn); sales_layout.addLayout(actions)
        self.sales_table.cellDoubleClicked.connect(lambda *_: self.show_sale_details())
        self.report_tabs.addTab(sales_page,self.tr("أرشيف المبيعات","Sales archive"))
        self.update_report()
        return page

    def configure_readonly_table(self,table,select_rows=False):
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(46)
        header=table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setStretchLastSection(True)
        header.setMinimumSectionSize(92)
        table.setHorizontalScrollMode(QTableWidget.ScrollPerPixel)
        table.setVerticalScrollMode(QTableWidget.ScrollPerPixel)
        table.setWordWrap(False); table.setCornerButtonEnabled(False)
        table.setShowGrid(False)
        if select_rows:
            table.setSelectionBehavior(QTableWidget.SelectRows)
            table.setSelectionMode(QTableWidget.SingleSelection)
        else:
            table.setSelectionMode(QTableWidget.NoSelection)
    def build_settings(self):
        page=QWidget()
        root=QVBoxLayout(page)
        root.setSpacing(12)
        root.addWidget(self.title(self.tr("الإعدادات","Settings")))
        tabs=QTabWidget()
        tabs.setDocumentMode(True)
        tabs.setTabPosition(QTabWidget.North)
        tabs.setMovable(False)
        root.addWidget(tabs,1)

        # Products
        products_page=QWidget()
        products_layout=QVBoxLayout(products_page)
        products_layout.setSpacing(12)
        products_layout.addWidget(QLabel(self.tr(
            "إدارة قائمة المنتجات والأسعار والصور",
            "Manage products, prices and images"
        )))
        product_actions=QHBoxLayout()
        add_product=QPushButton(self.tr("إضافة منتج","Add product"))
        add_product.setObjectName("primary")
        add_product.clicked.connect(self.add_product)
        edit_product=QPushButton(self.tr("تعديل المحدد","Edit selected"))
        edit_product.clicked.connect(self.edit_product)
        disable_product=QPushButton(self.tr("تعطيل المحدد","Disable selected"))
        disable_product.clicked.connect(self.disable_product)
        for button in (add_product,edit_product,disable_product):
            button.setMinimumHeight(42)
            product_actions.addWidget(button)
        products_layout.addLayout(product_actions)
        self.product_table=QTableWidget(0,3)
        self.product_table.setHorizontalHeaderLabels([
            self.tr("رقم","ID"),self.tr("اسم المنتج","Product name"),self.tr("السعر","Price")
        ])
        self.configure_readonly_table(self.product_table,select_rows=True)
        self.product_table.setColumnWidth(0,72)
        self.product_table.setColumnWidth(2,140)
        products_layout.addWidget(self.product_table,1)
        tabs.addTab(products_page,self.tr("المنتجات","Products"))

        # Categories
        categories_page=QWidget()
        categories_layout=QVBoxLayout(categories_page)
        categories_layout.setSpacing(12)
        categories_layout.addWidget(QLabel(self.tr(
            "نظّم المنتجات داخل أصناف واضحة تظهر في شاشة البيع",
            "Organize products into clear categories shown on the POS"
        )))
        add_category_card=self.card()
        category_form=QHBoxLayout(add_category_card)
        self.new_cat_ar=QLineEdit()
        self.new_cat_ar.setPlaceholderText(self.tr("اسم الصنف","Category name"))
        self.new_cat_ar.setClearButtonEnabled(True)
        self.new_cat_ar.returnPressed.connect(self.add_category)
        add_category=QPushButton(self.tr("إضافة صنف","Add category"))
        add_category.setObjectName("primary")
        add_category.clicked.connect(self.add_category)
        category_form.addWidget(self.new_cat_ar,1)
        category_form.addWidget(add_category)
        categories_layout.addWidget(add_category_card)
        category_actions=QHBoxLayout()
        edit_category=QPushButton(self.tr("تعديل الصنف المحدد","Edit selected category"))
        edit_category.clicked.connect(self.edit_category)
        disable_category=QPushButton(self.tr("تعطيل الصنف المحدد","Disable selected category"))
        disable_category.clicked.connect(self.disable_category)
        category_actions.addWidget(edit_category)
        category_actions.addWidget(disable_category)
        categories_layout.addLayout(category_actions)
        self.category_table=QTableWidget(0,2)
        self.category_table.setHorizontalHeaderLabels([
            self.tr("رقم","ID"),self.tr("اسم الصنف","Category name")
        ])
        self.configure_readonly_table(self.category_table,select_rows=True)
        self.category_table.setColumnWidth(0,80)
        categories_layout.addWidget(self.category_table,1)
        tabs.addTab(categories_page,self.tr("الأصناف","Categories"))

        # Appearance
        appearance_page=QWidget()
        appearance_layout=QVBoxLayout(appearance_page)
        appearance_layout.setSpacing(14)
        appearance_card=self.card()
        appearance_card_layout=QVBoxLayout(appearance_card)
        appearance_card_layout.setContentsMargins(18,16,18,16)
        appearance_card_layout.addWidget(QLabel(self.tr("اللون الرئيسي للبرنامج","Application accent color")))
        appearance_description=QLabel(self.tr(
            "يتغير لون الأزرار والعناصر النشطة فور اختيار لون جديد.",
            "Buttons and active controls update immediately when you choose a new color."
        ))
        appearance_description.setObjectName("settingsHint")
        appearance_description.setWordWrap(True)
        appearance_card_layout.addWidget(appearance_description)
        accent_row=QHBoxLayout()
        self.accent_swatch=QLabel()
        self.accent_swatch.setFixedSize(46,34)
        self.accent_swatch.setObjectName("accentSwatch")
        self.refresh_accent_swatch()
        accent_button=QPushButton(self.tr("اختيار اللون","Choose color"))
        accent_button.clicked.connect(self.choose_accent_color)
        accent_row.addWidget(self.accent_swatch)
        accent_row.addWidget(accent_button)
        accent_row.addStretch(1)
        appearance_card_layout.addLayout(accent_row)
        appearance_layout.addWidget(appearance_card)
        appearance_layout.addStretch(1)
        tabs.addTab(appearance_page,self.tr("المظهر والألوان","Appearance"))

        # Language
        language_page=QWidget()
        language_layout=QVBoxLayout(language_page)
        language_card=self.card()
        language_card_layout=QVBoxLayout(language_card)
        language_card_layout.setContentsMargins(18,16,18,16)
        language_card_layout.addWidget(QLabel(self.tr("لغة واجهة البرنامج","Application language")))
        language_note=QLabel(self.tr(
            "يمكن التبديل بين العربية والإنجليزية. ستُحفظ اللغة ويُعاد ترتيب الواجهة بالاتجاه المناسب.",
            "Switch between Arabic and English. The language is saved and the interface direction is updated."
        ))
        language_note.setObjectName("settingsHint")
        language_note.setWordWrap(True)
        language_card_layout.addWidget(language_note)
        language_button=QPushButton(self.tr("التبديل إلى الإنجليزية","Switch to Arabic"))
        language_button.setObjectName("primary")
        language_button.setMinimumHeight(46)
        language_button.clicked.connect(self.toggle_language)
        language_card_layout.addWidget(language_button)
        language_layout.addWidget(language_card)
        language_layout.addStretch(1)
        tabs.addTab(language_page,self.tr("اللغة","Language"))

        # Backup and security
        backup_page=QWidget()
        backup_layout=QVBoxLayout(backup_page)
        backup_layout.setSpacing(12)
        security_card=self.card()
        security_layout=QVBoxLayout(security_card)
        security_layout.setContentsMargins(18,16,18,16)
        security_layout.addWidget(QLabel(self.tr("حماية دخول الكاشير","Cashier access protection")))
        pin_button=QPushButton(self.tr("تغيير الرقم السري","Change cashier PIN"))
        pin_button.clicked.connect(self.change_pin)
        security_layout.addWidget(pin_button)
        backup_layout.addWidget(security_card)

        backup_card=self.card()
        backup_card_layout=QVBoxLayout(backup_card)
        backup_card_layout.setContentsMargins(18,16,18,16)
        backup_card_layout.addWidget(QLabel(self.tr("النسخ الاحتياطي واسترجاع البيانات","Backup and restore")))
        backup_note=QLabel(self.tr(
            "تتضمن النسخة قاعدة البيانات وصور المنتجات. احتفظ بنسخة خارج جهاز الكاشير.",
            "The backup includes the database and product images. Keep a copy away from the cashier PC."
        ))
        backup_note.setObjectName("settingsHint")
        backup_note.setWordWrap(True)
        backup_card_layout.addWidget(backup_note)
        backup_actions=QHBoxLayout()
        backup_button=QPushButton(self.tr("إنشاء نسخة احتياطية","Create backup"))
        backup_button.setObjectName("primary")
        backup_button.clicked.connect(self.backup)
        restore_button=QPushButton(self.tr("استرجاع نسخة","Restore backup"))
        restore_button.clicked.connect(self.restore)
        backup_actions.addWidget(backup_button)
        backup_actions.addWidget(restore_button)
        backup_card_layout.addLayout(backup_actions)
        integrity_row=QHBoxLayout()
        self.integrity_label=QLabel(self.tr("سلامة قاعدة البيانات: لم يتم الفحص بعد","Database integrity: not checked yet"))
        self.integrity_label.setObjectName("settingsHint")
        integrity_button=QPushButton(self.tr("فحص السلامة","Check integrity"))
        integrity_button.clicked.connect(self.check_database_integrity)
        integrity_row.addWidget(self.integrity_label,1)
        integrity_row.addWidget(integrity_button)
        backup_card_layout.addLayout(integrity_row)
        backup_layout.addWidget(backup_card)
        backup_layout.addStretch(1)
        tabs.addTab(backup_page,self.tr("النسخ والحماية","Backup & security"))
        return page

    def apply_language_direction(self):
        self.setLayoutDirection(Qt.RightToLeft if self.rtl else Qt.LeftToRight)

    def toggle_language(self):
        current_page=next(
            (key for key,page in self.pages.items() if page is self.stack.currentWidget()),
            "pos"
        )
        saved_cart={product_id:dict(item) for product_id,item in self.cart.items()}
        saved_category_id=self.category_id
        saved_last_sale_id=self.last_sale_id
        self.db.set_setting("language","en" if self.rtl else "ar")
        replacement=MainWindow(self.db)
        replacement.cart=saved_cart
        replacement.category_id=saved_category_id
        replacement.last_sale_id=saved_last_sale_id or replacement.latest_completed_sale_id()
        replacement.refresh_products()
        replacement.refresh_cart()
        replacement.print_receipt_btn.setEnabled(replacement.last_sale_id is not None)
        replacement.show_page(current_page)
        replacement.show()
        self._switching=True
        self.close()
    def show_page(self,key):
        self.stack.setCurrentWidget(self.pages[key])
        for k,b in self.nav_buttons:b.setChecked(k==key)
        if key=="settings":self.refresh_product_table();self.refresh_category_table()
        if key=="reports":self.update_report()
        if key=="expenses":self.refresh_expenses()

    def refresh_session(self):
        s=self.db.current_session()
        if s:
            self.session_label.setText(self.tr("الصندوق مفتوح","Cash session open"))
        else:
            self.session_label.setText(self.tr("الصندوق مغلق","Cash session closed"))
            QTimer.singleShot(100,self.opening_session_dialog)

    def opening_session_dialog(self):
        if self.db.current_session():return
        dialog=AmountDialog(self.tr("فتح الصندوق","Open cash session"),self.tr("أدخل المبلغ الموجود فعلياً في الصندوق قبل بدء البيع.","Enter the cash physically present before starting sales."),rtl=self.rtl,hint=self.tr("هذا هو رصيد البداية الذي ستُحسب عليه مبيعات ومصاريف هذه الجلسة فقط.","This is the starting balance for this session's sales and expenses."))
        if dialog.exec()!=QDialog.Accepted:return
        opening=dialog.amount.value()*100
        confirm=self.tr(f"تأكيد فتح الصندوق بمبلغ {money(opening)}؟",f"Confirm opening the safe with {money(opening)}?")
        if QMessageBox.question(self,self.tr("تأكيد فتح الصندوق","Confirm cash opening"),confirm)!=QMessageBox.Yes:return
        try:
            self.db.open_session(opening)
            self.refresh_session(); self.refresh_daily_stats(); self.update_report()
        except Exception as exc:
            QMessageBox.critical(self,self.tr("تعذر فتح الصندوق","Could not open cash session"),str(exc))

    def refresh_products(self):
        categories=self.db.categories()
        valid_ids={category["id"] for category in categories}
        if self.category_id not in valid_ids:
            self.category_id=categories[0]["id"] if categories else None

        while self.catrow.count():
            item=self.catrow.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.category_buttons=[]
        for category in categories:
            button=QPushButton(category["name_ar"])
            button.setObjectName("categoryTab")
            button.setCheckable(True)
            button.setChecked(category["id"]==self.category_id)
            button.setMinimumSize(148,48)
            button.setSizePolicy(QSizePolicy.Fixed,QSizePolicy.Fixed)
            button.clicked.connect(lambda checked=False,cid=category["id"]: self.select_category(cid))
            self.catrow.addWidget(button)
            self.category_buttons.append(button)
        self.catrow.addStretch(1)

        while self.products_grid.count():
            item=self.products_grid.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.product_cards=[]
        products=self.db.products(self.category_id) if self.category_id is not None else []
        for product in products:
            name=product["name_ar"]
            button=QToolButton()
            button.setText(f"{name}\n{money(product['price_cents'])}")
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setMinimumSize(245,228)
            button.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            button.setIconSize(QSize(190,126))
            button.setObjectName("product")
            button.setToolTip(name)
            if product["image_path"] and Path(product["image_path"]).exists():
                button.setIcon(QIcon(product["image_path"]))
            button.clicked.connect(lambda checked=False,item=product: self.add_to_cart(item))
            self.product_cards.append(button)

        self.empty_products_label=None
        if not categories:
            self.empty_products_label=QLabel(self.tr("أضف صنفاً من الإعدادات لبدء تنظيم المنتجات","Add a category in Settings to start organizing products"))
        elif not products:
            selected=next((x["name_ar"] for x in categories if x["id"]==self.category_id),"")
            self.empty_products_label=QLabel(self.tr(f"لا توجد منتجات في صنف {selected}",f"No products in this category"))
        if self.empty_products_label:
            self.empty_products_label.setObjectName("emptyProducts")
            self.empty_products_label.setAlignment(Qt.AlignCenter)
            self.empty_products_label.setMinimumHeight(180)
        self.relayout_product_cards()

    def relayout_product_cards(self):
        if not hasattr(self,"products_grid"): return
        while self.products_grid.count():
            self.products_grid.takeAt(0)
        width=max(1,self.products_scroll.viewport().width())
        available=max(1,width-48)
        columns=max(1,min(4,(available+14)//(260+14)))
        for col in range(4):
            self.products_grid.setColumnStretch(col,1 if col<columns else 0)
        query=self.product_search.text().strip().casefold() if hasattr(self,"product_search") else ""
        visible_cards=[button for button in self.product_cards if query in button.toolTip().casefold()]
        self.search_empty_label.hide()
        if self.empty_products_label:
            self.empty_products_label.hide()
        for button in self.product_cards:
            button.hide()
        if visible_cards:
            for index,button in enumerate(visible_cards):
                button.show()
                self.products_grid.addWidget(button,index//columns,index%columns)
            rows=(len(visible_cards)+columns-1)//columns
            for row in range(rows):
                self.products_grid.setRowStretch(row,0)
        elif self.product_cards and query:
            self.search_empty_label.setText(self.tr("ما لقيناش منتج بهذا الاسم في الصنف الحالي","No products match this search in the current category"))
            self.products_grid.addWidget(self.search_empty_label,0,0,1,columns)
            self.search_empty_label.show()
            self.products_grid.setRowStretch(0,1)
        elif self.empty_products_label:
            self.products_grid.addWidget(self.empty_products_label,0,0,1,columns)
            self.empty_products_label.show()
            self.products_grid.setRowStretch(0,1)

    def refresh_product_search(self):
        query=self.product_search.text().strip().casefold()
        if not query:
            self.refresh_products()
            return
        products=self.db.products()
        matches=[p for p in products if query in str(p["name_ar"]).casefold()
                 or query in str(p["name_en"]).casefold()
                 or query in str(p["category_ar"]).casefold()]
        while self.products_grid.count():
            item=self.products_grid.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.product_cards=[]
        for product in matches:
            name=product["name_ar"]
            button=QToolButton()
            button.setText(f"{name}\\n{money(product['price_cents'])}")
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            button.setMinimumSize(245,228)
            button.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            button.setIconSize(QSize(190,126))
            button.setObjectName("product")
            button.setToolTip(f"{name} — {product['category_ar']}")
            if product["image_path"] and Path(product["image_path"]).exists():
                button.setIcon(QIcon(product["image_path"]))
            button.clicked.connect(lambda checked=False,item=product: self.add_to_cart(item))
            self.product_cards.append(button)
        if not matches:
            self.search_empty_label.setText(self.tr("ما لقيناش منتج مطابق في كامل القائمة","No matching product found"))
            self.products_grid.addWidget(self.search_empty_label,0,0,1,4)
            self.search_empty_label.show()
        else:
            self.relayout_product_cards()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"product_cards"):
            QTimer.singleShot(0,self.relayout_product_cards)

    def select_category(self,cid):
        self.category_id=cid
        if hasattr(self,"product_search") and self.product_search.text():
            self.product_search.clear()
        self.refresh_products()
    def add_to_cart(self,p):
        if not self.db.current_session():self.opening_session_dialog()
        if not self.db.current_session():return
        if p["id"] in self.cart:self.cart[p["id"]]["quantity"]+=1
        else:self.cart[p["id"]]={"id":p["id"],"name":p["name_ar"],"price_cents":p["price_cents"],"quantity":1}
        self.refresh_cart()
    def refresh_cart(self):
        self.cart_table.setRowCount(len(self.cart));total=0
        for r,x in enumerate(self.cart.values()):
            line=x["price_cents"]*x["quantity"];total+=line
            for c,v in enumerate([x["name"],str(x["quantity"]),money(x["price_cents"]),money(line)]):self.cart_table.setItem(r,c,QTableWidgetItem(v))
        self.total_label.setText(money(total))
        self.checkout.setEnabled(bool(self.cart) and self.db.current_session() is not None)
        self.clear_cart_button.setEnabled(bool(self.cart))
        self.refresh_daily_stats()
    def refresh_daily_stats(self):
        if not hasattr(self,"daily_stats"): return
        session=self.db.current_session()
        if not session: self.daily_stats.setText(self.tr("افتح الصندوق لبدء البيع","Open the cash session to start selling")); return
        totals=self.db.session_totals(session["id"]); orders=self.db.session_order_count(session["id"])
        self.daily_stats.setText(f"{self.tr('مبيعات اليوم','Today sales')}: {money(totals['sales'])}    •    {self.tr('الطلبات','Orders')}: {orders}    •    {self.tr('المصاريف','Expenses')}: {money(totals['expenses'])}")
    def selected_cart_item(self):
        r=self.cart_table.currentRow()
        if r<0 or r>=len(self.cart):return None
        return list(self.cart.keys())[r]
    def edit_cart_quantity(self,row,column):
        if column!=1 or row<0 or row>=len(self.cart):
            return
        product_id=list(self.cart.keys())[row]
        current=self.cart[product_id]["quantity"]
        quantity,ok=QInputDialog.getInt(
            self,self.tr("تعديل الكمية","Edit quantity"),
            self.tr("الكمية المطلوبة","New quantity"),current,1,9999,1
        )
        if ok:
            self.cart[product_id]["quantity"]=quantity
            self.refresh_cart()

    def increase_item(self):
        k=self.selected_cart_item()
        if k:self.cart[k]["quantity"]+=1;self.refresh_cart()
    def decrease_item(self):
        k=self.selected_cart_item()
        if k:
            self.cart[k]["quantity"]-=1
            if self.cart[k]["quantity"]<=0:del self.cart[k]
            self.refresh_cart()
    def remove_item(self):
        k=self.selected_cart_item()
        if k:del self.cart[k];self.refresh_cart()
    def clear_cart(self,confirm=True):
        if not self.cart:return
        if confirm:
            answer=QMessageBox.question(
                self,self.tr("إفراغ الطلب","Clear order"),
                self.tr("هل تريد حذف جميع المنتجات من الطلب الحالي؟","Remove all items from the current order?"),
                QMessageBox.Yes|QMessageBox.No
            )
            if answer!=QMessageBox.Yes:return
        self.cart.clear()
        self.refresh_cart()
    def confirm_sale(self):
        session=self.db.current_session()
        if not session:
            QMessageBox.warning(self,self.tr("نقطة البيع","Point of Sale"),self.tr("افتح الصندوق أولاً","Open the cash session first")); return
        if not self.cart:return
        items=list(self.cart.values())
        subtotal=sum(item["price_cents"]*item["quantity"] for item in items)
        current=self.db.session_totals(session["id"])["expected"]
        dialog=CheckoutDialog(items,subtotal,current,self.rtl,self)
        if dialog.exec()!=QDialog.Accepted:return
        try:
            sale_id=self.db.add_sale(session["id"],items,discount_cents=dialog.discount_cents)
            self.last_sale_id=sale_id; self.print_receipt_btn.setEnabled(True); self.clear_cart(confirm=False)
            self.refresh_daily_stats(); self.refresh_session(); self.update_report()
            self.notify(self.tr("تم تسجيل البيع بنجاح","Sale recorded successfully"))
            if dialog.print_requested:
                self.print_sale_receipt(sale_id)
        except Exception as exc:
            QMessageBox.critical(self,self.tr("تعذر تسجيل البيع","Could not record sale"),str(exc))

    def receipt_amount_html(self,cents):
        value=int(cents)
        whole,fraction=divmod(abs(value),100)
        sign="-" if value<0 else ""
        # Isolate the amount from Arabic labels so digits and currency never swap places.
        return (f"<span class='money' dir='ltr'><bdi>{sign}{whole:,}.{fraction:02d}</bdi>"
                f"&nbsp;<span class='currency' dir='rtl'>دج</span></span>")

    def build_receipt_html(self,sale,items,paper_width):
        narrow=int(paper_width)==58
        direction="rtl" if self.rtl else "ltr"
        content_width=202 if narrow else 286
        font_size=8.5 if narrow else 9.5
        receipt_id=html.escape(str(sale["id"]))
        try:
            stamp=datetime.fromisoformat(str(sale["created_at"]))
            date_text=stamp.strftime("%d/%m/%Y")
            time_text=stamp.strftime("%H:%M:%S")
        except (TypeError,ValueError):
            date_text=html.escape(str(sale["created_at"] or ""))
            time_text=""

        rows=[]
        for item in items:
            name=html.escape(str(item["product_name"]))
            quantity=int(item["quantity"])
            unit_html=self.receipt_amount_html(item["unit_price_cents"])
            line_html=self.receipt_amount_html(item["line_total_cents"])
            if narrow:
                rows.append(
                    "<tr class='narrow-item'><td colspan='2'>"
                    f"<div class='product-name'>{name}</div>"
                    "<table class='narrow-detail' dir='rtl'><tr>"
                    f"<td class='quantity-unit'><span class='qty'>{quantity}</span> × {unit_html}</td>"
                    f"<td class='line-total'>{line_html}</td>"
                    "</tr></table></td></tr>"
                )
            else:
                rows.append(
                    "<tr>"
                    f"<td class='product-name'>{name}</td>"
                    f"<td class='qty'>{quantity}</td>"
                    f"<td class='numeric'>{unit_html}</td>"
                    f"<td class='numeric line-total'>{line_html}</td>"
                    "</tr>"
                )

        if narrow:
            item_header=(
                f"<tr><th colspan='2'>{self.tr('تفاصيل المنتجات','Items')}</th></tr>"
            )
            item_widths="<col style='width:58%'><col style='width:42%'>"
        else:
            item_header=(
                f"<tr><th class='product-heading'>{self.tr('المنتج','Product')}</th>"
                f"<th>{self.tr('الكمية','Qty')}</th>"
                f"<th>{self.tr('سعر الوحدة','Unit price')}</th>"
                f"<th>{self.tr('المجموع','Total')}</th></tr>"
            )
            item_widths=(
                "<col style='width:38%'><col style='width:12%'>"
                "<col style='width:24%'><col style='width:26%'>"
            )

        subtotal=int(sale["total_cents"])+int(sale["discount_cents"])
        subtotal_html=self.receipt_amount_html(subtotal)
        discount_html=self.receipt_amount_html(sale["discount_cents"])
        total_html=self.receipt_amount_html(sale["total_cents"])
        voided=sale["status"]!="completed"
        voided_banner=(
            f"<div class='voided'>{self.tr('عملية بيع ملغاة','VOIDED SALE')}</div>"
            if voided else ""
        )
        brand=html.escape(self.tr(BRAND_NAME_AR,BRAND_NAME_EN))
        thanks=html.escape(self.tr("شكراً لزيارتكم","Thank you for visiting"))
        return f"""<!DOCTYPE html>
<html dir="{direction}">
<head><meta charset="utf-8"><style>
body{{width:{content_width-12}px;margin:0 auto;padding:5px 6px;background:#fff;color:#111;
font-family:Arial,'Segoe UI',sans-serif;font-size:{font_size}pt;line-height:1.32;overflow-wrap:anywhere;}}
*{{color:#111;}}
.header{{text-align:center;padding:2px 0 9px;border-bottom:1px dashed #555;}}
.logo{{width:{112 if narrow else 142}px;height:auto;max-height:62px;object-fit:contain;}}
.brand{{font-size:{14 if narrow else 16}pt;font-weight:800;margin:3px 0 2px;}}
.receipt-kind{{font-size:8pt;color:#444;}}
.meta{{width:100%;border-collapse:collapse;margin-top:7px;}}
.meta td{{padding:2.5px 1px;font-size:8pt;}}
.meta .meta-label{{text-align:right;color:#555;}}
.meta .meta-value{{text-align:left;direction:ltr;white-space:nowrap;font-weight:700;}}
.voided{{margin:8px 0;padding:6px;border:1.5px solid #333;text-align:center;font-size:12pt;font-weight:900;}}
.items{{width:100%;max-width:100%;border-collapse:collapse;table-layout:fixed;margin-top:9px;}}
.items th{{font-size:{7.5 if narrow else 8.5}pt;font-weight:800;padding:6px 2px;border-bottom:1.5px solid #222;text-align:center;}}
.items td{{padding:5px 2px;border-bottom:1px dotted #aaa;vertical-align:middle;overflow-wrap:anywhere;word-break:normal;}}
.items .product-heading{{text-align:right;}}
.items .product-name{{font-weight:700;text-align:right;}}
.items .qty{{text-align:center;direction:ltr;white-space:nowrap;}}
.items .numeric{{text-align:center;white-space:normal;font-size:{7.2 if narrow else 8.2}pt;}}
.items .line-total{{font-weight:800;}}
.narrow-item td{{padding:6px 1px 7px;border-bottom:1px dotted #999;}}
.narrow-detail{{width:100%;border-collapse:collapse;margin-top:3px;}}
.narrow-detail td{{padding:1px 0;border:0;font-size:8pt;}}
.narrow-detail .quantity-unit{{text-align:right;white-space:nowrap;}}
.narrow-detail .line-total{{text-align:left;direction:ltr;white-space:nowrap;font-size:8.5pt;}}
.money{{direction:ltr;unicode-bidi:embed;white-space:nowrap;font-weight:inherit;display:inline-block;}} .currency{{unicode-bidi:isolate;font-size:0.9em;}}
.totals{{width:100%;border-collapse:collapse;margin-top:10px;border-top:1px dashed #555;}}
.totals td{{padding:4px 1px;vertical-align:middle;}}
.totals .label{{text-align:right;color:#333;}}
.totals .value{{text-align:left;direction:ltr;white-space:nowrap;font-weight:700;font-size:9pt;}}
.totals .final td{{border-top:1.8px solid #222;padding-top:7px;font-size:{10.5 if narrow else 12}pt;font-weight:900;}}
.footer{{text-align:center;margin-top:10px;padding-top:8px;border-top:1px dashed #555;font-size:8.5pt;font-weight:700;}}
.footer-note{{font-size:7.5pt;font-weight:400;color:#555;margin-top:3px;}}
</style></head>
<body>
<div class="header">
<img class="logo" src="brand-logo">
<div class="brand">{brand}</div>
<div class="receipt-kind">{self.tr('وصل بيع','SALES RECEIPT')}</div>
<table class="meta" dir="rtl">
<tr><td class="meta-label">{self.tr('رقم الوصل','Receipt no.')}</td><td class="meta-value">#{receipt_id}</td></tr>
<tr><td class="meta-label">{self.tr('التاريخ','Date')}</td><td class="meta-value">{html.escape(date_text)}</td></tr>
<tr><td class="meta-label">{self.tr('الوقت','Time')}</td><td class="meta-value">{html.escape(time_text)}</td></tr>
</table>
</div>
{voided_banner}
<table class="items" dir="rtl">
<colgroup>{item_widths}</colgroup>
{item_header}
{''.join(rows)}
</table>
<table class="totals" dir="rtl">
<tr><td class="label">{self.tr('المجموع الفرعي','Subtotal')}</td><td class="value">{subtotal_html}</td></tr>
<tr><td class="label">{self.tr('التخفيض','Discount')}</td><td class="value">{discount_html}</td></tr>
<tr class="final"><td class="label">{self.tr('المبلغ الإجمالي','TOTAL')}</td><td class="value">{total_html}</td></tr>
</table>
<div class="footer">{thanks}</div>
<div class="footer-note">{html.escape(self.tr(BRAND_NAME_AR,BRAND_NAME_EN))}</div>
</body></html>"""

    def latest_completed_sale_id(self):
        return self.db.latest_completed_sale_id()

    def print_last_receipt(self):
        self.last_sale_id=self.latest_completed_sale_id()
        if not self.last_sale_id:
            QMessageBox.information(
                self,self.tr("إعادة طباعة آخر وصل","Reprint last receipt"),
                self.tr("لا توجد عملية بيع مكتملة لطباعة وصلها بعد.","There is no completed sale to print yet.")
            )
            return
        self.print_sale_receipt(self.last_sale_id)

    def print_selected_sale_receipt(self):
        selected=self.sales_table.selectionModel().selectedRows()
        row=selected[0].row() if selected else self.sales_table.currentRow()
        if row<0 or not self.sales_table.item(row,0):
            QMessageBox.information(self,self.tr("أرشيف المبيعات","Sales archive"),self.tr("حدد سطراً من عملية البيع أولاً، ثم اضغط طباعة الوصل المحدد.","Select a sale row first, then choose Print selected receipt."))
            return
        sale_id=int(self.sales_table.item(row,0).text())
        self.print_sale_receipt(sale_id)

    def detect_receipt_paper_width(self,printer_info):
        """Detect 58/80mm thermal rolls from the installed default driver."""
        if not printer_info or printer_info.isNull():
            return None
        name=printer_info.printerName().lower().replace(" ","")
        compact_name="".join(character for character in name if character.isalnum())
        if any(token in compact_name for token in ("58mm","pos58","xp58","xprinter58","pt58")):
            return 58
        if any(token in compact_name for token in ("80mm","pos80","xp80","xprinter80","pt80")):
            return 80
        try:
            candidates=[]
            for page in printer_info.supportedPageSizes():
                size=page.size(QPageSize.Unit.Millimeter)
                short_side=min(size.width(),size.height())
                long_side=max(size.width(),size.height())
                if 45 <= short_side <= 90 and long_side >= 100:
                    candidates.append(short_side)
            if candidates:
                closest=min(candidates,key=lambda value:min(abs(value-58),abs(value-80)))
                return 58 if abs(closest-58)<abs(closest-80) else 80
        except (AttributeError,TypeError,ValueError):
            pass
        return None

    def print_sale_receipt(self,sale_id):
        details=self.db.sale_details(sale_id)
        if not details:
            QMessageBox.warning(self,self.tr("الطباعة","Printing"),self.tr("الوصل غير موجود","Receipt not found"))
            return

        printer_info=QPrinterInfo.defaultPrinter()
        printer_available=bool(printer_info and not printer_info.isNull())
        detected_width=self.detect_receipt_paper_width(printer_info) if printer_available else None
        try:
            saved_width=int(self.db.setting("receipt_paper_width","80"))
        except (TypeError,ValueError):
            saved_width=80
        paper_width=detected_width or (saved_width if saved_width in (58,80) else 80)
        if detected_width in (58,80):
            self.db.set_setting("receipt_paper_width",str(detected_width))
        printer_name=printer_info.printerName() if printer_available else ""

        sale=details["sale"]
        items=details["items"]
        receipt_html=self.build_receipt_html(sale,items,paper_width)
        preview=ReceiptPreviewDialog(
            receipt_html,paper_width,self.rtl,brand_logo_image(),self,
            printer_name=printer_name,printer_available=printer_available,
            paper_width_detected=detected_width in (58,80)
        )
        if preview.exec()!=QDialog.Accepted or not preview.print_requested:
            return

        try:
            printer=QPrinter(QPrinter.HighResolution)
            printer.setPrinterName(printer_name)
            measure_document=QTextDocument()
            measure_document.addResource(QTextDocument.ImageResource,QUrl("brand-logo"),brand_logo_image())
            measure_document.setHtml(receipt_html)
            printable_width_mm=paper_width-4.0
            printable_width_px=printable_width_mm*96.0/25.4
            measure_document.setTextWidth(printable_width_px)
            measure_document.adjustSize()
            content_height_mm=measure_document.size().height()*25.4/96.0
            paper_height=max(88,int(content_height_mm+4.0+0.99))
            page_size=QPageSize(
                QSizeF(float(paper_width),float(paper_height)),
                QPageSize.Unit.Millimeter,
                f"Al Omda receipt {paper_width}mm",
                QPageSize.SizeMatchPolicy.ExactMatch,
            )
            layout=QPageLayout(
                page_size,
                QPageLayout.Orientation.Portrait,
                QMarginsF(2.0,2.0,2.0,2.0),
                QPageLayout.Unit.Millimeter,
            )
            printer.setPageLayout(layout)
            printer.setResolution(203)

            document=QTextDocument()
            document.setHtml(receipt_html)
            document.addResource(QTextDocument.ImageResource,QUrl("brand-logo"),brand_logo_image())
            page_rect=printer.pageRect(QPrinter.Unit.Point)
            document.setPageSize(QSizeF(page_rect.width(),page_rect.height()))
            document.print(printer)
            self.notify(self.tr(
                f"تم إرسال وصل العملية رقم {sale_id} إلى الطابعة",
                f"Receipt #{sale_id} sent to the default printer"
            ))
        except Exception as exc:
            QMessageBox.critical(
                self,self.tr("تعذر طباعة الوصل","Receipt printing failed"),
                self.tr(f"لم يتم إرسال الوصل للطابعة: {exc}",f"The receipt could not be sent to the printer: {exc}")
            )

    def refresh_expenses(self):
        if not hasattr(self,"expenses_table"):return
        start,end=self.selected_period_dates(self.expense_period,self.expense_period_start,self.expense_period_end)
        rows=self.db.report_expenses(start,end)
        self.expenses_table.setRowCount(len(rows))
        for i,x in enumerate(rows):
            category_names={"أجور العمال":"Staff wages","مشتريات ولوازم":"Purchases and supplies","كهرباء وماء":"Utilities","تنظيف":"Cleaning","صيانة":"Maintenance","أخرى":"Other"}
            shown_category=x["category"] if self.rtl else category_names.get(x["category"],x["category"])
            vals=[str(x["id"]),display_timestamp(x["created_at"]),shown_category,money(x["amount_cents"]),x["note"]]
            for j,value in enumerate(vals):self.expenses_table.setItem(i,j,QTableWidgetItem(value))

    def add_expense(self):
        session=self.db.current_session()
        if not session:
            QMessageBox.warning(self,self.tr("المصاريف","Expenses"),self.tr("افتح الصندوق أولاً","Open the cash session first")); return
        amount=self.exp_amount.value()*100
        category=self.exp_cat.currentData() or self.exp_cat.currentText()
        category_label=self.exp_cat.currentText()
        note=self.exp_note.text().strip()
        expected=self.db.session_totals(session["id"])["expected"]
        message=self.tr(
            f"تأكيد إخراج {money(amount)} للصنف: {category_label}؟"+chr(10)+f"الرصيد بعد العملية: {money(expected-amount)}",
            f"Confirm expense of {money(amount)} for {category_label}?"+chr(10)+f"Balance after transaction: {money(expected-amount)}"
        )
        if QMessageBox.question(self,self.tr("تأكيد المصروف","Confirm expense"),message)!=QMessageBox.Yes:return
        try:
            self.db.add_expense(session["id"],category,amount,note)
            self.refresh_daily_stats(); self.refresh_expenses(); self.update_report()
            self.exp_amount.setValue(1); self.exp_note.clear()
            self.notify(self.tr("تم تسجيل المصروف بنجاح","Expense recorded successfully"))
        except Exception as exc:
            QMessageBox.critical(self,self.tr("خطأ في تسجيل المصروف","Expense error"),str(exc))

    def update_report(self):
        if not hasattr(self,"sales_metric"): return
        start_text,end_text=self.selected_period_dates(self.period,self.period_start,self.period_end)
        report=self.db.report(start_text,end_text)
        nl=chr(10)
        self.sales_metric.setText(self.tr("المبيعات","Sales")+nl+self.tr("اضغط لعرض المنتجات المباعة","Open products sold")+nl+money(report["sales"]))
        self.expenses_metric.setText(self.tr("المصاريف","Expenses")+nl+money(report["expenses"]))
        self.orders_metric.setText(self.tr("عدد الطلبات","Orders")+nl+str(report["orders"]))
        self.net_metric.setText(self.tr("صافي الحركة","Net movement")+nl+money(report["net_cash_flow"]))
        current=self.db.current_session()
        if current:
            totals=self.db.session_totals(current["id"])
            self.cash_session_heading.setText(self.tr(f"الجلسة المفتوحة حالياً — رقم {current['id']}",f"Current open session — #{current['id']}"))
            self.cash_session_note.hide()
            self.cash_opening_value.setText(money(totals["opening"]))
            self.cash_sales_value.setText(money(totals["sales"]))
            self.cash_expenses_value.setText(money(totals["expenses"]))
            self.cash_expected_value.setText(money(totals["expected"]))
            for widget in self.cash_metric_values.values(): widget.parentWidget().show()
        else:
            self.cash_session_heading.setText(self.tr("لا توجد جلسة صندوق مفتوحة","No open cash session"))
            self.cash_session_note.setText(self.tr("افتح الصندوق لتسجيل المبلغ الافتتاحي ومتابعة الرصيد المتوقع.","Open a cash session to record the opening cash and track the expected balance."))
            self.cash_session_note.show()
            for widget in self.cash_metric_values.values():
                widget.setText("—"); widget.parentWidget().hide()

        product_rows=self.db.report_product_totals(start_text,end_text)
        self.product_totals_table.setRowCount(len(product_rows))
        for i,item in enumerate(product_rows):
            values=(item["product_name"],str(item["quantity"]),money(item["total"]))
            for j,value in enumerate(values): self.product_totals_table.setItem(i,j,QTableWidgetItem(value))

        sessions=self.db.recent_sessions(200); self.sessions_table.setRowCount(len(sessions))
        for i,session in enumerate(sessions):
            expected=session["expected_cash_cents"]
            if session["status"]=="open": expected=self.db.session_totals(session["id"])["expected"]
            values=(
                str(session["id"]),display_timestamp(session["opened_at"]),
                display_timestamp(session["closed_at"]) if session["closed_at"] else "—",
                self.tr("مفتوحة","Open") if session["status"]=="open" else self.tr("مغلقة","Closed"),
                money(session["opening_cash_cents"]),money(session["sales_total"]),money(session["expense_total"]),
                money(expected or 0),money(session["counted_cash_cents"]) if session["counted_cash_cents"] is not None else "—",
                money(session["variance_cents"]) if session["variance_cents"] is not None else "—"
            )
            for j,value in enumerate(values):
                cell=QTableWidgetItem(value)
                if j==3:
                    cell.setTextAlignment(Qt.AlignCenter)
                    cell.setForeground(QColor("#39B879" if session["status"]=="open" else "#ADB4BE"))
                elif j in (0,4,5,6,7,8,9):
                    cell.setTextAlignment(Qt.AlignCenter)
                self.sessions_table.setItem(i,j,cell)

        self.refresh_sales_archive()

    def refresh_sales_archive(self):
        if not hasattr(self,"sales_table"):
            return
        sales=self.db.sales_history()
        self.sales_table.setRowCount(len(sales))
        for i,sale in enumerate(sales):
            status_labels={
                "completed":self.tr("مكتملة","Completed"),
                "voided":self.tr("ملغاة","Voided"),
                "refunded":self.tr("مسترجعة","Refunded"),
            }
            status=status_labels.get(sale["status"],str(sale["status"]))
            values=(str(sale["id"]),display_timestamp(sale["created_at"]),money(sale["total_cents"]),status)
            for j,value in enumerate(values):
                cell=QTableWidgetItem(value)
                if j in (0,2): cell.setTextAlignment(Qt.AlignCenter)
                if j==3:
                    cell.setTextAlignment(Qt.AlignCenter)
                    color={"completed":"#39B879","voided":"#E45B61","refunded":"#E5A93D"}.get(sale["status"],"#ADB4BE")
                    cell.setForeground(QColor(color))
                self.sales_table.setItem(i,j,cell)
        self.filter_sales_archive()

    def filter_sales_archive(self):
        if not hasattr(self,"sales_table") or not hasattr(self,"sales_search"):
            return
        query=self.sales_search.text().strip().casefold()
        for row in range(self.sales_table.rowCount()):
            values=[self.sales_table.item(row,col).text() if self.sales_table.item(row,col) else ""
                    for col in range(self.sales_table.columnCount())]
            self.sales_table.setRowHidden(row,bool(query) and query not in " ".join(values).casefold())

    def show_sale_details(self):
        row=self.sales_table.currentRow()
        if row<0:
            QMessageBox.information(self,self.tr("أرشيف المبيعات","Sales archive"),self.tr("اختر عملية بيع أولاً","Select a sale first")); return
        sale_id=int(self.sales_table.item(row,0).text())
        details=self.db.sale_details(sale_id)
        if not details:return
        sale=details["sale"]
        dialog=QDialog(self)
        dialog.setWindowTitle(self.tr(f"تفاصيل عملية البيع رقم {sale_id}",f"Sale #{sale_id} details"))
        dialog.setLayoutDirection(Qt.RightToLeft if self.rtl else Qt.LeftToRight)
        dialog.setMinimumSize(680,480)
        layout=QVBoxLayout(dialog); layout.setSpacing(10)
        layout.addWidget(QLabel(self.tr("التاريخ والوقت: ","Date & time: ")+display_timestamp(sale["created_at"])))
        table=QTableWidget(len(details["items"]),4)
        table.setHorizontalHeaderLabels([self.tr("المنتج","Product"),self.tr("الكمية","Quantity"),self.tr("سعر الوحدة","Unit price"),self.tr("مجموع السطر","Line total")])
        table.setEditTriggers(QTableWidget.NoEditTriggers); table.setSelectionMode(QTableWidget.NoSelection)
        table.verticalHeader().setVisible(False); table.setCornerButtonEnabled(False); table.horizontalHeader().setStretchLastSection(True)
        for i,item in enumerate(details["items"]):
            values=(item["product_name"],str(item["quantity"]),money(item["unit_price_cents"]),money(item["line_total_cents"]))
            for j,value in enumerate(values): table.setItem(i,j,QTableWidgetItem(value))
        layout.addWidget(table,1)
        subtotal=sale["total_cents"]+sale["discount_cents"]
        layout.addWidget(QLabel(self.tr("المجموع الفرعي: ","Subtotal: ")+money(subtotal)))
        layout.addWidget(QLabel(self.tr("التخفيض: ","Discount: ")+money(sale["discount_cents"])))
        layout.addWidget(QLabel(self.tr("المبلغ النهائي: ","Final amount: ")+money(sale["total_cents"])))
        buttons=QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText(self.tr("إغلاق","Close"))
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def void_selected_sale(self):
        row=self.sales_table.currentRow()
        if row<0:
            QMessageBox.information(self,self.tr("أرشيف المبيعات","Sales archive"),self.tr("اختر عملية بيع أولاً","Select a sale first"));return
        sale_id=int(self.sales_table.item(row,0).text())
        reason,ok=QInputDialog.getText(self,self.tr("إلغاء البيع","Void sale"),self.tr("سبب الإلغاء (إجباري)","Reason for voiding (required)"))
        if not ok:return
        if not reason.strip():
            QMessageBox.warning(self,self.tr("إلغاء البيع","Void sale"),self.tr("يجب إدخال سبب الإلغاء","A reason is required"));return
        if QMessageBox.question(self,self.tr("تأكيد إلغاء البيع","Confirm sale void"),self.tr("هل تؤكد إلغاء عملية البيع؟ سيتم تسجيل عكس الحركة في الصندوق.","Confirm voiding this sale? The reversal will be recorded in the cash ledger."))!=QMessageBox.Yes:return
        try:
            amount=self.db.void_sale(sale_id,reason)
            self.last_sale_id=self.latest_completed_sale_id()
            self.print_receipt_btn.setEnabled(self.last_sale_id is not None)
            self.notify(self.tr(f"تم إلغاء البيع بقيمة {money(amount)}",f"Sale voided: {money(amount)}"))
            self.update_report();self.refresh_session();self.refresh_daily_stats()
        except ValueError as exc:
            messages={
                "sale_session_not_open":self.tr("يمكن إلغاء مبيعات الجلسة المفتوحة فقط. المبيعات المؤرشفة تبقى محفوظة.","Only sales in the currently open session can be voided."),
                "sale_not_active":self.tr("عملية البيع ملغاة أو غير نشطة مسبقاً.","This sale is already voided or inactive."),
                "sale_not_found":self.tr("عملية البيع غير موجودة.","Sale not found.")
            }
            QMessageBox.warning(self,self.tr("تعذر إلغاء البيع","Could not void sale"),messages.get(str(exc),str(exc)))
    def refresh_product_table(self):
        if not hasattr(self,"product_table"):return
        rows=self.db.products();self.product_table.setRowCount(len(rows))
        for i,p in enumerate(rows):
            vals=[str(p["id"]),p["name_ar"],money(p["price_cents"])]
            for j,v in enumerate(vals):
                item=QTableWidgetItem(v)
                if j in (0,2): item.setTextAlignment(Qt.AlignCenter)
                self.product_table.setItem(i,j,item)
    def add_product(self):
        dialog=ProductDialog(self.db,rtl=self.rtl)
        if dialog.exec()!=QDialog.Accepted:return
        name=dialog.ar.text().strip()
        if not name:
            QMessageBox.warning(self,self.tr("بيانات المنتج","Product details"),self.tr("أدخل اسم المنتج أولاً","Enter a product name first")); return
        try:
            self.db.save_product(None,dialog.cat.currentData(),name,name,dialog.price.value()*100,dialog.image)
            self.refresh_product_table(); self.refresh_products()
        except Exception as exc:
            QMessageBox.critical(self,self.tr("تعذر حفظ المنتج","Could not save product"),str(exc))

    def edit_product(self):
        row=self.product_table.currentRow()
        if row<0:
            QMessageBox.information(self,self.tr("إدارة المنتجات","Product management"),self.tr("اختر منتجاً من الجدول أولاً","Select a product from the table first")); return
        product_id=int(self.product_table.item(row,0).text())
        product=next((item for item in self.db.products() if item["id"]==product_id),None)
        if not product:return
        dialog=ProductDialog(self.db,product,self.rtl)
        if dialog.exec()!=QDialog.Accepted:return
        name=dialog.ar.text().strip()
        if not name:
            QMessageBox.warning(self,self.tr("بيانات المنتج","Product details"),self.tr("اسم المنتج لا يمكن أن يكون فارغاً","Product name cannot be empty")); return
        try:
            self.db.save_product(product_id,dialog.cat.currentData(),name,name,dialog.price.value()*100,dialog.image)
            self.refresh_product_table(); self.refresh_products()
        except Exception as exc:
            QMessageBox.critical(self,self.tr("تعذر تعديل المنتج","Could not update product"),str(exc))

    def disable_product(self):
        row=self.product_table.currentRow()
        if row<0:
            QMessageBox.information(self,self.tr("إدارة المنتجات","Product management"),self.tr("اختر منتجاً أولاً","Select a product first")); return
        product_id=int(self.product_table.item(row,0).text())
        question=self.tr("هل تريد تعطيل هذا المنتج؟ لن يظهر في نقطة البيع، وستبقى المبيعات القديمة محفوظة.","Disable this product? It will disappear from the POS, while historical sales remain.")
        if QMessageBox.question(self,self.tr("تعطيل المنتج","Disable product"),question)!=QMessageBox.Yes:return
        try:
            self.db.deactivate_product(product_id)
            self.refresh_product_table(); self.refresh_products()
        except Exception as exc:
            QMessageBox.critical(self,self.tr("تعذر تعطيل المنتج","Could not disable product"),str(exc))

    def refresh_category_table(self):
        if not hasattr(self,"category_table"):return
        rows=self.db.categories();self.category_table.setRowCount(len(rows))
        for i,c in enumerate(rows):
            for j,value in enumerate((str(c["id"]),c["name_ar"])):
                item=QTableWidgetItem(value)
                if j==0:item.setTextAlignment(Qt.AlignCenter)
                self.category_table.setItem(i,j,item)

    def add_category(self):
        name=self.new_cat_ar.text().strip()
        if not name:
            QMessageBox.warning(self,self.tr("إدارة الأصناف","Category management"),self.tr("أدخل اسم الصنف أولاً","Enter a category name first")); return
        try:
            self.db.add_category(name,name)
            self.new_cat_ar.clear()
            self.refresh_products(); self.refresh_category_table()
        except Exception as exc:
            QMessageBox.warning(self,self.tr("تعذر إضافة الصنف","Could not add category"),str(exc))

    def edit_category(self):
        row=self.category_table.currentRow()
        if row<0:
            QMessageBox.information(self,self.tr("إدارة الأصناف","Category management"),self.tr("اختر صنفاً أولاً","Select a category first")); return
        category_id=int(self.category_table.item(row,0).text())
        current=next((item for item in self.db.categories() if item["id"]==category_id),None)
        if not current:return
        name,ok=QInputDialog.getText(self,self.tr("تعديل الصنف","Edit category"),self.tr("اسم الصنف","Category name"),text=current["name_ar"])
        if not ok:return
        name=name.strip()
        if not name:
            QMessageBox.warning(self,self.tr("إدارة الأصناف","Category management"),self.tr("اسم الصنف لا يمكن أن يكون فارغاً","Category name cannot be empty")); return
        try:
            self.db.update_category(category_id,name,name)
            self.refresh_category_table(); self.refresh_products()
        except Exception as exc:
            QMessageBox.warning(self,self.tr("تعذر تعديل الصنف","Could not update category"),str(exc))

    def disable_category(self):
        row=self.category_table.currentRow()
        if row<0:
            QMessageBox.information(self,self.tr("إدارة الأصناف","Category management"),self.tr("اختر صنفاً أولاً","Select a category first")); return
        category_id=int(self.category_table.item(row,0).text())
        question=self.tr("تعطيل الصنف؟ لا يمكن تعطيله ما دامت فيه منتجات نشطة. المبيعات القديمة ستبقى محفوظة.","Disable category? It cannot be disabled while it contains active products. Historical sales remain.")
        if QMessageBox.question(self,self.tr("تعطيل الصنف","Disable category"),question)!=QMessageBox.Yes:return
        try:
            self.db.deactivate_category(category_id)
            self.refresh_category_table(); self.refresh_products()
        except ValueError:
            QMessageBox.warning(self,self.tr("تعذر تعطيل الصنف","Could not disable category"),self.tr("انقل المنتجات النشطة إلى صنف آخر أو عطّلها أولاً.","Move active products to another category or disable them first."))
        except Exception as exc:
            QMessageBox.critical(self,self.tr("تعذر تعطيل الصنف","Could not disable category"),str(exc))

    def refresh_accent_swatch(self):
        if not hasattr(self,"accent_swatch"):return
        color=self.db.setting("accent_color",ORANGE)
        self.accent_swatch.setStyleSheet(
            f"background:{color};border:1px solid #AAB0BA;border-radius:7px;"
        )

    def check_database_integrity(self):
        try:
            result=self.db.integrity_check()
            if result=="ok":
                self.integrity_label.setText(self.tr("سلامة قاعدة البيانات: سليمة","Database integrity: OK"))
                self.notify(self.tr("فحص قاعدة البيانات ناجح","Database integrity check passed"))
            else:
                self.integrity_label.setText(self.tr(f"نتيجة الفحص: {result}",f"Integrity check: {result}"))
                QMessageBox.warning(self,self.tr("تنبيه سلامة البيانات","Database integrity warning"),str(result))
        except Exception as exc:
            QMessageBox.critical(self,self.tr("فشل فحص قاعدة البيانات","Database check failed"),str(exc))

    def choose_accent_color(self):
        global ORANGE
        previous=self.db.setting("accent_color",ORANGE)
        current=QColor(previous)
        color=QColorDialog.getColor(current,self,self.tr("اللون الرئيسي","Accent color"))
        if not color.isValid():return
        ORANGE=color.name()
        self.db.set_setting("accent_color",ORANGE)
        app=QApplication.instance()
        if app:
            app.setStyleSheet(app.styleSheet().replace(previous,ORANGE))
        self.refresh_accent_swatch()

    def change_pin(self):
        old,ok=QInputDialog.getText(self,self.tr("تغيير الرقم السري","Change PIN"),self.tr("الرقم السري الحالي","Current PIN"),QLineEdit.Password)
        if not ok:return
        if not self.db.verify_pin(old):
            QMessageBox.warning(self,self.tr("الرقم السري","PIN"),self.tr("الرقم السري غير صحيح","Incorrect PIN")); return
        new,ok=QInputDialog.getText(self,self.tr("تغيير الرقم السري","Change PIN"),self.tr("الرقم السري الجديد","New PIN"),QLineEdit.Password)
        if not ok:return
        if len(new)<4:
            QMessageBox.warning(self,self.tr("الرقم السري","PIN"),self.tr("يجب أن يتكون الرمز من 4 أحرف أو أرقام على الأقل","PIN must contain at least 4 characters")); return
        self.db.change_pin(new)
        QMessageBox.information(self,self.tr("الرقم السري","PIN"),self.tr("تم تحديث الرقم السري بنجاح","PIN updated successfully"))

    def backup(self):
        path,_=QFileDialog.getSaveFileName(self,self.tr("إنشاء نسخة احتياطية","Create backup"),"al_omda_backup.zip","Backup archive (*.zip);;SQLite database (*.sqlite3)")
        if not path:return
        try:
            self.db.backup(Path(path))
            QMessageBox.information(self,self.tr("النسخ الاحتياطي","Backup"),self.tr("تم إنشاء النسخة الاحتياطية بنجاح","Backup created successfully"))
        except Exception as exc:
            QMessageBox.critical(self,self.tr("تعذر إنشاء النسخة","Backup failed"),str(exc))

    def restore(self):
        path,_=QFileDialog.getOpenFileName(self,self.tr("استرجاع نسخة احتياطية","Restore backup"),"","Backup archive (*.zip);;SQLite database (*.sqlite3 *.db)")
        if not path:return
        message=self.tr("سيتم استبدال قاعدة البيانات الحالية. سيُنشئ البرنامج نسخة قبل الاستبدال. هل تريد المتابعة؟","The current database will be replaced. A safety backup will be created first. Continue?")
        if QMessageBox.warning(self,self.tr("تأكيد الاسترجاع","Confirm restore"),message,QMessageBox.Yes|QMessageBox.No)!=QMessageBox.Yes:return
        try:
            self.db.restore(Path(path))
            QMessageBox.information(self,self.tr("تم الاسترجاع","Restore complete"),self.tr("أعد تشغيل البرنامج لتحميل البيانات المسترجعة.","Restart the application to load restored data."))
        except Exception as exc:
            QMessageBox.critical(self,self.tr("فشل الاسترجاع","Restore failed"),str(exc))

    def close_cash_session(self):
        session=self.db.current_session()
        if not session:return
        totals=self.db.session_totals(session["id"])
        dialog=AmountDialog(self.tr("إغلاق الصندوق","Close cash session"),self.tr("عدّ النقود الموجودة فعلياً في درج الصندوق وأدخل المبلغ أدناه.","Count the cash physically in the drawer and enter the amount below."),rtl=self.rtl,hint=self.tr(f"الرصيد المتوقع: {money(totals['expected'])}",f"Expected balance: {money(totals['expected'])}"))
        if dialog.exec()!=QDialog.Accepted:return
        counted=dialog.amount.value()*100
        variance=counted-totals["expected"]
        message=self.tr(
            f"المتوقع: {money(totals['expected'])}"+chr(10)+f"المعدود: {money(counted)}"+chr(10)+f"الفارق: {money(variance)}"+chr(10)+"تأكيد إغلاق الصندوق؟",
            f"Expected: {money(totals['expected'])}"+chr(10)+f"Counted: {money(counted)}"+chr(10)+f"Variance: {money(variance)}"+chr(10)+"Confirm cash closing?"
        )
        if QMessageBox.question(self,self.tr("تأكيد إغلاق الصندوق","Confirm cash closing"),message)!=QMessageBox.Yes:return
        result=self.db.close_session(session["id"],counted)
        receipt=self.tr(
            f"المبلغ المتوقع: {money(result['expected'])}"+chr(10)+f"المبلغ المعدود: {money(result['counted'])}"+chr(10)+f"الفارق: {money(result['variance'])}",
            f"Expected: {money(result['expected'])}"+chr(10)+f"Counted: {money(result['counted'])}"+chr(10)+f"Variance: {money(result['variance'])}"
        )
        self.notify(receipt.replace(chr(10),"  •  "),6500)
        self.refresh_session(); self.update_report(); self.refresh_daily_stats()

    def closeEvent(self,event):
        if getattr(self,"_switching",False):
            event.accept();return
        if self.db.current_session():
            answer=QMessageBox.question(self,self.tr("الخروج من البرنامج","Exit application"),self.tr("الصندوق مازال مفتوحاً. هل تريد الخروج؟","Cash session is still open. Exit anyway?"),QMessageBox.Yes|QMessageBox.No)
            if answer!=QMessageBox.Yes:event.ignore();return
        event.accept()

def main():
    global ORANGE
    app=QApplication(sys.argv);app.setFont(QFont("Segoe UI",10));app.setWindowIcon(build_app_icon())
    db=Database()
    configured=QColor(db.setting("accent_color",ORANGE))
    if configured.isValid(): ORANGE=configured.name()
    app.setStyleSheet(f"""
    QWidget{{background:{BG};color:{TEXT};font-size:14px;}}
    QFrame#panel{{background:{PANEL};border:1px solid #383A40;border-radius:12px;}}
    QLabel#brand{{font-size:19px;font-weight:900;color:{ORANGE};padding:4px 2px 12px 2px;}}
    QLabel#brandLogo{{background:transparent;padding:3px;border:0;}}
    QPushButton#categoryTab{{background:#343A44;border:1px solid #4A5360;border-radius:10px;padding:10px 16px;font-size:15px;font-weight:800;}}
    QPushButton#categoryTab:hover{{background:#414A57;border:1px solid {ORANGE};}}
    QPushButton#categoryTab:checked{{background:{ORANGE};color:#171717;border:1px solid {ORANGE};}}
    QLabel#emptyProducts{{background:{PANEL};border:1px dashed #505866;border-radius:14px;color:#BBC2CC;font-size:17px;font-weight:700;padding:28px;}}
    QTextBrowser#receiptPreview{{background:#FFFFFF;color:#171717;border:1px solid #B9BEC7;border-radius:4px;padding:12px;}}
    QLabel#receiptPreviewNote{{font-size:12px;color:#ADB4BE;padding:2px 4px;}}
    QFrame#receiptPreviewHeader{{background:#292D35;border:1px solid #454D58;border-radius:10px;}}
    QLabel#receiptPreviewTitle{{font-size:18px;font-weight:800;}}
    QLabel#settingsHint{{color:#ADB4BE;font-size:13px;padding:3px;}}
    QLabel#accentSwatch{{border-radius:7px;}}
    QTableWidget::item:selected:active{{background:#46566B;color:#FFFFFF;}}
    QTableWidget::item:selected:!active{{background:#394554;color:#FFFFFF;}}
    QPushButton:disabled{{background:#292D35;color:#80858D;border:1px solid #383D45;}}
    QLabel#pageTitle{{font-size:24px;font-weight:700;padding:8px 2px 14px 2px;}}
    QLabel#total{{font-size:28px;font-weight:800;color:{ORANGE};padding:12px;}}
    QLabel#report{{background:{PANEL};padding:22px;border-radius:10px;font-size:16px;}}
    QPushButton{{background:#34363D;border:1px solid #454851;border-radius:8px;padding:11px 14px;}}
    QPushButton:hover{{border:1px solid {ORANGE};background:#3B3D44;}}
    QPushButton:checked{{background:{ORANGE};color:#171717;font-weight:700;}}
    QPushButton#primary{{background:{ORANGE};color:#171717;font-weight:800;padding:15px;}}
    QLineEdit,QSpinBox,QComboBox,QTableWidget,QTabWidget::pane{{background:#22242A;border:1px solid #444750;border-radius:7px;padding:8px;}}
    QTableWidget{{alternate-background-color:#292D35;gridline-color:#3A3F48;selection-background-color:#46566B;selection-color:#FFFFFF;}}
    QTableWidget::item{{padding:10px 9px;border-bottom:1px solid #343943;}}
    QTableWidget::item:alternate{{background:#292D35;}}
    QTableWidget::item:selected{{background:#46566B;color:#FFFFFF;}}
    QHeaderView::section{{background:#343B46;color:{TEXT};padding:13px 10px;border:0;border-bottom:2px solid {ORANGE};font-weight:800;min-height:24px;}}
    QTabWidget::pane{{border:1px solid #41444D;border-radius:10px;top:-1px;}}
    QTabBar::tab{{background:#30333A;color:{TEXT};min-width:130px;min-height:38px;padding:9px 18px;margin:3px;border:1px solid #484C55;border-radius:8px;font-weight:700;}}
    QTabBar::tab:selected{{background:{ORANGE};color:#191A1E;border-color:{ORANGE};}}
    QTabBar::tab:!selected:hover{{background:#414650;}}
    QLabel#metric{{background:{PANEL};border:1px solid #41444D;border-radius:12px;padding:18px;font-size:17px;font-weight:700;}}
    QPushButton#metricClickable{{background:{PANEL};border:1px solid {ORANGE};border-radius:12px;padding:18px;font-size:17px;font-weight:800;text-align:center;}}
    QPushButton#metricClickable:hover{{background:#414650;border:2px solid {ORANGE};}}
    QTableCornerButton::section{{background:#34363D;border:0;}}
    QScrollArea{{border:0;}}
    QDialog{{background:#202228;border:1px solid #555963;border-radius:12px;}}
    QMessageBox,QInputDialog{{background:#202228;min-width:420px;}}
    QMessageBox QLabel{{background:transparent;color:{TEXT};border:0;padding:10px;font-size:15px;}}
    QDialog QLabel{{color:{TEXT};padding:6px;}}
    QDialog QLineEdit,QDialog QSpinBox,QDialog QComboBox{{min-height:34px;padding:7px 10px;}}
    QLabel#dialogDescription{{font-size:16px;font-weight:700;padding:2px 0 6px 0;}}
    QFrame#dialogHintCard{{background:#292D35;border:1px solid #434A55;border-radius:10px;}}
    QLabel#dialogHint{{font-size:15px;font-weight:700;color:{ORANGE};padding:4px;}}
    QLabel#fieldLabel{{font-size:14px;font-weight:700;}}
    QSpinBox#cashAmountInput{{font-size:24px;font-weight:800;padding:10px;background:#17191E;border:1px solid #596170;border-radius:10px;}}
    QLabel#currencyBadge{{background:#343A44;color:{TEXT};border:1px solid #4B5360;border-radius:10px;font-size:18px;font-weight:800;padding:8px;}}
    QFrame#cashSummaryCard{{background:{PANEL};border:1px solid #414650;border-radius:14px;}}
    QLabel#cashSummaryHeading{{font-size:17px;font-weight:800;padding:3px 2px;}}
    QLabel#cashSummaryNote{{color:#C5CAD2;padding:8px;}}
    QFrame#cashMetricCard{{background:#202329;border:1px solid #414650;border-radius:10px;}}
    QLabel#cashMetricTitle{{font-size:13px;color:#BAC0CA;font-weight:700;}}
    QLabel#cashMetricValue{{font-size:19px;font-weight:800;color:{ORANGE};}}
    QStatusBar{{background:#202329;color:{TEXT};border-top:1px solid #414650;padding:5px;font-weight:600;}}
    QDialogButtonBox QPushButton{{min-width:112px;min-height:36px;padding:10px 16px;}}
    QMessageBox QPushButton{{min-width:100px;min-height:34px;padding:8px 14px;}}
    QToolButton#product{{background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #343943,stop:1 #252930);border:1px solid #505966;border-radius:15px;padding:14px;font-size:17px;font-weight:800;}}
    QToolButton#product:hover{{border:2px solid {ORANGE};background:#3B424D;}}
    QToolButton#product:pressed{{background:#20242B;border:2px solid {ORANGE};}}
    """)
    install_windows_titlebar_filter(app)
    pin=PinDialog(db)
    if pin.exec()!=QDialog.Accepted:return 0
    w=MainWindow(db);w.show()
    return app.exec()

if __name__=="__main__":raise SystemExit(main())

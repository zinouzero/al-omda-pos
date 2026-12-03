from __future__ import annotations
import hashlib, os, shutil, sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

APP_DIR = Path(os.getenv("LOCALAPPDATA", Path.home())) / "AlOmdaPOS"
APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "al_omda_pos.sqlite3"

def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")

class Database:
    def __init__(self, path: Path = DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA busy_timeout=5000")
        return con

    def initialize(self):
        with self.connect() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY AUTOINCREMENT,name_ar TEXT NOT NULL,name_en TEXT NOT NULL DEFAULT '',sort_order INTEGER NOT NULL DEFAULT 0,active INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT,category_id INTEGER NOT NULL REFERENCES categories(id),name_ar TEXT NOT NULL,name_en TEXT NOT NULL DEFAULT '',price_cents INTEGER NOT NULL CHECK(price_cents>=0),image_path TEXT NOT NULL DEFAULT '',active INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY AUTOINCREMENT,business_date TEXT NOT NULL,opened_at TEXT NOT NULL,opening_cash_cents INTEGER NOT NULL CHECK(opening_cash_cents>=0),closed_at TEXT,expected_cash_cents INTEGER,counted_cash_cents INTEGER,variance_cents INTEGER,status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','closed')));
            CREATE UNIQUE INDEX IF NOT EXISTS one_open_session ON sessions(status) WHERE status='open';
            CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY AUTOINCREMENT,session_id INTEGER NOT NULL REFERENCES sessions(id),created_at TEXT NOT NULL,total_cents INTEGER NOT NULL CHECK(total_cents>=0),status TEXT NOT NULL DEFAULT 'completed' CHECK(status IN ('completed','voided','refunded')));
            CREATE TABLE IF NOT EXISTS sale_items(id INTEGER PRIMARY KEY AUTOINCREMENT,sale_id INTEGER NOT NULL REFERENCES sales(id),product_id INTEGER REFERENCES products(id),product_name TEXT NOT NULL,unit_price_cents INTEGER NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),line_total_cents INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY AUTOINCREMENT,session_id INTEGER NOT NULL REFERENCES sessions(id),created_at TEXT NOT NULL,category TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents>0),note TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT,created_at TEXT NOT NULL,action TEXT NOT NULL,details TEXT NOT NULL);
            """)
            for k,v in {"restaurant_name":"العمدة شاورما","language":"ar","cashier_pin_hash":hashlib.sha256(b"1234").hexdigest()}.items():
                con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(k,v))
            if con.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
                con.executemany("INSERT INTO categories(name_ar,name_en) VALUES(?,?)",[
                    ("السندويتشات","Sandwiches"),("المقبلات الباردة","Cold Starters"),
                    ("المقبلات الساخنة","Hot Starters"),("المشروبات","Drinks")])

    def setting(self,key,default=""):
        with self.connect() as c:
            r=c.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
            return r["value"] if r else default
    def set_setting(self,key,value):
        with self.connect() as c:
            c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,value))
    def verify_pin(self,pin):
        return hashlib.sha256(pin.encode()).hexdigest()==self.setting("cashier_pin_hash")
    def change_pin(self,pin):
        self.set_setting("cashier_pin_hash",hashlib.sha256(pin.encode()).hexdigest())
    def categories(self):
        with self.connect() as c:
            return c.execute("SELECT * FROM categories WHERE active=1 ORDER BY sort_order,id").fetchall()
    def products(self,category_id=None):
        with self.connect() as c:
            q="SELECT p.*,c.name_ar category_ar FROM products p JOIN categories c ON c.id=p.category_id WHERE p.active=1"
            if category_id is not None: q+=" AND p.category_id=?"
            q+=" ORDER BY p.id DESC"
            return c.execute(q,() if category_id is None else (category_id,)).fetchall()
    def add_category(self,ar,en):
        with self.connect() as c: c.execute("INSERT INTO categories(name_ar,name_en) VALUES(?,?)",(ar,en))
    def save_product(self,pid,cid,ar,en,price,image=""):
        with self.connect() as c:
            if pid: c.execute("UPDATE products SET category_id=?,name_ar=?,name_en=?,price_cents=?,image_path=? WHERE id=?",(cid,ar,en,price,image,pid))
            else: c.execute("INSERT INTO products(category_id,name_ar,name_en,price_cents,image_path,created_at) VALUES(?,?,?,?,?,?)",(cid,ar,en,price,image,now_iso()))
    def deactivate_product(self,pid):
        with self.connect() as c: c.execute("UPDATE products SET active=0 WHERE id=?",(pid,))
    def open_session(self,opening):
        with self.connect() as c:
            cur=c.execute("INSERT INTO sessions(business_date,opened_at,opening_cash_cents,status) VALUES(?,?,?,'open')",(datetime.now().date().isoformat(),now_iso(),opening))
            return cur.lastrowid
    def current_session(self):
        with self.connect() as c: return c.execute("SELECT * FROM sessions WHERE status='open'").fetchone()
    def add_sale(self,sid,items):
        if not items: raise ValueError("empty_order")
        total=sum(x["price_cents"]*x["quantity"] for x in items)
        with self.connect() as c:
            cur=c.execute("INSERT INTO sales(session_id,created_at,total_cents,status) VALUES(?,?,?,'completed')",(sid,now_iso(),total))
            sale_id=cur.lastrowid
            c.executemany("INSERT INTO sale_items(sale_id,product_id,product_name,unit_price_cents,quantity,line_total_cents) VALUES(?,?,?,?,?,?)",[(sale_id,x["id"],x["name"],x["price_cents"],x["quantity"],x["price_cents"]*x["quantity"]) for x in items])
            return sale_id
    def add_expense(self,sid,category,amount,note):
        with self.connect() as c: c.execute("INSERT INTO expenses(session_id,created_at,category,amount_cents,note) VALUES(?,?,?,?,?)",(sid,now_iso(),category,amount,note))
    def session_totals(self,sid):
        with self.connect() as c:
            sales=c.execute("SELECT COALESCE(SUM(total_cents),0) FROM sales WHERE session_id=? AND status='completed'",(sid,)).fetchone()[0]
            expenses=c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE session_id=?",(sid,)).fetchone()[0]
            opening=c.execute("SELECT opening_cash_cents FROM sessions WHERE id=?",(sid,)).fetchone()[0]
            return {"opening":opening,"sales":sales,"expenses":expenses,"expected":opening+sales-expenses}
    def close_session(self,sid,counted):
        t=self.session_totals(sid); variance=counted-t["expected"]
        with self.connect() as c:
            c.execute("UPDATE sessions SET closed_at=?,expected_cash_cents=?,counted_cash_cents=?,variance_cents=?,status='closed' WHERE id=? AND status='open'",(now_iso(),t["expected"],counted,variance,sid))
        return {**t,"counted":counted,"variance":variance}
    def session_order_count(self,sid):
        with self.connect() as c:
            return c.execute("SELECT COUNT(*) FROM sales WHERE session_id=? AND status='completed'",(sid,)).fetchone()[0]

    def session_product_totals(self,sid):
        with self.connect() as c:
            return c.execute("SELECT product_name,SUM(quantity) quantity,SUM(line_total_cents) total FROM sale_items i JOIN sales s ON s.id=i.sale_id WHERE s.session_id=? AND s.status='completed' GROUP BY product_name ORDER BY quantity DESC",(sid,)).fetchall()

    def report(self,start,end):
        with self.connect() as c:
            sales=c.execute("SELECT COALESCE(SUM(total_cents),0) FROM sales s JOIN sessions x ON x.id=s.session_id WHERE x.business_date BETWEEN ? AND ? AND s.status='completed'",(start,end)).fetchone()[0]
            expenses=c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM expenses e JOIN sessions x ON x.id=e.session_id WHERE x.business_date BETWEEN ? AND ?",(start,end)).fetchone()[0]
            orders=c.execute("SELECT COUNT(*) FROM sales s JOIN sessions x ON x.id=s.session_id WHERE x.business_date BETWEEN ? AND ? AND s.status='completed'",(start,end)).fetchone()[0]
            return {"sales":sales,"expenses":expenses,"orders":orders,"net_cash_flow":sales-expenses}
    def recent_sessions(self,limit=100):
        with self.connect() as c:
            return c.execute("SELECT x.*,(SELECT COALESCE(SUM(total_cents),0) FROM sales s WHERE s.session_id=x.id AND s.status='completed') sales_total,(SELECT COALESCE(SUM(amount_cents),0) FROM expenses e WHERE e.session_id=x.id) expense_total FROM sessions x ORDER BY x.id DESC LIMIT ?",(limit,)).fetchall()
    def backup(self,dest):
        dest=Path(dest); dest.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as src, sqlite3.connect(dest) as dst: src.backup(dst)
    def restore(self,src):
        src=Path(src)
        if not src.exists(): raise FileNotFoundError(src)
        with sqlite3.connect(src) as c:
            if c.execute("PRAGMA integrity_check").fetchone()[0]!="ok": raise ValueError("backup_integrity_failed")
        # Preserve the current database before replacing it.
        if self.path.exists():
            shutil.copy2(self.path, self.path.with_suffix(".before-restore.bak"))

        # SQLite may keep the newest committed pages in WAL sidecar files.
        # Remove stale sidecars before installing the restored snapshot, or
        # they can be replayed over the restored database on the next connect.
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(self.path) + suffix)
            if sidecar.exists():
                sidecar.unlink()

        temp_restore = self.path.with_suffix(".restore.tmp")
        shutil.copy2(src, temp_restore)
        os.replace(temp_restore, self.path)
        self.initialize()

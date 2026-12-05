from __future__ import annotations
import hashlib, hmac, os, shutil, sqlite3, uuid, tempfile, zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

APP_DIR = Path(os.getenv("LOCALAPPDATA", Path.home())) / "AlOmdaPOS"
APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "al_omda_pos.sqlite3"

def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")

def hash_pin(pin: str) -> str:
    salt=os.urandom(16)
    digest=hashlib.pbkdf2_hmac("sha256",pin.encode("utf-8"),salt,310000)
    return "pbkdf2_sha256$"+salt.hex()+"$"+digest.hex()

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
        con.execute("PRAGMA synchronous=FULL")
        con.execute("PRAGMA busy_timeout=10000")
        return con

    def initialize(self):
        # Take a consistent pre-migration snapshot before altering an existing database.
        if self.path.exists() and self.path.stat().st_size:
            with sqlite3.connect(self.path) as check:
                tables={r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                sales_cols={r[1] for r in check.execute("PRAGMA table_info(sales)")} if "sales" in tables else set()
            if "sales" in tables and "discount_cents" not in sales_cols:
                snapshot=self.path.with_name(self.path.stem+".pre-financial-migration.bak")
                if not snapshot.exists():
                    with self.connect() as src, sqlite3.connect(snapshot) as dst:
                        src.backup(dst)
                    with sqlite3.connect(snapshot) as verify:
                        if verify.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                            snapshot.unlink(missing_ok=True)
                            raise RuntimeError("pre_migration_backup_integrity_failed")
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
            CREATE TABLE IF NOT EXISTS cash_transactions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id TEXT NOT NULL UNIQUE,
                session_id INTEGER NOT NULL REFERENCES sessions(id),
                transaction_type TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                related_type TEXT NOT NULL DEFAULT '',
                related_id INTEGER,
                previous_balance_cents INTEGER NOT NULL,
                resulting_balance_cents INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS cash_transactions_session_idx ON cash_transactions(session_id,id);
            """)
            if "discount_cents" not in {r[1] for r in con.execute("PRAGMA table_info(sales)")}:
                con.execute("ALTER TABLE sales ADD COLUMN discount_cents INTEGER NOT NULL DEFAULT 0 CHECK(discount_cents>=0)")
            for k,v in {"restaurant_name":"العمدة شاورما","language":"ar","cashier_pin_hash":hash_pin("1234")}.items():
                con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)",(k,v))
            if con.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
                con.executemany("INSERT INTO categories(name_ar,name_en) VALUES(?,?)",[
                    ("السندويتشات","Sandwiches"),("المقبلات الباردة","Cold Starters"),
                    ("المقبلات الساخنة","Hot Starters"),("المشروبات","Drinks")])

    @staticmethod
    def _record_cash_transaction(con, session_id, tx_type, amount, previous, description="", related_type="", related_id=None):
        transaction_id=str(uuid.uuid4())
        resulting=previous+amount
        con.execute(
            """INSERT INTO cash_transactions(transaction_id,session_id,transaction_type,amount_cents,created_at,
               description,related_type,related_id,previous_balance_cents,resulting_balance_cents)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (transaction_id,session_id,tx_type,amount,now_iso(),description,related_type,related_id,previous,resulting)
        )
        return resulting

    def setting(self,key,default=""):
        with self.connect() as c:
            r=c.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
            return r["value"] if r else default
    def set_setting(self,key,value):
        with self.connect() as c:
            c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,value))
    def verify_pin(self,pin):
        stored=self.setting("cashier_pin_hash")
        if stored.startswith("pbkdf2_sha256$"):
            try:
                _,salt_hex,digest_hex=stored.split("$",2)
                actual=hashlib.pbkdf2_hmac("sha256",pin.encode("utf-8"),bytes.fromhex(salt_hex),310000).hex()
                return hmac.compare_digest(actual,digest_hex)
            except (ValueError,TypeError):
                return False
        # Upgrade databases created by the early prototype's unsalted SHA-256 PIN.
        legacy=hashlib.sha256(pin.encode("utf-8")).hexdigest()
        if hmac.compare_digest(legacy,stored):
            self.change_pin(pin)
            return True
        return False
    def change_pin(self,pin):
        if not isinstance(pin,str) or len(pin)<4 or len(pin)>12:
            raise ValueError("invalid_pin")
        self.set_setting("cashier_pin_hash",hash_pin(pin))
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
        ar=str(ar).strip();en=str(en).strip()
        if not ar:
            raise ValueError("category_name_required")
        with self.connect() as c:
            c.execute("INSERT INTO categories(name_ar,name_en) VALUES(?,?)",(ar,en))

    def update_category(self,cid,ar,en):
        ar=str(ar).strip();en=str(en).strip()
        if not ar:
            raise ValueError("category_name_required")
        with self.connect() as c:
            cur=c.execute("UPDATE categories SET name_ar=?,name_en=? WHERE id=? AND active=1",(ar,en,cid))
            if cur.rowcount!=1:
                raise ValueError("category_not_found")

    def deactivate_category(self,cid):
        with self.connect() as c:
            active_products=c.execute(
                "SELECT COUNT(*) FROM products WHERE category_id=? AND active=1",(cid,)
            ).fetchone()[0]
            if active_products:
                raise ValueError("category_has_active_products")
            cur=c.execute("UPDATE categories SET active=0 WHERE id=? AND active=1",(cid,))
            if cur.rowcount!=1:
                raise ValueError("category_not_found")
    def save_product(self,pid,cid,ar,en,price,image=""):
        ar=str(ar).strip()
        en=str(en).strip()
        if not ar or not isinstance(price,int) or price < 0:
            raise ValueError("invalid_product")
        stored_image=""
        if image:
            source=Path(image)
            if not source.is_file():
                raise FileNotFoundError(source)
            image_dir=self.path.parent/"product_images"
            image_dir.mkdir(parents=True,exist_ok=True)
            if source.resolve().parent==image_dir.resolve():
                stored_image=str(source.resolve())
            else:
                suffix=source.suffix.lower()
                if suffix not in {".png",".jpg",".jpeg",".webp"}:
                    raise ValueError("unsupported_product_image")
                target=image_dir/f"{uuid.uuid4().hex}{suffix}"
                shutil.copy2(source,target)
                stored_image=str(target)
        with self.connect() as c:
            if pid:
                c.execute("UPDATE products SET category_id=?,name_ar=?,name_en=?,price_cents=?,image_path=? WHERE id=?",(cid,ar,en,price,stored_image,pid))
            else:
                c.execute("INSERT INTO products(category_id,name_ar,name_en,price_cents,image_path,created_at) VALUES(?,?,?,?,?,?)",(cid,ar,en,price,stored_image,now_iso()))
    def deactivate_product(self,pid):
        with self.connect() as c: c.execute("UPDATE products SET active=0 WHERE id=?",(pid,))
    def open_session(self,opening):
        if not isinstance(opening, int) or opening < 0:
            raise ValueError("invalid_opening_cash")
        with self.connect() as c:
            cur=c.execute("INSERT INTO sessions(business_date,opened_at,opening_cash_cents,status) VALUES(?,?,?,'open')",(datetime.now().date().isoformat(),now_iso(),opening))
            self._record_cash_transaction(c,cur.lastrowid,"opening",opening,0,"Opening cash","session",cur.lastrowid)
            c.execute("INSERT INTO audit_log(created_at,action,details) VALUES(?,?,?)",(now_iso(),"session_opened",f"session_id={cur.lastrowid};opening={opening}"))
            return cur.lastrowid
    def current_session(self):
        with self.connect() as c: return c.execute("SELECT * FROM sessions WHERE status='open'").fetchone()
    def add_sale(self,sid,items,discount_cents=0):
        if not items:
            raise ValueError("empty_order")
        normalized=[]
        for item in items:
            price=item.get("price_cents")
            quantity=item.get("quantity")
            name=str(item.get("name","")).strip()
            if not isinstance(price,int) or price < 0 or not isinstance(quantity,int) or quantity < 1 or not name:
                raise ValueError("invalid_sale_item")
            normalized.append((item.get("id"),name,price,quantity,price*quantity))
        subtotal=sum(row[2]*row[3] for row in normalized)
        if not isinstance(discount_cents,int) or discount_cents<0 or discount_cents>subtotal:
            raise ValueError("invalid_discount")
        total=subtotal-discount_cents
        with self.connect() as c:
            session=c.execute("SELECT status FROM sessions WHERE id=?",(sid,)).fetchone()
            if not session or session["status"]!="open":
                raise ValueError("cash_session_not_open")
            cur=c.execute("INSERT INTO sales(session_id,created_at,total_cents,status,discount_cents) VALUES(?,?,?,'completed',?)",(sid,now_iso(),total,discount_cents))
            sale_id=cur.lastrowid
            c.executemany("INSERT INTO sale_items(sale_id,product_id,product_name,unit_price_cents,quantity,line_total_cents) VALUES(?,?,?,?,?,?)",[(sale_id,pid,name,price,qty,line) for pid,name,price,qty,line in normalized])
            current=c.execute("SELECT opening_cash_cents FROM sessions WHERE id=?",(sid,)).fetchone()[0]
            previous=current + c.execute("SELECT COALESCE(SUM(total_cents),0) FROM sales WHERE session_id=? AND status='completed' AND id<>?",(sid,sale_id)).fetchone()[0] - c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE session_id=?",(sid,)).fetchone()[0]
            self._record_cash_transaction(c,sid,"sale",total,previous,f"Sale #{sale_id}","sale",sale_id)
            c.execute("INSERT INTO audit_log(created_at,action,details) VALUES(?,?,?)",(now_iso(),"sale_recorded",f"sale_id={sale_id};session_id={sid};subtotal={subtotal};discount={discount_cents};total={total}"))
            return sale_id
    def add_expense(self,sid,category,amount,note):
        category=str(category).strip()
        if not category or not isinstance(amount,int) or amount <= 0:
            raise ValueError("invalid_expense")
        with self.connect() as c:
            session=c.execute("SELECT status FROM sessions WHERE id=?",(sid,)).fetchone()
            if not session or session["status"]!="open":
                raise ValueError("cash_session_not_open")
            cur=c.execute("INSERT INTO expenses(session_id,created_at,category,amount_cents,note) VALUES(?,?,?,?,?)",(sid,now_iso(),category,amount,str(note or "").strip()))
            totals=self.session_totals(sid)
            previous=totals["expected"]
            self._record_cash_transaction(c,sid,"expense",-amount,previous,f"{category}: {str(note or '').strip()}","expense",cur.lastrowid)
            c.execute("INSERT INTO audit_log(created_at,action,details) VALUES(?,?,?)",(now_iso(),"expense_recorded",f"expense_id={cur.lastrowid};session_id={sid};amount={amount};category={category}"))
    def session_totals(self,sid):
        with self.connect() as c:
            sales=c.execute("SELECT COALESCE(SUM(total_cents),0) FROM sales WHERE session_id=? AND status='completed'",(sid,)).fetchone()[0]
            expenses=c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE session_id=?",(sid,)).fetchone()[0]
            opening=c.execute("SELECT opening_cash_cents FROM sessions WHERE id=?",(sid,)).fetchone()[0]
            return {"opening":opening,"sales":sales,"expenses":expenses,"expected":opening+sales-expenses}
    def close_session(self,sid,counted):
        if not isinstance(counted,int) or counted < 0:
            raise ValueError("invalid_counted_cash")
        with self.connect() as c:
            session=c.execute("SELECT opening_cash_cents,status FROM sessions WHERE id=?",(sid,)).fetchone()
            if not session or session["status"]!="open":
                raise ValueError("cash_session_not_open")
            sales=c.execute("SELECT COALESCE(SUM(total_cents),0) FROM sales WHERE session_id=? AND status='completed'",(sid,)).fetchone()[0]
            expenses=c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM expenses WHERE session_id=?",(sid,)).fetchone()[0]
            t={"opening":session["opening_cash_cents"],"sales":sales,"expenses":expenses,"expected":session["opening_cash_cents"]+sales-expenses}
            variance=counted-t["expected"]
            self._record_cash_transaction(c,sid,"closing_variance",variance,t["expected"],"Cash count variance","session",sid)
            c.execute("UPDATE sessions SET closed_at=?,expected_cash_cents=?,counted_cash_cents=?,variance_cents=?,status='closed' WHERE id=? AND status='open'",(now_iso(),t["expected"],counted,variance,sid))
            c.execute("INSERT INTO audit_log(created_at,action,details) VALUES(?,?,?)",(now_iso(),"session_closed",f"session_id={sid};expected={t['expected']};counted={counted};variance={variance}"))
        return {**t,"counted":counted,"variance":variance}
    def sale_details(self,sale_id):
        with self.connect() as c:
            sale=c.execute("SELECT * FROM sales WHERE id=?",(sale_id,)).fetchone()
            if not sale:
                return None
            items=c.execute("SELECT product_name,unit_price_cents,quantity,line_total_cents FROM sale_items WHERE sale_id=? ORDER BY id",(sale_id,)).fetchall()
            return {"sale":sale,"items":items,"restaurant_name":self.setting("restaurant_name","")}

    def recent_sales(self,limit=100):
        with self.connect() as c:
            return c.execute(
                "SELECT s.id,s.created_at,s.total_cents,s.status,s.session_id "
                "FROM sales s ORDER BY s.id DESC LIMIT ?",(limit,)
            ).fetchall()

    def sales_history(self, search=""):
        """Return the complete sale archive, newest first; optional SQL-safe text search."""
        query=str(search or "").strip()
        with self.connect() as c:
            if query.isdigit():
                return c.execute(
                    "SELECT s.id,s.created_at,s.total_cents,s.status,s.session_id "
                    "FROM sales s WHERE s.id=? ORDER BY s.id DESC",(int(query),)
                ).fetchall()
            if query:
                pattern="%"+query.replace("%","\\%").replace("_","\\_")+"%"
                return c.execute(
                    "SELECT s.id,s.created_at,s.total_cents,s.status,s.session_id "
                    "FROM sales s WHERE s.created_at LIKE ? ESCAPE '\\\\' "
                    "ORDER BY s.id DESC",(pattern,)
                ).fetchall()
            return c.execute(
                "SELECT s.id,s.created_at,s.total_cents,s.status,s.session_id "
                "FROM sales s ORDER BY s.id DESC"
            ).fetchall()

    def latest_completed_sale_id(self):
        with self.connect() as c:
            row=c.execute(
                "SELECT id FROM sales WHERE status='completed' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return int(row["id"]) if row else None

    def void_sale(self,sale_id,reason):
        reason=str(reason or "").strip()
        if not reason:
            raise ValueError("void_reason_required")
        with self.connect() as c:
            sale=c.execute("SELECT session_id,total_cents,status FROM sales WHERE id=?",(sale_id,)).fetchone()
            if not sale:
                raise ValueError("sale_not_found")
            session=c.execute("SELECT status FROM sessions WHERE id=?",(sale["session_id"],)).fetchone()
            if not session or session["status"]!="open":
                raise ValueError("sale_session_not_open")
            if sale["status"]!="completed":
                raise ValueError("sale_not_active")
            c.execute("UPDATE sales SET status='voided' WHERE id=? AND status='completed'",(sale_id,))
            totals=self.session_totals(sale["session_id"])
            previous=totals["expected"]
            self._record_cash_transaction(c,sale["session_id"],"sale_void",-sale["total_cents"],previous,f"Void sale #{sale_id}","sale",sale_id)
            c.execute(
                "INSERT INTO audit_log(created_at,action,details) VALUES(?,?,?)",
                (now_iso(),"sale_voided",f"sale_id={sale_id};session_id={sale['session_id']};amount={sale['total_cents']};reason={reason}")
            )
        return sale["total_cents"]

    def session_order_count(self,sid):
        with self.connect() as c:
            return c.execute("SELECT COUNT(*) FROM sales WHERE session_id=? AND status='completed'",(sid,)).fetchone()[0]

    def report_product_totals(self,start,end):
        with self.connect() as c:
            return c.execute(
                "SELECT i.product_name,SUM(i.quantity) quantity,SUM(i.line_total_cents) total "
                "FROM sale_items i JOIN sales s ON s.id=i.sale_id "
                "JOIN sessions x ON x.id=s.session_id "
                "WHERE x.business_date BETWEEN ? AND ? AND s.status='completed' "
                "GROUP BY i.product_name ORDER BY quantity DESC",(start,end)
            ).fetchall()

    def report(self,start,end):
        with self.connect() as c:
            sales=c.execute("SELECT COALESCE(SUM(total_cents),0) FROM sales s JOIN sessions x ON x.id=s.session_id WHERE x.business_date BETWEEN ? AND ? AND s.status='completed'",(start,end)).fetchone()[0]
            expenses=c.execute("SELECT COALESCE(SUM(amount_cents),0) FROM expenses e JOIN sessions x ON x.id=e.session_id WHERE x.business_date BETWEEN ? AND ?",(start,end)).fetchone()[0]
            orders=c.execute("SELECT COUNT(*) FROM sales s JOIN sessions x ON x.id=s.session_id WHERE x.business_date BETWEEN ? AND ? AND s.status='completed'",(start,end)).fetchone()[0]
            return {"sales":sales,"expenses":expenses,"orders":orders,"net_cash_flow":sales-expenses}
    def report_expenses(self,start,end):
        """Return every expense whose recorded calendar date falls in the inclusive range."""
        with self.connect() as c:
            return c.execute(
                "SELECT e.id,e.created_at,e.category,e.amount_cents,e.note,e.session_id "
                "FROM expenses e WHERE substr(e.created_at,1,10) BETWEEN ? AND ? "
                "ORDER BY e.id DESC",(start,end)
            ).fetchall()

    def recent_expenses(self,limit=100):
        with self.connect() as c:
            return c.execute(
                "SELECT e.id,e.created_at,e.category,e.amount_cents,e.note,e.session_id "
                "FROM expenses e ORDER BY e.id DESC LIMIT ?",(limit,)
            ).fetchall()

    def cash_ledger(self,session_id,limit=500):
        with self.connect() as c:
            return c.execute(
                "SELECT * FROM cash_transactions WHERE session_id=? ORDER BY id DESC LIMIT ?",
                (session_id,limit)
            ).fetchall()

    def integrity_check(self):
        with self.connect() as c:
            return c.execute("PRAGMA integrity_check").fetchone()[0]

    def recent_sessions(self,limit=100):
        with self.connect() as c:
            return c.execute("SELECT x.*,(SELECT COALESCE(SUM(total_cents),0) FROM sales s WHERE s.session_id=x.id AND s.status='completed') sales_total,(SELECT COALESCE(SUM(amount_cents),0) FROM expenses e WHERE e.session_id=x.id) expense_total FROM sessions x ORDER BY x.id DESC LIMIT ?",(limit,)).fetchall()
    def backup(self,dest):
        dest=Path(dest)
        if dest.resolve()==self.path.resolve():
            raise ValueError("backup_destination_is_live_database")
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.suffix.lower()==".zip":
            with tempfile.TemporaryDirectory() as temp_name:
                temp=Path(temp_name)
                snapshot=temp/"database.sqlite3"
                with self.connect() as src, sqlite3.connect(snapshot) as dst:
                    src.backup(dst)
                with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED) as archive:
                    archive.write(snapshot,"database.sqlite3")
                    for folder_name in ("product_images","branding"):
                        folder=self.path.parent/folder_name
                        if folder.exists():
                            for item in folder.rglob("*"):
                                if item.is_file():
                                    archive.write(item,Path(folder_name)/item.relative_to(folder))
            return
        with self.connect() as src, sqlite3.connect(dest) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise ValueError("backup_integrity_failed")

    def restore(self,src):
        src=Path(src)
        if not src.exists():
            raise FileNotFoundError(src)
        if src.resolve()==self.path.resolve():
            raise ValueError("restore_source_is_live_database")
        with tempfile.TemporaryDirectory() as temp_name:
            temp=Path(temp_name)
            image_source=None
            branding_source=None
            if zipfile.is_zipfile(src):
                with zipfile.ZipFile(src) as archive:
                    members=archive.namelist()
                    for name in members:
                        member=Path(name)
                        if member.is_absolute() or ".." in member.parts:
                            raise ValueError("invalid_backup_archive")
                    if "database.sqlite3" not in members:
                        raise ValueError("backup_database_missing")
                    archive.extractall(temp)
                restore_db=temp/"database.sqlite3"
                candidate=temp/"product_images"
                image_source=candidate if candidate.exists() else None
                brand_candidate=temp/"branding"
                branding_source=brand_candidate if brand_candidate.exists() else None
            else:
                restore_db=src
            with sqlite3.connect(restore_db) as check:
                if check.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                    raise ValueError("backup_integrity_failed")
            # Preserve the current database with a consistent SQLite snapshot.
            if self.path.exists():
                self.backup(self.path.with_suffix(".before-restore.bak"))
            for suffix in ("-wal","-shm"):
                sidecar=Path(str(self.path)+suffix)
                if sidecar.exists():
                    sidecar.unlink()
            staged=self.path.with_suffix(".restore.tmp")
            shutil.copy2(restore_db,staged)
            os.replace(staged,self.path)
            for folder_name,source_folder in (("product_images",image_source),("branding",branding_source)):
                target_folder=self.path.parent/folder_name
                if target_folder.exists():
                    shutil.rmtree(target_folder)
                if source_folder is not None:
                    shutil.copytree(source_folder,target_folder)
        self.initialize()

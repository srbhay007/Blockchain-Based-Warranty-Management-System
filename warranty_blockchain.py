import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import sqlite3
import hashlib
import json
import os
from datetime import datetime, timedelta

try:
    import qrcode
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "warranty_system.db")
CHAIN_FILE = os.path.join(BASE_DIR, "blockchain.json")


# ============================================================
# BLOCKCHAIN
# ============================================================

class Blockchain:
    def __init__(self, filename=CHAIN_FILE):
        self.filename = filename
        self.chain = []
        self.load()

    def calculate_hash(self, block):
        copy_block = dict(block)
        copy_block.pop("hash", None)
        raw = json.dumps(copy_block, sort_keys=True).encode()
        return hashlib.sha256(raw).hexdigest()

    def create_genesis(self):
        block = {
            "index": 0,
            "timestamp": datetime.now().isoformat(),
            "data": {
                "type": "GENESIS",
                "message": "Warranty Blockchain Genesis Block"
            },
            "previous_hash": "0"
        }
        block["hash"] = self.calculate_hash(block)
        self.chain = [block]
        self.save()

    def load(self):
        if not os.path.exists(self.filename):
            self.create_genesis()
            return
        try:
            with open(self.filename, "r", encoding="utf-8") as f:
                self.chain = json.load(f)
            if not self.chain:
                self.create_genesis()
        except Exception:
            self.create_genesis()

    def save(self):
        with open(self.filename, "w", encoding="utf-8") as f:
            json.dump(self.chain, f, indent=4)

    def add_block(self, data):
        previous = self.chain[-1]
        block = {
            "index": len(self.chain),
            "timestamp": datetime.now().isoformat(),
            "data": data,
            "previous_hash": previous["hash"]
        }
        block["hash"] = self.calculate_hash(block)
        self.chain.append(block)
        self.save()
        return block

    def verify(self):
        for i, block in enumerate(self.chain):
            if block["hash"] != self.calculate_hash(block):
                return False, f"Block {i} hash is invalid."
            if i > 0 and block["previous_hash"] != self.chain[i - 1]["hash"]:
                return False, f"Block {i} previous hash is invalid."
        return True, "Blockchain is valid and has not been tampered with."


# ============================================================
# DATABASE
# ============================================================

class Database:
    def __init__(self, db_file=DB_FILE):
        self.conn = sqlite3.connect(db_file)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()
        self.seed_users()

    def create_tables(self):
        cur = self.conn.cursor()

        cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            name TEXT NOT NULL
        )
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id TEXT UNIQUE NOT NULL,
            product_name TEXT NOT NULL,
            manufacturer TEXT NOT NULL,
            purchase_date TEXT NOT NULL,
            customer TEXT NOT NULL,
            owner_phone TEXT,
            warranty_months INTEGER NOT NULL,
            warranty_start TEXT NOT NULL,
            warranty_end TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'ACTIVE',
            warranty_activated INTEGER NOT NULL DEFAULT 0
        )
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id TEXT NOT NULL,
            action TEXT NOT NULL,
            actor TEXT NOT NULL,
            details TEXT NOT NULL,
            timestamp TEXT NOT NULL
        )
        """)

        self.conn.commit()

        # Upgrade databases created by earlier versions. Existing product
        # records are kept; the new activation flag starts as NOT ACTIVE.
        cur.execute("PRAGMA table_info(products)")
        columns = {row[1] for row in cur.fetchall()}
        if "warranty_activated" not in columns:
            cur.execute("ALTER TABLE products ADD COLUMN warranty_activated INTEGER NOT NULL DEFAULT 0")
            self.conn.commit()

    def seed_users(self):
        users = [
            ("admin", "admin123", "admin", "System Admin"),
            ("manufacturer", "manu123", "manufacturer", "ABC Electronics"),
            ("seller", "seller123", "seller", "XYZ Retailer"),
            ("customer", "customer123", "customer", "Demo Customer")
        ]
        cur = self.conn.cursor()
        for username, password, role, name in users:
            try:
                cur.execute(
                    "INSERT INTO users(username,password,role,name) VALUES(?,?,?,?)",
                    (username, password, role, name)
                )
            except sqlite3.IntegrityError:
                pass
        self.conn.commit()

    def create_user(self, username, password, role, name):
        username = username.strip()
        password = password.strip()
        role = role.strip().lower()
        name = name.strip()
        if not username or not password or not name:
            raise ValueError("Username, password and name are required.")
        if role not in ("admin", "manufacturer", "seller", "customer"):
            raise ValueError("Invalid role.")
        cur = self.conn.cursor()
        cur.execute("INSERT INTO users(username,password,role,name) VALUES(?,?,?,?)",
                    (username, password, role, name))
        self.conn.commit()

    def all_users(self):
        cur = self.conn.cursor()
        cur.execute("SELECT id, username, role, name FROM users ORDER BY id DESC")
        return cur.fetchall()

    def get_user(self, username):
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM users WHERE username=?", (username,))
        return cur.fetchone()

    def update_user(self, old_username, username, name, role):
        username = username.strip()
        name = name.strip()
        role = role.strip().lower()
        if not username or not name:
            raise ValueError("Username and name are required.")
        if role not in ("admin", "manufacturer", "seller", "customer"):
            raise ValueError("Invalid role.")
        cur = self.conn.cursor()
        cur.execute("UPDATE users SET username=?, name=?, role=? WHERE username=?",
                    (username, name, role, old_username))
        self.conn.commit()

    def change_password(self, username, current_password, new_password):
        if not new_password.strip():
            raise ValueError("New password cannot be empty.")
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM users WHERE username=? AND password=?",
                    (username, current_password))
        if not cur.fetchone():
            raise ValueError("Current password is incorrect.")
        cur.execute("UPDATE users SET password=? WHERE username=?",
                    (new_password, username))
        self.conn.commit()

    def delete_user(self, username):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM users WHERE username=?", (username,))
        self.conn.commit()

    def login(self, username, password, role=None):
        cur = self.conn.cursor()
        if role:
            cur.execute(
                "SELECT * FROM users WHERE username=? AND password=? AND role=?",
                (username, password, role)
            )
        else:
            cur.execute(
                "SELECT * FROM users WHERE username=? AND password=?",
                (username, password)
            )
        return cur.fetchone()

    def add_product(self, data):
        cur = self.conn.cursor()
        cur.execute("""
        INSERT INTO products(
            product_id, product_name, manufacturer, purchase_date,
            customer, owner_phone, warranty_months,
            warranty_start, warranty_end, status, warranty_activated
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
        """, (
            data["product_id"], data["product_name"], data["manufacturer"],
            data["purchase_date"], data["customer"], data["owner_phone"],
            data["warranty_months"], data["warranty_start"],
            data["warranty_end"], data["status"],
            data.get("warranty_activated", 0)
        ))
        self.conn.commit()

    def get_product(self, product_id):
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM products WHERE product_id=?", (product_id,))
        return cur.fetchone()

    def update_product(self, product_id, data):
        cur = self.conn.cursor()
        cur.execute("""
        UPDATE products SET
            product_name=?,
            manufacturer=?,
            customer=?,
            owner_phone=?,
            warranty_months=?,
            warranty_start=?,
            warranty_end=?,
            status=?,
            warranty_activated=?
        WHERE product_id=?
        """, (
            data["product_name"], data["manufacturer"], data["customer"],
            data["owner_phone"], data["warranty_months"],
            data["warranty_start"], data["warranty_end"],
            data["status"], data.get("warranty_activated", 0), product_id
        ))
        self.conn.commit()

    def delete_product(self, product_id):
        # Physical deletion is intentionally allowed only for the
        # database record. The blockchain history remains immutable.
        cur = self.conn.cursor()
        cur.execute("DELETE FROM products WHERE product_id=?", (product_id,))
        self.conn.commit()

    def update_owner(self, product_id, owner, phone):
        cur = self.conn.cursor()
        cur.execute("""
        UPDATE products SET customer=?, owner_phone=? WHERE product_id=?
        """, (owner, phone, product_id))
        self.conn.commit()

    def update_warranty(self, product_id, months, new_end):
        cur = self.conn.cursor()
        cur.execute("""
        UPDATE products
        SET warranty_months=?, warranty_end=?
        WHERE product_id=?
        """, (months, new_end, product_id))
        self.conn.commit()

    def activate_warranty(self, product_id):
        cur = self.conn.cursor()
        cur.execute(
            "UPDATE products SET warranty_activated=1 WHERE product_id=?",
            (product_id,)
        )
        self.conn.commit()

    def set_status(self, product_id, status):
        cur = self.conn.cursor()
        cur.execute(
            "UPDATE products SET status=? WHERE product_id=?",
            (status, product_id)
        )
        self.conn.commit()

    def add_transaction(self, product_id, action, actor, details):
        cur = self.conn.cursor()
        cur.execute("""
        INSERT INTO transactions(product_id,action,actor,details,timestamp)
        VALUES(?,?,?,?,?)
        """, (
            product_id, action, actor, details, datetime.now().isoformat()
        ))
        self.conn.commit()

    def search_products(self, keyword):
        cur = self.conn.cursor()
        pattern = f"%{keyword}%"
        cur.execute("""
        SELECT * FROM products
        WHERE product_id LIKE ?
           OR product_name LIKE ?
           OR customer LIKE ?
           OR manufacturer LIKE ?
        ORDER BY id DESC
        """, (pattern, pattern, pattern, pattern))
        return cur.fetchall()

    def all_products(self, include_deleted=False):
        cur = self.conn.cursor()
        if include_deleted:
            cur.execute("SELECT * FROM products ORDER BY id DESC")
        else:
            cur.execute(
                "SELECT * FROM products WHERE status!='DELETED' ORDER BY id DESC"
            )
        return cur.fetchall()

    def stats(self):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM products WHERE status!='DELETED'")
        total = cur.fetchone()[0]
        cur.execute("""
        SELECT COUNT(*) FROM products
        WHERE status='ACTIVE' AND warranty_activated=1
        """)
        active = cur.fetchone()[0]
        cur.execute("""
        SELECT COUNT(*) FROM products
        WHERE status='EXPIRED' AND warranty_activated=1
        """)
        expired = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM transactions")
        transactions = cur.fetchone()[0]
        return total, active, expired, transactions

    def stats_for_user(self, user):
        if user and user["role"] == "customer":
            name = user["name"]
            cur = self.conn.cursor()
            cur.execute("SELECT COUNT(*) FROM products WHERE status!='DELETED' AND customer=?", (name,))
            total = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM products WHERE status='ACTIVE' AND warranty_activated=1 AND customer=?", (name,))
            active = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM products WHERE status='EXPIRED' AND warranty_activated=1 AND customer=?", (name,))
            expired = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM transactions")
            transactions = cur.fetchone()[0]
            return total, active, expired, transactions
        return self.stats()

    def products_for_customer(self, customer_name):
        cur = self.conn.cursor()
        cur.execute("""
            SELECT * FROM products
            WHERE customer=? AND status!='DELETED'
            ORDER BY id DESC
        """, (customer_name,))
        return cur.fetchall()

    def search_products_for_user(self, keyword, user):
        if user and user["role"] == "customer":
            pattern = f"%{keyword}%"
            cur = self.conn.cursor()
            cur.execute("""
                SELECT * FROM products
                WHERE customer=? AND status!='DELETED'
                  AND (product_id LIKE ? OR product_name LIKE ? OR manufacturer LIKE ?)
                ORDER BY id DESC
            """, (user["name"], pattern, pattern, pattern))
            return cur.fetchall()
        return self.search_products(keyword)


# ============================================================
# MAIN APPLICATION
# ============================================================

class WarrantyApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Blockchain-Based Warranty Management System")
        self.geometry("1150x720")
        self.minsize(950, 620)

        self.db = Database()
        self.blockchain = Blockchain()
        self.current_user = None
        self.focused_module_index = 0
        self.theme = "light"
        self.themes = {
            "light": {
                "bg": "#f4f6f8", "panel": "#ffffff", "text": "#111827",
                "muted": "#6b7280", "header": "#1f2937", "button": "#ffffff",
                "button_text": "#111827", "accent": "#2563eb", "danger": "#dc2626"
            },
            "dark": {
                "bg": "#111827", "panel": "#1f2937", "text": "#f9fafb",
                "muted": "#9ca3af", "header": "#030712", "button": "#374151",
                "button_text": "#f9fafb", "accent": "#3b82f6", "danger": "#ef4444"
            }
        }

        # Only one module window is allowed to stay open at a time.
        # Opening another module automatically closes the previous one.
        self.active_module_window = None

        self.configure_styles()
        self.configure(bg=self.colors()["bg"])
        self.show_login()

    def colors(self):
        return self.themes[self.theme]

    def apply_theme_tree(self, widget):
        c = self.colors()
        try:
            cls = widget.winfo_class()
            if cls in ("Tk", "Toplevel", "Frame", "Labelframe"):
                widget.configure(bg=c["bg"] if cls in ("Tk", "Toplevel") else c["panel"])
            elif cls == "Label":
                widget.configure(bg=c["panel"], fg=c["text"])
            elif cls == "Button":
                widget.configure(bg=c["button"], fg=c["button_text"], activebackground=c["accent"])
            elif cls == "Entry":
                widget.configure(bg=c["panel"], fg=c["text"], insertbackground=c["text"])
            elif cls == "Text":
                widget.configure(bg=c["panel"], fg=c["text"], insertbackground=c["text"])
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self.apply_theme_tree(child)

    def configure_styles(self):
        c = self.colors()
        try:
            style = ttk.Style(self)
            style.configure("Treeview", background=c["panel"], foreground=c["text"],
                            fieldbackground=c["panel"], rowheight=28)
            style.map("Treeview", background=[("selected", c["accent"])],
                      foreground=[("selected", "white")])
            style.configure("Treeview.Heading", background=c["header"], foreground="white")
            style.configure("TCombobox", fieldbackground=c["panel"], foreground=c["text"])
        except tk.TclError:
            pass

    def apply_theme(self):
        self.configure(bg=self.colors()["bg"])
        self.configure_styles()

    def toggle_theme(self):
        self.theme = "dark" if self.theme == "light" else "light"
        self.configure_styles()
        self.show_dashboard() if self.current_user else self.show_login()

    def clear(self):
        for widget in self.winfo_children():
            widget.destroy()

    def is_admin(self):
        return self.current_user and self.current_user["role"] == "admin"

    def require_admin(self):
        if not self.is_admin():
            messagebox.showwarning(
                "Admin Permission Required",
                "This operation is allowed only for the Admin."
            )
            return False
        return True

    def header(self, parent, title, subtitle=""):
        c = self.colors()
        frame = tk.Frame(parent, bg=c["header"], padx=20, pady=15)
        frame.pack(fill="x")
        tk.Label(
            frame, text=title, font=("Arial", 20, "bold"),
            bg=c["header"], fg="white"
        ).pack(anchor="w")
        if subtitle:
            tk.Label(
                frame, text=subtitle, font=("Arial", 10),
                bg=c["header"], fg="#d1d5db"
            ).pack(anchor="w", pady=(3, 0))
        return frame

    # --------------------------------------------------------
    # KEYBOARD ACTIONS
    # --------------------------------------------------------

    def bind_enter_action(self, window, command):
        """Run a form action when Enter is pressed in any common input widget."""
        def on_enter(event=None):
            try:
                command()
            except tk.TclError:
                pass
            return "break"

        # Bind directly to the window and every input control. Direct widget
        # bindings run before the global dashboard binding.
        window.bind("<Return>", on_enter)
        window.bind("<KP_Enter>", on_enter)

        def bind_children(widget):
            for child in widget.winfo_children():
                if isinstance(child, (tk.Entry, ttk.Entry, ttk.Combobox, tk.Text)):
                    child.bind("<Return>", on_enter, add="+")
                    child.bind("<KP_Enter>", on_enter, add="+")
                bind_children(child)
        bind_children(window)

    def unbind_dashboard_keyboard(self):
        """Safely remove the old dashboard global keyboard handler."""
        bind_id = getattr(self, "dashboard_bind_id", None)
        if bind_id:
            try:
                self.unbind_all("<KeyPress>", bind_id)
            except (tk.TclError, TypeError):
                pass
            self.dashboard_bind_id = None

    # --------------------------------------------------------
    # LOGIN
    # --------------------------------------------------------

    def show_login(self):
        self.close_active_module_window()
        # Remove the previous dashboard keyboard binding before rebuilding the UI.
        self.unbind_dashboard_keyboard()
        self.clear()
        c = self.colors()

        outer = tk.Frame(self, bg=c["bg"])
        outer.pack(fill="both", expand=True)

        box = tk.Frame(outer, bg=c["panel"], padx=45, pady=35,
                       highlightthickness=1, highlightbackground=c["muted"])
        box.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(box, text="Blockchain Warranty System",
                 font=("Arial", 24, "bold"), bg=c["panel"], fg=c["text"]).pack(pady=(0, 8))
        tk.Label(box, text="Secure Product Warranty Management",
                 font=("Arial", 11), bg=c["panel"], fg=c["muted"]).pack(pady=(0, 25))

        tk.Label(box, text="Login As", bg=c["panel"], fg=c["text"]).pack(anchor="w")
        role_var = tk.StringVar(value="customer")
        role_box = ttk.Combobox(
            box, textvariable=role_var,
            values=["admin", "manufacturer", "seller", "customer"],
            state="readonly", width=32
        )
        role_box.pack(pady=(3, 12), fill="x")

        tk.Label(box, text="Username", bg=c["panel"], fg=c["text"]).pack(anchor="w")
        username = tk.Entry(box, width=35, bg=c["panel"], fg=c["text"], insertbackground=c["text"])
        username.pack(pady=(3, 12), fill="x")

        tk.Label(box, text="Password", bg=c["panel"], fg=c["text"]).pack(anchor="w")
        password = tk.Entry(box, width=35, show="*", bg=c["panel"], fg=c["text"], insertbackground=c["text"])
        password.pack(pady=(3, 15), fill="x")

        def login():
            user = self.db.login(username.get().strip(), password.get(), role_var.get())
            if user:
                self.current_user = dict(user)
                self.show_dashboard()
            else:
                messagebox.showerror(
                    "Login Failed",
                    "Invalid username, password, or selected role."
                )

        login_btn = tk.Button(box, text="LOGIN", command=login,
                  bg=c["accent"], fg="white", relief="flat", pady=9)
        login_btn.pack(fill="x", pady=8)
        self.bind_enter_action(box, login)
        # Explicit login bindings make Enter work from username, password,
        # role selection, and the Login button itself.
        username.bind("<Return>", lambda e: (login(), "break")[1])
        password.bind("<Return>", lambda e: (login(), "break")[1])
        role_box.bind("<Return>", lambda e: (login(), "break")[1])
        login_btn.bind("<Return>", lambda e: (login(), "break")[1])

        tk.Button(box, text="Switch to Dark Theme" if self.theme == "light" else "Switch to Light Theme",
                  command=self.toggle_theme, bg=c["button"], fg=c["button_text"],
                  relief="flat", pady=7).pack(fill="x", pady=(3, 8))

        tk.Label(box, text="Select the role that belongs to your login account.",
                 font=("Arial", 8), bg=c["panel"], fg=c["muted"]).pack(pady=(8, 0))

    # --------------------------------------------------------
    # DASHBOARD
    # --------------------------------------------------------

    def show_dashboard(self):
        self.close_active_module_window()
        # A dashboard action can rebuild the dashboard. Always remove the old
        # callback first, otherwise Enter can call a destroyed button.
        self.unbind_dashboard_keyboard()
        self.clear()
        role = self.current_user["role"]
        c = self.colors()

        self.header(
            self,
            "Blockchain-Based Warranty Management System",
            f"Logged in as: {self.current_user['name']} ({role.upper()})"
        )

        top = tk.Frame(self, bg=c["bg"], pady=10)
        top.pack(fill="x", padx=15)

        stats = self.db.stats_for_user(self.current_user)
        labels = [
            ("My Products" if role == "customer" else "Total Products", stats[0]),
            ("My Active Warranties" if role == "customer" else "Active Warranties", stats[1]),
            ("My Expired Warranties" if role == "customer" else "Expired Warranties", stats[2]),
            ("Blockchain Transactions", stats[3])
        ]

        for title, value in labels:
            card = tk.Frame(top, bg=c["panel"], padx=18, pady=10)
            card.pack(side="left", fill="x", expand=True, padx=5)
            tk.Label(card, text=title, bg=c["panel"], fg=c["muted"]).pack()
            tk.Label(card, text=str(value), bg=c["panel"], fg=c["text"],
                     font=("Arial", 20, "bold")).pack()

        body = tk.Frame(self, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=20, pady=5)

        title_row = tk.Frame(body, bg=c["bg"])
        title_row.pack(fill="x", pady=(0, 8))
        tk.Label(title_row, text="Available Modules", bg=c["bg"], fg=c["text"],
                 font=("Arial", 15, "bold")).pack(side="left")
        tk.Button(title_row, text="Dark Theme" if self.theme == "light" else "Light Theme",
                  command=self.toggle_theme, bg=c["button"], fg=c["button_text"],
                  relief="flat", padx=12, pady=5).pack(side="right")

        # Six fixed modules per row. The first six always fill the first row,
        # the next six fill the second row, and so on.
        modules = []
        if role in ("admin", "manufacturer"):
            modules.append(("Register Product", self.register_product))
        if role in ("admin", "manufacturer", "seller"):
            modules.append(("Activate Warranty", self.activate_warranty))

        modules += [
            ("Verify Warranty", self.verify_warranty),
            ("Search Product", self.search_product),
            ("Transfer Warranty", self.transfer_warranty),
            ("Warranty Certificate", self.certificate),
            ("Generate QR", self.generate_qr),
            ("Change Password", self.change_password),
        ]

        if role == "admin":
            modules += [
                ("Edit Product", self.admin_edit_product),
                ("Extend Warranty", self.admin_extend_warranty),
                ("Delete Product", self.admin_delete_product),
                ("Restore Product", self.admin_restore_product),
                ("Transaction History", self.transaction_history),
                ("All Product Entries", self.all_product_entries),
                ("Manage Users", self.manage_users),
            ]

        modules += [
            ("View Blockchain", self.view_blockchain),
            ("Verify Blockchain", self.verify_blockchain),
            ("Logout", self.show_login),
        ]

        modules_frame = tk.Frame(body, bg=c["bg"])
        modules_frame.pack(fill="x", pady=(0, 10))
        self.module_buttons = []
        for index, (text, command) in enumerate(modules):
            self.add_button(modules_frame, text, command, index)

        # Keyboard support. The navigation follows the 6-column dashboard
        # layout: Left/Right = same row, Up/Down = previous/next row.
        if self.module_buttons:
            self.focused_module_index = 0
            self.module_buttons[0].focus_set()

        def focus_module(index):
            if not self.module_buttons:
                return
            index %= len(self.module_buttons)
            button = self.module_buttons[index]
            if not button.winfo_exists():
                return
            self.focused_module_index = index
            button.focus_set()

        def dashboard_key(event):
            if not self.module_buttons:
                return

            # Ignore callbacks from an old dashboard whose widgets were
            # destroyed during navigation/theme changes.
            valid_buttons = [b for b in self.module_buttons if b.winfo_exists()]
            if len(valid_buttons) != len(self.module_buttons):
                return "break"

            current = self.focused_module_index
            key = event.keysym

            if key == "Right":
                # Move one module to the right, wrapping to the next row.
                focus_module(current + 1)
                return "break"
            if key == "Left":
                focus_module(current - 1)
                return "break"
            if key == "Down":
                # Six modules are fixed in every row.
                target = current + 6
                if target < len(self.module_buttons):
                    focus_module(target)
                return "break"
            if key == "Up":
                target = current - 6
                if target >= 0:
                    focus_module(target)
                return "break"
            if key in ("Return", "KP_Enter"):
                button = self.module_buttons[current]
                if button.winfo_exists():
                    button.invoke()
                return "break"
            if key == "Tab":
                focus_module(current + 1)
                return "break"

        # Keep exactly one global dashboard binding. This prevents the common
        # 'invalid command name' error after a module rebuilds the dashboard.
        self.dashboard_bind_id = self.bind_all("<KeyPress>", dashboard_key, add="+")

        reminder = self.expiry_reminders()
        reminder_box = tk.Frame(body, bg=c["panel"], padx=15, pady=12)
        reminder_box.pack(fill="both", expand=True, pady=(3, 0))
        tk.Label(reminder_box, text="Warranty Expiry Reminder",
                 font=("Arial", 13, "bold"), bg=c["panel"], fg=c["text"]).pack(anchor="w")

        if reminder:
            for item in reminder:
                tk.Label(reminder_box, text=item, bg=c["panel"], fg=c["text"], anchor="w").pack(fill="x", pady=2)
        else:
            tk.Label(reminder_box, text="No warranties are expiring in the next 30 days.",
                     bg=c["panel"], fg=c["muted"]).pack(anchor="w", pady=8)

        
    def add_button(self, parent, text, command, index=None):
        c = self.colors()
        if index is None:
            index = len(parent.winfo_children())
        row = index // 6
        col = index % 6
        btn = tk.Button(
            parent, text=text, command=command,
            height=2, relief="flat", bg=c["button"], fg=c["button_text"],
            activebackground=c["accent"], activeforeground="white",
            takefocus=True
        )
        btn.grid(row=row, column=col, padx=5, pady=5, sticky="ew")
        parent.grid_columnconfigure(col, weight=1, uniform="module")
        self.module_buttons.append(btn) if hasattr(self, "module_buttons") else None

    def customer_can_access(self, product):
        if not product:
            return False
        if self.current_user["role"] != "customer":
            return True
        return product["customer"].strip().lower() == self.current_user["name"].strip().lower() and product["status"] != "DELETED"

    def get_accessible_product(self, product_id):
        product = self.db.get_product(product_id)
        if not product or not self.customer_can_access(product):
            return None
        return product

    # --------------------------------------------------------
    # SINGLE MODULE WINDOW
    # --------------------------------------------------------

    def close_active_module_window(self):
        """Close the currently open module window, if any."""
        win = getattr(self, "active_module_window", None)
        if win is not None:
            try:
                if win.winfo_exists():
                    try:
                        win.grab_release()
                    except tk.TclError:
                        pass
                    win.destroy()
            except tk.TclError:
                pass
        self.active_module_window = None

    def module_window(self, title, geometry=None, modal=False):
        """Create the only allowed module window.

        If another module is already open, it is closed first. This prevents
        Verify Warranty + Register Product (or any other combination) from
        remaining open at the same time.
        """
        self.close_active_module_window()

        win = tk.Toplevel(self)
        self.active_module_window = win
        win.title(title)
        if geometry:
            win.geometry(geometry)
        win.transient(self)

        def on_close():
            try:
                win.grab_release()
            except tk.TclError:
                pass
            try:
                if win.winfo_exists():
                    win.destroy()
            except tk.TclError:
                pass
            if getattr(self, "active_module_window", None) is win:
                self.active_module_window = None

        win.protocol("WM_DELETE_WINDOW", on_close)

        if modal:
            win.grab_set()

        return win

    # --------------------------------------------------------
    # FORM
    # --------------------------------------------------------

    def form_window(self, title, fields):
        win = self.module_window(title, "520x650", modal=True)

        frame = tk.Frame(win, padx=25, pady=20)
        frame.pack(fill="both", expand=True)

        tk.Label(
            frame, text=title,
            font=("Arial", 18, "bold")
        ).pack(pady=(0, 20))

        entries = {}

        for label in fields:
            tk.Label(frame, text=label).pack(anchor="w", pady=(5, 2))
            entry = tk.Entry(frame, width=52)
            entry.pack(pady=(0, 5))
            entries[label] = entry

        return win, frame, entries

    # --------------------------------------------------------
    # REGISTER PRODUCT
    # --------------------------------------------------------

    def register_product(self):
        fields = [
            "Product ID", "Product Name", "Manufacturer",
            "Customer Name", "Customer Phone", "Warranty Months"
        ]

        win, frame, e = self.form_window(
            "Register New Product", fields
        )

        e["Manufacturer"].insert(0, self.current_user["name"])

        def save():
            product_id = e["Product ID"].get().strip()
            product_name = e["Product Name"].get().strip()
            manufacturer = e["Manufacturer"].get().strip()
            customer = e["Customer Name"].get().strip()
            phone = e["Customer Phone"].get().strip()

            try:
                months = int(e["Warranty Months"].get().strip())
                if months <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror(
                    "Error",
                    "Warranty months must be a positive number.",
                    parent=win
                )
                return

            if not product_id or not product_name or not manufacturer or not customer:
                messagebox.showerror(
                    "Error",
                    "Please fill all required fields.",
                    parent=win
                )
                return

            if self.db.get_product(product_id):
                messagebox.showerror(
                    "Error",
                    "Product ID already exists.",
                    parent=win
                )
                return

            start = datetime.now().date()
            end = start + timedelta(days=months * 30)

            data = {
                "product_id": product_id,
                "product_name": product_name,
                "manufacturer": manufacturer,
                "purchase_date": str(start),
                "customer": customer,
                "owner_phone": phone,
                "warranty_months": months,
                "warranty_start": str(start),
                "warranty_end": str(end),
                "status": "ACTIVE",
                "warranty_activated": 0
            }

            try:
                self.db.add_product(data)

                block = self.blockchain.add_block({
                    "type": "PRODUCT_REGISTERED",
                    **data
                })

                self.db.add_transaction(
                    product_id, "REGISTER",
                    self.current_user["name"],
                    f"Product registered. Block #{block['index']}"
                )

                messagebox.showinfo(
                    "Success",
                    f"Product {product_id} registered.\n"
                    f"Blockchain Block: {block['index']}",
                    parent=win
                )
                win.destroy()
                self.show_dashboard()

            except Exception as ex:
                messagebox.showerror("Error", str(ex), parent=win)

        tk.Button(
            frame, text="Register Product", command=save,
            bg="#2563eb", fg="white", relief="flat", pady=8
        ).pack(fill="x", pady=20)
        self.bind_enter_action(win, save)

    # --------------------------------------------------------
    # ACTIVATE WARRANTY
    # --------------------------------------------------------

    def activate_warranty(self):
        if self.current_user["role"] not in ("admin", "manufacturer", "seller"):
            messagebox.showwarning(
                "Permission Denied",
                "Warranty activation is allowed only for Admin, Manufacturer, or Seller."
            )
            return

        fields = ["Product ID", "Customer Name", "Customer Phone"]
        win, frame, e = self.form_window(
            "Activate / Sell Warranty", fields
        )

        def save():
            pid = e["Product ID"].get().strip()
            customer = e["Customer Name"].get().strip()
            phone = e["Customer Phone"].get().strip()

            product = self.db.get_product(pid)

            if not product or product["status"] == "DELETED":
                messagebox.showerror(
                    "Error", "Product not found.", parent=win
                )
                return

            if not customer:
                messagebox.showerror(
                    "Error", "Customer name is required.", parent=win
                )
                return

            self.db.update_owner(pid, customer, phone)
            self.db.activate_warranty(pid)

            block = self.blockchain.add_block({
                "type": "WARRANTY_ACTIVATED",
                "product_id": pid,
                "customer": customer,
                "phone": phone,
                "seller": self.current_user["name"]
            })

            self.db.add_transaction(
                pid, "ACTIVATE",
                self.current_user["name"],
                f"Warranty activated for {customer}. Block #{block['index']}"
            )

            messagebox.showinfo(
                "Success",
                f"Warranty activated.\nBlockchain Block: {block['index']}",
                parent=win
            )
            win.destroy()
            self.show_dashboard()

        tk.Button(
            frame, text="Activate Warranty", command=save,
            bg="#2563eb", fg="white", relief="flat", pady=8
        ).pack(fill="x", pady=20)
        self.bind_enter_action(win, save)

    # --------------------------------------------------------
    # ADMIN: EDIT PRODUCT
    # --------------------------------------------------------

    def admin_edit_product(self):
        if not self.require_admin():
            return

        pid = simpledialog.askstring(
            "Admin - Edit Product",
            "Enter Product ID:",
            parent=self
        )
        if not pid:
            return

        pid = pid.strip()
        product = self.db.get_product(pid)

        if not product or product["status"] == "DELETED":
            messagebox.showerror("Error", "Product not found.")
            return

        fields = [
            "Product Name", "Manufacturer",
            "Customer Name", "Customer Phone",
            "Warranty Months"
        ]

        win, frame, e = self.form_window(
            "Admin - Edit Product", fields
        )

        e["Product Name"].insert(0, product["product_name"])
        e["Manufacturer"].insert(0, product["manufacturer"])
        e["Customer Name"].insert(0, product["customer"])
        e["Customer Phone"].insert(0, product["owner_phone"] or "")
        e["Warranty Months"].insert(0, str(product["warranty_months"]))

        def save():
            name = e["Product Name"].get().strip()
            manufacturer = e["Manufacturer"].get().strip()
            customer = e["Customer Name"].get().strip()
            phone = e["Customer Phone"].get().strip()

            try:
                months = int(e["Warranty Months"].get().strip())
                if months <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror(
                    "Error",
                    "Warranty months must be a positive number.",
                    parent=win
                )
                return

            if not name or not manufacturer or not customer:
                messagebox.showerror(
                    "Error",
                    "Required fields cannot be empty.",
                    parent=win
                )
                return

            # Preserve the original start date. Recalculate end date
            # from the original start date when editing warranty months.
            start = datetime.strptime(
                product["warranty_start"], "%Y-%m-%d"
            ).date()
            new_end = start + timedelta(days=months * 30)

            data = {
                "product_name": name,
                "manufacturer": manufacturer,
                "customer": customer,
                "owner_phone": phone,
                "warranty_months": months,
                "warranty_start": str(start),
                "warranty_end": str(new_end),
                "status": "ACTIVE",
                "warranty_activated": int(product["warranty_activated"])
            }

            old_data = dict(product)

            self.db.update_product(pid, data)

            block = self.blockchain.add_block({
                "type": "ADMIN_PRODUCT_EDIT",
                "product_id": pid,
                "old_data": old_data,
                "new_data": data,
                "admin": self.current_user["name"]
            })

            self.db.add_transaction(
                pid, "ADMIN_EDIT",
                self.current_user["name"],
                f"Product details edited. Block #{block['index']}"
            )

            messagebox.showinfo(
                "Updated",
                f"Product {pid} updated successfully.\n"
                f"Blockchain Block: {block['index']}",
                parent=win
            )

            win.destroy()
            self.show_dashboard()

        tk.Button(
            frame, text="Save Changes", command=save,
            bg="#2563eb", fg="white", relief="flat", pady=8
        ).pack(fill="x", pady=20)
        self.bind_enter_action(win, save)

    # --------------------------------------------------------
    # ADMIN: EXTEND WARRANTY
    # --------------------------------------------------------

    def admin_extend_warranty(self):
        if not self.require_admin():
            return

        pid = simpledialog.askstring(
            "Admin - Extend Warranty",
            "Enter Product ID:",
            parent=self
        )
        if not pid:
            return

        pid = pid.strip()
        product = self.db.get_product(pid)

        if not product or product["status"] == "DELETED":
            messagebox.showerror("Error", "Product not found.")
            return

        try:
            current_end = datetime.strptime(
                product["warranty_end"], "%Y-%m-%d"
            ).date()
        except ValueError:
            messagebox.showerror("Error", "Invalid warranty end date.")
            return

        extra_months = simpledialog.askinteger(
            "Extend Warranty",
            (
                f"Product: {product['product_name']}\n"
                f"Current End Date: {current_end}\n\n"
                "Enter additional warranty months:"
            ),
            minvalue=1,
            parent=self
        )

        if not extra_months:
            return

        new_end = current_end + timedelta(days=extra_months * 30)
        new_total_months = (
            int(product["warranty_months"]) + extra_months
        )

        old_end = product["warranty_end"]

        self.db.update_warranty(
            pid,
            new_total_months,
            str(new_end)
        )

        block = self.blockchain.add_block({
            "type": "WARRANTY_EXTENDED",
            "product_id": pid,
            "old_end_date": old_end,
            "new_end_date": str(new_end),
            "extra_months": extra_months,
            "total_warranty_months": new_total_months,
            "admin": self.current_user["name"]
        })

        self.db.add_transaction(
            pid, "EXTEND",
            self.current_user["name"],
            (
                f"Warranty extended by {extra_months} month(s). "
                f"New end date: {new_end}. "
                f"Block #{block['index']}"
            )
        )

        messagebox.showinfo(
            "Warranty Extended",
            (
                f"Warranty extended successfully.\n\n"
                f"Old End Date: {old_end}\n"
                f"New End Date: {new_end}\n"
                f"Additional Months: {extra_months}\n"
                f"Blockchain Block: {block['index']}"
            )
        )

        self.show_dashboard()

    # --------------------------------------------------------
    # ADMIN: DELETE PRODUCT
    # --------------------------------------------------------

    def admin_delete_product(self):
        if not self.require_admin():
            return

        pid = simpledialog.askstring(
            "Admin - Delete Product",
            "Enter Product ID:",
            parent=self
        )
        if not pid:
            return

        pid = pid.strip()
        product = self.db.get_product(pid)

        if not product:
            messagebox.showerror("Error", "Product not found.")
            return

        confirm = messagebox.askyesno(
            "Confirm Delete",
            (
                f"Delete product {pid}?\n\n"
                f"Product: {product['product_name']}\n"
                f"Customer: {product['customer']}\n\n"
                "This creates an immutable blockchain deletion record."
            )
        )

        if not confirm:
            return

        # Instead of destroying blockchain history, mark the database
        # record as DELETED. This keeps an audit trail.
        self.db.set_status(pid, "DELETED")

        block = self.blockchain.add_block({
            "type": "PRODUCT_DELETED",
            "product_id": pid,
            "product_name": product["product_name"],
            "reason": "Deleted by administrator",
            "admin": self.current_user["name"]
        })

        self.db.add_transaction(
            pid, "DELETE",
            self.current_user["name"],
            f"Product marked deleted. Block #{block['index']}"
        )

        messagebox.showinfo(
            "Deleted",
            (
                f"Product {pid} has been deleted from active records.\n"
                f"Blockchain audit record: Block #{block['index']}"
            )
        )

        self.show_dashboard()

    # --------------------------------------------------------
    # ADMIN: RESTORE PRODUCT
    # --------------------------------------------------------

    def admin_restore_product(self):
        if not self.require_admin():
            return

        pid = simpledialog.askstring(
            "Admin - Restore Product",
            "Enter deleted Product ID:",
            parent=self
        )
        if not pid:
            return

        pid = pid.strip()
        product = self.db.get_product(pid)

        if not product:
            messagebox.showerror("Error", "Product not found.")
            return

        if product["status"] != "DELETED":
            messagebox.showinfo(
                "Restore",
                "This product is not marked as deleted."
            )
            return

        self.db.set_status(pid, "ACTIVE")

        block = self.blockchain.add_block({
            "type": "PRODUCT_RESTORED",
            "product_id": pid,
            "admin": self.current_user["name"]
        })

        self.db.add_transaction(
            pid, "RESTORE",
            self.current_user["name"],
            f"Product restored. Block #{block['index']}"
        )

        messagebox.showinfo(
            "Restored",
            f"Product {pid} restored successfully."
        )

        self.show_dashboard()

    # --------------------------------------------------------
    # WARRANTY VERIFICATION
    # --------------------------------------------------------

    def verify_warranty(self):
        pid = simpledialog.askstring(
            "Verify Warranty",
            "Enter Product ID:",
            parent=self
        )
        if not pid:
            return

        pid = pid.strip()
        product = self.get_accessible_product(pid)

        if not product or product["status"] == "DELETED":
            messagebox.showerror(
                "Not Found",
                "No active warranty record found for this Product ID."
            )
            return

        status = self.get_status(product)

        if status != product["status"]:
            self.db.set_status(pid, status)

        records = sum(
            1 for b in self.blockchain.chain
            if b.get("data", {}).get("product_id") == pid
        )

        messagebox.showinfo(
            "Warranty Verification",
            (
                f"Product ID: {product['product_id']}\n\n"
                f"Product: {product['product_name']}\n\n"
                f"Manufacturer: {product['manufacturer']}\n\n"
                f"Owner: {product['customer']}\n\n"
                f"Warranty Start: {product['warranty_start']}\n\n"
                f"Warranty End: {product['warranty_end']}\n\n"
                f"Warranty Months: {product['warranty_months']}\n\n"
                f"Status: {status}\n\n"
                f"Blockchain Records: {records}"
            )
        )

    # --------------------------------------------------------
    # SEARCH
    # --------------------------------------------------------

    def search_product(self):
        keyword = simpledialog.askstring(
            "Search Product",
            "Enter Product ID, Product Name, Manufacturer, or Customer:",
            parent=self
        )
        if keyword is None:
            return

        rows = self.db.search_products_for_user(keyword.strip(), self.current_user)

        win = self.module_window("Product Search Results", "1050x500")

        columns = ("product_id", "product_name", "manufacturer", "customer", "start", "end", "months", "status")
        tree = ttk.Treeview(win, columns=columns, show="headings")
        headings = {
            "product_id":"Product ID", "product_name":"Product", "manufacturer":"Manufacturer",
            "customer":"Customer", "start":"Start", "end":"End", "months":"Months", "status":"Status"
        }
        for col in columns:
            tree.heading(col, text=headings[col])
            tree.column(col, width=125)
        for row in rows:
            status = "DELETED" if row["status"] == "DELETED" else self.get_status(row)
            tree.insert("", "end", values=(row["product_id"], row["product_name"], row["manufacturer"],
                                             row["customer"], row["warranty_start"], row["warranty_end"],
                                             row["warranty_months"], status))
        tree.pack(fill="both", expand=True, padx=10, pady=10)
        if self.current_user["role"] == "customer":
            tk.Label(win, text="Customer privacy: only products assigned to your account are shown.",
                     fg=self.colors()["muted"]).pack(pady=(0, 8))
        
    # --------------------------------------------------------
    # TRANSFER
    # --------------------------------------------------------

    def transfer_warranty(self):
        pid = simpledialog.askstring(
            "Warranty Transfer",
            "Enter Product ID:",
            parent=self
        )

        if not pid:
            return

        pid = pid.strip()
        product = self.get_accessible_product(pid)

        if not product or product["status"] == "DELETED":
            messagebox.showerror("Error", "Product not found.")
            return

        new_owner = simpledialog.askstring(
            "Warranty Transfer",
            f"Current Owner: {product['customer']}\nEnter New Owner:",
            parent=self
        )

        if not new_owner:
            return

        new_phone = simpledialog.askstring(
            "Warranty Transfer",
            "Enter New Owner Phone:",
            parent=self
        ) or ""

        self.db.update_owner(pid, new_owner, new_phone)

        block = self.blockchain.add_block({
            "type": "WARRANTY_TRANSFER",
            "product_id": pid,
            "old_owner": product["customer"],
            "new_owner": new_owner,
            "new_phone": new_phone
        })

        self.db.add_transaction(
            pid, "TRANSFER",
            self.current_user["name"],
            (
                f"Ownership transferred from {product['customer']} "
                f"to {new_owner}. Block #{block['index']}"
            )
        )

        messagebox.showinfo(
            "Transfer Complete",
            f"Warranty transferred to {new_owner}."
        )

        self.show_dashboard()

    # --------------------------------------------------------
    # QR
    # --------------------------------------------------------

    def generate_qr(self):
        if not QR_AVAILABLE:
            messagebox.showwarning(
                "QR Library Missing",
                'Run: pip install "qrcode[pil]"'
            )
            return

        pid = simpledialog.askstring(
            "Generate QR Code",
            "Enter Product ID:",
            parent=self
        )

        if not pid:
            return

        product = self.get_accessible_product(pid.strip())

        if not product or product["status"] == "DELETED":
            messagebox.showerror("Error", "Product not found.")
            return

        status = self.get_status(product)

        qr_text = (
            "BLOCKCHAIN WARRANTY VERIFICATION\n"
            f"Product ID: {product['product_id']}\n"
            f"Product: {product['product_name']}\n"
            f"Manufacturer: {product['manufacturer']}\n"
            f"Owner: {product['customer']}\n"
            f"Warranty End: {product['warranty_end']}\n"
            f"Status: {status}"
        )

        path = filedialog.asksaveasfilename(
            parent=self,
            defaultextension=".png",
            filetypes=[("PNG Image", "*.png")]
        )

        if not path:
            return

        image = qrcode.make(qr_text)
        image.save(path)

        messagebox.showinfo(
            "QR Generated",
            f"QR code saved to:\n{path}"
        )

    # --------------------------------------------------------
    # CERTIFICATE
    # --------------------------------------------------------

    def certificate(self):
        pid = simpledialog.askstring(
            "Warranty Certificate",
            "Enter Product ID:",
            parent=self
        )

        if not pid:
            return

        product = self.get_accessible_product(pid.strip())

        if not product or product["status"] == "DELETED":
            messagebox.showerror("Error", "Product not found.")
            return

        status = self.get_status(product)

        certificate = f"""
============================================================
             DIGITAL WARRANTY CERTIFICATE
============================================================

Product ID       : {product['product_id']}
Product Name     : {product['product_name']}
Manufacturer     : {product['manufacturer']}
Current Owner    : {product['customer']}
Owner Phone      : {product['owner_phone'] or 'N/A'}

Purchase Date    : {product['purchase_date']}
Warranty Start   : {product['warranty_start']}
Warranty End     : {product['warranty_end']}
Warranty Period  : {product['warranty_months']} months
Current Status   : {status}

Blockchain Model : SHA-256 Linked Blocks
Generated On     : {datetime.now().isoformat()}

============================================================
This certificate was generated by the
Blockchain-Based Warranty Management System.
============================================================
"""

        path = filedialog.asksaveasfilename(
            parent=self,
            defaultextension=".txt",
            filetypes=[("Text File", "*.txt")]
        )

        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(certificate)

            messagebox.showinfo(
                "Certificate",
                f"Certificate saved to:\n{path}"
            )

    # --------------------------------------------------------
    # CHANGE PASSWORD (ALL USERS)
    # --------------------------------------------------------

    def change_password(self):
        win = self.module_window("Change My Password", "430x330", modal=True)
        c = self.colors()

        frame = tk.Frame(win, bg=c["panel"], padx=25, pady=25)
        frame.pack(fill="both", expand=True)
        tk.Label(frame, text="Change My Password", font=("Arial", 18, "bold"),
                 bg=c["panel"], fg=c["text"]).pack(pady=(0, 20))

        entries = {}
        for label in ("Current Password", "New Password", "Confirm New Password"):
            tk.Label(frame, text=label, bg=c["panel"], fg=c["text"]).pack(anchor="w")
            e = tk.Entry(frame, show="*", bg=c["panel"], fg=c["text"], insertbackground=c["text"])
            e.pack(fill="x", pady=(3, 10))
            entries[label] = e

        def save():
            current = entries["Current Password"].get()
            new = entries["New Password"].get()
            confirm = entries["Confirm New Password"].get()
            if new != confirm:
                messagebox.showerror("Error", "New passwords do not match.", parent=win)
                return
            try:
                self.db.change_password(self.current_user["username"], current, new)
                messagebox.showinfo("Success", "Password changed successfully.", parent=win)
                win.destroy()
            except Exception as ex:
                messagebox.showerror("Error", str(ex), parent=win)

        tk.Button(frame, text="Change Password", command=save, bg=c["accent"], fg="white",
                  relief="flat", pady=8).pack(fill="x", pady=10)
        self.bind_enter_action(win, save)
        
    # --------------------------------------------------------
    # ADMIN: ALL PRODUCT ENTRIES
    # --------------------------------------------------------

    def all_product_entries(self):
        if not self.require_admin():
            return

        win = self.module_window("Admin - All Product Entries", "1250x620")
        c = self.colors()
        win.configure(bg=c["bg"])

        tk.Label(win, text="All Product Entries (Admin Only)",
                 font=("Arial", 16, "bold"), bg=c["bg"], fg=c["text"]).pack(anchor="w", padx=10, pady=(10, 2))
        tk.Label(win, text="Complete customer and product details, including deleted records.",
                 font=("Arial", 9), fg=c["muted"], bg=c["bg"]).pack(anchor="w", padx=10, pady=(0, 8))

        frame = tk.Frame(win, bg=c["bg"])
        frame.pack(fill="both", expand=True, padx=10, pady=5)

        columns = ("id", "product_id", "product_name", "manufacturer", "purchase_date",
                   "customer", "phone", "months", "start", "end", "status")
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        headings = {
            "id":"DB ID", "product_id":"Product ID", "product_name":"Product Name",
            "manufacturer":"Manufacturer", "purchase_date":"Purchase Date",
            "customer":"Customer Name", "phone":"Customer Phone", "months":"Warranty Months",
            "start":"Warranty Start", "end":"Warranty End", "status":"Status"
        }
        widths = {
            "id":60, "product_id":95, "product_name":130, "manufacturer":140,
            "purchase_date":105, "customer":125, "phone":115, "months":105,
            "start":105, "end":105, "status":90
        }
        for col in columns:
            tree.heading(col, text=headings[col])
            tree.column(col, width=widths[col], minwidth=70, anchor="center")

        yscroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        for row in self.db.all_products(include_deleted=True):
            status = "DELETED" if row["status"] == "DELETED" else self.get_status(row)
            tree.insert("", "end", values=(
                row["id"], row["product_id"], row["product_name"], row["manufacturer"],
                row["purchase_date"], row["customer"], row["owner_phone"] or "",
                row["warranty_months"], row["warranty_start"], row["warranty_end"], status
            ))

    # --------------------------------------------------------
    # ADMIN: MANAGE USERS
    # --------------------------------------------------------

    def manage_users(self):
        if not self.require_admin():
            return

        win = self.module_window("Admin - Manage Login Accounts", "980x600")
        c = self.colors()

        tk.Label(win, text="Manage Login Accounts", font=("Arial", 18, "bold"),
                 bg=c["panel"], fg=c["text"]).pack(pady=(12, 2))
        tk.Label(win, text="Admin can create, edit, and delete accounts. Every user can change their own password from the dashboard.",
                 fg=c["muted"], bg=c["panel"], wraplength=900).pack(pady=(0, 10))

        form = tk.Frame(win, bg=c["panel"], padx=15, pady=10)
        form.pack(fill="x")
        labels = ["Username", "Password", "Name"]
        entries = {}
        for i, label in enumerate(labels):
            tk.Label(form, text=label, bg=c["panel"], fg=c["text"]).grid(row=0, column=i, padx=5, sticky="w")
            entries[label] = tk.Entry(form, width=22, show="*" if label == "Password" else "",
                                      bg=c["panel"], fg=c["text"], insertbackground=c["text"])
            entries[label].grid(row=1, column=i, padx=5, pady=4)

        role_var = tk.StringVar(value="customer")
        tk.Label(form, text="Role", bg=c["panel"], fg=c["text"]).grid(row=0, column=3, padx=5, sticky="w")
        ttk.Combobox(form, textvariable=role_var, values=["admin", "manufacturer", "seller", "customer"],
                     state="readonly", width=18).grid(row=1, column=3, padx=5, pady=4)

        selected_old_username = {"value": None}

        def clear_form():
            selected_old_username["value"] = None
            for e in entries.values():
                e.delete(0, "end")
            role_var.set("customer")
            save_btn.config(text="Create Account")

        def create_or_update():
            username = entries["Username"].get().strip()
            password = entries["Password"].get()
            name = entries["Name"].get().strip()
            role = role_var.get()
            try:
                old_username = selected_old_username["value"]
                if old_username:
                    self.db.update_user(old_username, username, name, role)
                    if old_username == self.current_user["username"]:
                        refreshed = self.db.get_user(username)
                        if refreshed:
                            self.current_user = dict(refreshed)
                    if password.strip():
                        # Admin may set a new password while editing an account.
                        cur = self.db.conn.cursor()
                        cur.execute("UPDATE users SET password=? WHERE username=?", (password, username))
                        self.db.conn.commit()
                    messagebox.showinfo("Updated", "User account updated successfully.", parent=win)
                else:
                    self.db.create_user(username, password, role, name)
                    messagebox.showinfo("Success", "Login account created successfully.", parent=win)
                clear_form()
                refresh()
            except sqlite3.IntegrityError:
                messagebox.showerror("Error", "Username already exists.", parent=win)
            except Exception as ex:
                messagebox.showerror("Error", str(ex), parent=win)

        save_btn = tk.Button(form, text="Create Account", command=create_or_update,
                             bg=c["accent"], fg="white", relief="flat", padx=12, pady=6)
        save_btn.grid(row=1, column=4, padx=8)
        self.bind_enter_action(win, create_or_update)
        tk.Button(form, text="Clear", command=clear_form, bg=c["button"], fg=c["button_text"],
                  relief="flat", padx=12, pady=6).grid(row=1, column=5, padx=5)

        tree_frame = tk.Frame(win, bg=c["panel"])
        tree_frame.pack(fill="both", expand=True, padx=15, pady=10)
        tree = ttk.Treeview(tree_frame, columns=("id", "username", "role", "name"), show="headings")
        for col, title, width in [("id", "ID", 60), ("username", "Username", 200), ("role", "Role", 140), ("name", "Name", 300)]:
            tree.heading(col, text=title)
            tree.column(col, width=width)
        tree.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        scroll.pack(side="right", fill="y")
        tree.configure(yscrollcommand=scroll.set)

        def refresh():
            for item in tree.get_children():
                tree.delete(item)
            for row in self.db.all_users():
                tree.insert("", "end", values=(row["id"], row["username"], row["role"], row["name"]))

        def edit_selected():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("Select User", "Select an account first.", parent=win)
                return
            username = tree.item(selected[0], "values")[1]
            user = self.db.get_user(username)
            if not user:
                return
            selected_old_username["value"] = username
            entries["Username"].delete(0, "end"); entries["Username"].insert(0, user["username"])
            entries["Name"].delete(0, "end"); entries["Name"].insert(0, user["name"])
            entries["Password"].delete(0, "end")
            role_var.set(user["role"])
            save_btn.config(text="Save User Changes")

        def delete_selected():
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("Select User", "Select an account first.", parent=win)
                return
            username = tree.item(selected[0], "values")[1]
            if username == self.current_user["username"]:
                messagebox.showwarning("Not Allowed", "You cannot delete the currently logged-in admin account.", parent=win)
                return
            if messagebox.askyesno("Confirm", f"Delete login account '{username}'?", parent=win):
                self.db.delete_user(username)
                clear_form()
                refresh()

        controls = tk.Frame(win, bg=c["panel"])
        controls.pack(fill="x", padx=15, pady=(0, 12))
        tk.Button(controls, text="Edit Selected Account", command=edit_selected, bg=c["button"], fg=c["button_text"],
                  relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        tk.Button(controls, text="Delete Selected Account", command=delete_selected, bg=c["danger"], fg="white",
                  relief="flat", padx=12, pady=6).pack(side="left", padx=4)
        tk.Label(controls, text="Password field can be filled during Admin Edit to set a new password.",
                 bg=c["panel"], fg=c["muted"]).pack(side="left", padx=10)

        refresh()

    # --------------------------------------------------------
    # TRANSACTION HISTORY
    # --------------------------------------------------------

    def transaction_history(self):
        if not self.require_admin():
            return

        win = self.module_window("Admin - Transaction History", "1100x550")
        win.configure(bg=self.colors()["bg"])

        cur = self.db.conn.cursor()
        cur.execute("""
        SELECT product_id, action, actor, details, timestamp
        FROM transactions
        ORDER BY id DESC
        """)

        rows = cur.fetchall()

        columns = (
            "product_id", "action", "actor", "details", "timestamp"
        )

        tree = ttk.Treeview(
            win, columns=columns, show="headings"
        )

        widths = {
            "product_id": 120,
            "action": 120,
            "actor": 150,
            "details": 450,
            "timestamp": 220
        }

        for col in columns:
            tree.heading(col, text=col.replace("_", " ").title())
            tree.column(col, width=widths[col])

        for row in rows:
            tree.insert(
                "", "end",
                values=(
                    row["product_id"],
                    row["action"],
                    row["actor"],
                    row["details"],
                    row["timestamp"]
                )
            )

        tree.pack(fill="both", expand=True, padx=10, pady=10)

    # --------------------------------------------------------
    # BLOCKCHAIN VIEW
    # --------------------------------------------------------

    def view_blockchain(self):
        win = self.module_window("Blockchain Ledger", "1050x650")

        text = tk.Text(win, wrap="word", font=("Consolas", 9),
                       bg=self.colors()["panel"], fg=self.colors()["text"],
                       insertbackground=self.colors()["text"])
        text.pack(fill="both", expand=True, padx=10, pady=10)

        if self.current_user and self.current_user["role"] == "customer":
            # Customer privacy: show only the genesis block and blocks related to
            # products currently owned by the logged-in customer.
            own_ids = {p["product_id"] for p in self.db.products_for_customer(self.current_user["name"])}
            blocks = [b for b in self.blockchain.chain
                      if b.get("index") == 0 or b.get("data", {}).get("product_id") in own_ids]
            text.insert("end", "Customer Privacy View\nOnly blockchain records for your products are shown.\n\n")
        else:
            blocks = self.blockchain.chain

        for block in blocks:
            text.insert("end", json.dumps(block, indent=4))
            text.insert("end", "\n\n" + "-" * 100 + "\n\n")

        text.config(state="disabled")

    # --------------------------------------------------------
    # BLOCKCHAIN VERIFY
    # --------------------------------------------------------

    def verify_blockchain(self):
        valid, message = self.blockchain.verify()

        if valid:
            messagebox.showinfo(
                "Blockchain Verification",
                message
            )
        else:
            messagebox.showerror(
                "Blockchain Verification Failed",
                message
            )

    # --------------------------------------------------------
    # STATUS
    # --------------------------------------------------------

    def get_status(self, product):
        if product["status"] == "DELETED":
            return "DELETED"

        if not int(product["warranty_activated"]):
            return "NOT ACTIVE YET"

        try:
            end = datetime.strptime(
                product["warranty_end"],
                "%Y-%m-%d"
            ).date()

            return "ACTIVE" if end >= datetime.now().date() else "EXPIRED"

        except Exception:
            return product["status"]

    # --------------------------------------------------------
    # EXPIRY REMINDERS
    # --------------------------------------------------------

    def expiry_reminders(self):
        reminders = []
        today = datetime.now().date()

        products = (
            self.db.products_for_customer(self.current_user["name"])
            if self.current_user and self.current_user["role"] == "customer"
            else self.db.all_products()
        )

        for product in products:
            try:
                end = datetime.strptime(
                    product["warranty_end"],
                    "%Y-%m-%d"
                ).date()

                days = (end - today).days

                if 0 <= days <= 30:
                    reminders.append(
                        f"{product['product_id']} - "
                        f"{product['product_name']} for "
                        f"{product['customer']} expires in "
                        f"{days} day(s)."
                    )
            except Exception:
                pass

        return reminders[:10]


# ============================================================
# START PROGRAM
# ============================================================

if __name__ == "__main__":
    app = WarrantyApp()
    app.mainloop()

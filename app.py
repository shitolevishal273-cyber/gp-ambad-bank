import os
import csv
import io
import sqlite3
import secrets
from datetime import datetime, timedelta
from functools import wraps
from decimal import Decimal, InvalidOperation

from flask import Flask, render_template, request, redirect, url_for, session, flash, g, make_response, send_file
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "bank_demo.db")

app = Flask(__name__)
app.secret_key = os.environ.get("BANK_DEMO_SECRET") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS staff (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'staff'
    );
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_number TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        dob TEXT NOT NULL,
        phone TEXT NOT NULL,
        email TEXT,
        address TEXT NOT NULL,
        account_type TEXT NOT NULL,
        balance_cents INTEGER NOT NULL DEFAULT 0 CHECK(balance_cents >= 0),
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_number TEXT NOT NULL,
        staff_username TEXT NOT NULL,
        transaction_type TEXT NOT NULL CHECK(transaction_type IN ('CREDIT', 'DEBIT')),
        amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
        balance_after_cents INTEGER NOT NULL CHECK(balance_after_cents >= 0),
        note TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(account_number) REFERENCES customers(account_number)
    );
    CREATE TABLE IF NOT EXISTS transfers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reference TEXT UNIQUE NOT NULL,
        sender_account TEXT NOT NULL,
        receiver_account TEXT NOT NULL,
        amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
        sender_balance_after_cents INTEGER NOT NULL CHECK(sender_balance_after_cents >= 0),
        receiver_balance_after_cents INTEGER NOT NULL CHECK(receiver_balance_after_cents >= 0),
        created_at TEXT NOT NULL,
        FOREIGN KEY(sender_account) REFERENCES customers(account_number),
        FOREIGN KEY(receiver_account) REFERENCES customers(account_number)
    );
    CREATE TABLE IF NOT EXISTS loan_applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_number TEXT NOT NULL,
        loan_type TEXT NOT NULL,
        principal_cents INTEGER NOT NULL CHECK(principal_cents > 0),
        annual_rate REAL NOT NULL DEFAULT 10.0,
        tenure_months INTEGER NOT NULL,
        purpose TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'PENDING',
        created_at TEXT NOT NULL,
        reviewed_at TEXT,
        FOREIGN KEY(account_number) REFERENCES customers(account_number)
    );
    CREATE TABLE IF NOT EXISTS fixed_deposits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_number TEXT NOT NULL,
        principal_cents INTEGER NOT NULL CHECK(principal_cents > 0),
        annual_rate REAL NOT NULL,
        tenure_months INTEGER NOT NULL,
        start_date TEXT NOT NULL,
        maturity_date TEXT NOT NULL,
        maturity_value_cents INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'ACTIVE',
        FOREIGN KEY(account_number) REFERENCES customers(account_number)
    );
    CREATE TABLE IF NOT EXISTS customer_cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_number TEXT NOT NULL,
        card_type TEXT NOT NULL CHECK(card_type IN ('DEBIT','CREDIT')),
        last_four TEXT NOT NULL,
        expiry TEXT NOT NULL,
        created_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'ACTIVE',
        visible_to_customer INTEGER NOT NULL DEFAULT 1,
        UNIQUE(account_number, card_type),
        FOREIGN KEY(account_number) REFERENCES customers(account_number)
    );
    """)
    # Safe, additive migrations for existing project databases.
    card_columns = {row[1] for row in db.execute("PRAGMA table_info(customer_cards)").fetchall()}
    if "visible_to_customer" not in card_columns:
        db.execute("ALTER TABLE customer_cards ADD COLUMN visible_to_customer INTEGER NOT NULL DEFAULT 1")
    # Add customer sign-in credentials to existing databases without deleting customer data.
    customer_columns = {row[1] for row in db.execute("PRAGMA table_info(customers)").fetchall()}
    if "customer_password_hash" not in customer_columns:
        db.execute("ALTER TABLE customers ADD COLUMN customer_password_hash TEXT")
    # Requested local staff starter account.
    existing = db.execute("SELECT id FROM staff WHERE username = ?", ("vishal",)).fetchone()
    if existing:
        db.execute("UPDATE staff SET password_hash = ?, role = ? WHERE username = ?",
                   (generate_password_hash("vishal123"), "admin", "vishal"))
    else:
        db.execute("INSERT INTO staff(username, password_hash, role) VALUES(?,?,?)",
                   ("vishal", generate_password_hash("vishal123"), "admin"))
    db.commit()
    db.close()


def issue_demo_cards(db, account_number, cardholder):
    """Create non-functional, masked demonstration cards for an account."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for kind in ("DEBIT", "CREDIT"):
        exists = db.execute("SELECT 1 FROM customer_cards WHERE account_number=? AND card_type=?", (account_number, kind)).fetchone()
        if not exists:
            last_four = "".join(secrets.choice("0123456789") for _ in range(4))
            db.execute("INSERT INTO customer_cards(account_number,card_type,last_four,expiry,created_at) VALUES(?,?,?,?,?)",
                       (account_number, kind, last_four, "12/30", now))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "staff_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def staff_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "staff_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        if session.get("role") not in ("staff", "admin"):
            flash("You do not have permission to access this page.", "danger")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)
    return wrapped


@app.before_request
def csrf_setup():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)


@app.context_processor
def inject_globals():
    return {"csrf_token": session.get("csrf_token", "")}


def valid_csrf():
    return secrets.compare_digest(request.form.get("csrf_token", ""), session.get("csrf_token", ""))


def money(cents):
    return f"₹{cents / 100:,.2f}"


app.jinja_env.filters["money"] = money

def emi_cents(principal_cents, annual_rate, months):
    """Return an indicative reducing-balance monthly EMI in paise."""
    if not months or months <= 0:
        return 0
    monthly_rate = float(annual_rate) / 1200
    if monthly_rate == 0:
        return round(principal_cents / months)
    factor = (1 + monthly_rate) ** months
    return round(principal_cents * monthly_rate * factor / (factor - 1))

app.jinja_env.filters["emi"] = lambda principal, rate, months: money(emi_cents(principal, rate, months))


def amount_to_cents(value):
    try:
        amount = Decimal(value.strip())
        if not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2:
            return None
        return int(amount * 100)
    except (InvalidOperation, AttributeError, ValueError):
        return None


@app.route("/")
def index():
    if "staff_id" in session:
        return redirect(url_for("dashboard"))
    if "customer_account" in session:
        return redirect(url_for("my_account"))
    return render_template("home.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired. Please try again.", "danger")
            return redirect(url_for("login"))
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM staff WHERE username = ?", (username,)).fetchone()
        staff_columns = {row[1] for row in db.execute("PRAGMA table_info(staff)").fetchall()}
        active = ("is_active" not in staff_columns) or bool(user and user["is_active"])
        if user and active and check_password_hash(user["password_hash"], password):
            session.clear()
            session["staff_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["csrf_token"] = secrets.token_urlsafe(32)
            flash(f"Welcome, {user['username']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    if not valid_csrf():
        flash("Security token expired. Please try again.", "danger")
        return redirect(url_for("dashboard"))
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    total_customers = db.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    total_cents = db.execute("SELECT COALESCE(SUM(balance_cents), 0) FROM customers").fetchone()[0]
    low_balance = db.execute("SELECT account_number, full_name, balance_cents FROM customers WHERE balance_cents < 100000 ORDER BY balance_cents ASC LIMIT 10").fetchall()
    recent = db.execute("""
        SELECT t.*, c.full_name FROM transactions t
        JOIN customers c ON c.account_number = t.account_number
        ORDER BY t.id DESC LIMIT 8
    """).fetchall()
    return render_template("dashboard.html", total_customers=total_customers,
                           total_cents=total_cents, recent=recent, low_balance=low_balance)


@app.route("/customers/new", methods=["GET", "POST"])
@staff_required
def new_customer():
    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired. Please try again.", "danger")
            return redirect(url_for("new_customer"))
        fields = {key: request.form.get(key, "").strip() for key in
                  ("full_name", "dob", "phone", "email", "address", "account_type", "initial_deposit", "customer_password")}
        required = ("full_name", "dob", "phone", "address", "account_type", "initial_deposit", "customer_password")
        if any(not fields[key] for key in required):
            flash("Please fill in all required fields.", "danger")
            return render_template("new_customer.html", fields=fields)
        if fields["account_type"] not in ("Savings", "Current", "Salary"):
            flash("Choose a valid account type.", "danger")
            return render_template("new_customer.html", fields=fields)
        if len(fields["customer_password"]) < 8:
            flash("Customer login password must be at least 8 characters.", "danger")
            return render_template("new_customer.html", fields=fields)
        if not fields["phone"].isdigit() or len(fields["phone"]) != 10:
            flash("Enter a valid 10-digit mobile number.", "danger")
            return render_template("new_customer.html", fields=fields)
        if amount_to_cents(fields["initial_deposit"]) is None:
            flash("Initial deposit must be a positive amount with up to 2 decimal places.", "danger")
            return render_template("new_customer.html", fields=fields)
        # Store only a password hash in the signed session while OTP verification is pending.
        fields["customer_password"] = generate_password_hash(fields["customer_password"])
        session["pending_new_customer"] = fields
        session["new_customer_otp"] = "".join(secrets.choice("0123456789") for _ in range(6))
        session["new_customer_otp_expires"] = (datetime.now() + timedelta(minutes=5)).timestamp()
        flash("OTP generated for this account-opening verification. No SMS is sent in this demo.", "info")
        return redirect(url_for("verify_new_customer"))
    return render_template("new_customer.html", fields={})


@app.route("/customers/new/verify", methods=["GET", "POST"])
@staff_required
def verify_new_customer():
    fields = session.get("pending_new_customer")
    if not fields or not session.get("new_customer_otp"):
        flash("Start the customer account-opening process first.", "warning")
        return redirect(url_for("new_customer"))
    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired. Please try again.", "danger")
            return redirect(url_for("verify_new_customer"))
        entered = request.form.get("otp", "").strip()
        if datetime.now().timestamp() > session.get("new_customer_otp_expires", 0):
            session.pop("new_customer_otp", None)
            flash("OTP expired. Please start account opening again.", "danger")
            return redirect(url_for("new_customer"))
        if not secrets.compare_digest(entered, session["new_customer_otp"]):
            flash("Incorrect OTP. Please try again.", "danger")
            return render_template("new_customer_otp.html", demo_otp=session["new_customer_otp"])
        db = get_db()
        deposit = amount_to_cents(fields["initial_deposit"])
        while True:
            account_number = "90" + "".join(secrets.choice("0123456789") for _ in range(10))
            if not db.execute("SELECT 1 FROM customers WHERE account_number = ?", (account_number,)).fetchone():
                break
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            db.execute("""INSERT INTO customers
                (account_number, full_name, dob, phone, email, address, account_type, balance_cents, created_at, customer_password_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (account_number, fields["full_name"], fields["dob"], fields["phone"], fields["email"],
                 fields["address"], fields["account_type"], deposit, now, fields["customer_password"]))
            db.execute("""INSERT INTO transactions
                (account_number, staff_username, transaction_type, amount_cents, balance_after_cents, note, created_at)
                VALUES (?, ?, 'CREDIT', ?, ?, ?, ?)""",
                (account_number, session["username"], deposit, deposit, "Initial deposit", now))
            issue_demo_cards(db, account_number, fields["full_name"])
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash("Could not create the account. Please try again.", "danger")
            return redirect(url_for("new_customer"))
        session.pop("pending_new_customer", None)
        session.pop("new_customer_otp", None)
        session.pop("new_customer_otp_expires", None)
        flash(f"OTP verified. Customer account and debit/credit cards created: {account_number}", "success")
        return redirect(url_for("customer_detail", account_number=account_number))
    return render_template("new_customer_otp.html", demo_otp=session["new_customer_otp"])


@app.route("/customers")
@login_required
def customers():
    q = request.args.get("q", "").strip()
    db = get_db()
    if q:
        like = f"%{q}%"
        rows = db.execute("""SELECT * FROM customers
            WHERE account_number LIKE ? OR full_name LIKE ? OR phone LIKE ?
            ORDER BY id DESC LIMIT 200""", (like, like, like)).fetchall()
    else:
        rows = db.execute("SELECT * FROM customers ORDER BY id DESC LIMIT 200").fetchall()
    return render_template("customers.html", customers=rows, q=q)


@app.route("/customers/export.csv")
@staff_required
def export_customers():
    """Download a CSV copy of the customer register for project reports."""
    rows = get_db().execute("""SELECT account_number, full_name, dob, phone, email, address,
        account_type, balance_cents, created_at FROM customers ORDER BY id DESC""").fetchall()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Account Number", "Full Name", "Date of Birth", "Phone", "Email", "Address", "Account Type", "Balance (INR)", "Opened At"])
    for row in rows:
        writer.writerow([row["account_number"], row["full_name"], row["dob"], row["phone"], row["email"] or "", row["address"], row["account_type"], f"{row['balance_cents'] / 100:.2f}", row["created_at"]])
    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = 'attachment; filename="gp_ambad_customer_register.csv"'
    return response


@app.route("/customers/<account_number>")
@login_required
def customer_detail(account_number):
    db = get_db()
    customer = db.execute("SELECT * FROM customers WHERE account_number = ?", (account_number,)).fetchone()
    if not customer:
        flash("Account not found.", "danger")
        return redirect(url_for("customers"))
    transactions = db.execute("""SELECT * FROM transactions
        WHERE account_number = ? ORDER BY id DESC LIMIT 50""", (account_number,)).fetchall()
    issue_demo_cards(db, account_number, customer["full_name"]); db.commit()
    cards = db.execute("SELECT * FROM customer_cards WHERE account_number=? ORDER BY card_type", (account_number,)).fetchall()
    return render_template("customer_detail.html", customer=customer, transactions=transactions, cards=cards)


@app.route("/customers/<account_number>/edit", methods=["GET", "POST"])
@staff_required
def edit_customer(account_number):
    db = get_db()
    customer = db.execute("SELECT * FROM customers WHERE account_number = ?", (account_number,)).fetchone()
    if not customer:
        flash("Account not found.", "danger")
        return redirect(url_for("customers"))
    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired. Please try again.", "danger")
            return redirect(url_for("edit_customer", account_number=account_number))
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        address = request.form.get("address", "").strip()
        if not phone or not address:
            flash("Phone and address are required.", "danger")
            return render_template("edit_customer.html", customer=customer, phone=phone, email=email, address=address)
        db.execute("UPDATE customers SET phone = ?, email = ?, address = ? WHERE account_number = ?",
                   (phone, email or None, address, account_number))
        db.commit()
        flash("Customer contact details updated.", "success")
        return redirect(url_for("customer_detail", account_number=account_number))
    return render_template("edit_customer.html", customer=customer, phone=customer["phone"],
                           email=customer["email"] or "", address=customer["address"])


@app.route("/customers/<account_number>/set-customer-password", methods=["POST"])
@staff_required
def set_customer_password(account_number):
    if not valid_csrf():
        flash("Security token expired. Please try again.", "danger")
        return redirect(url_for("customer_detail", account_number=account_number))
    password = request.form.get("customer_password", "")
    if len(password) < 8:
        flash("Customer login password must be at least 8 characters.", "danger")
        return redirect(url_for("customer_detail", account_number=account_number))
    db = get_db()
    customer = db.execute("SELECT account_number FROM customers WHERE account_number = ?", (account_number,)).fetchone()
    if not customer:
        flash("Account not found.", "danger")
        return redirect(url_for("customers"))
    db.execute("UPDATE customers SET customer_password_hash = ? WHERE account_number = ?",
               (generate_password_hash(password), account_number))
    db.commit()
    flash("Customer online-access password updated successfully.", "success")
    return redirect(url_for("customer_detail", account_number=account_number))


@app.route("/customer-login", methods=["GET", "POST"])
def customer_login():
    if "customer_account" in session:
        return redirect(url_for("my_account"))
    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired. Please try again.", "danger")
            return redirect(url_for("customer_login"))
        account_number = request.form.get("account_number", "").strip()
        password = request.form.get("password", "")
        customer = get_db().execute(
            "SELECT account_number, customer_password_hash FROM customers WHERE account_number = ?",
            (account_number,)).fetchone()
        if customer and customer["customer_password_hash"] and check_password_hash(customer["customer_password_hash"], password):
            session.clear()
            session["customer_account"] = customer["account_number"]
            session["csrf_token"] = secrets.token_urlsafe(32)
            flash("Welcome to your account.", "success")
            return redirect(url_for("my_account"))
        flash("Account number or password is incorrect, or online access has not been set up.", "danger")
    return render_template("customer_login.html")


@app.route("/customers/<account_number>/cards/<int:card_id>/visibility", methods=["POST"])
@staff_required
def toggle_customer_card_visibility(account_number, card_id):
    db = get_db()
    if not valid_csrf():
        flash("Security token expired. Please try again.", "danger")
        return redirect(url_for("customer_detail", account_number=account_number))
    card = db.execute("SELECT id, visible_to_customer FROM customer_cards WHERE id=? AND account_number=?", (card_id, account_number)).fetchone()
    if not card:
        flash("Card not found for this customer.", "danger")
    else:
        new_value = 0 if card["visible_to_customer"] else 1
        db.execute("UPDATE customer_cards SET visible_to_customer=? WHERE id=?", (new_value, card_id))
        db.commit()
        flash("Card hidden from customer." if not new_value else "Card is visible to customer again.", "success")
    return redirect(url_for("customer_detail", account_number=account_number))


@app.route("/my-account/cards")
def customer_cards():
    account_number = session.get("customer_account")
    if not account_number:
        flash("Please sign in to view your cards.", "warning")
        return redirect(url_for("customer_login"))
    db = get_db()
    customer = db.execute("SELECT full_name FROM customers WHERE account_number=?", (account_number,)).fetchone()
    if not customer:
        flash("Customer account not found.", "danger")
        return redirect(url_for("customer_login"))
    issue_demo_cards(db, account_number, customer["full_name"])
    db.commit()
    cards = db.execute("SELECT * FROM customer_cards WHERE account_number=? AND visible_to_customer=1 ORDER BY CASE card_type WHEN 'DEBIT' THEN 1 ELSE 2 END", (account_number,)).fetchall()
    hidden_count = db.execute("SELECT COUNT(*) FROM customer_cards WHERE account_number=? AND visible_to_customer=0", (account_number,)).fetchone()[0]
    return render_template("customer_cards.html", cards=cards, customer=customer, hidden_count=hidden_count)


@app.route("/my-account")
def my_account():
    account_number = session.get("customer_account")
    if not account_number:
        flash("Please sign in with your account number and password.", "warning")
        return redirect(url_for("customer_login"))
    db = get_db()
    customer = db.execute("""SELECT account_number, full_name, dob, phone, email, address,
        account_type, balance_cents, created_at FROM customers WHERE account_number = ?""",
        (account_number,)).fetchone()
    if not customer:
        session.clear()
        flash("Account not found. Please contact bank staff.", "danger")
        return redirect(url_for("customer_login"))
    transactions = db.execute("""SELECT transaction_type, amount_cents, balance_after_cents, note, created_at
        FROM transactions WHERE account_number = ? ORDER BY id DESC LIMIT 100""", (account_number,)).fetchall()
    return render_template("my_account.html", customer=customer, transactions=transactions)


@app.route("/my-account/transfer", methods=["GET", "POST"])
def customer_transfer():
    """Two-step demo transfer: validate details, then confirm with a simulated OTP."""
    sender_account = session.get("customer_account")
    if not sender_account:
        flash("Please sign in before making a transfer.", "warning")
        return redirect(url_for("customer_login"))
    db = get_db()
    sender = db.execute("SELECT account_number, full_name, balance_cents FROM customers WHERE account_number = ?", (sender_account,)).fetchone()
    if not sender:
        session.clear()
        return redirect(url_for("customer_login"))

    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired. Please try again.", "danger")
            return redirect(url_for("customer_transfer"))
        receiver_account = request.form.get("receiver_account", "").strip()
        amount = amount_to_cents(request.form.get("amount", ""))
        note = request.form.get("note", "").strip()[:120]
        if request.form.get("otp"):
            pending = session.get("pending_transfer") or {}
            if not pending or pending.get("expires", 0) < datetime.now().timestamp():
                session.pop("pending_transfer", None)
                flash("OTP expired. Please start the transfer again.", "warning")
                return redirect(url_for("customer_transfer"))
            if not secrets.compare_digest(request.form.get("otp", ""), pending.get("otp", "")):
                flash("Incorrect OTP. Please try again.", "danger")
                return render_template("otp_verify.html", pending=pending, demo_otp=pending["otp"])
            try:
                db.execute("BEGIN IMMEDIATE")
                sender_now = db.execute("SELECT * FROM customers WHERE account_number=?", (sender_account,)).fetchone()
                receiver = db.execute("SELECT * FROM customers WHERE account_number=?", (pending["receiver_account"],)).fetchone()
                value = int(pending["amount_cents"])
                if not receiver or not sender_now or value > sender_now["balance_cents"]:
                    db.rollback()
                    session.pop("pending_transfer", None)
                    flash("Account or balance changed. No transfer was processed.", "danger")
                    return redirect(url_for("customer_transfer"))
                sender_after = sender_now["balance_cents"] - value
                receiver_after = receiver["balance_cents"] + value
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                reference = "TRF" + secrets.token_hex(6).upper()
                db.execute("UPDATE customers SET balance_cents=? WHERE account_number=?", (sender_after, sender_account))
                db.execute("UPDATE customers SET balance_cents=? WHERE account_number=?", (receiver_after, receiver["account_number"]))
                db.execute("INSERT INTO transfers(reference,sender_account,receiver_account,amount_cents,sender_balance_after_cents,receiver_balance_after_cents,created_at) VALUES(?,?,?,?,?,?,?)", (reference,sender_account,receiver["account_number"],value,sender_after,receiver_after,now))
                note_text = f"Transfer {reference}" + (f" - {pending.get('note')}" if pending.get("note") else "")
                db.execute("INSERT INTO transactions(account_number,staff_username,transaction_type,amount_cents,balance_after_cents,note,created_at) VALUES(?,?,'DEBIT',?,?,?,?)", (sender_account,"CUSTOMER TRANSFER",value,sender_after,f"Sent to {receiver['account_number']}. {note_text}",now))
                db.execute("INSERT INTO transactions(account_number,staff_username,transaction_type,amount_cents,balance_after_cents,note,created_at) VALUES(?,?,'CREDIT',?,?,?,?)", (receiver["account_number"],"CUSTOMER TRANSFER",value,receiver_after,f"Received from {sender_account}. {note_text}",now))
                db.commit()
                session.pop("pending_transfer", None)
                flash("Transfer completed successfully after OTP verification.", "success")
                return redirect(url_for("transfer_receipt", reference=reference))
            except sqlite3.Error:
                db.rollback()
                app.logger.exception("Transfer failed")
                flash("Transfer failed. No balances were changed.", "danger")
                return redirect(url_for("customer_transfer"))

        receiver = db.execute("SELECT account_number FROM customers WHERE account_number=?", (receiver_account,)).fetchone()
        if not receiver or receiver_account == sender_account or amount is None or amount > sender["balance_cents"]:
            flash("Check the receiver account and amount. The transfer has not started.", "danger")
            return render_template("transfer.html", sender=sender)
        otp = f"{secrets.randbelow(1000000):06d}"
        pending = {"receiver_account": receiver_account, "amount_cents": amount, "note": note,
                   "otp": otp, "expires": (datetime.now()+timedelta(minutes=5)).timestamp()}
        session["pending_transfer"] = pending
        return render_template("otp_verify.html", pending=pending, demo_otp=otp)
    return render_template("transfer.html", sender=sender)


@app.route("/my-account/transfer/<reference>/receipt")
def transfer_receipt(reference):
    account_number = session.get("customer_account")
    if not account_number:
        flash("Please sign in to view this receipt.", "warning")
        return redirect(url_for("customer_login"))
    transfer = get_db().execute("""SELECT t.*, s.full_name AS sender_name,
        r.full_name AS receiver_name FROM transfers t
        JOIN customers s ON s.account_number = t.sender_account
        JOIN customers r ON r.account_number = t.receiver_account
        WHERE t.reference = ? AND (t.sender_account = ? OR t.receiver_account = ?)""",
        (reference, account_number, account_number)).fetchone()
    if not transfer:
        flash("Transfer receipt not found for your account.", "danger")
        return redirect(url_for("my_account"))
    return render_template("transfer_receipt.html", transfer=transfer,
                           current_account=account_number)


@app.route("/my-account/statement.csv")
def download_customer_statement():
    """A customer can export only the statement for their own signed-in account."""
    account_number = session.get("customer_account")
    if not account_number:
        flash("Please sign in to download your statement.", "warning")
        return redirect(url_for("customer_login"))
    rows = get_db().execute("""SELECT transaction_type, amount_cents, balance_after_cents, note, created_at
        FROM transactions WHERE account_number = ? ORDER BY id DESC""", (account_number,)).fetchall()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Date", "Type", "Description", "Amount (INR)", "Balance After (INR)"])
    for row in rows:
        writer.writerow([row["created_at"], row["transaction_type"], row["note"] or "", f"{row['amount_cents']/100:.2f}", f"{row['balance_after_cents']/100:.2f}"])
    response = make_response("\ufeff" + output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = 'attachment; filename="my_gp_ambad_statement.csv"'
    return response


@app.route("/my-account/statement.pdf")
def download_customer_statement_pdf():
    account = session.get("customer_account")
    if not account:
        flash("Please sign in to download your statement.", "warning")
        return redirect(url_for("customer_login"))
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    customer = get_db().execute("SELECT full_name, account_number, account_type, balance_cents FROM customers WHERE account_number=?", (account,)).fetchone()
    rows = get_db().execute("SELECT created_at, transaction_type, note, amount_cents, balance_after_cents FROM transactions WHERE account_number=? ORDER BY id DESC LIMIT 250", (account,)).fetchall()
    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm, topMargin=16*mm, bottomMargin=16*mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="BankTitle", parent=styles["Title"], textColor=colors.HexColor("#123b35"), fontSize=19))
    story = [Paragraph("G.P. AMBAD BANK", styles["BankTitle"]), Paragraph("CUSTOMER ACCOUNT STATEMENT · EDUCATIONAL DEMONSTRATION", styles["Normal"]), Spacer(1, 8*mm)]
    story += [Paragraph(f"<b>Customer:</b> {customer['full_name']}", styles["Normal"]), Paragraph(f"<b>Account:</b> {account} &nbsp;&nbsp; <b>Type:</b> {customer['account_type']}", styles["Normal"]), Paragraph(f"<b>Available balance:</b> ₹{customer['balance_cents']/100:,.2f}", styles["Normal"]), Spacer(1, 6*mm)]
    data = [["Date", "Type", "Description", "Amount (INR)", "Balance (INR)"]]
    for r in rows:
        data.append([r["created_at"], r["transaction_type"], (r["note"] or "-")[:55], f"{r['amount_cents']/100:,.2f}", f"{r['balance_after_cents']/100:,.2f}"])
    table = Table(data, repeatRows=1, colWidths=[31*mm, 20*mm, 57*mm, 28*mm, 30*mm])
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#123b35")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("FONTSIZE",(0,0),(-1,-1),7),("GRID",(0,0),(-1,-1),.35,colors.HexColor("#d8e2dc")),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#f3f7f4")]),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)]))
    story += [table, Spacer(1, 8*mm), Paragraph("This statement is generated by a college project simulation. It is not an official bank statement.", styles["Italic"])]
    doc.build(story)
    output.seek(0)
    return send_file(output, mimetype="application/pdf", as_attachment=True, download_name="gp_ambad_bank_statement.pdf")


@app.route("/my-account/change-password", methods=["POST"])
def change_customer_password():
    account_number = session.get("customer_account")
    if not account_number:
        flash("Please sign in to change your password.", "warning")
        return redirect(url_for("customer_login"))
    if not valid_csrf():
        flash("Security token expired. Please try again.", "danger")
        return redirect(url_for("my_account"))
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")
    db = get_db()
    customer = db.execute("SELECT customer_password_hash FROM customers WHERE account_number = ?", (account_number,)).fetchone()
    if not customer or not customer["customer_password_hash"] or not check_password_hash(customer["customer_password_hash"], current_password):
        flash("Current password is incorrect.", "danger")
    elif len(new_password) < 8:
        flash("New password must be at least 8 characters.", "danger")
    elif new_password != confirm_password:
        flash("New password and confirmation do not match.", "danger")
    elif new_password == current_password:
        flash("Choose a password different from your current password.", "warning")
    else:
        db.execute("UPDATE customers SET customer_password_hash = ? WHERE account_number = ?", (generate_password_hash(new_password), account_number))
        db.commit()
        flash("Your password has been changed successfully.", "success")
    return redirect(url_for("my_account"))


@app.route("/customer-logout", methods=["POST"])
def customer_logout():
    if not valid_csrf():
        flash("Security token expired. Please try again.", "danger")
        return redirect(url_for("my_account"))
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("customer_login"))


@app.route("/transactions", methods=["GET", "POST"])
@staff_required
def transactions():
    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired. Please try again.", "danger")
            return redirect(url_for("transactions"))
        account_number = request.form.get("account_number", "").strip()
        tx_type = request.form.get("transaction_type", "").strip()
        amount = amount_to_cents(request.form.get("amount", ""))
        note = request.form.get("note", "").strip()[:200]
        if tx_type not in ("CREDIT", "DEBIT") or amount is None:
            flash("Choose Credit or Debit and enter a valid positive amount (up to 2 decimal places).", "danger")
            return redirect(url_for("transactions", account=account_number))
        db = get_db()
        # Atomic balance update prevents accidental overdrafts.
        db.execute("BEGIN IMMEDIATE")
        customer = db.execute("SELECT * FROM customers WHERE account_number = ?", (account_number,)).fetchone()
        if not customer:
            db.rollback()
            flash("Account number was not found.", "danger")
            return redirect(url_for("transactions"))
        old_balance = customer["balance_cents"]
        if tx_type == "DEBIT" and amount > old_balance:
            db.rollback()
            flash("Insufficient balance. Debit was not processed.", "danger")
            return redirect(url_for("customer_detail", account_number=account_number))
        new_balance = old_balance + amount if tx_type == "CREDIT" else old_balance - amount
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute("UPDATE customers SET balance_cents = ? WHERE account_number = ?", (new_balance, account_number))
        cursor = db.execute("""INSERT INTO transactions
            (account_number, staff_username, transaction_type, amount_cents, balance_after_cents, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (account_number, session["username"], tx_type, amount, new_balance, note or None, now))
        transaction_id = cursor.lastrowid
        db.commit()
        flash(f"{tx_type.title()} successful. New balance: {money(new_balance)}", "success")
        return redirect(url_for("transaction_receipt", transaction_id=transaction_id))
    account = request.args.get("account", "").strip()
    customer = None
    if account:
        customer = get_db().execute("SELECT * FROM customers WHERE account_number = ?", (account,)).fetchone()
    return render_template("transactions.html", account=account, customer=customer)


@app.route("/transactions/<int:transaction_id>/receipt")
@staff_required
def transaction_receipt(transaction_id):
    row = get_db().execute("""SELECT t.*, c.full_name, c.account_type
        FROM transactions t JOIN customers c ON c.account_number = t.account_number
        WHERE t.id = ?""", (transaction_id,)).fetchone()
    if not row:
        flash("Transaction receipt not found.", "danger")
        return redirect(url_for("transactions"))
    return render_template("receipt.html", tx=row)


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404



# Additional administrator-only tools for the three-portal project.
def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "staff_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("Administrator permission is required.", "danger")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)
    return wrapped

@app.route("/staff")
@admin_required
def staff_list():
    db = get_db()
    columns = {row[1] for row in db.execute("PRAGMA table_info(staff)").fetchall()}
    if "is_active" not in columns:
        db.execute("ALTER TABLE staff ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
        db.commit()
    rows = db.execute("SELECT id, username, role, is_active FROM staff ORDER BY role, username").fetchall()
    return render_template("staff_list.html", title="Staff access management", staff=rows)

@app.route("/staff/new", methods=["POST"])
@admin_required
def staff_new():
    if not valid_csrf():
        flash("Security token expired. Please try again.", "danger")
        return redirect(url_for("staff_list"))
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if len(username) < 3 or len(password) < 8:
        flash("Use a username of 3+ characters and a password of 8+ characters.", "danger")
    else:
        db = get_db()
        cols = {row[1] for row in db.execute("PRAGMA table_info(staff)").fetchall()}
        if "is_active" not in cols:
            db.execute("ALTER TABLE staff ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
        try:
            db.execute("INSERT INTO staff(username,password_hash,role,is_active) VALUES(?,?,?,1)",
                       (username, generate_password_hash(password), "staff"))
            db.commit()
            flash("Staff account created successfully.", "success")
        except sqlite3.IntegrityError:
            flash("That username already exists.", "danger")
    return redirect(url_for("staff_list"))

@app.route("/staff/<int:staff_id>/toggle", methods=["POST"])
@admin_required
def staff_toggle(staff_id):
    if not valid_csrf():
        flash("Security token expired. Please try again.", "danger")
        return redirect(url_for("staff_list"))
    db = get_db()
    cols = {row[1] for row in db.execute("PRAGMA table_info(staff)").fetchall()}
    if "is_active" not in cols:
        db.execute("ALTER TABLE staff ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
    row = db.execute("SELECT username, role, is_active FROM staff WHERE id=?", (staff_id,)).fetchone()
    if not row:
        flash("Staff account not found.", "danger")
    elif row["role"] == "admin":
        flash("Administrator accounts are protected from this action.", "warning")
    else:
        db.execute("UPDATE staff SET is_active=? WHERE id=?", (0 if row["is_active"] else 1, staff_id))
        db.commit()
        flash("Staff access updated.", "success")
    return redirect(url_for("staff_list"))


@app.route("/my-account/loans", methods=["GET", "POST"])
def customer_loans():
    account = session.get("customer_account")
    if not account:
        return redirect(url_for("customer_login"))
    db = get_db()
    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired.", "danger")
            return redirect(url_for("customer_loans"))
        loan_type = request.form.get("loan_type", "Personal")
        amount = amount_to_cents(request.form.get("amount", ""))
        tenure = request.form.get("tenure", type=int)
        purpose = request.form.get("purpose", "").strip()[:250]
        if loan_type not in ("Personal", "Education", "Home", "Vehicle") or amount is None or not tenure or not 3 <= tenure <= 360 or not purpose:
            flash("Please enter valid loan details. Tenure must be 3–360 months.", "danger")
        else:
            db.execute("INSERT INTO loan_applications(account_number,loan_type,principal_cents,annual_rate,tenure_months,purpose,created_at) VALUES(?,?,?,?,?,?,?)", (account,loan_type,amount,10.0,tenure,purpose,datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            db.commit()
            flash("Loan application submitted for administrator review.", "success")
            return redirect(url_for("customer_loans"))
    loans = db.execute("SELECT * FROM loan_applications WHERE account_number=? ORDER BY id DESC", (account,)).fetchall()
    return render_template("loans.html", loans=loans)


@app.route("/admin/loans")
@admin_required
def admin_loans():
    rows = get_db().execute("SELECT l.*, c.full_name FROM loan_applications l JOIN customers c ON c.account_number=l.account_number ORDER BY l.id DESC").fetchall()
    return render_template("admin_loans.html", loans=rows)


@app.route("/admin/loans/<int:loan_id>/review", methods=["POST"])
@admin_required
def review_loan(loan_id):
    if not valid_csrf():
        flash("Security token expired.", "danger")
        return redirect(url_for("admin_loans"))
    status = request.form.get("status")
    if status not in ("APPROVED", "REJECTED"):
        flash("Invalid review action.", "danger")
    else:
        db = get_db()
        db.execute("UPDATE loan_applications SET status=?, reviewed_at=? WHERE id=? AND status='PENDING'", (status,datetime.now().strftime("%Y-%m-%d %H:%M:%S"),loan_id))
        db.commit()
        flash("Loan application " + status.lower() + ".", "success")
    return redirect(url_for("admin_loans"))


@app.route("/my-account/fixed-deposits", methods=["GET", "POST"])
def customer_fixed_deposits():
    account = session.get("customer_account")
    if not account:
        return redirect(url_for("customer_login"))
    db = get_db()
    # Automatically credit matured deposits once, when the customer visits this page.
    due = db.execute("SELECT * FROM fixed_deposits WHERE account_number=? AND status='ACTIVE' AND maturity_date<=?", (account,datetime.now().strftime("%Y-%m-%d"))).fetchall()
    for fd in due:
        customer = db.execute("SELECT balance_cents FROM customers WHERE account_number=?", (account,)).fetchone()
        new_balance = customer["balance_cents"] + fd["maturity_value_cents"]
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute("UPDATE customers SET balance_cents=? WHERE account_number=?", (new_balance,account))
        db.execute("UPDATE fixed_deposits SET status='MATURED' WHERE id=?", (fd["id"],))
        db.execute("INSERT INTO transactions(account_number,staff_username,transaction_type,amount_cents,balance_after_cents,note,created_at) VALUES(?,?,'CREDIT',?,?,?,?)", (account,"FIXED DEPOSIT",fd["maturity_value_cents"],new_balance,f"Fixed deposit #{fd['id']} maturity payout",now))
    if due: db.commit()
    if request.method == "POST":
        if not valid_csrf():
            flash("Security token expired.", "danger")
            return redirect(url_for("customer_fixed_deposits"))
        amount = amount_to_cents(request.form.get("amount", ""))
        tenure = request.form.get("tenure", type=int)
        if amount is None or not tenure or tenure not in (3,6,12,24,36,60) :
            flash("Choose a valid deposit amount and tenure (3, 6, 12, 24, 36 or 60 months).", "danger")
        else:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT balance_cents FROM customers WHERE account_number=?", (account,)).fetchone()
            if amount > current["balance_cents"]:
                db.rollback(); flash("Insufficient balance to create this fixed deposit.", "danger")
            else:
                rate = 6.5
                start_date = datetime.now().date()
                maturity_date = start_date + timedelta(days=round(tenure*30.4375))
                maturity_value = round(amount * (1 + rate/100 * tenure/12))
                db.execute("UPDATE customers SET balance_cents=balance_cents-? WHERE account_number=?", (amount,account))
                balance = current["balance_cents"] - amount
                db.execute("INSERT INTO fixed_deposits(account_number,principal_cents,annual_rate,tenure_months,start_date,maturity_date,maturity_value_cents) VALUES(?,?,?,?,?,?,?)", (account,amount,rate,tenure,start_date.isoformat(),maturity_date.isoformat(),maturity_value))
                db.execute("INSERT INTO transactions(account_number,staff_username,transaction_type,amount_cents,balance_after_cents,note,created_at) VALUES(?,?,'DEBIT',?,?,?,?)", (account,"FIXED DEPOSIT",amount,balance,f"Fixed deposit opened for {tenure} months",datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
                db.commit(); flash("Fixed deposit created successfully.", "success"); return redirect(url_for("customer_fixed_deposits"))
    deposits = db.execute("SELECT * FROM fixed_deposits WHERE account_number=? ORDER BY id DESC", (account,)).fetchall()
    customer = db.execute("SELECT balance_cents FROM customers WHERE account_number=?", (account,)).fetchone()
    return render_template("fixed_deposits.html", deposits=deposits, balance=customer["balance_cents"])


@app.route("/admin/overview")
@admin_required
def admin_overview():
    db = get_db()
    customers = db.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    balances = db.execute("SELECT COALESCE(SUM(balance_cents),0) FROM customers").fetchone()[0]
    transfers = db.execute("SELECT COUNT(*) FROM transfers").fetchone()[0]
    loans = db.execute("SELECT COUNT(*) FROM loan_applications").fetchone()[0]
    pending = db.execute("SELECT COUNT(*) FROM loan_applications WHERE status='PENDING'").fetchone()[0]
    fds = db.execute("SELECT COUNT(*) FROM fixed_deposits WHERE status='ACTIVE'").fetchone()[0]
    recent = db.execute("SELECT created_at,transaction_type,amount_cents,note,account_number FROM transactions ORDER BY id DESC LIMIT 12").fetchall()
    monthly = db.execute("SELECT substr(created_at,1,7) AS month, COUNT(*) AS total FROM transactions GROUP BY month ORDER BY month DESC LIMIT 6").fetchall()
    return render_template("admin_overview.html", customers=customers, balances=balances, transfers=transfers, loans=loans, pending=pending, fds=fds, recent=recent, monthly=list(reversed(monthly)))

@app.route("/reports")
@login_required
def reports():
    db = get_db()
    total = db.execute("SELECT COALESCE(SUM(balance_cents),0) FROM customers").fetchone()[0]
    customers_count = db.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    tx_count = db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    credits = db.execute("SELECT COALESCE(SUM(amount_cents),0) FROM transactions WHERE transaction_type='CREDIT'").fetchone()[0]
    debits = db.execute("SELECT COALESCE(SUM(amount_cents),0) FROM transactions WHERE transaction_type='DEBIT'").fetchone()[0]
    return render_template("reports.html", title="Reports", total=total, customers=customers_count, txcount=tx_count, credits=credits, debits=debits)

@app.route("/audit")
@admin_required
def audit():
    db = get_db()
    db.execute("CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL, action TEXT NOT NULL, details TEXT, created_at TEXT NOT NULL)")
    rows = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200").fetchall()
    return render_template("audit.html", title="Activity log", rows=rows)


if __name__ == "__main__":
    init_db()
    app.run(debug=False)

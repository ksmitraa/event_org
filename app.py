from flask import Flask, render_template, request, redirect, url_for, session
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
import uuid
from datetime import datetime

app = Flask(__name__)
app.secret_key = "super_secret_key"

def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="Subhash@2005",
        database="event_system"
    )

def is_valid_date_yyyy_mm_dd(date_str: str) -> bool:
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except Exception:
        return False

@app.route("/")
def home():
    return redirect(url_for("user_login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        raw_password = request.form.get("password", "")

        if not name or not email or not raw_password:
            return render_template("register.html", error="All fields are required")

        hashed = generate_password_hash(raw_password)

        db = get_db()
        cur = db.cursor()
        try:
            cur.execute(
                "INSERT INTO users (name, email, password) VALUES (%s,%s,%s)",
                (name, email, hashed)
            )
            db.commit()
            return redirect(url_for("user_login"))
        except mysql.connector.Error:
            return render_template("register.html", error="Email already registered")
        finally:
            cur.close()
            db.close()

    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def user_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        db = get_db()
        cur = db.cursor()
        try:
            cur.execute("SELECT id, name, email, password FROM users WHERE email=%s", (email,))
            user = cur.fetchone()
        finally:
            cur.close()
            db.close()

        if user and check_password_hash(user[3], password):
            session.clear()
            session["user_id"] = user[0]
            session["user_name"] = user[1]
            return redirect(url_for("user_dashboard"))

        return render_template("user_login.html", error="Invalid email or password")

    return render_template("user_login.html")

@app.route("/user/dashboard")
def user_dashboard():
    if "user_id" not in session:
        return redirect(url_for("user_login"))

    db = get_db()
    cur = db.cursor()
    try:
        cur.execute("""
            SELECT 
                e.id, e.title, e.description, e.event_date, e.location, e.capacity, e.price, e.status,
                (e.capacity - IFNULL((
                    SELECT SUM(b.qty) FROM bookings b 
                    WHERE b.event_id = e.id AND b.payment_status='paid'
                ), 0)) AS seats_left
            FROM events e
            WHERE e.status='active'
            ORDER BY e.event_date ASC
        """)
        events = cur.fetchall()
    finally:
        cur.close()
        db.close()

    return render_template("user_dashboard.html", events=events, name=session.get("user_name"))

@app.route("/book/<int:event_id>", methods=["POST"])
def book_event(event_id):
    if "user_id" not in session:
        return redirect(url_for("user_login"))

    qty_str = request.form.get("qty", "1").strip()
    try:
        qty = int(qty_str)
    except ValueError:
        return "Invalid quantity"

    if qty <= 0:
        return "Invalid quantity"

    db = get_db()
    cur = db.cursor()

    try:
        cur.execute("""
            SELECT 
                (capacity - IFNULL((
                    SELECT SUM(qty) FROM bookings 
                    WHERE event_id=%s AND payment_status='paid'
                ), 0)) AS seats_left,
                price
            FROM events
            WHERE id=%s AND status='active'
        """, (event_id, event_id))

        row = cur.fetchone()
        if not row:
            return "Event not found or not active"

        seats_left = int(row[0])
        price = float(row[1] or 0.0)

        if qty > seats_left:
            return f"Not enough seats! Seats left: {seats_left}"

        pending_ticket_ids = []
        for i in range(1, qty + 1):
            full_name = request.form.get(f"full_name_{i}", "").strip()
            phone = request.form.get(f"phone_{i}", "").strip()
            id_proof = request.form.get(f"id_proof_{i}", "").strip()

            if not full_name or not phone:
                return f"Missing details for Ticket {i}"

            ticket_id = "TICKET-" + uuid.uuid4().hex[:10].upper()
            pending_ticket_ids.append(ticket_id)

            cur.execute("""
                INSERT INTO bookings
                (user_id, event_id, ticket_id, qty, status, full_name, phone, id_proof, amount, payment_status)
                VALUES (%s,%s,%s,1,'booked',%s,%s,%s,%s,'pending')
            """, (session["user_id"], event_id, ticket_id, full_name, phone, id_proof, price))

        db.commit()

        session["pending_ticket_ids"] = pending_ticket_ids
        session["pending_event_id"] = event_id

        return redirect(url_for("payment_page"))

    finally:
        cur.close()
        db.close()

@app.route("/payment")
def payment_page():
    if "user_id" not in session:
        return redirect(url_for("user_login"))

    ticket_ids = session.get("pending_ticket_ids")
    if not ticket_ids:
        return redirect(url_for("user_dashboard"))

    db = get_db()
    cur = db.cursor()
    try:
        placeholders = ",".join(["%s"] * len(ticket_ids))
        cur.execute(f"""
            SELECT ticket_id, full_name, phone, amount, payment_status
            FROM bookings
            WHERE user_id=%s AND ticket_id IN ({placeholders})
            ORDER BY id ASC
        """, tuple([session["user_id"]] + ticket_ids))

        tickets = cur.fetchall()
        total = sum(float(t[3] or 0) for t in tickets)

    finally:
        cur.close()
        db.close()

    return render_template("payment.html", tickets=tickets, total=total)

@app.route("/payment/confirm", methods=["POST"])
def confirm_payment():
    if "user_id" not in session:
        return redirect(url_for("user_login"))

    ticket_ids = session.get("pending_ticket_ids")
    if not ticket_ids:
        return redirect(url_for("user_dashboard"))

    db = get_db()
    db.autocommit = False 
    cur = db.cursor()

    try:
        placeholders = ",".join(["%s"] * len(ticket_ids))

        cur.execute(f"""
            SELECT event_id, ticket_id
            FROM bookings
            WHERE user_id=%s
              AND payment_status='pending'
              AND ticket_id IN ({placeholders})
            FOR UPDATE
        """, tuple([session["user_id"]] + ticket_ids))

        rows = cur.fetchall()
        if not rows:
            db.rollback()
            return "No pending tickets found."

        event_map = {}
        for event_id, t_id in rows:
            event_map.setdefault(event_id, []).append(t_id)

        for event_id, t_list in event_map.items():
            cur.execute("SELECT capacity FROM events WHERE id=%s FOR UPDATE", (event_id,))
            ev = cur.fetchone()
            if not ev:
                db.rollback()
                return "Event not found."

            capacity = int(ev[0])

            cur.execute("""
                SELECT IFNULL(SUM(qty), 0)
                FROM bookings
                WHERE event_id=%s AND payment_status='paid'
                FOR UPDATE
            """, (event_id,))
            paid_count = int(cur.fetchone()[0])

            seats_left = capacity - paid_count
            want = len(t_list) 

            if want > seats_left:
                db.rollback()
                return f"Payment failed: Only {seats_left} seats left, but you are confirming {want}."

        cur.execute(f"""
            UPDATE bookings
            SET payment_status='paid'
            WHERE user_id=%s
              AND payment_status='pending'
              AND ticket_id IN ({placeholders})
        """, tuple([session["user_id"]] + ticket_ids))

        db.commit()

        session.pop("pending_ticket_ids", None)
        session.pop("pending_event_id", None)

        return redirect(url_for("my_bookings"))

    except Exception as e:
        db.rollback()
        return f"Payment error: {e}"

    finally:
        cur.close()
        db.close()
@app.route("/my-bookings")
def my_bookings():
    if "user_id" not in session:
        return redirect(url_for("user_login"))

    db = get_db()
    cur = db.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT 
                b.ticket_id,
                b.full_name,
                b.phone,
                b.amount,
                b.payment_status,
                b.created_at,
                e.title AS event_title,
                e.event_date,
                e.location
            FROM bookings b
            JOIN events e ON e.id = b.event_id
            WHERE b.user_id=%s
            ORDER BY b.id DESC
        """, (session["user_id"],))

        bookings = cur.fetchall()  
    finally:
        cur.close()
        db.close()

    return render_template("my_bookings.html",
                           bookings=bookings,
                           name=session.get("user_name"))

@app.route("/booking/pay/<ticket_id>", methods=["POST"])
def pay_booking(ticket_id):
    if "user_id" not in session:
        return redirect(url_for("user_login"))

    db = get_db()
    cur = db.cursor()
    try:
        cur.execute("""
            SELECT ticket_id
            FROM bookings
            WHERE user_id=%s AND ticket_id=%s AND payment_status='pending'
        """, (session["user_id"], ticket_id))
        row = cur.fetchone()
        if not row:
            return "Ticket not found or already paid/cancelled"
    finally:
        cur.close()
        db.close()

    
    session["pending_ticket_ids"] = [ticket_id]
    return redirect(url_for("payment_page"))


@app.route("/booking/cancel/<ticket_id>", methods=["POST"])
def cancel_booking(ticket_id):
    if "user_id" not in session:
        return redirect(url_for("user_login"))

    db = get_db()
    cur = db.cursor()
    try:
  
        cur.execute("""
            DELETE FROM bookings
            WHERE user_id=%s AND ticket_id=%s AND payment_status='pending'
        """, (session["user_id"], ticket_id))
        db.commit()
    finally:
        cur.close()
        db.close()

    return redirect(url_for("my_bookings"))

@app.route("/admin/register", methods=["GET", "POST"])
def admin_register():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not password:
            return render_template("admin_register.html", error="All fields are required")

        db = get_db()
        cur = db.cursor()
        try:
            cur.execute(
                "INSERT INTO admins (username, password) VALUES (%s, %s)",
                (username, password)   
            )
            db.commit()
            return redirect(url_for("admin_login"))
        except mysql.connector.Error:
            return render_template("admin_register.html", error="Admin username already exists")
        finally:
            cur.close()
            db.close()

    return render_template("admin_register.html")

@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        db = get_db()
        cur = db.cursor()
        try:
            cur.execute("SELECT id, username, password FROM admins WHERE username=%s", (username,))
            admin = cur.fetchone()
        finally:
            cur.close()
            db.close()

        if admin and admin[2] == password:
            session.clear()
            session["admin_id"] = admin[0]
            session["admin_name"] = admin[1]
            return redirect(url_for("admin_dashboard"))

        return render_template("admin_login.html", error="Invalid admin credentials")

    return render_template("admin_login.html")


@app.route("/admin/dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    db = get_db()
    cur = db.cursor()
    try:
        cur.execute("""
    SELECT 
        e.*,
        IFNULL((
            SELECT COUNT(*) FROM bookings b
            WHERE b.event_id = e.id AND b.payment_status='paid'
        ), 0) AS booked_count
    FROM events e
    WHERE e.admin_id = %s
    ORDER BY e.id DESC
""", (session["admin_id"],))
        events = cur.fetchall()
    finally:
        cur.close()
        db.close()

    return render_template("admin_dashboard.html", events=events, admin=session.get("admin_name"))

@app.route("/admin/bookings")
def admin_bookings():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    db = get_db()
    cur = db.cursor(dictionary=True)
    try:
        cur.execute("""
            SELECT 
                b.ticket_id, b.full_name, b.phone, b.id_proof, b.amount, b.payment_status, b.created_at,
                u.name, u.email,
                e.title, e.event_date, e.location
            FROM bookings b
            JOIN users u ON u.id = b.user_id
            JOIN events e ON e.id = b.event_id
            WHERE b.payment_status='paid'
            ORDER BY b.id DESC
        """)
        bookings = cur.fetchall()
    finally:
        cur.close()
        db.close()

    return render_template("admin_bookings.html", bookings=bookings, admin=session.get("admin_name"))


@app.route("/admin/add", methods=["GET", "POST"])
def add_event():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        event_date = request.form.get("event_date", "").strip()
        location = request.form.get("location", "").strip()
        capacity_str = request.form.get("capacity", "").strip()
        price_str = request.form.get("price", "0").strip()

        if not title or not event_date or not location or not capacity_str:
            return render_template("add_event.html", error="Fill all required fields")

        if not is_valid_date_yyyy_mm_dd(event_date):
            return render_template("add_event.html", error="Invalid date. Use YYYY-MM-DD")

        try:
            capacity = int(capacity_str)
            if capacity <= 0:
                return render_template("add_event.html", error="Capacity must be > 0")
        except ValueError:
            return render_template("add_event.html", error="Capacity must be a number")

        try:
            price = float(price_str)
            if price < 0:
                return render_template("add_event.html", error="Price must be >= 0")
        except ValueError:
            return render_template("add_event.html", error="Price must be a number")

        db = get_db()
        cur = db.cursor()
        try:
            cur.execute(
    """INSERT INTO events
       (title, description, event_date, location, capacity, price, admin_id)
       VALUES (%s,%s,%s,%s,%s,%s,%s)""",
    (title, description, event_date, location, capacity, price, session["admin_id"])
)
            db.commit()
        finally:
            cur.close()
            db.close()

        return redirect(url_for("admin_dashboard"))

    return render_template("add_event.html")


@app.route("/admin/edit/<int:event_id>", methods=["GET", "POST"])
def edit_event(event_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    db = get_db()
    cur = db.cursor(dictionary=True)

    try:
        cur.execute("SELECT * FROM events WHERE id=%s AND admin_id=%s", (event_id, session["admin_id"]))
        event = cur.fetchone()
        if not event:
            return "Event not found"

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            event_date = request.form.get("event_date", "").strip()
            location = request.form.get("location", "").strip()
            capacity_str = request.form.get("capacity", "").strip()
            price_str = request.form.get("price", "0").strip()
            status = request.form.get("status", "active").strip()

            if not title or not location or not capacity_str:
                return render_template("edit_event.html", event=event, error="Title, Location, Capacity are required")

            if not event_date:
                event_date = event["event_date"]
            else:
                if not is_valid_date_yyyy_mm_dd(event_date):
                    return render_template("edit_event.html", event=event, error="Invalid date. Use YYYY-MM-DD")

            try:
                capacity = int(capacity_str)
                if capacity <= 0:
                    return render_template("edit_event.html", event=event, error="Capacity must be > 0")
            except ValueError:
                return render_template("edit_event.html", event=event, error="Capacity must be a number")

            try:
                price = float(price_str)
                if price < 0:
                    return render_template("edit_event.html", event=event, error="Price must be >= 0")
            except ValueError:
                return render_template("edit_event.html", event=event, error="Price must be a number")

            cur.execute("""
                UPDATE events
                SET title=%s, description=%s, event_date=%s, location=%s, capacity=%s, price=%s, status=%s
                WHERE id=%s AND admin_id=%s
            """, (title, description, event_date, location, capacity, price, status, event_id ,session["admin_id"]))

            db.commit()
            return redirect(url_for("admin_dashboard"))

        return render_template("edit_event.html", event=event)

    finally:
        cur.close()
        db.close()


@app.route("/admin/delete/<int:event_id>")
def delete_event(event_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    db = get_db()
    cur = db.cursor()
    try:
        cur.execute("DELETE FROM events WHERE id=%s AND admin_id=%s", (event_id, session["admin_id"]))
        db.commit()
    finally:
        cur.close()
        db.close()

    return redirect(url_for("admin_dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("user_login"))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
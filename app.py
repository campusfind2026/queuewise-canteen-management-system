from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3

app = Flask(__name__)
app.secret_key = "queuewise-demo-key"

DB_NAME = "Quewise.db"


def connect_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def create_table():
    conn = connect_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            ticket TEXT NOT NULL UNIQUE,
            status TEXT DEFAULT 'Waiting'
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            price REAL NOT NULL,
            stock INTEGER NOT NULL DEFAULT 0
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            ticket TEXT NOT NULL,
            total REAL NOT NULL,
            status TEXT DEFAULT 'Waiting',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL
        )
    """)

    count = conn.execute(
        "SELECT COUNT(*) FROM menu_items"
    ).fetchone()[0]

    if count == 0:
        sample_items = [
            ("Veg Sandwich", 40, 20),
            ("Samosa", 15, 15),
            ("Veg Puff", 20, 10),
            ("Lemon Juice", 25, 8),
            ("Idli", 30, 20)
        ]

        conn.executemany(
            "INSERT INTO menu_items (name, price, stock) VALUES (?, ?, ?)",
            sample_items
        )

    conn.commit()
    conn.close()


@app.route("/")
def home():
    conn = connect_db()

    menu_items = conn.execute(
        "SELECT * FROM menu_items ORDER BY id"
    ).fetchall()

    students = conn.execute("""
        SELECT * FROM students
        WHERE status IN ('Waiting', 'Preparing', 'Ready')
        ORDER BY id
    """).fetchall()

    total_waiting = conn.execute("""
        SELECT COUNT(*) FROM students
        WHERE status = 'Waiting'
    """).fetchone()[0]

    conn.close()

    return render_template(
        "index.html",
        menu_items=menu_items,
        students=students,
        total_waiting=total_waiting
    )


@app.route("/place_order", methods=["POST"])
def place_order():
    name = request.form.get("name", "").strip()

    if not name or len(name) > 60:
        flash("Please enter a valid name.")
        return redirect(url_for("home"))

    conn = connect_db()

    try:
        conn.execute("BEGIN IMMEDIATE")

        menu_items = conn.execute(
            "SELECT * FROM menu_items ORDER BY id"
        ).fetchall()

        selected_items = []
        total = 0

        for item in menu_items:
            try:
                quantity = int(request.form.get(
                    f"qty_{item['id']}", "0"
                ))
            except ValueError:
                raise ValueError("Please enter valid quantities.")

            if quantity < 0:
                raise ValueError("Quantity cannot be negative.")

            if quantity > item["stock"]:
                raise ValueError(
                    f"Only {item['stock']} portions of "
                    f"{item['name']} are available."
                )

            if quantity > 0:
                selected_items.append((item, quantity))
                total += item["price"] * quantity

        if not selected_items:
            raise ValueError("Please select at least one food item.")

        last = conn.execute(
            "SELECT MAX(id) FROM students"
        ).fetchone()[0]

        ticket = f"Q{(last or 0) + 1:03d}"

        cursor = conn.execute("""
            INSERT INTO orders (name, ticket, total)
            VALUES (?, ?, ?)
        """, (name, ticket, total))

        order_id = cursor.lastrowid

        conn.execute("""
            INSERT INTO students (name, ticket, status)
            VALUES (?, ?, 'Waiting')
        """, (name, ticket))

        for item, quantity in selected_items:
            conn.execute("""
                UPDATE menu_items
                SET stock = stock - ?
                WHERE id = ? AND stock >= ?
            """, (quantity, item["id"], quantity))

            conn.execute("""
                INSERT INTO order_items
                (order_id, item_name, price, quantity)
                VALUES (?, ?, ?, ?)
            """, (
                order_id,
                item["name"],
                item["price"],
                quantity
            ))

        conn.commit()

        confirmation = {
            "name": name,
            "ticket": ticket,
            "total": total,
            "items": [
                {
                    "name": item["name"],
                    "price": item["price"],
                    "quantity": quantity,
                    "subtotal": item["price"] * quantity
                }
                for item, quantity in selected_items
            ]
        }

        return render_template(
            "index.html",
            menu_items=conn.execute(
                "SELECT * FROM menu_items ORDER BY id"
            ).fetchall(),
            students=conn.execute("""
                SELECT * FROM students
                WHERE status IN ('Waiting', 'Preparing', 'Ready')
                ORDER BY id
            """).fetchall(),
            total_waiting=conn.execute("""
                SELECT COUNT(*) FROM students
                WHERE status = 'Waiting'
            """).fetchone()[0],
            confirmation=confirmation
        )

    except (ValueError, sqlite3.Error) as error:
        conn.rollback()

        if isinstance(error, ValueError):
            flash(str(error))
        else:
            flash("Something went wrong. Please try again.")

        return redirect(url_for("home"))

    finally:
        conn.close()


@app.route("/staff")
def staff():
    conn = connect_db()

    menu_items = conn.execute(
        "SELECT * FROM menu_items ORDER BY id"
    ).fetchall()

    orders = conn.execute("""
        SELECT orders.*, students.id AS student_id
        FROM orders
        JOIN students ON students.ticket = orders.ticket
        ORDER BY orders.id DESC
    """).fetchall()

    order_items = conn.execute("""
        SELECT * FROM order_items
        ORDER BY order_id DESC, id
    """).fetchall()

    conn.close()

    return render_template(
        "staff.html",
        menu_items=menu_items,
        orders=orders,
        order_items=order_items
    )


@app.route("/add_item", methods=["POST"])
def add_item():
    name = request.form.get("name", "").strip()

    try:
        price = float(request.form.get("price", ""))
        stock = int(request.form.get("stock", ""))

        if not name or len(name) > 80:
            raise ValueError

        if price <= 0 or stock < 0:
            raise ValueError

    except ValueError:
        flash("Enter a valid food name, price and stock.")
        return redirect(url_for("staff"))

    conn = connect_db()

    try:
        conn.execute("""
            INSERT INTO menu_items (name, price, stock)
            VALUES (?, ?, ?)
        """, (name, price, stock))

        conn.commit()
        flash(f"{name} added successfully!")

    except sqlite3.IntegrityError:
        conn.rollback()
        flash("This food item already exists.")

    finally:
        conn.close()

    return redirect(url_for("staff"))


@app.route("/update/<int:student_id>/<status>", methods=["POST"])
def update_status(student_id, status):
    allowed_status = ["Waiting", "Preparing", "Ready", "Completed"]

    if status not in allowed_status:
        return redirect(url_for("staff"))

    conn = connect_db()

    student = conn.execute(
        "SELECT ticket FROM students WHERE id = ?",
        (student_id,)
    ).fetchone()

    if student:
        conn.execute(
            "UPDATE students SET status = ? WHERE id = ?",
            (status, student_id)
        )

        conn.execute(
            "UPDATE orders SET status = ? WHERE ticket = ?",
            (status, student["ticket"])
        )

    conn.commit()
    conn.close()

    return redirect(url_for("staff"))


@app.route("/update_stock/<int:item_id>", methods=["POST"])
def update_stock(item_id):
    try:
        stock = int(request.form.get("stock", ""))

        if stock < 0:
            raise ValueError

    except ValueError:
        flash("Enter a valid stock quantity.")
        return redirect(url_for("staff"))

    conn = connect_db()

    conn.execute(
        "UPDATE menu_items SET stock = ? WHERE id = ?",
        (stock, item_id)
    )

    conn.commit()
    conn.close()

    return redirect(url_for("staff"))


if __name__ == "__main__":
    create_table()
    app.run(host="0.0.0.0", port=5000, debug=True)
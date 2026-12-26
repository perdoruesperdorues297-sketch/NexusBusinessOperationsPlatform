from datetime import date, timedelta
from functools import wraps
import csv
import io
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort, make_response, current_app
from werkzeug.security import generate_password_hash, check_password_hash
from .db import get_db
from .auth import current_user, login_required, admin_required, csrf_token, validate_csrf

bp = Blueprint("main", __name__)

@bp.app_context_processor
def inject_globals():
    from datetime import date
    return {"current_user": current_user(), "csrf_token": csrf_token,
            "now_date": date.today().strftime("%d %b %Y").upper(),
            "now_year": date.today().year}

@bp.before_app_request
def ensure_setup():
    if request.endpoint in {"main.setup", "static"}:
        return
    db = get_db()
    count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count == 0:
        return redirect(url_for("main.setup"))

@bp.route("/setup", methods=["GET", "POST"])
def setup():
    db = get_db()
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        validate_csrf()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if not name or not email or len(password) < 10:
            flash("Enter your name and email, and use a password of at least 10 characters.", "error")
        elif password != confirm:
            flash("The passwords do not match.", "error")
        else:
            db.execute("INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?)",
                       (name, email, generate_password_hash(password), "admin"))
            db.commit()
            flash("Administrator account created. You can now sign in.", "success")
            return redirect(url_for("main.login"))
    return render_template("setup.html")

@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        validate_csrf()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['name'].split()[0]}.", "success")
            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("main.dashboard"))
        flash("The email or password was not recognised.", "error")
    return render_template("login.html")

@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    validate_csrf()
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("main.login"))

def log_action(action, entity, entity_id=None, details=None):
    user = current_user()
    get_db().execute(
        "INSERT INTO audit_logs (user_id,action,entity,entity_id,details) VALUES (?,?,?,?,?)",
        (user["id"] if user else None, action, entity, entity_id, details)
    )
    get_db().commit()

@bp.route("/")
@login_required
def dashboard():
    db = get_db()
    today = date.today()
    first_day = today.replace(day=1).isoformat()
    metrics = {
        "revenue": db.execute("""SELECT COALESCE(SUM(p.amount),0) FROM payments p
            WHERE p.payment_date >= ?""", (first_day,)).fetchone()[0],
        "expenses": db.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE expense_date >= ?", (first_day,)).fetchone()[0],
        "open_invoices": db.execute("SELECT COUNT(*) FROM invoices WHERE status IN ('Unpaid','Partially paid')").fetchone()[0],
        "orders": db.execute("SELECT COUNT(*) FROM orders WHERE order_date >= ?", (first_day,)).fetchone()[0],
        "customers": db.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
        "low_stock": db.execute("SELECT COUNT(*) FROM products WHERE stock_quantity <= reorder_level").fetchone()[0],
    }
    recent_orders = db.execute("""SELECT o.id,o.order_date,o.status,c.name customer,
        COALESCE(SUM(oi.quantity*oi.unit_price),0) total
        FROM orders o JOIN customers c ON c.id=o.customer_id
        LEFT JOIN order_items oi ON oi.order_id=o.id
        GROUP BY o.id ORDER BY o.id DESC LIMIT 6""").fetchall()
    low_products = db.execute("""SELECT id,sku,name,stock_quantity,reorder_level FROM products
        WHERE stock_quantity <= reorder_level ORDER BY stock_quantity ASC LIMIT 5""").fetchall()
    monthly = db.execute("""SELECT strftime('%Y-%m', payment_date) month, SUM(amount) total
        FROM payments WHERE payment_date >= date('now','-5 months')
        GROUP BY month ORDER BY month""").fetchall()
    return render_template("dashboard.html", metrics=metrics, recent_orders=recent_orders,
                           low_products=low_products, monthly=monthly)

RESOURCE_FIELDS = {
    "customers": [
        ("name","Customer name","text",True),("company","Company","text",False),
        ("email","Email address","email",False),("phone","Phone","text",False),
        ("address","Address","textarea",False),("notes","Notes","textarea",False)
    ],
    "suppliers": [
        ("name","Supplier name","text",True),("company","Company","text",False),
        ("email","Email address","email",False),("phone","Phone","text",False),
        ("address","Address","textarea",False),("notes","Notes","textarea",False)
    ],
    "products": [
        ("sku","SKU","text",True),("name","Product name","text",True),
        ("category","Category","text",False),("unit_price","Unit price (€)","number",True),
        ("stock_quantity","Stock quantity","number",True),("reorder_level","Reorder level","number",True),
        ("supplier_id","Supplier","supplier",False)
    ],
    "expenses": [
        ("expense_date","Expense date","date",True),("category","Category","text",True),
        ("description","Description","text",True),("amount","Amount (€)","number",True),
        ("supplier_id","Supplier","supplier",False)
    ],
}
RESOURCE_LABELS = {"customers":"Customers","suppliers":"Suppliers","products":"Products","expenses":"Expenses"}

def resource_rows(resource, search=""):
    db = get_db()
    if resource == "products":
        sql = """SELECT p.*,s.name supplier_name FROM products p LEFT JOIN suppliers s ON s.id=p.supplier_id"""
        params = ()
        if search:
            sql += " WHERE p.name LIKE ? OR p.sku LIKE ? OR p.category LIKE ?"
            params = (f"%{search}%",)*3
        return db.execute(sql + " ORDER BY p.name", params).fetchall()
    if resource == "expenses":
        sql = """SELECT e.*,s.name supplier_name FROM expenses e LEFT JOIN suppliers s ON s.id=e.supplier_id"""
        params = ()
        if search:
            sql += " WHERE e.description LIKE ? OR e.category LIKE ?"
            params = (f"%{search}%",)*2
        return db.execute(sql + " ORDER BY e.expense_date DESC,e.id DESC", params).fetchall()
    sql = f"SELECT * FROM {resource}"
    params = ()
    if search:
        sql += " WHERE name LIKE ? OR company LIKE ? OR email LIKE ?"
        params = (f"%{search}%",)*3
    return db.execute(sql + " ORDER BY name", params).fetchall()

@bp.route("/<resource>")
@login_required
def resource_list(resource):
    if resource not in RESOURCE_FIELDS:
        abort(404)
    search = request.args.get("q","").strip()
    rows = resource_rows(resource, search)
    return render_template("resource_list.html", resource=resource, label=RESOURCE_LABELS[resource],
                           rows=rows, search=search, fields=RESOURCE_FIELDS[resource])

@bp.route("/<resource>/new", methods=["GET","POST"])
@login_required
def resource_new(resource):
    if resource not in RESOURCE_FIELDS:
        abort(404)
    db = get_db()
    if request.method == "POST":
        validate_csrf()
        values = {}
        errors = []
        for key,label,kind,required in RESOURCE_FIELDS[resource]:
            value = request.form.get(key,"").strip()
            if required and not value:
                errors.append(f"{label} is required.")
            if kind == "number" and value:
                try:
                    number = float(value) if key in ("unit_price","amount") else int(value)
                    if number < 0 or (key in ("amount",) and number == 0):
                        errors.append(f"{label} must be greater than zero." if key == "amount" else f"{label} cannot be negative.")
                    values[key] = number
                except ValueError:
                    errors.append(f"{label} must be a valid number.")
            elif kind == "supplier":
                values[key] = int(value) if value else None
            else:
                values[key] = value
        if errors:
            for error in errors: flash(error,"error")
        else:
            keys = list(values.keys())
            try:
                cur = db.execute(f"INSERT INTO {resource} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})",
                                 tuple(values[k] for k in keys))
                db.commit()
                log_action("Created", resource, cur.lastrowid, values.get("name") or values.get("description") or "")
                flash(f"{RESOURCE_LABELS[resource][:-1] if resource.endswith('s') else RESOURCE_LABELS[resource]} added.", "success")
                return redirect(url_for("main.resource_list", resource=resource))
            except Exception as exc:
                db.rollback()
                flash("This record could not be saved. Check that unique fields such as SKU are not already in use.", "error")
    suppliers = db.execute("SELECT id,name FROM suppliers ORDER BY name").fetchall()
    return render_template("resource_form.html", resource=resource, label=RESOURCE_LABELS[resource],
                           fields=RESOURCE_FIELDS[resource], suppliers=suppliers, row=None)

@bp.route("/<resource>/<int:item_id>/edit", methods=["GET","POST"])
@login_required
def resource_edit(resource,item_id):
    if resource not in RESOURCE_FIELDS: abort(404)
    db = get_db()
    row = db.execute(f"SELECT * FROM {resource} WHERE id = ?", (item_id,)).fetchone()
    if not row: abort(404)
    if request.method == "POST":
        validate_csrf()
        values, errors = {}, []
        for key,label,kind,required in RESOURCE_FIELDS[resource]:
            value = request.form.get(key,"").strip()
            if required and not value: errors.append(f"{label} is required.")
            if kind == "number" and value:
                try:
                    number = float(value) if key in ("unit_price","amount") else int(value)
                    if number < 0 or (key == "amount" and number == 0): errors.append(f"Invalid {label.lower()}.")
                    values[key] = number
                except ValueError: errors.append(f"{label} must be a valid number.")
            elif kind == "supplier": values[key] = int(value) if value else None
            else: values[key] = value
        if errors:
            for error in errors: flash(error,"error")
        else:
            keys=list(values)
            try:
                db.execute(f"UPDATE {resource} SET {','.join(k+'=?' for k in keys)} WHERE id=?", (*[values[k] for k in keys],item_id))
                db.commit()
                log_action("Updated",resource,item_id,values.get("name") or values.get("description") or "")
                flash("Changes saved.","success")
                return redirect(url_for("main.resource_list",resource=resource))
            except Exception:
                db.rollback()
                flash("Changes could not be saved. Check for duplicate values.","error")
    suppliers=db.execute("SELECT id,name FROM suppliers ORDER BY name").fetchall()
    return render_template("resource_form.html",resource=resource,label=RESOURCE_LABELS[resource],
                           fields=RESOURCE_FIELDS[resource],suppliers=suppliers,row=row)

@bp.route("/<resource>/<int:item_id>/delete",methods=["POST"])
@login_required
def resource_delete(resource,item_id):
    if resource not in RESOURCE_FIELDS: abort(404)
    validate_csrf()
    db=get_db()
    row=db.execute(f"SELECT * FROM {resource} WHERE id=?",(item_id,)).fetchone()
    if not row: abort(404)
    try:
        db.execute(f"DELETE FROM {resource} WHERE id=?",(item_id,))
        db.commit()
        log_action("Deleted",resource,item_id,row["name"] if "name" in row.keys() else row["description"])
        flash("Record deleted.","success")
    except Exception:
        db.rollback()
        flash("This record is linked to other business records and cannot be deleted.","error")
    return redirect(url_for("main.resource_list",resource=resource))

@bp.route("/orders")
@login_required
def orders():
    rows=get_db().execute("""SELECT o.*,c.name customer,
        COALESCE(SUM(oi.quantity*oi.unit_price),0) total
        FROM orders o JOIN customers c ON c.id=o.customer_id
        LEFT JOIN order_items oi ON oi.order_id=o.id GROUP BY o.id ORDER BY o.id DESC""").fetchall()
    return render_template("orders.html",rows=rows)

@bp.route("/orders/new",methods=["GET","POST"])
@login_required
def order_new():
    db=get_db()
    customers=db.execute("SELECT id,name FROM customers ORDER BY name").fetchall()
    products=db.execute("SELECT id,sku,name,unit_price,stock_quantity FROM products ORDER BY name").fetchall()
    if request.method=="POST":
        validate_csrf()
        customer_id=request.form.get("customer_id",type=int)
        product_id=request.form.get("product_id",type=int)
        quantity=request.form.get("quantity",type=int)
        order_date=request.form.get("order_date","").strip()
        notes=request.form.get("notes","").strip()
        product=db.execute("SELECT * FROM products WHERE id=?",(product_id,)).fetchone()
        customer=db.execute("SELECT id FROM customers WHERE id=?",(customer_id,)).fetchone()
        if not customer or not product or not order_date or not quantity or quantity<1:
            flash("Choose a customer and product, enter a date and a quantity greater than zero.","error")
        elif quantity>product["stock_quantity"]:
            flash(f"Only {product['stock_quantity']} units are currently in stock.","error")
        else:
            try:
                cur=db.execute("INSERT INTO orders (customer_id,order_date,notes) VALUES (?,?,?)",(customer_id,order_date,notes))
                order_id=cur.lastrowid
                db.execute("INSERT INTO order_items (order_id,product_id,quantity,unit_price) VALUES (?,?,?,?)",
                           (order_id,product_id,quantity,product["unit_price"]))
                db.execute("UPDATE products SET stock_quantity=stock_quantity-? WHERE id=?",(quantity,product_id))
                total=quantity*product["unit_price"]
                invoice_no=f"INV-{date.today().year}-{order_id:04d}"
                db.execute("INSERT INTO invoices (order_id,invoice_number,issue_date,due_date,total) VALUES (?,?,?,?,?)",
                           (order_id,invoice_no,order_date,(date.fromisoformat(order_date)+timedelta(days=30)).isoformat(),total))
                db.commit()
                log_action("Created","order",order_id,f"Order {order_id}, total €{total:.2f}")
                flash(f"Order #{order_id} and invoice {invoice_no} created. Stock was updated.","success")
                return redirect(url_for("main.orders"))
            except Exception:
                db.rollback()
                flash("The order could not be created. Check the selected details and try again.","error")
    return render_template("order_form.html",customers=customers,products=products,today=date.today().isoformat())

@bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    db=get_db()
    order=db.execute("""SELECT o.*,c.name customer,c.email customer_email FROM orders o
        JOIN customers c ON c.id=o.customer_id WHERE o.id=?""",(order_id,)).fetchone()
    if not order: abort(404)
    items=db.execute("""SELECT oi.*,p.name product,p.sku FROM order_items oi JOIN products p ON p.id=oi.product_id
        WHERE oi.order_id=?""",(order_id,)).fetchall()
    invoice=db.execute("SELECT * FROM invoices WHERE order_id=?",(order_id,)).fetchone()
    paid=db.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=?",(invoice["id"],)).fetchone()[0] if invoice else 0
    return render_template("order_detail.html",order=order,items=items,invoice=invoice,paid=paid,total=sum(item["quantity"]*item["unit_price"] for item in items))

@bp.route("/orders/<int:order_id>/status",methods=["POST"])
@login_required
def order_status(order_id):
    validate_csrf()
    status=request.form.get("status","")
    if status not in ("Pending","Processing","Completed","Cancelled"): abort(400)
    db=get_db()
    order=db.execute("SELECT id,status FROM orders WHERE id=?",(order_id,)).fetchone()
    if not order: abort(404)
    if order["status"] == "Cancelled" and status != "Cancelled":
        flash("A cancelled order cannot be reopened in this version of Nexus.", "warning")
        return redirect(url_for("main.order_detail", order_id=order_id))
    if status == "Cancelled" and order["status"] != "Cancelled":
        items = db.execute("SELECT product_id, quantity FROM order_items WHERE order_id=?", (order_id,)).fetchall()
        for item in items:
            db.execute("UPDATE products SET stock_quantity=stock_quantity+? WHERE id=?",
                       (item["quantity"], item["product_id"]))
    db.execute("UPDATE orders SET status=? WHERE id=?",(status,order_id))
    db.commit()
    log_action("Updated status","order",order_id,status)
    flash("Order status updated.","success")
    return redirect(url_for("main.order_detail",order_id=order_id))

@bp.route("/invoices")
@login_required
def invoices():
    rows=get_db().execute("""SELECT i.*,c.name customer,COALESCE(SUM(p.amount),0) paid
        FROM invoices i JOIN orders o ON o.id=i.order_id JOIN customers c ON c.id=o.customer_id
        LEFT JOIN payments p ON p.invoice_id=i.id GROUP BY i.id ORDER BY i.id DESC""").fetchall()
    return render_template("invoices.html",rows=rows)

@bp.route("/invoices/<int:invoice_id>/payment",methods=["POST"])
@login_required
def invoice_payment(invoice_id):
    validate_csrf()
    db=get_db()
    invoice=db.execute("SELECT * FROM invoices WHERE id=?",(invoice_id,)).fetchone()
    if not invoice: abort(404)
    amount=request.form.get("amount",type=float)
    payment_date=request.form.get("payment_date","").strip()
    method=request.form.get("method","Bank transfer").strip()
    reference=request.form.get("reference","").strip()
    paid=db.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE invoice_id=?",(invoice_id,)).fetchone()[0]
    if not amount or amount<=0 or not payment_date or amount>invoice["total"]-paid+0.001:
        flash("Enter a valid payment amount that does not exceed the remaining balance.","error")
    else:
        db.execute("INSERT INTO payments (invoice_id,payment_date,amount,method,reference) VALUES (?,?,?,?,?)",
                   (invoice_id,payment_date,amount,method,reference))
        new_paid=paid+amount
        status="Paid" if new_paid >= invoice["total"]-0.001 else "Partially paid"
        db.execute("UPDATE invoices SET status=? WHERE id=?",(status,invoice_id))
        db.commit()
        log_action("Recorded payment","invoice",invoice_id,f"€{amount:.2f} via {method}")
        flash("Payment recorded.","success")
    return redirect(url_for("main.invoices"))

@bp.route("/reports")
@login_required
def reports():
    db=get_db()
    rows=db.execute("""SELECT strftime('%Y-%m',o.order_date) month,
        COUNT(DISTINCT o.id) orders,COALESCE(SUM(oi.quantity*oi.unit_price),0) sales
        FROM orders o LEFT JOIN order_items oi ON oi.order_id=o.id
        WHERE o.status!='Cancelled' GROUP BY month ORDER BY month DESC LIMIT 12""").fetchall()
    category=db.execute("""SELECT COALESCE(p.category,'Uncategorised') category,
        SUM(oi.quantity*oi.unit_price) total FROM order_items oi
        JOIN products p ON p.id=oi.product_id GROUP BY p.category ORDER BY total DESC""").fetchall()
    totals=db.execute("""SELECT
        (SELECT COALESCE(SUM(oi.quantity*oi.unit_price),0) FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.status!='Cancelled') sales,
        (SELECT COALESCE(SUM(amount),0) FROM expenses) expenses,
        (SELECT COALESCE(SUM(amount),0) FROM payments) collected""").fetchone()
    return render_template("reports.html",monthly=rows,category=category,totals=totals)

@bp.route("/reports/orders.csv")
@login_required
def export_orders():
    rows=get_db().execute("""SELECT o.id,o.order_date,c.name customer,o.status,
        COALESCE(SUM(oi.quantity*oi.unit_price),0) total FROM orders o
        JOIN customers c ON c.id=o.customer_id LEFT JOIN order_items oi ON oi.order_id=o.id
        GROUP BY o.id ORDER BY o.order_date DESC""").fetchall()
    output=io.StringIO()
    writer=csv.writer(output)
    writer.writerow(["Order ID","Date","Customer","Status","Total EUR"])
    for row in rows: writer.writerow([row["id"],row["order_date"],row["customer"],row["status"],f'{row["total"]:.2f}'])
    response=make_response("\ufeff"+output.getvalue())
    response.headers["Content-Type"]="text/csv; charset=utf-8"
    response.headers["Content-Disposition"]="attachment; filename=nexus-orders.csv"
    return response

@bp.route("/team",methods=["GET","POST"])
@admin_required
def team():
    db=get_db()
    if request.method=="POST":
        validate_csrf()
        name=request.form.get("name","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        role=request.form.get("role","staff")
        if not name or not email or len(password)<10 or role not in ("admin","staff"):
            flash("Complete all fields. Passwords must contain at least 10 characters.","error")
        else:
            try:
                db.execute("INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?)",
                           (name,email,generate_password_hash(password),role))
                db.commit()
                log_action("Added user","user",None,email)
                flash("Team member added.","success")
            except Exception:
                db.rollback()
                flash("That email address is already in use.","error")
        return redirect(url_for("main.team"))
    users=db.execute("SELECT id,name,email,role,created_at FROM users ORDER BY name").fetchall()
    return render_template("team.html",users=users)

@bp.route("/activity")
@login_required
def activity():
    rows=get_db().execute("""SELECT a.*,u.name user_name FROM audit_logs a
        LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 100""").fetchall()
    return render_template("activity.html",rows=rows)

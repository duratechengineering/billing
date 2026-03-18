from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from sqlalchemy import func

app = Flask(__name__)
app.secret_key = "secret123"

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ------------------ MODELS ------------------

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100))
    email = db.Column(db.String(100))
    password = db.Column(db.String(100))


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    price = db.Column(db.Float)
    stock = db.Column(db.Integer)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))


class Invoice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))


class InvoiceItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey('invoice.id'))
    product_id = db.Column(db.Integer)
    quantity = db.Column(db.Integer)
    price = db.Column(db.Float)
    total = db.Column(db.Float)

# ------------------ AUTH ------------------

@app.route("/signup", methods=["GET","POST"])
def signup():
    if request.method == "POST":
        user = User(
            username=request.form["username"],
            email=request.form["email"],
            password=request.form["password"]
        )
        db.session.add(user)
        db.session.commit()
        return redirect("/login")

    return render_template("signup.html")


@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(
            email=request.form["email"],
            password=request.form["password"]
        ).first()

        if user:
            session["user_id"] = user.id
            session["username"] = user.username
            return redirect("/")
        return "Invalid Login"

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")

# ------------------ HOME ------------------

@app.route("/")
def index():
    if "user_id" not in session:
        return redirect("/login")

    products = Product.query.filter_by(user_id=session["user_id"]).all()
    return render_template("index.html", products=products)

# ------------------ PRODUCT ------------------

@app.route("/add_product", methods=["POST"])
def add_product():
    if "user_id" not in session:
        return redirect("/login")

    product = Product(
        name=request.form["name"],
        price=float(request.form["price"]),
        stock=int(request.form["stock"]),
        user_id=session["user_id"]
    )
    db.session.add(product)
    db.session.commit()
    return redirect("/")
    
# ------------------ edit invoice ------------------

@app.route("/edit_invoice/<int:id>", methods=["GET", "POST"])
def edit_invoice(id):

    if "user_id" not in session:
        return redirect("/login")

    invoice = Invoice.query.get_or_404(id)
    items = InvoiceItem.query.filter_by(invoice_id=id).all()
    products = Product.query.filter_by(user_id=session["user_id"]).all()

    if request.method == "POST":

        # restore old stock
        for item in items:
            product = Product.query.get(item.product_id)
            product.stock += item.quantity
            db.session.delete(item)

        product_ids = request.form.getlist("product_id[]")
        quantities = request.form.getlist("quantity[]")

        for i in range(len(product_ids)):
            product = Product.query.get(int(product_ids[i]))
            qty = int(quantities[i])

            if product.stock < qty:
                return f"Not enough stock for {product.name}"

            total = product.price * qty
            product.stock -= qty

            new_item = InvoiceItem(
                invoice_id=id,
                product_id=product.id,
                quantity=qty,
                price=product.price,
                total=total
            )

            db.session.add(new_item)

        db.session.commit()
        return redirect("/invoices")

    return render_template("edit_invoice.html",
                           invoice=invoice,
                           items=items,
                           products=products)
# ------------------ GENERATE INVOICE ------------------

@app.route("/generate_invoice", methods=["GET","POST"])
def generate_invoice():

    if "user_id" not in session:
        return redirect("/login")

    products = Product.query.filter_by(user_id=session["user_id"]).all()

    if request.method == "POST":

        product_ids = request.form.getlist("product_id[]")
        quantities = request.form.getlist("quantity[]")

        invoice = Invoice(user_id=session["user_id"])
        db.session.add(invoice)
        db.session.commit()

        for i in range(len(product_ids)):

            product = Product.query.get(int(product_ids[i]))
            qty = int(quantities[i])

            if qty <= 0:
                continue

            if product.stock == 0:
                return f"{product.name} is Out of Stock ❌"

            if product.stock < qty:
                return f"Only {product.stock} left for {product.name}"

            total = product.price * qty
            product.stock -= qty

            item = InvoiceItem(
                invoice_id=invoice.id,
                product_id=product.id,
                quantity=qty,
                price=product.price,
                total=total
            )

            db.session.add(item)

        db.session.commit()
        return redirect("/invoices")

    return render_template("invoice.html", products=products)

# ------------------ VIEW INVOICES ------------------

@app.route("/invoices")
def invoices():

    if "user_id" not in session:
        return redirect("/login")

    invoices = Invoice.query.filter_by(user_id=session["user_id"]).all()

    invoice_data = []

    for inv in invoices:

        items_db = InvoiceItem.query.filter_by(invoice_id=inv.id).all()

        product_list = []   # 🔥 renamed (important)
        total = 0

        for item in items_db:
            product = Product.query.get(item.product_id)

            product_list.append({
                "name": product.name,
                "qty": item.quantity,
                "price": item.price,
                "total": item.total
            })

            total += item.total

        invoice_data.append({
            "id": inv.id,
            "date": inv.date,
            "products": product_list,   # 🔥 fixed key name
            "total": total
        })

    return render_template("invoices.html", invoice_data=invoice_data)

# ------------------ PRINT ------------------

@app.route("/invoice/<int:id>")
def invoice_print(id):

    invoice = Invoice.query.get_or_404(id)
    items_db = InvoiceItem.query.filter_by(invoice_id=id).all()

    items = []
    total = 0

    for item in items_db:
        product = Product.query.get(item.product_id)

        items.append({
            "name": product.name,
            "quantity": item.quantity,
            "price": item.price,
            "total": item.total
        })

        total += item.total

    return render_template("invoice_print.html",
                           invoice=invoice,
                           items=items,
                           total=total)

# ------------------ DELETE ------------------

@app.route("/delete_invoice/<int:id>")
def delete_invoice(id):

    invoice = Invoice.query.get_or_404(id)
    items = InvoiceItem.query.filter_by(invoice_id=id).all()

    for item in items:
        product = Product.query.get(item.product_id)
        product.stock += item.quantity
        db.session.delete(item)

    db.session.delete(invoice)
    db.session.commit()

    return redirect("/invoices")

# ------------------ DASHBOARD ------------------

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]

    today = datetime.utcnow().date()
    month = datetime.utcnow().month

    invoices_today = Invoice.query.filter(
        func.date(Invoice.date) == today,
        Invoice.user_id == user_id
    ).all()

    daily_sales = sum(
        item.total
        for inv in invoices_today
        for item in InvoiceItem.query.filter_by(invoice_id=inv.id)
    )

    invoices_month = Invoice.query.filter(
        func.extract('month', Invoice.date) == month,
        Invoice.user_id == user_id
    ).all()

    monthly_sales = sum(
        item.total
        for inv in invoices_month
        for item in InvoiceItem.query.filter_by(invoice_id=inv.id)
    )

    return render_template("dashboard.html",
                           daily_sales=daily_sales,
                           monthly_sales=monthly_sales)

# ------------------ MAIN ------------------

if __name__ == "__main__":
    with app.app_context():
        db.create_all()

    app.run(debug=True)
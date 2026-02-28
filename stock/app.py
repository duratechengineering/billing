from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.secret_key = "secret123"

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ------------------ DATABASE MODELS ------------------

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


# ------------------ SIGNUP ------------------

@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]

        new_user = User(username=username, email=email, password=password)
        db.session.add(new_user)
        db.session.commit()

        return redirect("/login")

    return render_template("signup.html")


# ------------------ LOGIN ------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        user = User.query.filter_by(email=email, password=password).first()

        if user:
            session["user_id"] = user.id
            session["username"] = user.username
            return redirect("/")
        else:
            return "Invalid Login"

    return render_template("login.html")


# ------------------ LOGOUT ------------------

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    session.pop("username", None)
    return redirect("/login")


# ------------------ HOME ------------------

@app.route('/')
def index():
    if "user_id" not in session:
        return redirect("/login")

    products = Product.query.filter_by(
        user_id=session["user_id"]
    ).all()

    return render_template('index.html', products=products)


# ------------------ ADD PRODUCT ------------------

@app.route('/add_product', methods=['POST'])
def add_product():
    if "user_id" not in session:
        return redirect("/login")

    name = request.form['name']
    price = float(request.form['price'])
    stock = int(request.form['stock'])

    new_product = Product(
        name=name,
        price=price,
        stock=stock,
        user_id=session["user_id"]
    )

    db.session.add(new_product)
    db.session.commit()

    return redirect('/')


# ------------------ GENERATE INVOICE ------------------

@app.route('/generate_invoice', methods=['GET', 'POST'])
def generate_invoice():

    if "user_id" not in session:
        return redirect("/login")

    products = Product.query.filter_by(
        user_id=session["user_id"]
    ).all()

    if request.method == 'POST':

        product_ids = request.form.getlist('product_id')
        quantities = request.form.getlist('quantity')

        new_invoice = Invoice(user_id=session["user_id"])
        db.session.add(new_invoice)
        db.session.commit()

        for i in range(len(product_ids)):
            product = Product.query.get(int(product_ids[i]))
            qty = int(quantities[i])

            if qty <= 0:
                continue

            if product.stock < qty:
                return f"Not enough stock for {product.name}"

            total = product.price * qty
            product.stock -= qty

            item = InvoiceItem(
                invoice_id=new_invoice.id,
                product_id=product.id,
                quantity=qty,
                price=product.price,
                total=total
            )

            db.session.add(item)

        db.session.commit()
        return redirect('/invoices')

    return render_template('invoice.html', products=products)


# ------------------ VIEW INVOICES ------------------

@app.route('/invoices')
def invoices():

    if "user_id" not in session:
        return redirect("/login")

    all_invoices = Invoice.query.filter_by(
        user_id=session["user_id"]
    ).order_by(Invoice.id.desc()).all()

    invoice_data = []

    for invoice in all_invoices:
        items = InvoiceItem.query.filter_by(invoice_id=invoice.id).all()

        total_amount = 0
        product_list = []

        for item in items:
            product = Product.query.get(item.product_id)
            total_amount += item.total

            product_list.append({
                "name": product.name,
                "quantity": item.quantity,
                "price": item.price,
                "item_total": item.total
            })

        invoice_data.append({
            "id": invoice.id,
            "date": invoice.date.strftime("%d-%m-%Y %H:%M"),
            "products": product_list,
            "total": total_amount
        })

    return render_template("invoices.html", invoice_data=invoice_data)


# ------------------ PRINT SINGLE INVOICE ------------------

@app.route("/invoice/<int:id>")
def invoice_print(id):

    if "user_id" not in session:
        return redirect("/login")

    invoice = Invoice.query.get_or_404(id)

    # Security check
    if invoice.user_id != session["user_id"]:
        return "Unauthorized Access"

    items_db = InvoiceItem.query.filter_by(invoice_id=id).all()

    items = []
    total = 0

    for item in items_db:
        product = Product.query.get(item.product_id)
        total += item.total

        items.append({
            "name": product.name,
            "quantity": item.quantity,
            "price": item.price,
            "total": item.total
        })

    return render_template(
        "invoice_print.html",
        invoice=invoice,
        items=items,
        total=total
    )


# ------------------ DELETE INVOICE ------------------

@app.route('/delete_invoice/<int:id>')
def delete_invoice(id):

    if "user_id" not in session:
        return redirect("/login")

    invoice = Invoice.query.get_or_404(id)

    # Security check
    if invoice.user_id != session["user_id"]:
        return "Unauthorized Access"

    items = InvoiceItem.query.filter_by(invoice_id=id).all()

    for item in items:
        product = Product.query.get(item.product_id)
        product.stock += item.quantity
        db.session.delete(item)

    db.session.delete(invoice)
    db.session.commit()

    return redirect('/invoices')


# ------------------ MAIN ------------------

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)

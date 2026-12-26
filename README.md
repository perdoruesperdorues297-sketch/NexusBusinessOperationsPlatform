# Nexus Business Operations & Intelligence Platform

Nexus is a small business operations application built with Python, Flask and SQLite. It brings together customer records, suppliers, products, sales orders, invoices, payments, expenses and basic management reporting in one local workspace.

The project is designed as a practical portfolio application. It demonstrates how a business process can be represented in a relational database and supported by a web interface. It is intentionally kept readable: the database schema is explicit, the main routes are grouped by workflow, and the templates are ordinary Jinja/HTML.

## Main features

- Dashboard with monthly collections, expenses, open invoices, orders and low-stock indicators.
- Customer and supplier records with search, create, edit and delete actions.
- Product catalogue with SKU uniqueness, prices, stock quantity and reorder level.
- Sales order creation with stock validation and automatic stock deduction.
- Cancelling an order returns its reserved quantities to inventory; cancelled orders cannot be reopened in this version.
- Automatic invoice creation for each sales order, with a 30-day due date.
- Payment recording with balance validation and automatic invoice status updates.
- Expense register with supplier association.
- Monthly sales and product-category summaries.
- CSV export for sales orders.
- Administrator and staff accounts.
- CSRF protection on forms, password hashing, parameterized SQL and an activity log.

## Technology

- Python 3
- Flask
- SQLite
- HTML and Jinja templates
- CSS and a small amount of vanilla JavaScript

## Requirements

- Python 3.10 or newer
- pip

## Run locally on Windows

Open PowerShell in the project folder.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

Open `http://127.0.0.1:5000/setup` in your browser. The first screen asks you to create the administrator account. After setup, sign in using the email and password you chose.

If PowerShell blocks activation for the current terminal session, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

## First-use workflow

1. Create the administrator account.
2. Add at least one customer.
3. Add a supplier if you need to associate products or expenses with one.
4. Add products and enter their current stock quantities.
5. Create a sales order. Nexus checks available stock, deducts the quantity and creates an invoice.
6. Open Invoices to record payments and monitor remaining balances.
7. Add expenses and review Reports.

## Database

The SQLite database is created automatically at `instance/nexus.sqlite3` on first run. It is intentionally excluded from Git by `.gitignore`; each user creates their own local database.

To reset the local demo data, stop the application and delete `instance/nexus.sqlite3`. The next run will create a fresh database and show the first-time setup screen. This permanently deletes the records in that local database.

## Project structure

```text
NexusBusinessOperationsPlatform/
├── nexus/
│   ├── __init__.py
│   ├── auth.py
│   ├── db.py
│   ├── routes.py
│   ├── static/
│   │   └── style.css
│   └── templates/
│       ├── activity.html
│       ├── base.html
│       ├── dashboard.html
│       ├── invoices.html
│       ├── login.html
│       ├── order_detail.html
│       ├── order_form.html
│       ├── orders.html
│       ├── reports.html
│       ├── resource_form.html
│       ├── resource_list.html
│       ├── setup.html
│       └── team.html
├── instance/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
└── run.py
```

## Notes and limitations

This is a local portfolio application, not a production-ready accounting or ERP system. Before exposing it to the public internet, configure a strong secret key, use HTTPS, add deployment-specific security settings, use a production WSGI server, back up the database and conduct a security review. It does not calculate tax, handle refunds or returns, or integrate with banks or payment providers. The reporting figures are operational summaries and are not statutory financial statements.

The application starts with an empty workspace so that the person evaluating it can create their own records and follow the workflows.

from flask import Flask, render_template, request, redirect, url_for, session, flash, Response
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection, init_db
from datetime import datetime
import calendar
import sqlite3
import csv
import io

app = Flask(__name__)
app.secret_key = 'super_secret_key_change_later'

init_db()

@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        hashed_pw = generate_password_hash(password)

        conn = get_db_connection()
        try:
            conn.execute(
                'INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)',
                (name, email, hashed_pw)
            )
            conn.commit()
            print(f"NEW USER: {name} ({email})", flush=True)
            flash('Account ban gaya! Ab login karein.')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Yeh email pehle se registered hai.')
        finally:
            conn.close()

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            print(f"LOGIN: {user['name']} ({user['email']})", flush=True)
            return redirect(url_for('dashboard'))
        else:
            flash('Galat email ya password!')

    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_db_connection()

    transactions = conn.execute(
        'SELECT * FROM transactions WHERE user_id = ? ORDER BY date DESC, id DESC',
        (user_id,)
    ).fetchall()

    # Category-wise expense chart data (SQL GROUP BY)
    category_data = conn.execute('''
        SELECT category, SUM(amount) as total
        FROM transactions
        WHERE user_id = ? AND type = 'expense'
        GROUP BY category
    ''', (user_id,)).fetchall()

    conn.close()

    total_income = sum(t['amount'] for t in transactions if t['type'] == 'income')
    total_expense = sum(t['amount'] for t in transactions if t['type'] == 'expense')
    balance = total_income - total_expense

    chart_labels = [row['category'] for row in category_data]
    chart_values = [row['total'] for row in category_data]

    # Current month ki daily limit aur aaj ka kharcha calculate karna
    now = datetime.now()
    current_month = now.strftime('%Y-%m')
    today_str = now.strftime('%Y-%m-%d')
    days_in_month = calendar.monthrange(now.year, now.month)[1]

    monthly_income = sum(
        t['amount'] for t in transactions
        if t['type'] == 'income' and str(t['date']).startswith(current_month)
    )
    daily_limit = round(monthly_income / days_in_month, 2) if monthly_income > 0 else 0

    today_expense = sum(
        t['amount'] for t in transactions
        if t['type'] == 'expense' and str(t['date']) == today_str
    )

    return render_template(
        'dashboard.html',
        name=session['user_name'],
        transactions=transactions,
        total_income=total_income,
        total_expense=total_expense,
        balance=balance,
        chart_labels=chart_labels,
        chart_values=chart_values,
        daily_limit=daily_limit,
        today_expense=today_expense
    )

@app.route('/add', methods=['POST'])
def add_transaction():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    t_type = request.form['type']
    category = request.form['category']
    amount = float(request.form['amount'])
    date = request.form['date']
    note = request.form['note']

    conn = get_db_connection()
    conn.execute(
        'INSERT INTO transactions (user_id, type, category, amount, date, note) VALUES (?, ?, ?, ?, ?, ?)',
        (session['user_id'], t_type, category, amount, date, note)
    )
    conn.commit()
    conn.close()
    return redirect(url_for('dashboard'))

@app.route('/delete/<int:id>')
def delete_transaction(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db_connection()
    conn.execute(
        'DELETE FROM transactions WHERE id = ? AND user_id = ?',
        (id, session['user_id'])
    )
    conn.commit()
    conn.close()
    return redirect(url_for('dashboard'))

@app.route('/export')
def export_csv():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db_connection()
    transactions = conn.execute(
        'SELECT date, type, category, amount, note FROM transactions WHERE user_id = ? ORDER BY date DESC',
        (session['user_id'],)
    ).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Date', 'Type', 'Category', 'Amount', 'Note'])

    for t in transactions:
        writer.writerow([t['date'], t['type'], t['category'], t['amount'], t['note']])

    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=transactions.csv'}
    )

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

if __name__ == '__main__':
    app.run(debug=True)
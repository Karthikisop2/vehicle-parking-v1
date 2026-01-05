from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, json
import sqlite3
from datetime import datetime
from flask_bootstrap import Bootstrap
import json
from datetime import datetime, timedelta
import random
import logging

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('app.log'),  
        logging.StreamHandler()  
    ]
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = 'p`u_9TV6J9+$g4c'
Bootstrap(app)
app.jinja_env.filters['round'] = lambda x, d=0: round(float(x), d)


def init_db():
    with sqlite3.connect('parking.db', timeout=10) as conn:
        conn.execute('PRAGMA foreign_keys = ON')
        c = conn.cursor()

        c.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            email TEXT,
            full_name TEXT
        )''')

        c.execute('''CREATE TABLE IF NOT EXISTS parking_lots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prime_location_name TEXT NOT NULL,
            price REAL NOT NULL,
            address TEXT NOT NULL,
            pin_code TEXT NOT NULL,
            maximum_number_of_spots INTEGER NOT NULL
        )''')

        c.execute('''CREATE TABLE IF NOT EXISTS parking_spots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lot_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (lot_id) REFERENCES parking_lots(id)
        )''')

        c.execute('''CREATE TABLE IF NOT EXISTS reservations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            spot_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            parking_timestamp TEXT NOT NULL,
            leaving_timestamp TEXT,
            parking_cost REAL,
            FOREIGN KEY (spot_id) REFERENCES parking_spots(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )''')

        c.execute("PRAGMA table_info(users)")
        columns = [col[1] for col in c.fetchall()]  

        if 'email' not in columns:
            c.execute("ALTER TABLE users ADD COLUMN email TEXT")
        if 'full_name' not in columns:
            c.execute("ALTER TABLE users ADD COLUMN full_name TEXT")

        c.execute("""
            INSERT OR IGNORE INTO users (username, password, role) VALUES (?, ?, ?)
        """, ('admin', 'admin123', 'admin'))

        conn.commit()

def get_db():
    conn = sqlite3.connect('parking.db', timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn

@app.route('/')
def index():
    logger.info("Accessing index page")
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    logger.info(f"Login attempt - Method: {request.method}")
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        logger.debug(f"Login attempt for username: {username}")
        try:
            with get_db() as conn:
                c = conn.cursor()
                c.execute("SELECT * FROM users WHERE username = ? AND password = ?", (username, password))
                user = c.fetchone()
                if user:
                    session['user_id'] = user['id']
                    session['role'] = user['role']
                    session['username'] = user['username']
                    logger.info(f"Successful login for user: {username}, role: {user['role']}")
                    if user['role'] == 'admin':
                        return redirect(url_for('admin_dashboard'))
                    return redirect(url_for('user_dashboard'))
                logger.warning(f"Failed login attempt for username: {username} - Invalid credentials")
                flash('Invalid credentials', 'error')
        except sqlite3.Error as e:
            logger.error(f"Database error during login for username {username}: {str(e)}")
            flash('Database error occurred', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    logger.info(f"Register attempt - Method: {request.method}")
    if request.method == 'GET':
        a, b = random.randint(800, 2000), random.randint(1, 10)
        session['captcha_answer'] = str(a + b)
        logger.debug(f"Generated CAPTCHA: {a} + {b} = {session['captcha_answer']}")
        return render_template('login.html', captcha_question=f"[CAPTCHA] What is {a} + {b}?")

    user_answer = request.form.get('captcha', '').strip()
    logger.debug(f"User CAPTCHA answer: {user_answer}, Expected: {session.get('captcha_answer')}")
    if user_answer != session.get('captcha_answer'):
        logger.warning("Incorrect CAPTCHA answer")
        flash('Incorrect answer to the CAPTCHA question.', 'danger')
        a, b = random.randint(800, 2000), random.randint(1, 10)
        session['captcha_answer'] = str(a + b)
        logger.debug(f"Regenerated CAPTCHA: {a} + {b} = {session['captcha_answer']}")
        return render_template('login.html', captcha_question=f"[CAPTCHA] What is {a} + {b}?")
    
    username = request.form['username']
    password = request.form['password']
    email = request.form['email']
    full_name = request.form['full_name']
    logger.debug(f"Registering user: {username}, email: {email}")

    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute("INSERT INTO users (username, password, role, email, full_name) VALUES (?, ?, ?, ?, ?)", 
                      (username, password, 'user', email, full_name))
            conn.commit()
            logger.info(f"Successful registration for username: {username}")
            flash('Registration successful! Please log in.', 'message')
            return redirect(url_for('login'))
    except sqlite3.IntegrityError as e:
        logger.error(f"Registration failed for username {username}: {str(e)}")
        flash('Username already exists', 'error')
        return redirect(url_for('register'))
    except sqlite3.Error as e:
        logger.error(f"Database error during registration for username {username}: {str(e)}")
        flash('Database error occurred', 'error')
        return redirect(url_for('register'))

@app.route('/admin_dashboard')
def admin_dashboard():
    logger.info("Accessing admin dashboard")
    if 'role' not in session or session['role'] != 'admin':
        logger.warning("Unauthorized access attempt to admin dashboard")
        flash('Unauthorized access', 'error')
        return redirect(url_for('login'))
    
    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT * FROM parking_lots")
            lots = c.fetchall()
            logger.debug(f"Retrieved {len(lots)} parking lots")
            
            status = request.args.get('status', '')
            lot_id = request.args.get('lot_id', '')
            query = "SELECT ps.*, r.user_id FROM parking_spots ps LEFT JOIN reservations r ON ps.id = r.spot_id AND r.leaving_timestamp IS NULL WHERE 1=1"
            params = []
            if status:
                query += " AND ps.status = ?"
                params.append(status)
            if lot_id:
                query += " AND ps.lot_id = ?"
                params.append(lot_id)
            c.execute(query, params)
            spots = c.fetchall()
            logger.debug(f"Retrieved {len(spots)} parking spots with status: {status}, lot_id: {lot_id}")
            
            c.execute("SELECT * FROM users WHERE role = 'user'")
            users = c.fetchall()
            logger.debug(f"Retrieved {len(users)} users")
            
            c.execute("SELECT l.id, l.prime_location_name, COUNT(s.id) as total_spots, SUM(CASE WHEN s.status = 'O' THEN 1 ELSE 0 END) as occupied FROM parking_lots l LEFT JOIN parking_spots s ON l.id = s.lot_id GROUP BY l.id")
            summary = c.fetchall()
            logger.debug(f"Generated parking lot summary with {len(summary)} entries")
            
            chart_data = {
                'labels': [str(row['prime_location_name']).replace('"', '\\"') for row in summary],
                'total_spots': [int(row['total_spots']) for row in summary],
                'occupied_spots': [int(row['occupied']) for row in summary]
            }
            logger.debug("Prepared chart data for admin dashboard")
        return render_template('admin_dashboard.html', lots=lots, spots=spots, users=users, 
                            chart_data=json.dumps(chart_data, ensure_ascii=False))
    except sqlite3.Error as e:
        logger.error(f"Database error in admin dashboard: {str(e)}")
        flash('Database error occurred', 'error')
        return redirect(url_for('login'))

@app.route('/create_lot', methods=['POST'])
def create_lot():
    logger.info("Attempting to create parking lot")
    if 'role' not in session or session['role'] != 'admin':
        logger.warning("Unauthorized attempt to create parking lot")
        return redirect(url_for('login'))
    
    name = request.form['name']
    price = float(request.form['price'])
    address = request.form['address']
    pin_code = request.form['pin_code']
    max_spots = int(request.form['max_spots'])
    logger.debug(f"Creating lot: {name}, price: {price}, spots: {max_spots}")
    
    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute("INSERT INTO parking_lots (prime_location_name, price, address, pin_code, maximum_number_of_spots) VALUES (?, ?, ?, ?, ?)",
                      (name, price, address, pin_code, max_spots))
            lot_id = c.lastrowid
            logger.debug(f"Created parking lot with ID: {lot_id}")
            for _ in range(max_spots):
                c.execute("INSERT INTO parking_spots (lot_id, status) VALUES (?, ?)", (lot_id, 'A'))
            conn.commit()
            logger.info(f"Successfully created parking lot: {name} with {max_spots} spots")
            flash('Parking lot created', 'message')
    except sqlite3.Error as e:
        logger.error(f"Database error while creating parking lot {name}: {str(e)}")
        flash('Database error occurred', 'error')
    return redirect(url_for('admin_dashboard'))

@app.route('/edit_lot/<int:lot_id>', methods=['POST'])
def edit_lot(lot_id):
    logger.info(f"Attempting to edit parking lot ID: {lot_id}")
    if 'role' not in session or session['role'] != 'admin':
        logger.warning("Unauthorized attempt to edit parking lot")
        return redirect(url_for('login'))
    
    name = request.form['name']
    price = float(request.form['price'])
    address = request.form['address']
    pin_code = request.form['pin_code']
    max_spots = int(request.form['max_spots'])
    logger.debug(f"Editing lot ID {lot_id}: name={name}, price={price}, max_spots={max_spots}")
    
    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT maximum_number_of_spots FROM parking_lots WHERE id = ?", (lot_id,))
            current_spots = c.fetchone()['maximum_number_of_spots']
            c.execute("SELECT COUNT(*) as count FROM parking_spots WHERE lot_id = ? AND status = 'O'", (lot_id,))
            occupied = c.fetchone()['count']
            logger.debug(f"Lot ID {lot_id}: current_spots={current_spots}, occupied={occupied}")
            
            if max_spots < occupied:
                logger.warning(f"Cannot reduce spots for lot ID {lot_id}: requested {max_spots}, occupied {occupied}")
                flash('Cannot reduce spots below occupied count', 'error')
            else:
                c.execute("UPDATE parking_lots SET prime_location_name = ?, price = ?, address = ?, pin_code = ?, maximum_number_of_spots = ? WHERE id = ?",
                          (name, price, address, pin_code, max_spots, lot_id))
                c.execute("SELECT COUNT(*) as count FROM parking_spots WHERE lot_id = ?", (lot_id,))
                current_count = c.fetchone()['count']
                if max_spots > current_count:
                    for _ in range(max_spots - current_count):
                        c.execute("INSERT INTO parking_spots (lot_id, status) VALUES (?, ?)", (lot_id, 'A'))
                    logger.debug(f"Added {max_spots - current_count} new spots to lot ID {lot_id}")
                elif max_spots < current_count:
                    c.execute("""
                        DELETE FROM parking_spots 
                        WHERE id IN (
                            SELECT id FROM parking_spots 
                            WHERE lot_id = ? AND status = 'A' 
                            ORDER BY id ASC 
                            LIMIT ?
                        )
                    """, (lot_id, current_count - max_spots))
                    logger.debug(f"Removed {current_count - max_spots} spots from lot ID {lot_id}")
                conn.commit()
                logger.info(f"Successfully updated parking lot ID: {lot_id}")
                flash('Parking lot updated', 'message')
    except sqlite3.Error as e:
        logger.error(f"Database error while editing lot ID {lot_id}: {str(e)}")
        flash('Database error occurred', 'error')
    return redirect(url_for('admin_dashboard'))

@app.route('/delete_lot/<int:lot_id>')
def delete_lot(lot_id):
    logger.info(f"Attempting to delete parking lot ID: {lot_id}")
    if 'role' not in session or session['role'] != 'admin':
        logger.warning("Unauthorized attempt to delete parking lot")
        return redirect(url_for('login'))
    
    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT COUNT(*) as count FROM parking_spots WHERE lot_id = ? AND status = 'O'", (lot_id,))
            occupied = c.fetchone()['count']
            if occupied > 0:
                logger.warning(f"Cannot delete lot ID {lot_id}: {occupied} spots occupied")
                flash('Cannot delete lot with occupied spots', 'error')
            else:
                c.execute("""
                    DELETE FROM reservations 
                    WHERE spot_id IN (
                        SELECT id FROM parking_spots WHERE lot_id = ?
                    )
                """, (lot_id,))
                c.execute("DELETE FROM parking_spots WHERE lot_id = ?", (lot_id,))
                c.execute("DELETE FROM parking_lots WHERE id = ?", (lot_id,))
                conn.commit()
                logger.info(f"Successfully deleted parking lot ID: {lot_id}")
                flash('Parking lot deleted', 'error')
    except sqlite3.Error as e:
        logger.error(f"Database error while deleting lot ID {lot_id}: {str(e)}")
        flash('Database error occurred', 'error')
    return redirect(url_for('admin_dashboard'))

@app.route('/user_dashboard')
def user_dashboard():
    logger.info(f"Accessing user dashboard for user ID: {session.get('user_id')}")
    if 'user_id' not in session:
        logger.warning("Unauthorized access attempt to user dashboard")
        flash('Please log in', 'message')
        return redirect(url_for('login'))
    
    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT * FROM parking_lots")
            lots = c.fetchall()
            logger.debug(f"Retrieved {len(lots)} parking lots for user dashboard")
            
            c.execute("SELECT r.*, s.lot_id, l.prime_location_name FROM reservations r JOIN parking_spots s ON r.spot_id = s.id JOIN parking_lots l ON s.lot_id = l.id WHERE r.user_id = ? AND r.leaving_timestamp IS NULL", (session['user_id'],))
            reservations = c.fetchall()
            logger.debug(f"Retrieved {len(reservations)} active reservations")
            
            c.execute("SELECT r.*, s.lot_id, l.prime_location_name FROM reservations r JOIN parking_spots s ON r.spot_id = s.id JOIN parking_lots l ON s.lot_id = l.id WHERE r.user_id = ? AND r.leaving_timestamp IS NOT NULL", (session['user_id'],))
            past_reservations = c.fetchall()
            logger.debug(f"Retrieved {len(past_reservations)} past reservations")
            
            today = datetime.now().date()
            start_date = min([datetime.fromisoformat(r['parking_timestamp']).date() for r in reservations + past_reservations], default=today) 
            end_date = today
            date_range = [start_date + timedelta(days=x) for x in range((end_date - start_date).days + 1)]
            chart_data = {'labels': [d.strftime('%Y-%m-%d') for d in date_range], 'costs': [0] * len(date_range)}
            logger.debug(f"Generated date range for chart: {start_date} to {end_date}")
            
            for r in reservations + past_reservations:
                parking_date = datetime.fromisoformat(r['parking_timestamp']).date()
                leaving_date = datetime.fromisoformat(r['leaving_timestamp']).date() if r['leaving_timestamp'] else today
                cost = float(r['parking_cost'] or 0)
                for d in date_range:
                    if parking_date <= d <= leaving_date:
                        idx = date_range.index(d)
                        chart_data['costs'][idx] += cost
            logger.debug("Prepared chart data for user dashboard")
        return render_template('user_dashboard.html', lots=lots, reservations=reservations, 
                            past_reservations=past_reservations, 
                            chart_data=json.dumps(chart_data, ensure_ascii=False))
    except sqlite3.Error as e:
        logger.error(f"Database error in user dashboard for user ID {session.get('user_id')}: {str(e)}")
        flash('Database error occurred', 'error')
        return redirect(url_for('login'))
    except Exception as e:
        logger.error(f"Unexpected error in user dashboard: {str(e)}")
        flash('An unexpected error occurred', 'error')
        return redirect(url_for('login'))

@app.route('/book_spot/<int:lot_id>')
def book_spot(lot_id):
    logger.info(f"Attempting to book spot in lot ID: {lot_id} for user ID: {session.get('user_id')}")
    if 'user_id' not in session:
        logger.warning("Unauthorized attempt to book spot")
        return redirect(url_for('login'))
    
    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT COUNT(*) as count FROM reservations r JOIN parking_spots s ON r.spot_id = s.id WHERE s.lot_id = ? AND r.user_id = ? AND r.leaving_timestamp IS NULL", (lot_id, session['user_id']))
            existing_reservations = c.fetchone()['count']
            if existing_reservations > 0:
                logger.warning(f"User ID {session['user_id']} already has a reservation in lot ID {lot_id}")
                flash('You already have a spot booked in this lot', 'error')
                return redirect(url_for('user_dashboard'))
            
            c.execute("SELECT id FROM parking_spots WHERE lot_id = ? AND status = 'A' LIMIT 1", (lot_id,))
            spot = c.fetchone()
            if spot:
                spot_id = spot['id']
                c.execute("UPDATE parking_spots SET status = 'O' WHERE id = ?", (spot_id,))
                c.execute("SELECT price FROM parking_lots WHERE id = ?", (lot_id,))
                price = c.fetchone()['price']
                c.execute("INSERT INTO reservations (spot_id, user_id, parking_timestamp, parking_cost) VALUES (?, ?, ?, ?)",
                          (spot_id, session['user_id'], datetime.now().isoformat(), price))
                conn.commit()
                logger.info(f"Successfully booked spot ID {spot_id} in lot ID {lot_id} for user ID {session['user_id']}")
                flash('Spot booked successfully', 'message')
            else:
                logger.warning(f"No available spots in lot ID {lot_id}")
                flash('No available spots', 'error')
    except sqlite3.Error as e:
        logger.error(f"Database error while booking spot in lot ID {lot_id}: {str(e)}")
        flash('Database error occurred', 'error')
    return redirect(url_for('user_dashboard'))

@app.route('/release_spot/<int:reservation_id>')
def release_spot(reservation_id):
    logger.info(f"Attempting to release reservation ID: {reservation_id} for user ID: {session.get('user_id')}")
    if 'user_id' not in session:
        logger.warning("Unauthorized attempt to release spot")
        return redirect(url_for('login'))
    
    try:
        with get_db() as conn:
            c = conn.cursor()
            c.execute("SELECT spot_id FROM reservations WHERE id = ? AND user_id = ?", (reservation_id, session['user_id']))
            reservation = c.fetchone()
            if reservation:
                c.execute("UPDATE parking_spots SET status = 'A' WHERE id = ?", (reservation['spot_id'],))
                c.execute("UPDATE reservations SET leaving_timestamp = ? WHERE id = ?", 
                          (datetime.now().isoformat(), reservation_id))
                conn.commit()
                logger.info(f"Successfully released reservation ID {reservation_id}")
                flash('Spot released', 'message')
            else:
                logger.warning(f"Invalid reservation ID {reservation_id} for user ID {session['user_id']}")
                flash('Invalid reservation', 'error')
    except sqlite3.Error as e:
        logger.error(f"Database error while releasing reservation ID {reservation_id}: {str(e)}")
        flash('Database error occurred', 'error')
    return redirect(url_for('user_dashboard'))

@app.route('/logout')
def logout():
    logger.info(f"User {session.get('username')} logging out")
    session.clear()
    flash('Logged out', 'message')
    return redirect(url_for('index'))

@app.route('/debug_chart_data')
def debug_chart_data():
    with get_db() as conn:
        c = conn.cursor()
        c.execute("SELECT l.id, l.prime_location_name, COUNT(s.id) as total_spots, SUM(CASE WHEN s.status = 'O' THEN 1 ELSE 0 END) as occupied FROM parking_lots l LEFT JOIN parking_spots s ON l.id = s.lot_id GROUP BY l.id")
        summary = [dict(row) for row in c.fetchall()]
        c.execute("SELECT r.*, s.lot_id, l.prime_location_name FROM reservations r JOIN parking_spots s ON r.spot_id = s.id JOIN parking_lots l ON s.lot_id = l.id WHERE r.user_id = ?", (session.get('user_id', 0),))
        reservations = [dict(row) for row in c.fetchall()]
    return jsonify({'summary': summary, 'reservations': reservations})

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
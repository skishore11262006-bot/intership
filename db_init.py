import os
import sqlite3
from werkzeug.security import generate_password_hash

DATABASE_PATH = 'database.db'

def create_directories():
    """Create all required directories if they do not exist."""
    directories = [
        'uploads',
        os.path.join('uploads', 'aadhaar'),
        os.path.join('uploads', 'college_id'),
        os.path.join('uploads', 'offer_letter'),
        'templates',
        os.path.join('static', 'css'),
        os.path.join('static', 'js')
    ]
    for directory in directories:
        if not os.path.exists(directory):
            os.makedirs(directory)
            print(f"Created directory: {directory}")

def initialize_database():
    """Initialize the SQLite database schema and seed the default admin."""
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    # Create applications table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            student_name TEXT NOT NULL,
            register_number TEXT,
            college_name TEXT,
            aadhaar_number TEXT,
            gmail_id TEXT UNIQUE,
            phone TEXT,
            domain TEXT,
            status TEXT NOT NULL,
            aadhaar_file TEXT,
            college_id_file TEXT,
            offer_letter_file TEXT
        )
    ''')
    print("Created 'applications' table.")

    # Create users table for admin authentication
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    ''')
    print("Created 'users' table.")

    # Seed default admin user if not exists
    cursor.execute("SELECT id FROM users WHERE username = 'admin'")
    admin_exists = cursor.fetchone()
    
    if not admin_exists:
        # Default credentials: admin / admin123
        hashed_password = generate_password_hash('admin123')
        cursor.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ('admin', hashed_password)
        )
        conn.commit()
        print("Default admin user created (Username: admin, Password: admin123).")
    else:
        print("Admin user already exists.")

    conn.close()
    print("Database initialization complete.")

if __name__ == '__main__':
    # Ensure working directory is correct when running as a script
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    create_directories()
    initialize_database()

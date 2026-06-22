import os
import sqlite3
import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory, send_file
from werkzeug.security import check_password_hash
import fitz  # PyMuPDF to generate valid test PDFs

# Import system modules
from gmail_reader import sync_emails
from ocr_extractor import extract_aadhaar_data, extract_college_id_data, extract_offer_letter_data
from verification_engine import verify_application
from excel_export import generate_excel_report

app = Flask(__name__)
app.secret_key = 'ai_internship_verification_secret_key_12345'
DATABASE_PATH = 'database.db'

# Ensure upload folders exist
for folder in ['aadhaar', 'college_id', 'offer_letter']:
    os.makedirs(os.path.join('uploads', folder), exist_ok=True)

def get_db_connection():
    """Establishes connection to the SQLite database with row formatting enabled."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def login_required(f):
    """Decorator to protect admin routes."""
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please log in to access this page.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/login', methods=['GET', 'POST'])
def login():
    """Admin Login Page."""
    if 'logged_in' in session:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password_hash'], password):
            session['logged_in'] = True
            session['username'] = username
            flash('Successfully logged in!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password.', 'danger')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    """Logs out the administrator."""
    session.pop('logged_in', None)
    session.pop('username', None)
    flash('Successfully logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/')
@app.route('/dashboard')
@login_required
def dashboard():
    """Admin Dashboard Home."""
    conn = get_db_connection()
    
    # 1. Fetch dashboard card counts
    total = conn.execute('SELECT COUNT(*) FROM applications').fetchone()[0]
    approved = conn.execute("SELECT COUNT(*) FROM applications WHERE status = 'Approved'").fetchone()[0]
    rejected = conn.execute("SELECT COUNT(*) FROM applications WHERE status = 'Rejected'").fetchone()[0]
    pending = conn.execute("SELECT COUNT(*) FROM applications WHERE status = 'Pending'").fetchone()[0]
    missing = conn.execute("SELECT COUNT(*) FROM applications WHERE status = 'Missing Information'").fetchone()[0]
    
    # 2. Get search filter parameters
    search_query = request.args.get('search', '').strip()
    
    # Base query for applications list
    query = 'SELECT * FROM applications'
    params = []
    
    if search_query:
        query += ' WHERE student_name LIKE ? OR register_number LIKE ? OR gmail_id LIKE ?'
        search_wildcard = f"%{search_query}%"
        params.extend([search_wildcard, search_wildcard, search_wildcard])
        
    query += ' ORDER BY date DESC'
    applications = conn.execute(query, params).fetchall()
    conn.close()
    
    return render_template(
        'dashboard.html',
        total=total,
        approved=approved,
        rejected=rejected,
        pending=pending,
        missing=missing,
        applications=applications,
        search_query=search_query
    )

@app.route('/review/<int:app_id>', methods=['GET', 'POST'])
@login_required
def review_application(app_id):
    """Detailed Application Review Page."""
    conn = get_db_connection()
    
    if request.method == 'POST':
        # Handle manual status override by Admin
        new_status = request.form.get('status')
        if new_status in ['Approved', 'Rejected', 'Pending', 'Missing Information']:
            conn.execute('UPDATE applications SET status = ? WHERE id = ?', (new_status, app_id))
            conn.commit()
            flash(f'Application status updated to {new_status}!', 'success')
            
    application = conn.execute('SELECT * FROM applications WHERE id = ?', (app_id,)).fetchone()
    conn.close()
    
    if not application:
        flash('Application not found.', 'danger')
        return redirect(url_for('dashboard'))
        
    return render_template('review.html', app=application)

@app.route('/uploads/<string:category>/<path:filename>')
@login_required
def view_document(category, filename):
    """Serves uploaded candidate documents securely."""
    # Ensure category is safe
    if category not in ['aadhaar', 'college_id', 'offer_letter']:
        return "Invalid file category", 400
    directory = os.path.abspath(os.path.join('uploads', category))
    return send_from_directory(directory, filename)

@app.route('/sync-gmail')
@login_required
def sync_gmail_route():
    """Triggers Gmail API Sync to fetch incoming applications."""
    try:
        parsed_apps = sync_emails()
        if not parsed_apps:
            flash('No new applications matching query found or Gmail API is not configured.', 'info')
            return redirect(url_for('dashboard'))
            
        conn = get_db_connection()
        new_count = 0
        
        for app_data in parsed_apps:
            gmail_id = app_data['gmail_id']
            
            # Check if this email was already processed
            exists = conn.execute('SELECT id FROM applications WHERE gmail_id = ?', (gmail_id,)).fetchone()
            if exists:
                continue
                
            # Perform OCR Extractions
            aadhaar_file = app_data['attachments'].get('aadhaar')
            college_id_file = app_data['attachments'].get('college_id')
            offer_letter_file = app_data['attachments'].get('offer_letter')
            
            # Run OCR on files
            aadhaar_info = extract_aadhaar_data(aadhaar_file, app_data['student_name']) if aadhaar_file else {}
            college_info = extract_college_id_data(college_id_file, app_data['student_name']) if college_id_file else {}
            offer_info = extract_offer_letter_data(offer_letter_file, app_data['student_name']) if offer_letter_file else {}
            
            # Verify details
            status, reason = verify_application(
                email_name=app_data['student_name'],
                phone=app_data['phone'],
                domain=app_data['domain'],
                aadhaar_data=aadhaar_info,
                college_id_data=college_info,
                offer_letter_data=offer_info,
                has_aadhaar_file=bool(aadhaar_file),
                has_college_id_file=bool(college_id_file),
                has_offer_letter_file=bool(offer_letter_file)
            )
            
            # Save to Database
            conn.execute('''
                INSERT INTO applications (
                    date, student_name, register_number, college_name, aadhaar_number,
                    gmail_id, phone, domain, status, 
                    aadhaar_file, college_id_file, offer_letter_file
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                app_data['date'],
                app_data['student_name'],
                college_info.get('register_number'),
                college_info.get('college_name'),
                aadhaar_info.get('aadhaar_number'),
                gmail_id,
                app_data['phone'] or app_data['email'], # Use email if phone is not extracted
                app_data['domain'] or 'General Internship',
                status,
                os.path.basename(aadhaar_file) if aadhaar_file else None,
                os.path.basename(college_id_file) if college_id_file else None,
                os.path.basename(offer_letter_file) if offer_letter_file else None
            ))
            new_count += 1
            
        conn.commit()
        conn.close()
        
        flash(f'Gmail Sync complete! Processed {new_count} new application(s).', 'success')
    except Exception as e:
        flash(f"Gmail sync failed: {str(e)}", 'danger')
        
    return redirect(url_for('dashboard'))

# Helper function to generate clean mock PDFs containing text
def generate_mock_pdf(filepath, text):
    """Generates a valid PDF with text embedded using PyMuPDF (fitz)."""
    try:
        doc = fitz.open()
        page = doc.new_page()
        # insert text at coordinate (50, 100)
        page.insert_text((50, 100), text, fontsize=12)
        doc.save(filepath)
        doc.close()
        return True
    except Exception as e:
        print(f"Error creating mock PDF: {e}")
        return False

@app.route('/mock-sync')
@login_required
def trigger_mock_sync():
    """
    Creates 4 dummy applications with generated PDFs inside uploads/
    and inserts them into the DB. This allows full pipeline testing.
    """
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    mock_applicants = [
        {
            'student_name': 'Rahul Sharma',
            'email': 'rahul.sharma@gmail.com',
            'phone': '9876543210',
            'domain': 'Python / AI Developer',
            'gmail_id': 'msg_0001_approved',
            # Contents to write in their PDFs
            'aadhaar_text': 'GOVERNMENT OF INDIA\nName: Rahul Sharma\nAadhaar No: 1234 5678 9012\nDOB: 12/05/2002',
            'college_text': 'Delhi Technological University\nSTUDENT ID CARD\nName: Rahul Sharma\nRoll No: DTU/2022/849\nBranch: Computer Eng',
            'offer_text': 'INTERNSHIP OFFER LETTER\nDear Rahul Sharma,\nWe are pleased to offer you an internship. Signed by Rahul Sharma',
            'has_aadhaar': True, 'has_college': True, 'has_offer': True
        },
        {
            'student_name': 'Priya Patel',
            'email': 'priya.patel@gmail.com',
            'phone': '8765432109',
            'domain': 'Web Development',
            'gmail_id': 'msg_0002_rejected',
            # Name Mismatch on College ID (Priya Shah instead of Priya Patel)
            'aadhaar_text': 'GOVERNMENT OF INDIA\nName: Priya Patel\nAadhaar No: 2345 6789 0123\nDOB: 24/09/2003',
            'college_text': 'L.D. College of Engineering\nSTUDENT IDENTITY CARD\nName: Priya Shah\nReg No: LDCE/198\nBranch: IT',
            'offer_text': 'INTERNSHIP OFFER LETTER\nDear Priya Patel,\nWe offer you a web developer internship. Signed by Priya Patel',
            'has_aadhaar': True, 'has_college': True, 'has_offer': True
        },
        {
            'student_name': 'Amit Kumar',
            'email': 'amit.kumar@gmail.com',
            'phone': '7654321098',
            'domain': 'Data Science',
            'gmail_id': 'msg_0003_pending',
            # Missing Aadhaar Number text in PDF (simulate blurry scan)
            'aadhaar_text': 'GOVERNMENT OF INDIA\nName: Amit Kumar\nDOB: 01/01/2001',
            'college_text': 'IIT Bombay\nName: Amit Kumar\nRoll No: IITB/890\nDepartment: CSE',
            'offer_text': 'INTERNSHIP OFFER LETTER\nDear Amit Kumar,\nWe offer you data science role. Signed',
            'has_aadhaar': True, 'has_college': True, 'has_offer': True
        },
        {
            'student_name': 'Sneha Reddy',
            'email': 'sneha.reddy@gmail.com',
            'phone': '9008007006',
            'domain': 'Java Developer',
            'gmail_id': 'msg_0004_missing',
            # Missing College ID document
            'aadhaar_text': 'GOVERNMENT OF INDIA\nName: Sneha Reddy\nAadhaar No: 9876 5432 1098',
            'college_text': '',
            'offer_text': 'INTERNSHIP OFFER LETTER\nDear Sneha Reddy,\nWe offer you Java internship. Signed',
            'has_aadhaar': True, 'has_college': False, 'has_offer': True
        }
    ]
    
    conn = get_db_connection()
    new_entries = 0
    
    for applicant in mock_applicants:
        gmail_id = applicant['gmail_id']
        
        # Check if already synced
        exists = conn.execute('SELECT id FROM applications WHERE gmail_id = ?', (gmail_id,)).fetchone()
        if exists:
            continue
            
        aadhaar_path = None
        college_path = None
        offer_path = None
        
        # 1. Generate PDFs
        if applicant['has_aadhaar']:
            aadhaar_path = os.path.join('uploads', 'aadhaar', f"{gmail_id}_aadhaar.pdf")
            generate_mock_pdf(aadhaar_path, applicant['aadhaar_text'])
            
        if applicant['has_college']:
            college_path = os.path.join('uploads', 'college_id', f"{gmail_id}_college_id.pdf")
            generate_mock_pdf(college_path, applicant['college_text'])
            
        if applicant['has_offer']:
            offer_path = os.path.join('uploads', 'offer_letter', f"{gmail_id}_offer_letter.pdf")
            generate_mock_pdf(offer_path, applicant['offer_text'])
            
        # 2. Run OCR Extraction on the generated PDFs
        aadhaar_info = extract_aadhaar_data(aadhaar_path, applicant['student_name']) if aadhaar_path else {}
        college_info = extract_college_id_data(college_path, applicant['student_name']) if college_path else {}
        offer_info = extract_offer_letter_data(offer_path, applicant['student_name']) if offer_path else {}
        
        # 3. Verify application
        status, reason = verify_application(
            email_name=applicant['student_name'],
            phone=applicant['phone'],
            domain=applicant['domain'],
            aadhaar_data=aadhaar_info,
            college_id_data=college_info,
            offer_letter_data=offer_info,
            has_aadhaar_file=bool(aadhaar_path),
            has_college_id_file=bool(college_path),
            has_offer_letter_file=bool(offer_path)
        )
        
        # 4. Insert into database
        conn.execute('''
            INSERT INTO applications (
                date, student_name, register_number, college_name, aadhaar_number,
                gmail_id, phone, domain, status, 
                aadhaar_file, college_id_file, offer_letter_file
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            now_str,
            applicant['student_name'],
            college_info.get('register_number'),
            college_info.get('college_name'),
            aadhaar_info.get('aadhaar_number'),
            gmail_id,
            applicant['phone'],
            applicant['domain'],
            status,
            os.path.basename(aadhaar_path) if aadhaar_path else None,
            os.path.basename(college_path) if college_path else None,
            os.path.basename(offer_path) if offer_path else None
        ))
        new_entries += 1
        
    conn.commit()
    conn.close()
    
    flash(f"Demo Sync Complete! Added {new_entries} applications representing Approved, Rejected, Pending, and Missing cases.", 'success')
    return redirect(url_for('dashboard'))

@app.route('/export-excel')
@login_required
def export_excel():
    """Triggers generation and download of the Excel report."""
    output_filename = "Internship_Verification_Report.xlsx"
    # Use temporary or relative paths in workspace
    output_path = os.path.join('uploads', output_filename)
    
    generated = generate_excel_report(DATABASE_PATH, output_path)
    
    if generated and os.path.exists(output_path):
        return send_file(
            output_path,
            as_attachment=True,
            download_name=output_filename
        )
    else:
        flash("Failed to generate Excel report.", "danger")
        return redirect(url_for('dashboard'))

if __name__ == '__main__':
    # Ensure working directory is file's directory
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    app.run(debug=True, host='127.0.0.1', port=5000)

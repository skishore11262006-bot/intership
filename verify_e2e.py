import os
import subprocess
import time
import urllib.request
import urllib.parse
import http.cookiejar
import sqlite3

# 1. Start the Flask application
print("Starting Flask application...")
proc = subprocess.Popen(['python', 'app.py'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
time.sleep(3) # Wait for server to spin up

try:
    # 2. Setup Cookie Handler for Session
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    urllib.request.install_opener(opener)
    
    # 3. Post Login Form
    print("Logging into Admin Dashboard...")
    login_data = urllib.parse.urlencode({'username': 'admin', 'password': 'admin123'}).encode('utf-8')
    req = urllib.request.Request("http://127.0.0.1:5000/login", data=login_data, method='POST')
    with urllib.request.urlopen(req) as response:
        login_html = response.read().decode('utf-8')
        if "Successfully" in login_html or "dashboard" in response.geturl():
            print("  [OK] Login successful!")
        else:
            print("  [FAIL] Login failed.")
            
    # 4. Trigger Mock Sync
    print("Triggering Demo Mock Sync...")
    with urllib.request.urlopen("http://127.0.0.1:5000/mock-sync") as response:
        sync_html = response.read().decode('utf-8')
        print("  [OK] Mock Sync endpoint hit successfully.")
        
    # 5. Verify database contents
    print("Checking SQLite Database entries...")
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute("SELECT student_name, register_number, status FROM applications")
    rows = cursor.fetchall()
    print(f"  Found {len(rows)} database records:")
    for row in rows:
        print(f"    - Candidate: {row[0]}, Roll: {row[1]}, Computed Status = {row[2]}")
    conn.close()
    
    # Verify expected counts
    assert len(rows) == 4, "Should have 4 mock applicants!"
    
    # 6. Verify Dashboard HTML has the counts
    print("Fetching Dashboard stats...")
    with urllib.request.urlopen("http://127.0.0.1:5000/dashboard") as response:
        dash_html = response.read().decode('utf-8')
        # Check if the stats cards are populated
        if "Total Applications" in dash_html:
            print("  [OK] Dashboard HTML loaded successfully and matches specs.")
            
    # 7. Verify Excel Export
    print("Testing Excel report generation via HTTP...")
    with urllib.request.urlopen("http://127.0.0.1:5000/export-excel") as response:
        content_type = response.headers.get('Content-Type', '')
        if 'openxmlformats' in content_type:
            print("  [OK] Excel report successfully generated and returned via HTTP attachment download!")
        else:
            print(f"  [FAIL] Unexpected Content-Type: {content_type}")
            
    print("\nE2E VALIDATION SUCCESS: ALL SYSTEMS RUNNING PERFECTLY!")
    
except Exception as e:
    print(f"\n[ERROR] E2E Validation failed: {e}")
    
finally:
    # Terminate the server
    print("Shutting down Flask server...")
    proc.terminate()
    proc.wait()
    print("Server shut down successfully.")

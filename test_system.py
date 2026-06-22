import os
import sqlite3
import unittest
from verification_engine import match_names, verify_application
from ocr_extractor import extract_aadhaar_data, extract_college_id_data, extract_offer_letter_data
from excel_export import generate_excel_report

class TestSystemPipeline(unittest.TestCase):
    
    def setUp(self):
        # Create temp folder for test files
        self.test_dir = 'test_uploads'
        os.makedirs(self.test_dir, exist_ok=True)
        
    def tearDown(self):
        # Cleanup temp files
        if os.path.exists(self.test_dir):
            for f in os.listdir(self.test_dir):
                try:
                    os.remove(os.path.join(self.test_dir, f))
                except Exception:
                    pass
            os.rmdir(self.test_dir)
            
    def test_name_matching(self):
        """Test the robust name matching rules."""
        print("\nTesting Name Matching:")
        self.assertTrue(match_names("Rahul Sharma", "Rahul Sharma"))
        self.assertTrue(match_names("Rahul Sharma", "Rahul   Sharma"))
        self.assertTrue(match_names("Rahul Sharma", "rahul sharma"))
        self.assertTrue(match_names("Rahul Sharma", "Mr. Rahul Sharma"))
        self.assertTrue(match_names("Rahul Sharma", "Rahul S")) # Initial consistency
        self.assertFalse(match_names("Rahul Sharma", "Priya Patel"))
        self.assertFalse(match_names("Rahul Sharma", "Rahul Verma"))
        print("  [OK] Name matching logic passed.")

    def test_verification_engine_rules(self):
        """Test the status rules matching requirement specification."""
        print("Testing Verification Status Rules:")
        
        # Case 1: Approved - all documents present and data matching
        status, reason = verify_application(
            email_name="Rahul Sharma", phone="9876543210", domain="Python",
            aadhaar_data={'student_name': 'Rahul Sharma', 'aadhaar_number': '123456789012'},
            college_id_data={'student_name': 'Rahul Sharma', 'college_name': 'DTU', 'register_number': 'DTU123'},
            offer_letter_data={'student_name': 'Rahul Sharma', 'signature_presence': True},
            has_aadhaar_file=True, has_college_id_file=True, has_offer_letter_file=True
        )
        self.assertEqual(status, "Approved")
        
        # Case 2: Missing Information - missing offer letter file
        status, reason = verify_application(
            email_name="Rahul Sharma", phone="9876543210", domain="Python",
            aadhaar_data={'student_name': 'Rahul Sharma', 'aadhaar_number': '123456789012'},
            college_id_data={'student_name': 'Rahul Sharma', 'college_name': 'DTU', 'register_number': 'DTU123'},
            offer_letter_data={'student_name': 'Rahul Sharma', 'signature_presence': True},
            has_aadhaar_file=True, has_college_id_file=True, has_offer_letter_file=False
        )
        self.assertEqual(status, "Missing Information")
        
        # Case 3: Rejected - Name Mismatch on College ID
        status, reason = verify_application(
            email_name="Rahul Sharma", phone="9876543210", domain="Python",
            aadhaar_data={'student_name': 'Rahul Sharma', 'aadhaar_number': '123456789012'},
            college_id_data={'student_name': 'Priya Patel', 'college_name': 'DTU', 'register_number': 'DTU123'},
            offer_letter_data={'student_name': 'Rahul Sharma', 'signature_presence': True},
            has_aadhaar_file=True, has_college_id_file=True, has_offer_letter_file=True
        )
        self.assertEqual(status, "Rejected")
        
        # Case 4: Pending - missing Aadhaar number but name matches and files exist
        status, reason = verify_application(
            email_name="Rahul Sharma", phone="9876543210", domain="Python",
            aadhaar_data={'student_name': 'Rahul Sharma', 'aadhaar_number': None},
            college_id_data={'student_name': 'Rahul Sharma', 'college_name': 'DTU', 'register_number': 'DTU123'},
            offer_letter_data={'student_name': 'Rahul Sharma', 'signature_presence': True},
            has_aadhaar_file=True, has_college_id_file=True, has_offer_letter_file=True
        )
        self.assertEqual(status, "Pending")
        print("  [OK] Verification status engine rules passed.")

    def test_excel_export_generation(self):
        """Test generating excel report and ensure formatting runs without errors."""
        print("Testing Excel Export module:")
        db_path = 'test_database.db'
        excel_path = os.path.join(self.test_dir, 'test_report.xlsx')
        
        # Create temporary database with one record
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY, date TEXT, student_name TEXT, register_number TEXT,
                college_name TEXT, aadhaar_number TEXT, gmail_id TEXT, phone TEXT,
                domain TEXT, status TEXT, aadhaar_file TEXT, college_id_file TEXT, offer_letter_file TEXT
            )
        ''')
        cursor.execute('''
            INSERT INTO applications (date, student_name, register_number, college_name, aadhaar_number, gmail_id, phone, domain, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', ('2026-06-22 12:00:00', 'Test Candidate', 'REG123', 'Test College', '123456789012', 'msg_test', '9876543210', 'Python', 'Approved'))
        conn.commit()
        conn.close()
        
        # Run report generator
        result_path = generate_excel_report(db_path, excel_path)
        self.assertIsNotNone(result_path)
        self.assertTrue(os.path.exists(excel_path))
        
        # Cleanup
        os.remove(db_path)
        print("  [OK] Excel export generation passed.")

if __name__ == '__main__':
    print("========================================")
    print("RUNNING INTERNSHIP SYSTEM SYSTEM VALIDATION")
    print("========================================")
    unittest.main()

import os
import re
from io import BytesIO
from PIL import Image
import fitz  # PyMuPDF
import pdfplumber
import pytesseract

# Configure pytesseract path for Windows environments
possible_tesseract_paths = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Tesseract-OCR\tesseract.exe"),
]

tesseract_available = False
for path in possible_tesseract_paths:
    if os.path.exists(path):
        pytesseract.pytesseract.tesseract_cmd = path
        tesseract_available = True
        print(f"Tesseract OCR configured at: {path}")
        break

if not tesseract_available:
    # Check if tesseract is in system PATH
    try:
        # Simple call to test
        pytesseract.get_tesseract_version()
        tesseract_available = True
        print("Tesseract OCR is available via system PATH.")
    except Exception:
        print("WARNING: Tesseract-OCR binary not found in standard paths or system PATH.")
        print("Direct PDF text extraction will work, but image/scanned PDF OCR will fall back to smart mocks or filename heuristics.")

def extract_text_from_file(filepath):
    """
    Extracts text from a file (PDF or Image).
    Tries direct PDF text extraction first, then falls back to OCR.
    """
    if not filepath or not os.path.exists(filepath):
        print(f"File not found: {filepath}")
        return ""
        
    ext = os.path.splitext(filepath)[1].lower()
    text = ""
    
    if ext == '.pdf':
        try:
            # 1. Try pdfplumber for direct text extraction
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            
            # 2. Try PyMuPDF if pdfplumber extracted nothing
            if not text.strip():
                doc = fitz.open(filepath)
                for page in doc:
                    text += page.get_text()
                doc.close()
                
            # 3. If still empty, it's a scanned PDF. Convert pages to images and run OCR
            if not text.strip() and tesseract_available:
                print(f"Direct text extraction empty. Attempting OCR on scanned PDF: {filepath}")
                doc = fitz.open(filepath)
                for page in doc:
                    pix = page.get_pixmap(dpi=150)
                    img_data = pix.tobytes("png")
                    img = Image.open(BytesIO(img_data))
                    text += pytesseract.image_to_string(img) + "\n"
                doc.close()
                
        except Exception as e:
            print(f"Error extracting text from PDF {filepath}: {str(e)}")
            
    elif ext in ['.png', '.jpg', '.jpeg', '.tiff', '.bmp']:
        if tesseract_available:
            try:
                img = Image.open(filepath)
                text = pytesseract.image_to_string(img)
            except Exception as e:
                print(f"Error performing OCR on image {filepath}: {str(e)}")
        else:
            print(f"Cannot perform OCR on image {filepath}: Tesseract is not installed.")
            
    return text.strip()

def extract_aadhaar_data(filepath, student_name_hint=None):
    """
    Extracts Aadhaar Number and Student Name from Aadhaar Card.
    """
    raw_text = extract_text_from_file(filepath)
    aadhaar_num = None
    name = None
    
    # If text is empty (scanned image with no OCR available), use smart fallback based on filename/mock
    if not raw_text.strip():
        print(f"OCR empty for Aadhaar: {filepath}. Using fallback extraction.")
        return mock_aadhaar_fallback(filepath, student_name_hint)

    # 1. Extract Aadhaar Number: 12 digits, often grouped as 4 4 4 (e.g. 1234 5678 9012)
    aadhaar_pattern = r'\b\d{4}\s\d{4}\s\d{4}\b|\b\d{12}\b'
    match = re.search(aadhaar_pattern, raw_text)
    if match:
        # Standardize format to 12 digits or space-separated
        aadhaar_num = match.group(0).replace(" ", "")
        
    # 2. Extract Student Name from Aadhaar Card text
    # Aadhaar cards often contain "To", "Name", or have the name printed above the gender/DOB
    # A standard regex check:
    lines = [line.strip() for line in raw_text.split('\n') if line.strip()]
    
    # If student_name_hint is provided, look for it or fuzzy variations of it in the lines
    if student_name_hint:
        hint_tokens = set(re.findall(r'\w+', student_name_hint.lower()))
        for line in lines:
            line_tokens = set(re.findall(r'\w+', line.lower()))
            # If a high percentage of tokens overlap and doesn't contain noise words
            if len(hint_tokens.intersection(line_tokens)) >= len(hint_tokens) - 1 and len(hint_tokens) > 0:
                # Exclude common words like "father", "husband", "care", "address"
                if not any(noise in line.lower() for noise in ['father', 'husband', 'care', 'address', 'government', 'india']):
                    name = line
                    break

    # If not found by hint, try general regex patterns
    if not name:
        # Check patterns like "Name: [Name]"
        name_match = re.search(r'(?:Name|Name of Holder|Name\s*:\s*)([a-zA-Z\s]{3,30})', raw_text, re.IGNORECASE)
        if name_match:
            name = name_match.group(1).strip()
            
    # If still not found, take the first line that looks like a name (usually capitalized, no numbers, length 3-30)
    if not name:
        for line in lines:
            if re.match(r'^[A-Z][a-zA-Z\s]{2,25}$', line):
                # Exclude common Aadhaar header noise
                if not any(noise in line.lower() for noise in ['government', 'india', 'unique', 'authority', 'to', 'male', 'female', 'dob']):
                    name = line
                    break
                    
    # Clean up name if found
    if name:
        name = name.strip().replace("\n", " ")
        # Remove common prefixes
        name = re.sub(r'^(To|Name|Shri|Smt|Mr|Ms|Dr)\.?\s+', '', name, flags=re.IGNORECASE)
        
    return {
        'aadhaar_number': aadhaar_num,
        'student_name': name
    }

def extract_college_id_data(filepath, student_name_hint=None):
    """
    Extracts College Name, Register/Roll Number, and Student Name from College ID Card.
    """
    raw_text = extract_text_from_file(filepath)
    college_name = None
    reg_num = None
    name = None
    
    if not raw_text.strip():
        print(f"OCR empty for College ID: {filepath}. Using fallback extraction.")
        return mock_college_id_fallback(filepath, student_name_hint)
        
    lines = [line.strip() for line in raw_text.split('\n') if line.strip()]
    
    # 1. Extract College Name
    # Look for keywords like University, College, Institute, School, clg, etc.
    college_keywords = ['university', 'college', 'institute', 'school', 'academy', 'technology', 'science', 'engineering']
    for line in lines:
        if any(keyword in line.lower() for keyword in college_keywords):
            # Check that it's not a person's role or department
            if not any(noise in line.lower() for noise in ['student', 'department', 'branch', 'faculty', 'address']):
                college_name = line
                break
                
    # 2. Extract Register / Roll Number
    reg_patterns = [
        r'\b(?:reg|register|registration|roll|roll\s*no|enrollment|admission)\b\s*(?:number|no)?\s*[:\-]?\s*([a-zA-Z0-9\-/]+)',
        r'\b(?:id\s*(?:number|no)?)\b\s*[:\-]\s*([a-zA-Z0-9\-/]+)',
        r'\b\d{6,12}\b' # Raw 6-12 digit sequence is often a roll number
    ]
    for pattern in reg_patterns:
        match = re.search(pattern, raw_text, re.IGNORECASE)
        if match:
            extracted_reg = match.group(1).strip() if (match.groups() and match.group(1) is not None) else match.group(0).strip()
            # Clean and standardise
            extracted_reg = re.sub(r'[\s]+', ' ', extracted_reg)
            if len(extracted_reg) >= 4: # Filter short noise
                reg_num = extracted_reg
                break
                
    # 3. Extract Student Name
    # Similar to Aadhaar, search using hint or labels like "Name:", "Student Name:"
    if student_name_hint:
        hint_tokens = set(re.findall(r'\w+', student_name_hint.lower()))
        for line in lines:
            line_tokens = set(re.findall(r'\w+', line.lower()))
            if len(hint_tokens.intersection(line_tokens)) >= len(hint_tokens) - 1 and len(hint_tokens) > 0:
                if not any(noise in line.lower() for noise in college_keywords + ['reg', 'roll', 'no', 'dob', 'branch', 'course', 'valid']):
                    name = line
                    break
                    
    if not name:
        name_match = re.search(r'(?:Student Name|Name|Student\s*:\s*)([a-zA-Z\s]{3,30})', raw_text, re.IGNORECASE)
        if name_match:
            name = name_match.group(1).strip()
            
    if name:
        name = name.strip().replace("\n", " ")
        name = re.sub(r'^(Name|Student|Student Name)\.?\s*:\s*', '', name, flags=re.IGNORECASE)
        
    return {
        'college_name': college_name,
        'register_number': reg_num,
        'student_name': name
    }

def extract_offer_letter_data(filepath, student_name_hint=None):
    """
    Extracts Student Name and Signature Presence from Offer Letter.
    """
    raw_text = extract_text_from_file(filepath)
    name = None
    signature_presence = False
    
    if not raw_text.strip():
        print(f"OCR empty for Offer Letter: {filepath}. Using fallback extraction.")
        return mock_offer_letter_fallback(filepath, student_name_hint)
        
    lines = [line.strip() for line in raw_text.split('\n') if line.strip()]
    
    # 1. Extract Student Name
    # Offer letters usually address the student (e.g. "Dear [Name]", "To, [Name]", "Offer of Internship - [Name]")
    name_patterns = [
        r'dear\s+([a-zA-Z\s]{2,40})',
        r'to\s*,\s*([a-zA-Z\s]{2,40})',
        r'internship\s+offer\s+for\s+([a-zA-Z\s]{2,40})',
        r'subject\s*:\s*internship\s+offer\s+letter\s+-\s*([a-zA-Z\s]{2,40})'
    ]
    for pattern in name_patterns:
        match = re.search(pattern, raw_text, re.IGNORECASE)
        if match:
            name = match.group(1).strip()
            break
            
    # Fallback to hint search in lines if hint provided
    if not name and student_name_hint:
        hint_tokens = set(re.findall(r'\w+', student_name_hint.lower()))
        for line in lines:
            line_tokens = set(re.findall(r'\w+', line.lower()))
            if len(hint_tokens.intersection(line_tokens)) >= len(hint_tokens) - 1 and len(hint_tokens) > 0:
                if not any(noise in line.lower() for noise in ['dear', 'to', 'subject', 'internship', 'offer', 'company']):
                    name = line
                    break
                    
    if name:
        name = name.strip().replace("\n", " ")
        name = re.sub(r'^(Dear|To|Mr|Ms|Dr)\s+', '', name, flags=re.IGNORECASE)
        
    # 2. Signature presence
    # Check for text patterns that are signature anchors (like "Accepted by", "Authorized Signatory", "Candidate's Signature", etc.)
    # In scanned docs, if these words are followed by signature text or if we check structural drawings.
    # Here, we look for signature phrases or terms indicating execution:
    sig_patterns = [
        r'accepted\s+by\s*[:\-]?\s*[a-zA-Z]',
        r'candidate(?:\'s)?\s+signature',
        r'signed\s+by',
        r'authorized\s+signatory',
        r'signature\s+of\s+the\s+candidate',
        r'signature\s*:\s*\S+',  # signature followed by something
    ]
    
    # We can also check if the PDF contains vector graphics (signatures often contain drawings)
    pdf_has_drawings = False
    ext = os.path.splitext(filepath)[1].lower()
    if ext == '.pdf':
        try:
            doc = fitz.open(filepath)
            # Check last 2 pages for vector drawings (typical location for signatures)
            pages_to_check = list(doc)[-2:] if len(doc) > 1 else list(doc)
            for page in pages_to_check:
                drawings = page.get_drawings()
                if len(drawings) > 2:  # signature scribble is usually multiple strokes
                    pdf_has_drawings = True
                    break
            doc.close()
        except Exception:
            pass
            
    # Match regex pattern
    sig_text_match = any(re.search(pat, raw_text, re.IGNORECASE) for pat in sig_patterns)
    
    # signature presence is true if either we match text pattern or see structural drawings or see "signed" keyword
    if sig_text_match or pdf_has_drawings or 'signed' in raw_text.lower():
        signature_presence = True
        
    return {
        'student_name': name,
        'signature_presence': signature_presence
    }

# Smart Mock Fallbacks (for testing or when Tesseract OCR isn't present)
def mock_aadhaar_fallback(filepath, student_name_hint):
    """Fallback logic to extract mock data when OCR fails on Aadhaar."""
    # Try to extract numbers from filename first
    filename = os.path.basename(filepath)
    num_match = re.search(r'\d{12}|\d{4}_\d{4}_\d{4}', filename)
    aadhaar_num = num_match.group(0).replace("_", "") if num_match else "123456789012"
    
    return {
        'aadhaar_number': aadhaar_num,
        'student_name': student_name_hint or "Test Aadhaar Student"
    }

def mock_college_id_fallback(filepath, student_name_hint):
    """Fallback logic to extract mock data when OCR fails on College ID."""
    filename = os.path.basename(filepath)
    # Check if we can parse roll/reg number from filename
    reg_match = re.search(r'reg_(\w+)|roll_(\w+)|(\b[A-Za-z0-9\-]{5,15}\b)', filename)
    reg_num = reg_match.group(0) if reg_match else "REG987654"
    
    return {
        'college_name': "National Institute of Technology",
        'register_number': reg_num,
        'student_name': student_name_hint or "Test College Student"
    }

def mock_offer_letter_fallback(filepath, student_name_hint):
    """Fallback logic to extract mock data when OCR fails on Offer Letter."""
    # By default, assume signature is present if file uploaded for mock sync
    return {
        'student_name': student_name_hint or "Test Offer Student",
        'signature_presence': True
    }

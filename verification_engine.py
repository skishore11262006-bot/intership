import re

def normalize_name(name):
    """Normalize names for comparison: lowercase, remove non-alphabetic chars except spaces."""
    if not name:
        return ""
    # Remove titles
    name = re.sub(r'\b(to|mr|ms|mrs|shri|smt|dr|candidate)\.?\s+', '', name, flags=re.IGNORECASE)
    # Lowercase and keep only letters/spaces
    cleaned = re.sub(r'[^a-zA-Z\s]', '', name.lower())
    return " ".join(cleaned.split())

def match_names(name1, name2):
    """
    Compares two names using a token-based match to handle initials and middle names.
    Returns True if the names match, False otherwise.
    """
    n1 = normalize_name(name1)
    n2 = normalize_name(name2)
    
    if not n1 or not n2:
        return False
        
    # Exact match
    if n1 == n2:
        return True
        
    tokens1 = n1.split()
    tokens2 = n2.split()
    
    # Filter out single-letter tokens (initials)
    full_tokens1 = {t for t in tokens1 if len(t) > 1}
    full_tokens2 = {t for t in tokens2 if len(t) > 1}
    
    # Initials sets
    initials1 = {t[0] for t in tokens1}
    initials2 = {t[0] for t in tokens2}
    
    # If they don't even share a single initial character, they don't match
    if not initials1.intersection(initials2):
        return False
        
    # If either has no full tokens, we do a basic initials check
    if not full_tokens1 or not full_tokens2:
        return True
        
    # Find common full tokens
    common_full = full_tokens1.intersection(full_tokens2)
    if not common_full:
        # If they don't share any full token, check if one is a substring of another
        if n1 in n2 or n2 in n1:
            return True
        return False
        
    # Check for conflicts:
    # If name1 has a full token not in common_full, and name2 has a full token not in common_full,
    # then they have conflicting different names (like Verma vs Sharma).
    remaining1 = full_tokens1 - common_full
    remaining2 = full_tokens2 - common_full
    
    if remaining1 and remaining2:
        # Both have unique full tokens that are different -> mismatch!
        return False
        
    return True

def verify_application(email_name, phone, domain, 
                       aadhaar_data, college_id_data, offer_letter_data,
                       has_aadhaar_file, has_college_id_file, has_offer_letter_file):
    """
    Evaluates verification rules and returns a tuple (status, reason_details).
    
    Rules:
    - Missing any file -> 'Missing Information'
    - Name mismatch between Email Name and any document Name -> 'Rejected'
    - Names match, all files present, but details (Aadhaar number, Register number, College name, Offer Signature) missing -> 'Pending'
    - Everything present and matching -> 'Approved'
    """
    reasons = []
    
    # Rule 1: Check if any required document is missing
    missing_docs = []
    if not has_aadhaar_file:
        missing_docs.append("Aadhaar Card")
    if not has_college_id_file:
        missing_docs.append("College ID")
    if not has_offer_letter_file:
        missing_docs.append("Offer Letter")
        
    if missing_docs:
        return "Missing Information", f"Missing documents: {', '.join(missing_docs)}"

    # Retrieve names extracted from documents
    aadhaar_name = aadhaar_data.get('student_name')
    college_name_val = college_id_data.get('college_name')
    college_student_name = college_id_data.get('student_name')
    offer_student_name = offer_letter_data.get('student_name')
    
    # Retrieve numbers and details
    aadhaar_num = aadhaar_data.get('aadhaar_number')
    register_num = college_id_data.get('register_number')
    signature_present = offer_letter_data.get('signature_presence', False)

    # Rule 2: Check Name Comparisons (Mismatch -> Rejected)
    mismatches = []
    
    # Compare Email Name vs Aadhaar Name
    if aadhaar_name and not match_names(email_name, aadhaar_name):
        mismatches.append(f"Aadhaar Name ('{aadhaar_name}')")
        
    # Compare Email Name vs College ID Name
    if college_student_name and not match_names(email_name, college_student_name):
        mismatches.append(f"College ID Name ('{college_student_name}')")
        
    # Compare Email Name vs Offer Letter Name
    if offer_student_name and not match_names(email_name, offer_student_name):
        mismatches.append(f"Offer Letter Name ('{offer_student_name}')")
        
    if mismatches:
        return "Rejected", f"Name mismatch on: {', '.join(mismatches)} (Email Name: '{email_name}')"

    # Rule 3: Check detail existence (Missing fields -> Pending)
    missing_fields = []
    if not aadhaar_num:
        missing_fields.append("Aadhaar Number")
    elif not re.match(r'^\d{12}$', str(aadhaar_num)):
        # Invalid Aadhaar format
        missing_fields.append("Valid 12-digit Aadhaar Number")
        
    if not register_num:
        missing_fields.append("College Register/Roll Number")
        
    if not college_name_val:
        missing_fields.append("College Name")
        
    if not signature_present:
        missing_fields.append("Offer Letter Signature")

    if not aadhaar_name:
        missing_fields.append("Aadhaar Student Name")
    if not college_student_name:
        missing_fields.append("College ID Student Name")
    if not offer_student_name:
        missing_fields.append("Offer Letter Student Name")

    if missing_fields:
        return "Pending", f"Review required. Could not extract: {', '.join(missing_fields)}"

    # If all checks pass
    return "Approved", "All verification checks passed successfully."

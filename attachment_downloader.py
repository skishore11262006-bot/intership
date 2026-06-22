import os
import base64

UPLOAD_BASE_DIR = 'uploads'
CATEGORIES = {
    'aadhaar': ['aadhaar', 'adhar', 'uidai', 'national_id', 'identity'],
    'college_id': ['college', 'university', 'student_id', 'id_card', 'uni_id', 'roll', 'reg', 'clg'],
    'offer_letter': ['offer', 'letter', 'appointment', 'signed', 'agreement', 'internship_letter']
}

def classify_filename(filename):
    """Classify the attachment based on its filename keywords."""
    filename_lower = filename.lower()
    
    # Check Offer Letter keywords first since it's a specific letter
    for keyword in CATEGORIES['offer_letter']:
        if keyword in filename_lower:
            return 'offer_letter'
            
    # Check College ID keywords
    for keyword in CATEGORIES['college_id']:
        if keyword in filename_lower:
            return 'college_id'
            
    # Check Aadhaar keywords
    for keyword in CATEGORIES['aadhaar']:
        if keyword in filename_lower:
            return 'aadhaar'
            
    # Heuristics for direct "id" in name
    if 'id' in filename_lower:
        # If it contains "card" or "clg" or "student", it's likely college_id
        if any(x in filename_lower for x in ['card', 'clg', 'student', 'roll', 'reg']):
            return 'college_id'
        else:
            return 'aadhaar' # Default ID to Aadhaar
            
    return 'unknown'

def download_attachment(service, user_id, message_id, attachment_id, filename):
    """
    Downloads an attachment from a Gmail message using Gmail API.
    Saves it to the appropriate subfolder based on classification.
    Returns the final saved file path relative to the project directory.
    """
    try:
        attachment = service.users().messages().attachments().get(
            userId=user_id, messageId=message_id, id=attachment_id
        ).execute()
        
        file_data = base64.urlsafe_b64decode(attachment['data'].encode('UTF-8'))
        
        category = classify_filename(filename)
        # If unknown, keep it in the base uploads directory
        if category != 'unknown':
            target_dir = os.path.join(UPLOAD_BASE_DIR, category)
        else:
            target_dir = UPLOAD_BASE_DIR
            
        if not os.path.exists(target_dir):
            os.makedirs(target_dir)
            
        # Clean filename to avoid path traversal and prefix with Gmail ID to ensure uniqueness
        safe_filename = "".join([c for c in filename if c.isalpha() or c.isdigit() or c in ['.', '_', '-']]).strip()
        final_filename = f"{message_id}_{safe_filename}"
        file_path = os.path.join(target_dir, final_filename)
        
        with open(file_path, 'wb') as f:
            f.write(file_data)
            
        print(f"Downloaded and saved attachment: {file_path} (Classified as: {category})")
        return category, file_path
        
    except Exception as e:
        print(f"Error downloading attachment {filename}: {str(e)}")
        return 'error', None

import os
import re
import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from attachment_downloader import download_attachment

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

def get_gmail_service():
    """Authenticate and return the Gmail API service instance."""
    creds = None
    if os.path.exists('token.json'):
        try:
            creds = Credentials.from_authorized_user_file('token.json', SCOPES)
        except Exception as e:
            print(f"Error loading token.json: {e}")
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"Error refreshing credentials: {e}")
                creds = None
        
        if not creds:
            if not os.path.exists('credentials.json'):
                print("credentials.json not found! Please download OAuth credentials from Google Developer Console.")
                return None
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
            
        with open('token.json', 'w') as token:
            token.write(creds.to_json())

    return build('gmail', 'v1', credentials=creds)

def parse_sender_info(from_header):
    """Extract name and email address from the From header."""
    # Pattern to match "Name <email@domain.com>" or just "email@domain.com"
    match = re.match(r'(?:"?([^"]*)"?\s)?(?:<)?([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})(?:>)?', from_header)
    if match:
        name = match.group(1) or ""
        email = match.group(2)
        return name.strip(), email.strip()
    return "", from_header.strip()

def get_email_body(payload):
    """Recursively traverse the Gmail payload to extract the text body."""
    body = ""
    if 'parts' in payload:
        for part in payload['parts']:
            mime_type = part.get('mimeType')
            if mime_type == 'text/plain':
                data = part.get('body', {}).get('data', '')
                import base64
                body += base64.urlsafe_b64decode(data.encode('UTF-8')).decode('UTF-8', errors='ignore')
            elif mime_type == 'text/html':
                # Store html but prefer text if available
                data = part.get('body', {}).get('data', '')
                import base64
                body += base64.urlsafe_b64decode(data.encode('UTF-8')).decode('UTF-8', errors='ignore')
            elif 'parts' in part:
                body += get_email_body(part)
    else:
        # Single part message
        data = payload.get('body', {}).get('data', '')
        if data:
            import base64
            body = base64.urlsafe_b64decode(data.encode('UTF-8')).decode('UTF-8', errors='ignore')
            
    # Clean up HTML tags if body contains HTML
    body_clean = re.sub(r'<[^>]+>', '\n', body)
    return body_clean

def extract_fields_from_body(body, sender_name):
    """
    Extracts name, phone, and domain from the email body text.
    Uses regex patterns and falls back to sender name if body doesn't specify name.
    """
    # Clean up whitespace
    body_lines = [line.strip() for line in body.split('\n') if line.strip()]
    body_text = "\n".join(body_lines)
    
    # 1. Student Name
    name = ""
    name_patterns = [
        r'(?:name|student name)\s*:\s*([a-zA-Z\s]{2,50})',
        r'my name is\s+([a-zA-Z\s]{2,50})',
        r'i am\s+([a-zA-Z\s]{2,50})'
    ]
    for pattern in name_patterns:
        match = re.search(pattern, body_text, re.IGNORECASE)
        if match:
            name = match.group(1).strip()
            break
    if not name:
        name = sender_name # Fallback to sender name
        
    # 2. Phone Number
    phone = ""
    phone_patterns = [
        r'(?:phone|mobile|contact|tel)\s*(?:number|no)?\s*[:\-]?\s*([+]?[0-9\s-]{10,15})',
        r'\b([+]?[0-9]{1,3}[-\s]?)?[0-9]{10}\b'
    ]
    for pattern in phone_patterns:
        match = re.search(pattern, body_text, re.IGNORECASE)
        if match:
            # Clean non-digits from the matching phone number except '+'
            raw_phone = match.group(1) if len(match.groups()) > 0 and match.group(1) else match.group(0)
            phone = "".join([c for c in raw_phone if c.isdigit() or c == '+'])
            break
            
    # 3. Domain Applied
    domain = ""
    domain_patterns = [
        r'(?:domain|position|role|applied for)\s*:\s*([a-zA-Z\s\+\#\.\-]{2,40})',
        r'domain of\s+([a-zA-Z\s\+\#\.\-]{2,40})',
        r'applying for\s+([a-zA-Z\s\+\#\.\-]{2,40})\s+internship',
        r'internship in\s+([a-zA-Z\s\+\#\.\-]{2,40})'
    ]
    for pattern in domain_patterns:
        match = re.search(pattern, body_text, re.IGNORECASE)
        if match:
            domain = match.group(1).strip()
            break
            
    # Standardize common domains
    if domain:
        domain_lower = domain.lower()
        if 'web' in domain_lower:
            domain = 'Web Development'
        elif 'python' in domain_lower or 'machine' in domain_lower or 'ai' in domain_lower:
            domain = 'Python / AI Developer'
        elif 'data' in domain_lower:
            domain = 'Data Science'
        elif 'java' in domain_lower:
            domain = 'Java Developer'
            
    return name, phone, domain

def sync_emails():
    """
    Syncs email applications from Gmail.
    Returns a list of parsed applications.
    """
    service = get_gmail_service()
    if not service:
        print("Gmail service could not be initialized.")
        return []

    # Search for emails with Internship Application in subject
    query = 'subject:"Internship Application"'
    results = service.users().messages().list(userId='me', q=query).execute()
    messages = results.get('messages', [])
    
    parsed_apps = []
    
    for msg in messages:
        try:
            msg_id = msg['id']
            msg_details = service.users().messages().get(userId='me', id=msg_id).execute()
            
            # Extract headers
            headers = msg_details['payload']['headers']
            subject = ""
            from_header = ""
            date_header = ""
            for h in headers:
                if h['name'] == 'Subject':
                    subject = h['value']
                elif h['name'] == 'From':
                    from_header = h['value']
                elif h['name'] == 'Date':
                    date_header = h['value']
            
            sender_name, sender_email = parse_sender_info(from_header)
            
            # Extract Date
            try:
                # Format: Mon, 22 Jun 2026 19:07:17 +0530
                # We can store raw or parse
                date_str = date_header
            except Exception:
                date_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                
            body = get_email_body(msg_details['payload'])
            student_name, phone, domain = extract_fields_from_body(body, sender_name)
            
            # Download attachments
            attachments_dict = {
                'aadhaar': None,
                'college_id': None,
                'offer_letter': None
            }
            
            parts = msg_details['payload'].get('parts', [])
            # Helper to recursively look for attachments
            def process_parts(parts_list):
                for part in parts_list:
                    filename = part.get('filename')
                    if filename:
                        attachment_id = part.get('body', {}).get('attachmentId')
                        if attachment_id:
                            cat, path = download_attachment(service, 'me', msg_id, attachment_id, filename)
                            if cat in attachments_dict:
                                attachments_dict[cat] = path
                    elif 'parts' in part:
                        process_parts(part['parts'])
                        
            process_parts(parts)
            
            parsed_apps.append({
                'gmail_id': msg_id,
                'date': date_str,
                'student_name': student_name,
                'phone': phone,
                'domain': domain,
                'email': sender_email,
                'attachments': attachments_dict
            })
            
        except Exception as e:
            print(f"Error processing email message {msg.get('id')}: {str(e)}")
            
    return parsed_apps

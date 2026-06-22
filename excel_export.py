import sqlite3
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

def generate_excel_report(db_path, output_path):
    """
    Queries the SQLite database and generates a beautifully formatted Excel report.
    Returns the file path on success, or None on failure.
    """
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Select target columns as requested
        cursor.execute('''
            SELECT date, student_name, register_number, college_name, 
                   aadhaar_number, gmail_id, phone, domain, status 
            FROM applications
            ORDER BY date DESC
        ''')
        rows = cursor.fetchall()
        conn.close()
        
        # Create Workbook
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Verified Applications"
        
        # Make gridlines visible
        ws.views.sheetView[0].showGridLines = True
        
        # Header list
        headers = [
            "Date", "Student Name", "Register Number", "College Name", 
            "Aadhaar Number", "Gmail ID", "Phone", "Domain", "Status"
        ]
        
        # Styles
        font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        fill_header = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid") # Deep navy
        alignment_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
        alignment_left = Alignment(horizontal="left", vertical="center")
        
        thin_side = Side(border_style="thin", color="D3D3D3")
        thin_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
        
        # Write headers
        for col_idx, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = alignment_center
            cell.border = thin_border
            
        # Write rows
        font_data = Font(name="Calibri", size=11)
        fill_approved = PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid") # soft green
        fill_rejected = PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid") # soft red
        fill_pending = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid") # soft yellow
        fill_missing = PatternFill(start_color="E2E3E5", end_color="E2E3E5", fill_type="solid") # soft gray
        
        for row_idx, row_data in enumerate(rows, 2):
            for col_idx, value in enumerate(row_data, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.font = font_data
                cell.border = thin_border
                
                # Alignments
                if col_idx in [1, 5, 6, 7]: # Date, Aadhaar, Gmail ID, Phone
                    cell.alignment = alignment_center
                elif col_idx == 9: # Status
                    cell.alignment = alignment_center
                    status_val = str(value).lower()
                    if 'approved' in status_val:
                        cell.fill = fill_approved
                    elif 'rejected' in status_val:
                        cell.fill = fill_rejected
                    elif 'pending' in status_val:
                        cell.fill = fill_pending
                    elif 'missing' in status_val:
                        cell.fill = fill_missing
                else:
                    cell.alignment = alignment_left
                    
        # Auto-adjust column widths
        for col in ws.columns:
            max_len = 0
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            for cell in col:
                val_str = str(cell.value or '')
                if len(val_str) > max_len:
                    max_len = len(val_str)
            # Add padding
            ws.column_dimensions[col_letter].width = max(max_len + 4, 12)
            
        # Freeze top row
        ws.freeze_panes = "A2"
        
        wb.save(output_path)
        print(f"Excel report successfully generated: {output_path}")
        return output_path
        
    except Exception as e:
        print(f"Error generating Excel report: {str(e)}")
        return None

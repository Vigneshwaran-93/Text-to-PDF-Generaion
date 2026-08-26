import os
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from document_parsers.list_of_directors import ListOfDirectorsModel
from document_parsers.form_48 import Form48Model

def generate_directors_pdf(data: ListOfDirectorsModel, output_path: str):
    """
    Generates a professional PDF for the List of Directors.
    """
    doc = SimpleDocTemplate(
        output_path, 
        pagesize=letter,
        rightMargin=54, 
        leftMargin=54,
        topMargin=54, 
        bottomMargin=54
    )
    story = []
    styles = getSampleStyleSheet()
    
    # Custom styles
    company_title_style = ParagraphStyle(
        'CompanyTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=16,
        leading=20,
        alignment=1,  # Center
        spaceAfter=4
    )
    
    company_addr_style = ParagraphStyle(
        'CompanyAddr',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12,
        alignment=1,  # Center
        spaceAfter=15
    )
    
    doc_title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=18,
        alignment=1,  # Center
        spaceBefore=15,
        spaceAfter=15
    )
    
    body_style = ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        spaceAfter=10
    )
    
    table_header_style = ParagraphStyle(
        'TableHeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=12,
        textColor=colors.whitesmoke
    )
    
    table_cell_style = ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12
    )

    # 1. Company Name and Address
    story.append(Paragraph(data.company_name, company_title_style))
    story.append(Paragraph(data.company_address, company_addr_style))
    story.append(Spacer(1, 10))
    
    # 2. Date (Format from YYYY-MM-DD to e.g. 17th July, 2026 if applicable)
    date_str = data.date
    import re
    import datetime
    if re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        try:
            dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
            day = dt.day
            suffix = "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
            date_str = f"{day}{suffix} {dt.strftime('%B')}, {dt.year}"
        except Exception:
            pass

    story.append(Paragraph(f"<b>Date:</b> {date_str}", body_style))
    story.append(Spacer(1, 10))
    
    # 3. Recipient ("To, ...") - constrained to 30% of printable area width (504 * 0.3 = 151.2 pt)
    recipient_elements = [
        Paragraph("<b>To,</b>", body_style),
        Paragraph(data.recipient_name, body_style)
    ]
    if data.recipient_address:
        recipient_elements.append(Paragraph(data.recipient_address, body_style))
        
    to_table = Table([[recipient_elements, ""]], colWidths=[151.2, 352.8])
    to_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(to_table)
    story.append(Spacer(1, 15))
    
    # 4. Document Title
    story.append(Paragraph("LIST OF ALL DIRECTORS", doc_title_style))
    
    # 5. Directors Table
    # Table headers
    table_data = [[
        Paragraph("<b>Sr. No.</b>", table_header_style),
        Paragraph("<b>Name</b>", table_header_style),
        Paragraph("<b>DIN Number</b>", table_header_style),
        Paragraph("<b>Designation</b>", table_header_style)
    ]]
    
    # Add director rows
    for d in data.directors:
        table_data.append([
            Paragraph(str(d.sr_no), table_cell_style),
            Paragraph(d.name, table_cell_style),
            Paragraph(d.din, table_cell_style),
            Paragraph(d.designation, table_cell_style)
        ])
        
    # Column widths summing up to 504 pt (printable width of letter page with 54pt margins: 612 - 108 = 504)
    col_widths = [45, 175, 110, 174]
    t = Table(table_data, colWidths=col_widths)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#2C3E50")),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
        ('TOPPADDING', (0, 0), (-1, 0), 8),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
        ('TOPPADDING', (0, 1), (-1, -1), 6),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor("#BDC3C7")),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9F9")]),
    ]))
    story.append(t)
    story.append(Spacer(1, 40))
    
    # 6. Signatories at the bottom (two column layout)
    sig_row_names = []
    for sig in data.signatories:
        sig_row_names.append(Paragraph(f"<b>For {data.company_name}</b><br/><br/><br/>{sig.name}<br/>{sig.designation}", body_style))
        
    sig_table_data = []
    for idx in range(0, len(sig_row_names), 2):
        row = sig_row_names[idx:idx+2]
        if len(row) == 1:
            row.append("")
        sig_table_data.append(row)
        
    if sig_table_data:
        sig_table = Table(sig_table_data, colWidths=[252, 252])
        sig_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
        ]))
        story.append(KeepTogether(sig_table))
        
    doc.build(story)


def generate_form_48_pdf(data: Form48Model, output_path: str):
    """
    Generates a professional Form 48 agent authorization letter.
    """
    doc = SimpleDocTemplate(
        output_path, 
        pagesize=letter,
        rightMargin=54, 
        leftMargin=54,
        topMargin=54, 
        bottomMargin=54
    )
    story = []
    styles = getSampleStyleSheet()
    
    title_style = ParagraphStyle(
        'FormTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=18,
        alignment=1,  # Center
        spaceAfter=4
    )
    
    subtitle_style = ParagraphStyle(
        'FormSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=14,
        alignment=1,  # Center
        spaceAfter=15
    )
    
    body_style = ParagraphStyle(
        'FormBody',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10.5,
        leading=16,
        spaceAfter=12,
        alignment=4  # Justified
    )
    
    left_align_style = ParagraphStyle(
        'LeftAlign',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        spaceAfter=8
    )
    
    right_align_style = ParagraphStyle(
        'RightAlign',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        alignment=2,  # Right
        spaceAfter=8
    )

    # 1. Header/Titles
    story.append(Paragraph("FORM TM - M", title_style))
    story.append(Paragraph("THE TRADE MARKS ACT, 1999", subtitle_style))
    story.append(Paragraph("Form of Authorisation of an Agent<br/>(Section 145 and Rule 19)", subtitle_style))
    story.append(Spacer(1, 15))
    
    # 2. Recipient
    story.append(Paragraph("<b>To,</b>", left_align_style))
    story.append(Paragraph("The Registrar of Trade Marks,", left_align_style))
    story.append(Paragraph(data.trademark_registry or "Trademark Registry,", left_align_style))
    story.append(Spacer(1, 15))
    
    # 3. Main Authorization text
    body_text = (
        f"I, <b>{data.applicant_name}</b>, having address <b>{data.applicant_address}</b> do hereby "
        f"authorise, <b>{data.agent_name}</b>, <b>{data.agent_qualification}</b> having his office at "
        f"<b>{data.agent_office}</b>, to act, whether jointly or severally, as our agent for filing "
        f"application(s) for registration of trademark(s) and prosecuting applications for registration of "
        f"trademarks in all classes, oppositions, renewals, restorations, recordals of assignments, "
        f"licensing, recordal of registered users, no objection certificate and all proceedings before "
        f"the Registrar of Trade Marks or the Government of India and all acts, deeds and things (including "
        f"appointment of substitute or substitutes) as the said attorneys may deem necessary or expedient "
        f"in connection therewith or incidental thereto. Request that all notices, requisitions and "
        f"communications relating thereto may be sent to the Advocate at the above address. We hereby "
        f"revoke all previous authorizations, if any, in respect of trademark(s) and service mark(s) by the "
        f"company and hereby undertake to ratify and confirm whatsoever the said agent(s) shall lawfully "
        f"do or cause to be done by virtue of these presents."
    )
    story.append(Paragraph(body_text, body_style))
    story.append(Spacer(1, 40))
    
    # 4. Sign-off and Date section (aligned using a Table)
    date_str = data.date
    import re
    import datetime
    if re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        try:
            dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
            date_str = dt.strftime("%d/%m/%Y")
        except Exception:
            pass

    bottom_data = [
        [
            Paragraph(f"<b>Date:</b> {date_str}", left_align_style), 
            Paragraph(f"<b>Signature:</b><br/><br/><br/>________________________<br/><b>{data.signatory_name}</b><br/>Authorized Signatory", right_align_style)
        ]
    ]
    bottom_table = Table(bottom_data, colWidths=[252, 252])
    bottom_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (0, 0), 'LEFT'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(KeepTogether(bottom_table))
    
    doc.build(story)

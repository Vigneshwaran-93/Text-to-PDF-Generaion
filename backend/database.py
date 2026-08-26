import sqlite3
import os
import json

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create templates table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS templates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        fields_schema TEXT NOT NULL,
        layout_template TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # Check if we need to seed the default templates
    cursor.execute("SELECT COUNT(*) FROM templates")
    if cursor.fetchone()[0] == 0:
        print("Seeding database with default templates...")
        
        # 1. List of Directors Template
        directors_schema = {
            "fields": [
                {"name": "company_name", "type": "string", "label": "Company Name", "required": True, "placeholder": "Bluepeak Industries Private Limited"},
                {"name": "company_address", "type": "textarea", "label": "Company Address", "required": True, "placeholder": "402, Orchid Business Park, Baner Road, Pune..."},
                {"name": "date", "type": "date", "label": "Date", "required": True},
                {"name": "recipient_name", "type": "string", "label": "Recipient Name", "required": True, "placeholder": "Raise Securities Pvt Ltd"},
                {"name": "recipient_address", "type": "textarea", "label": "Recipient Address", "required": True, "placeholder": "22nd Floor, 63 GMA Gold Medal Avenue, S V Road..."},
                {
                    "name": "directors",
                    "type": "table",
                    "label": "Directors List",
                    "columns": [
                        {"name": "sr_no", "type": "number", "label": "Sr No", "hidden": True},
                        {"name": "name", "type": "string", "label": "Name", "required": True, "placeholder": "Rohit Ashok Deshmukh"},
                        {"name": "designation", "type": "string", "label": "Designation", "required": True, "placeholder": "Managing Director"},
                        {"name": "din", "type": "string", "label": "DIN", "required": True, "pattern": "^[0-9]{8}$", "placeholder": "01234567"}
                    ]
                },
                {
                    "name": "signatories",
                    "type": "table",
                    "label": "Authorized Signatories",
                    "columns": [
                        {"name": "name", "type": "string", "label": "Name", "required": True, "placeholder": "Mr./Mrs. Rohit Ashok Deshmukh"},
                        {"name": "designation", "type": "string", "label": "Designation", "required": True, "placeholder": "Director"}
                    ]
                }
            ]
        }
        
        directors_layout = {
            "elements": [
                {
                    "type": "paragraph",
                    "text": "{{ company_name }}",
                    "style": {
                        "fontName": "Helvetica-Bold",
                        "fontSize": 16,
                        "leading": 20,
                        "alignment": "center",
                        "spaceAfter": 4
                    }
                },
                {
                    "type": "paragraph",
                    "text": "{{ company_address }}",
                    "style": {
                        "fontName": "Helvetica",
                        "fontSize": 9,
                        "leading": 12,
                        "alignment": "center",
                        "spaceAfter": 15
                    }
                },
                {
                    "type": "spacer",
                    "height": 10
                },
                {
                    "type": "paragraph",
                    "text": "<b>Date:</b> {{ date | format_date_long }}",
                    "style": {
                        "fontName": "Helvetica",
                        "fontSize": 10,
                        "leading": 14,
                        "spaceAfter": 10
                    }
                },
                {
                    "type": "spacer",
                    "height": 10
                },
                {
                    "type": "columns",
                    "colWidths": [151.2, 352.8],
                    "cols": [
                        [
                            {
                                "type": "paragraph",
                                "text": "<b>To,</b>",
                                "style": {
                                    "fontName": "Helvetica",
                                    "fontSize": 10,
                                    "leading": 14,
                                    "spaceAfter": 8
                                }
                            },
                            {
                                "type": "paragraph",
                                "text": "{{ recipient_name }}",
                                "style": {
                                    "fontName": "Helvetica",
                                    "fontSize": 10,
                                    "leading": 14,
                                    "spaceAfter": 4
                                }
                            },
                            {
                                "type": "paragraph",
                                "text": "{{ recipient_address }}",
                                "style": {
                                    "fontName": "Helvetica",
                                    "fontSize": 10,
                                    "leading": 14,
                                    "spaceAfter": 8
                                }
                            }
                        ],
                        []
                    ]
                },
                {
                    "type": "spacer",
                    "height": 15
                },
                {
                    "type": "paragraph",
                    "text": "LIST OF ALL DIRECTORS",
                    "style": {
                        "fontName": "Helvetica-Bold",
                        "fontSize": 14,
                        "leading": 18,
                        "alignment": "center",
                        "spaceBefore": 15,
                        "spaceAfter": 15
                    }
                },
                {
                    "type": "table",
                    "headers": ["Sr. No.", "Name", "DIN Number", "Designation"],
                    "colWidths": [45, 175, 110, 174],
                    "data_key": "directors",
                    "columns": ["sr_no", "name", "din", "designation"],
                    "style": {
                        "headerBackground": "#2C3E50",
                        "gridColor": "#BDC3C7",
                        "rowBackgrounds": ["#FFFFFF", "#F8F9F9"]
                    }
                },
                {
                    "type": "spacer",
                    "height": 40
                },
                {
                    "type": "signatory_grid",
                    "data_key": "signatories",
                    "text_template": "<b>For {{ company_name }}</b><br/><br/><br/>{{ name }}<br/>{{ designation }}",
                    "colWidths": [252, 252]
                }
            ]
        }
        
        # 2. Form 48 Template
        form_48_schema = {
            "fields": [
                {"name": "applicant_name", "type": "string", "label": "Applicant Name", "required": True, "placeholder": "Sivakrishnan"},
                {"name": "applicant_address", "type": "textarea", "label": "Applicant Address", "required": True, "placeholder": "Dhanamal Street"},
                {"name": "agent_name", "type": "string", "label": "Agent Name", "required": True, "placeholder": "Vanchinathan"},
                {"name": "agent_qualification", "type": "string", "label": "Agent Qualification", "required": True, "placeholder": "Advocate"},
                {"name": "agent_office", "type": "string", "label": "Agent Office", "required": True, "placeholder": "Indiafilings"},
                {"name": "date", "type": "date", "label": "Date", "required": True},
                {"name": "signatory_name", "type": "string", "label": "Signatory Name", "required": True, "placeholder": "Sivakrishnan"},
                {"name": "trademark_registry", "type": "string", "label": "Trademark Registry", "required": True, "placeholder": "Trademark Registry, Chennai"}
            ]
        }
        
        form_48_layout = {
            "elements": [
                {
                    "type": "paragraph",
                    "text": "FORM TM - M",
                    "style": {
                        "fontName": "Helvetica-Bold",
                        "fontSize": 14,
                        "leading": 18,
                        "alignment": "center",
                        "spaceAfter": 4
                    }
                },
                {
                    "type": "paragraph",
                    "text": "THE TRADE MARKS ACT, 1999",
                    "style": {
                        "fontName": "Helvetica-Bold",
                        "fontSize": 10,
                        "leading": 14,
                        "alignment": "center",
                        "spaceAfter": 15
                    }
                },
                {
                    "type": "paragraph",
                    "text": "Form of Authorisation of an Agent<br/>(Section 145 and Rule 19)",
                    "style": {
                        "fontName": "Helvetica-Bold",
                        "fontSize": 10,
                        "leading": 14,
                        "alignment": "center",
                        "spaceAfter": 15
                    }
                },
                {
                    "type": "spacer",
                    "height": 15
                },
                {
                    "type": "paragraph",
                    "text": "<b>To,</b>",
                    "style": {
                        "fontName": "Helvetica",
                        "fontSize": 10,
                        "leading": 14,
                        "spaceAfter": 8
                    }
                },
                {
                    "type": "paragraph",
                    "text": "The Registrar of Trade Marks,",
                    "style": {
                        "fontName": "Helvetica",
                        "fontSize": 10,
                        "leading": 14,
                        "spaceAfter": 8
                    }
                },
                {
                    "type": "paragraph",
                    "text": "{{ trademark_registry }}",
                    "style": {
                        "fontName": "Helvetica",
                        "fontSize": 10,
                        "leading": 14,
                        "spaceAfter": 8
                    }
                },
                {
                    "type": "spacer",
                    "height": 15
                },
                {
                    "type": "paragraph",
                    "text": "I, <b>{{ applicant_name }}</b>, having address <b>{{ applicant_address }}</b> do hereby authorise, <b>{{ agent_name }}</b>, <b>{{ agent_qualification }}</b> having his office at <b>{{ agent_office }}</b>, to act, whether jointly or severally, as our agent for filing application(s) for registration of trademark(s) and prosecuting applications for registration of trademarks in all classes, oppositions, renewals, restorations, recordals of assignments, licensing, recordal of registered users, no objection certificate and all proceedings before the Registrar of Trade Marks or the Government of India and all acts, deeds and things (including appointment of substitute or substitutes) as the said attorneys may deem necessary or expedient in connection therewith or incidental thereto. Request that all notices, requisitions and communications relating thereto may be sent to the Advocate at the above address. We hereby revoke all previous authorizations, if any, in respect of trademark(s) and service mark(s) by the company and hereby undertake to ratify and confirm whatsoever the said agent(s) shall lawfully do or cause to be done by virtue of these presents.",
                    "style": {
                        "fontName": "Helvetica",
                        "fontSize": 10.5,
                        "leading": 16,
                        "spaceAfter": 12,
                        "alignment": "justify"
                    }
                },
                {
                    "type": "spacer",
                    "height": 40
                },
                {
                    "type": "columns",
                    "colWidths": [252, 252],
                    "cols": [
                        [
                            {
                                "type": "paragraph",
                                "text": "<b>Date:</b> {{ date | format_date_slash }}",
                                "style": {
                                    "fontName": "Helvetica",
                                    "fontSize": 10,
                                    "leading": 14,
                                    "spaceAfter": 8
                                }
                            }
                        ],
                        [
                            {
                                "type": "paragraph",
                                "text": "<b>Signature:</b><br/><br/><br/>________________________<br/><b>{{ signatory_name }}</b><br/>Authorized Signatory",
                                "style": {
                                    "fontName": "Helvetica",
                                    "fontSize": 10,
                                    "leading": 14,
                                    "spaceAfter": 8,
                                    "alignment": "right"
                                }
                            }
                        ]
                    ]
                }
            ]
        }
        
        cursor.execute(
            "INSERT INTO templates (name, fields_schema, layout_template) VALUES (?, ?, ?)",
            ("List of Directors", json.dumps(directors_schema), json.dumps(directors_layout))
        )
        
        cursor.execute(
            "INSERT INTO templates (name, fields_schema, layout_template) VALUES (?, ?, ?)",
            ("Form 48 Agent Authorisation", json.dumps(form_48_schema), json.dumps(form_48_layout))
        )
        
        conn.commit()
        print("Default templates seeded successfully.")
        
    conn.close()

if __name__ == "__main__":
    init_db()

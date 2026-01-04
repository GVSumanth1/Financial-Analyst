from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
import pdfplumber
import json
import os
import re

app = Flask(__name__)
CORS(app)

# Configure upload folder
UPLOAD_FOLDER = 'uploads'
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

def extract_text_from_pdf(pdf_path):
    """Extract text from PDF using pdfplumber"""
    text = ""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text += page.extract_text() + "\n"
    except Exception as e:
        print(f"Error extracting PDF: {str(e)}")
        return None
    return text

def extract_financial_data(text):
    """Extract financial data from text using regex patterns"""
    return extract_financial_data_regex(text)

def extract_financial_data_regex(text):
    """Fallback regex-based extraction"""
    data = {
        "year": "2025",
        "revenue": 0,
        "cogs": 0,
        "gross_profit": 0,
        "operating_expenses": {},
        "operating_income": 0,
        "net_income": 0
    }
    
    # Try to find revenue
    revenue_patterns = [
        r'(?:Total\s+)?Revenue[:\s]+\$?\s*([\d,]+)',
        r'(?:Total\s+)?Sales[:\s]+\$?\s*([\d,]+)',
        r'Net\s+Revenue[:\s]+\$?\s*([\d,]+)'
    ]
    
    for pattern in revenue_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            data['revenue'] = float(match.group(1).replace(',', ''))
            break
    
    # Try to find COGS
    cogs_patterns = [
        r'Cost\s+of\s+(?:Goods\s+)?Sold[:\s]+\$?\s*([\d,]+)',
        r'COGS[:\s]+\$?\s*([\d,]+)',
        r'Cost\s+of\s+Sales[:\s]+\$?\s*([\d,]+)'
    ]
    
    for pattern in cogs_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            data['cogs'] = float(match.group(1).replace(',', ''))
            break
    
    # Calculate gross profit if not found
    data['gross_profit'] = data['revenue'] - data['cogs']
    
    # Try to find operating expenses
    opex_patterns = [
        (r'Marketing[:\s]+\$?\s*([\d,]+)', 'Marketing'),
        (r'R&D[:\s]+\$?\s*([\d,]+)', 'Research & Development'),
        (r'Research\s+and\s+Development[:\s]+\$?\s*([\d,]+)', 'Research & Development'),
        (r'General\s+and\s+Administrative[:\s]+\$?\s*([\d,]+)', 'General & Administrative'),
        (r'G&A[:\s]+\$?\s*([\d,]+)', 'General & Administrative'),
        (r'Salaries[:\s]+\$?\s*([\d,]+)', 'Salaries'),
        (r'Rent[:\s]+\$?\s*([\d,]+)', 'Rent')
    ]
    
    for pattern, category in opex_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            data['operating_expenses'][category] = float(match.group(1).replace(',', ''))
    
    # Try to find net income
    net_income_patterns = [
        r'Net\s+Income[:\s]+\$?\s*([\d,]+)',
        r'Net\s+Profit[:\s]+\$?\s*([\d,]+)'
    ]
    
    for pattern in net_income_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            data['net_income'] = float(match.group(1).replace(',', ''))
            break
    
    return data

def convert_to_sankey_data(financial_data):
    """Convert financial data to Sankey diagram format"""
    nodes = []
    links = []
    node_names = {}
    
    def get_node_index(name):
        if name not in node_names:
            node_names[name] = len(nodes)
            nodes.append({"name": name})
        return node_names[name]
    
    revenue = financial_data.get('revenue', 0)
    cogs = financial_data.get('cogs', 0)
    gross_profit = financial_data.get('gross_profit', 0)
    operating_expenses = financial_data.get('operating_expenses', {})
    net_income = financial_data.get('net_income', 0)
    
    # If no data extracted, create sample data
    if revenue == 0 and cogs == 0 and gross_profit == 0 and len(operating_expenses) == 0:
        # Create a sample diagram to show the structure
        revenue = 1000000
        cogs = 400000
        gross_profit = 600000
        operating_expenses = {
            "Marketing": 150000,
            "R&D": 100000,
            "General & Admin": 150000
        }
        net_income = 200000
        
        financial_data['revenue'] = revenue
        financial_data['cogs'] = cogs
        financial_data['gross_profit'] = gross_profit
        financial_data['operating_expenses'] = operating_expenses
        financial_data['net_income'] = net_income
        financial_data['note'] = 'Sample data shown - could not extract data from PDF'
    
    # Revenue flows
    if revenue > 0:
        revenue_idx = get_node_index("Total Revenue")
        
        # Revenue to COGS
        if cogs > 0:
            cogs_idx = get_node_index("Cost of Goods Sold")
            links.append({
                "source": revenue_idx,
                "target": cogs_idx,
                "value": cogs
            })
        
        # Revenue to Gross Profit
        if gross_profit > 0:
            gp_idx = get_node_index("Gross Profit")
            links.append({
                "source": revenue_idx,
                "target": gp_idx,
                "value": gross_profit
            })
            
            # Gross Profit to Operating Expenses
            total_opex = sum(operating_expenses.values())
            if total_opex > 0:
                for category, amount in operating_expenses.items():
                    if amount > 0:
                        opex_idx = get_node_index(category)
                        links.append({
                            "source": gp_idx,
                            "target": opex_idx,
                            "value": amount
                        })
            
            # Gross Profit to Net Income
            if net_income > 0:
                ni_idx = get_node_index("Net Income")
                links.append({
                    "source": gp_idx,
                    "target": ni_idx,
                    "value": net_income
                })
    
    return {
        "nodes": nodes,
        "links": links
    }

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400
    
    if not file.filename.endswith('.pdf'):
        return jsonify({"error": "Only PDF files are allowed"}), 400
    
    try:
        # Save the file
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
        file.save(filepath)
        
        # Extract text from PDF
        text = extract_text_from_pdf(filepath)
        if not text:
            return jsonify({"error": "Could not extract text from PDF"}), 400
        
        # Extract financial data
        financial_data = extract_financial_data(text)
        
        # Convert to Sankey format
        sankey_data = convert_to_sankey_data(financial_data)
        
        # Clean up uploaded file
        os.remove(filepath)
        
        return jsonify({
            "financial_data": financial_data,
            "sankey_data": sankey_data
        })
    
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)

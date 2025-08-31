# Table Summarizer Agent

Extract and merge tables from multiple documents using AI.

## Setup

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Set OpenAI API key:**
   ```bash
   # Create .env file
   echo "OPENAI_API_KEY=your-api-key-here" > .env
   ```

## How to Run

### Option 1: Generate PDF Report (Recommended)

```bash
python generate_pdf_report.py
```

This will:
- Process all sample documents
- Generate a formatted PDF report
- Show processing statistics

### Option 2: Basic Usage

```python
from agent import create_agent

# Create agent
agent = create_agent()

# Process documents
result = agent.process_documents([
    'document1.pdf',
    'document2.docx',
    'spreadsheet.xlsx'
])

# Save results
if result.success:
    agent.save_to_file(result.merged_table, 'output.pdf')
    print(f"✅ Merged {len(result.merged_table.rows)} rows")
else:
    print(f"❌ Error: {result.error_message}")
```

### Option 3: Quick Processing

```python
from agent import process_documents_quick

result = process_documents_quick(
    ['doc1.pdf', 'doc2.docx'],
    output_path='merged_table.pdf'
)
```

## Supported Formats

- **PDF** (`.pdf`) - Extracts tables from PDF files
- **Word** (`.docx`) - Extracts tables from Word documents
- **Excel** (`.xlsx`, `.xls`) - Processes spreadsheets
- **CSV** (`.csv`) - Imports CSV files

## Output Formats

- **PDF** - Formatted table report (use `.pdf` extension)
- **Markdown** - Simple text format (use `.md` extension)

## Examples

See sample documents in `sample_docs/` folder and run:

```bash
python example_usage.py
```
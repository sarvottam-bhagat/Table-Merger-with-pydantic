"""
Simple script to generate PDF reports from your documents

Usage:
    python generate_pdf_report.py
    
This will process all sample documents and create a PDF report.
"""

from dotenv import load_dotenv
load_dotenv()

import logging
from pathlib import Path
from agent import create_agent

def setup_logging():
    """Set up basic logging"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

def generate_pdf_report(document_paths, output_filename="table_report.pdf"):
    """
    Generate a PDF report from the given documents
    
    Args:
        document_paths: List of paths to documents to process
        output_filename: Name of the output PDF file
    """
    print(f"🤖 Generating PDF report from {len(document_paths)} documents...")
    print(f"📄 Output file: {output_filename}")
    
    # Create agent
    agent = create_agent()
    
    # Process documents and generate PDF
    result = agent.process_documents(
        document_paths=document_paths,
        output_path=output_filename  # .pdf extension triggers PDF generation
    )
    
    if result.success:
        print("✅ PDF report generated successfully!")
        print(f"📊 Merged table contains {len(result.merged_table.rows)} rows")
        print(f"🗑️ Removed {result.merged_table.duplicate_rows_removed} duplicate rows")
        print(f"⏱️ Processing time: {result.processing_time_seconds:.2f} seconds")
        print(f"📁 Report saved as: {output_filename}")
        
        # Show summary
        if result.merged_table.merge_summary:
            print(f"📝 Summary: {result.merged_table.merge_summary}")
            
    else:
        print(f"❌ Failed to generate PDF: {result.error_message}")
    
    return result.success

def main():
    """Main function"""
    setup_logging()
    
    # Example 1: Process all sample documents
    print("=" * 60)
    print("📋 Example 1: Processing all sample documents")
    print("=" * 60)
    
    sample_docs = [
        "sample_docs_3/Table Merging part 1.pdf",
        "sample_docs_3/Table Merging part 2.pdf",
        "sample_docs_3/Table Merging part 3.pdf",
        "sample_docs_3/Table Merging part 4.pdf"
    ]
    
    generate_pdf_report(sample_docs, "table_report3.pdf")
    print("\n🎉 All PDF reports generated!")
    print("\nGenerated files:")
    print("  • table_report.pdf")
    
    print("\n💡 Tips:")
    print("  • Use .pdf extension for PDF output")
    print("  • Use .md extension for Markdown output")
    print("  • Tables are automatically formatted for landscape orientation")
    print("  • Duplicate rows are intelligently removed using AI")

if __name__ == "__main__":
    main()

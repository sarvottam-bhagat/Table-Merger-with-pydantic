"""
PDF Generator for Table Summarizer Agent

This module provides functionality to generate properly formatted PDF reports
with tables from the merged table results.
"""

import pandas as pd
from typing import List, Optional
from pathlib import Path
from datetime import datetime
import logging

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.enums import TA_CENTER, TA_LEFT

from models import MergedTableResult

logger = logging.getLogger(__name__)


class PDFTableGenerator:
    """Generate PDF reports with properly formatted tables"""
    
    def __init__(self, page_size=None, orientation='portrait'):
        """
        Initialize PDF generator
        
        Args:
            page_size: Page size (default: A4)
            orientation: 'portrait' or 'landscape'
        """
        if page_size is None:
            page_size = landscape(A4) if orientation == 'landscape' else A4
        
        self.page_size = page_size
        self.orientation = orientation
        self.styles = getSampleStyleSheet()
        
        # Create custom styles
        self.title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=TA_CENTER
        )
        
        self.heading_style = ParagraphStyle(
            'CustomHeading',
            parent=self.styles['Heading2'],
            fontSize=12,
            spaceAfter=12,
            spaceBefore=12
        )
        
        self.normal_style = ParagraphStyle(
            'CustomNormal',
            parent=self.styles['Normal'],
            fontSize=10,
            spaceAfter=6
        )
    
    def generate_pdf_report(self, 
                          merged_result: MergedTableResult, 
                          output_path: str,
                          title: str = "Merged Table Report",
                          include_summary: bool = True) -> bool:
        """
        Generate a PDF report with the merged table
        
        Args:
            merged_result: The merged table result
            output_path: Path where to save the PDF
            title: Report title
            include_summary: Whether to include summary information
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Ensure output_path is a string
            output_path_str = str(output_path)

            # Create document
            doc = SimpleDocTemplate(
                output_path_str,
                pagesize=self.page_size,
                rightMargin=0.5*inch,
                leftMargin=0.5*inch,
                topMargin=0.75*inch,
                bottomMargin=0.5*inch
            )
            
            # Build content
            story = []
            
            # Title
            story.append(Paragraph(title, self.title_style))
            story.append(Spacer(1, 12))
            
            # Summary section
            if include_summary and merged_result.merge_summary:
                story.append(Paragraph("Summary", self.heading_style))
                story.append(Paragraph(merged_result.merge_summary, self.normal_style))
                story.append(Spacer(1, 12))
            
            # Metadata
            if merged_result.source_documents:
                story.append(Paragraph("Source Documents", self.heading_style))
                for source_doc in merged_result.source_documents:
                    story.append(Paragraph(f"• {Path(source_doc).name}", self.normal_style))
                story.append(Spacer(1, 12))
            
            # Statistics
            story.append(Paragraph("Processing Statistics", self.heading_style))
            stats_data = [
                f"Total Original Rows: {merged_result.total_original_rows}",
                f"Duplicate Rows Removed: {merged_result.duplicate_rows_removed}",
                f"Final Rows: {len(merged_result.rows)}",
            ]
            for stat in stats_data:
                story.append(Paragraph(stat, self.normal_style))
            story.append(Spacer(1, 20))
            
            # Main table
            story.append(Paragraph("Merged Table", self.heading_style))

            if merged_result.headers and merged_result.rows:
                table_data = self._prepare_table_data(merged_result)
                pdf_table = self._create_pdf_table(table_data)
                story.append(pdf_table)
            else:
                story.append(Paragraph("No table data available", self.normal_style))
            
            # Generation timestamp
            story.append(Spacer(1, 20))
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            story.append(Paragraph(f"Generated on: {timestamp}", self.normal_style))
            
            # Build PDF
            doc.build(story)
            logger.info(f"PDF report generated successfully: {output_path_str}")
            return True

        except Exception as e:
            logger.error(f"Error generating PDF report: {e}", exc_info=True)
            return False
    
    def _prepare_table_data(self, merged_result) -> List[List[str]]:
        """Prepare table data for PDF generation"""
        # Start with headers
        data = [merged_result.headers]

        # Add rows
        for row in merged_result.rows:
            # Ensure row has same length as headers
            padded_row = row + [""] * (len(merged_result.headers) - len(row))
            data.append(padded_row[:len(merged_result.headers)])

        return data
    
    def _create_pdf_table(self, data: List[List[str]]) -> Table:
        """Create a formatted PDF table with proper text wrapping"""
        if not data:
            return Table([["No data available"]])

        # Wrap long text in cells
        wrapped_data = self._wrap_table_data(data)

        # Calculate intelligent column widths
        col_widths = self._calculate_column_widths(data)

        # Create table with calculated widths
        table = Table(wrapped_data, colWidths=col_widths)

        # Apply styling
        table.setStyle(TableStyle([
            # Header row styling
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),  # Left align for better readability
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),  # Top align for wrapped text
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),

            # Data rows styling
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('TEXTCOLOR', (0, 1), (-1, -1), colors.black),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, -1), 8),

            # Grid and borders
            ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),

            # Alternating row colors
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.beige, colors.lightgrey]),
        ]))

        return table

    def _wrap_table_data(self, data: List[List[str]]) -> List[List[str]]:
        """Wrap long text in table cells"""
        wrapped_data = []

        for row in data:
            wrapped_row = []
            for cell in row:
                # Wrap text if it's too long
                if len(str(cell)) > 30:  # Wrap if longer than 30 characters
                    wrapped_text = self._wrap_text(str(cell), 30)
                    wrapped_row.append(wrapped_text)
                else:
                    wrapped_row.append(str(cell))
            wrapped_data.append(wrapped_row)

        return wrapped_data

    def _wrap_text(self, text: str, width: int) -> str:
        """Wrap text to specified width"""
        import textwrap
        return '\n'.join(textwrap.wrap(text, width=width))

    def _calculate_column_widths(self, data: List[List[str]]) -> List[float]:
        """Calculate intelligent column widths based on content"""
        if not data:
            return [1*inch]

        available_width = self.page_size[0] - 1*inch  # Account for margins
        num_cols = len(data[0])

        # Calculate relative widths based on content length
        col_lengths = []
        for col_idx in range(num_cols):
            max_length = 0
            for row in data[:10]:  # Sample first 10 rows
                if col_idx < len(row):
                    cell_length = len(str(row[col_idx]))
                    max_length = max(max_length, cell_length)
            col_lengths.append(max_length)

        # Normalize to available width
        total_length = sum(col_lengths)
        if total_length == 0:
            return [available_width / num_cols] * num_cols

        # Calculate proportional widths with minimum width constraints
        min_width = 0.8 * inch  # Minimum column width
        col_widths = []

        for length in col_lengths:
            proportional_width = (length / total_length) * available_width
            col_widths.append(max(proportional_width, min_width))

        # Adjust if total exceeds available width
        total_width = sum(col_widths)
        if total_width > available_width:
            scale_factor = available_width / total_width
            col_widths = [w * scale_factor for w in col_widths]

        return col_widths


def generate_pdf_from_result(merged_result: MergedTableResult,
                           output_path: str,
                           title: str = "Table Merge Report",
                           orientation: str = 'landscape') -> bool:
    """
    Convenience function to generate PDF from merged result
    
    Args:
        merged_result: The merged table result
        output_path: Path where to save the PDF
        title: Report title
        orientation: 'portrait' or 'landscape'
        
    Returns:
        True if successful, False otherwise
    """
    generator = PDFTableGenerator(orientation=orientation)
    return generator.generate_pdf_report(merged_result, output_path, title)

import pandas as pd
from typing import List, Dict, Any, Optional
from pathlib import Path
import logging
from abc import ABC, abstractmethod

from models import TableData, DocumentTables, DocumentFormat

# Import document processing libraries
try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

try:
    import PyPDF2
    import pdfplumber
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False

try:
    import openpyxl
    EXCEL_AVAILABLE = True
except ImportError:
    EXCEL_AVAILABLE = False

logger = logging.getLogger(__name__)


class BaseTableExtractor(ABC):
    """Abstract base class for table extractors"""
    
    @abstractmethod
    def extract_tables(self, document_path: str) -> DocumentTables:
        """Extract tables from a document"""
        pass
    
    @abstractmethod
    def supports_format(self, format: DocumentFormat) -> bool:
        """Check if extractor supports the given format"""
        pass


class DocxTableExtractor(BaseTableExtractor):
    """Extract tables from DOCX documents"""
    
    def supports_format(self, format: DocumentFormat) -> bool:
        return format == DocumentFormat.DOCX and DOCX_AVAILABLE
    
    def extract_tables(self, document_path: str) -> DocumentTables:
        if not DOCX_AVAILABLE:
            raise ImportError("python-docx is required for DOCX support. Install with: pip install python-docx")
        
        doc = Document(document_path)
        tables = []
        
        for table_index, table in enumerate(doc.tables):
            if len(table.rows) == 0:
                continue
                
            # Extract headers from first row
            headers = []
            first_row = table.rows[0]
            for cell in first_row.cells:
                headers.append(cell.text.strip())
            
            # Extract data rows (skip header row)
            rows = []
            for row in table.rows[1:]:
                row_data = []
                for cell in row.cells:
                    row_data.append(cell.text.strip())
                if any(row_data):  # Skip empty rows
                    rows.append(row_data)
            
            if headers and rows:
                table_data = TableData(
                    headers=headers,
                    rows=rows,
                    source_document=document_path,
                    table_index=table_index
                )
                tables.append(table_data)
        
        return DocumentTables(
            document_path=document_path,
            format=DocumentFormat.DOCX,
            tables=tables
        )


class PdfTableExtractor(BaseTableExtractor):
    """Extract tables from PDF documents using pdfplumber"""
    
    def supports_format(self, format: DocumentFormat) -> bool:
        return format == DocumentFormat.PDF and PDF_AVAILABLE
    
    def extract_tables(self, document_path: str) -> DocumentTables:
        if not PDF_AVAILABLE:
            raise ImportError("pdfplumber is required for PDF support. Install with: pip install pdfplumber")
        
        import pdfplumber
        tables = []
        
        with pdfplumber.open(document_path) as pdf:
            table_index = 0
            for page_num, page in enumerate(pdf.pages):
                page_tables = page.extract_tables()
                
                for table_data in page_tables:
                    if not table_data or len(table_data) < 2:
                        continue

                    # Process table to handle merged cells
                    processed_table = self._process_merged_cells(table_data)

                    # First row as headers
                    headers = [str(cell).strip() if cell else "" for cell in processed_table[0]]

                    # Remaining rows as data
                    rows = []
                    for row in processed_table[1:]:
                        row_data = [str(cell).strip() if cell else "" for cell in row]
                        if any(row_data):
                            rows.append(row_data)

                    if headers and rows and self._is_valid_table(headers, rows):
                        table = TableData(
                            headers=headers,
                            rows=rows,
                            source_document=document_path,
                            table_index=table_index
                        )
                        tables.append(table)
                        table_index += 1
        
        return DocumentTables(
            document_path=document_path,
            format=DocumentFormat.PDF,
            tables=tables
        )

    def _process_merged_cells(self, table_data: List[List]) -> List[List]:
        """Process table data to handle merged/spanned cells"""
        if not table_data:
            return table_data

        processed = []

        for row_idx, row in enumerate(table_data):
            processed_row = []

            for col_idx, cell in enumerate(row):
                cell_value = str(cell).strip() if cell else ""

                # If cell is empty, try to inherit from cell above (for vertically merged cells)
                if not cell_value and row_idx > 0 and col_idx < len(processed[row_idx - 1]):
                    prev_cell = processed[row_idx - 1][col_idx]
                    # Only inherit if the previous cell has a meaningful value
                    if prev_cell and not prev_cell.isspace():
                        cell_value = prev_cell

                processed_row.append(cell_value)

            processed.append(processed_row)

        # Post-process to handle specific patterns like "(b) (4)" spanning multiple rows
        processed = self._handle_spanning_values(processed)

        # Post-process to fix "vials" in separate columns
        processed = self._fix_vials_separation(processed)

        # Post-process to handle lot names with embedded "(b) (4)"
        processed = self._fix_lot_name_b4(processed)

        # Filter out invalid tables and clean up columns
        processed = self._filter_and_clean_tables(processed)

        return processed

    def _handle_spanning_values(self, table_data: List[List]) -> List[List]:
        """Handle specific patterns where values span multiple rows"""
        if not table_data or len(table_data) < 2:
            return table_data

        # Look for patterns like "(b) (4)" that should span multiple rows
        # But skip column 0 (lot names) to avoid interfering with lot names that contain "(b) (4)"
        for col_idx in range(1, len(table_data[0])):  # Start from column 1, not 0
            spanning_value = None

            for row_idx in range(len(table_data)):
                if col_idx < len(table_data[row_idx]):
                    cell_value = table_data[row_idx][col_idx]

                    # Check if this cell contains a spanning value pattern
                    if cell_value and ("(b) (4)" in cell_value):
                        spanning_value = "(b) (4)"
                        # Clean the cell to just contain "(b) (4)"
                        table_data[row_idx][col_idx] = spanning_value
                    elif spanning_value and not cell_value:
                        # Empty cell that should inherit the spanning value
                        table_data[row_idx][col_idx] = spanning_value
                    elif cell_value and spanning_value:
                        # Check if we should combine values (e.g., "(b) (4)" + "vials")
                        if "vials" in cell_value.lower():
                            # Combine "(b) (4)" with "vials" and put in lot size column
                            combined = f"{spanning_value} {cell_value}"
                            # Find the lot size column (usually column 3, but could be different)
                            lot_size_col = 3
                            if col_idx != lot_size_col and lot_size_col < len(table_data[row_idx]):
                                table_data[row_idx][lot_size_col] = combined
                                table_data[row_idx][col_idx] = ""  # Clear the vials from this column
                            else:
                                table_data[row_idx][col_idx] = combined
                        elif cell_value != spanning_value and not ("(b)" in cell_value):
                            # New value found that's not part of the pattern, reset spanning
                            spanning_value = None

        return table_data

    def _fix_vials_separation(self, table_data: List[List]) -> List[List]:
        """Fix cases where 'vials' appears in a separate column from '(b) (4)'"""
        if not table_data or len(table_data) < 2:
            return table_data

        for row_idx in range(len(table_data)):
            row = table_data[row_idx]

            # Look for "(b) (4)" in lot size column (usually column 3)
            lot_size_col = 3
            if lot_size_col < len(row) and "(b) (4)" in str(row[lot_size_col]):

                # Check subsequent columns for "vials"
                for col_idx in range(lot_size_col + 1, len(row)):
                    cell_value = str(row[col_idx]).strip()
                    if cell_value and "vials" in cell_value.lower():
                        # Combine "(b) (4)" with "vials"
                        combined = f"{row[lot_size_col]} {cell_value}"
                        table_data[row_idx][lot_size_col] = combined
                        table_data[row_idx][col_idx] = ""  # Clear the vials from this column
                        break

        return table_data

    def _fix_lot_name_b4(self, table_data: List[List]) -> List[List]:
        """Handle lot names that have '(b) (4)' embedded in them - keep (b)(4) with lot names"""
        if not table_data or len(table_data) < 2:
            return table_data

        for row_idx in range(len(table_data)):
            row = table_data[row_idx]

            # Check lot column (column 0) for embedded "(b) (4)"
            if len(row) > 0:
                lot_value = str(row[0]).strip()

                # Handle different patterns of "(b) (4)" in lot names
                if "(b) (4)" in lot_value:
                    # Case 1: "AMPDP-200022\n(b) (4)" - keep together but format nicely
                    if "\n(b) (4)" in lot_value:
                        # Replace newline with space for better formatting
                        formatted_lot = lot_value.replace("\n(b) (4)", " (b) (4)")
                        table_data[row_idx][0] = formatted_lot

                    # Case 2: "AMPDP-200022 (b) (4)" - already formatted correctly, keep as is
                    elif " (b) (4)" in lot_value:
                        # Already properly formatted, no change needed
                        pass

                    # Case 3: Just "(b) (4)" by itself in lot column
                    elif lot_value == "(b) (4)":
                        # This might be a misplaced value, check if there's a lot size column
                        if len(row) > 3 and not str(row[3]).strip():
                            # Move to lot size column only if lot size is empty
                            table_data[row_idx][3] = "(b) (4)"
                            table_data[row_idx][0] = ""  # Clear from lot column
                        # Otherwise keep it in lot column as is

        return table_data

    def _filter_and_clean_tables(self, table_data: List[List]) -> List[List]:
        """Filter out invalid tables and clean up empty columns"""
        if not table_data or len(table_data) < 2:
            return table_data

        # Identify empty columns (columns that are empty in all rows)
        if table_data:
            max_cols = max(len(row) for row in table_data)
            empty_columns = set()

            for col_idx in range(max_cols):
                is_empty = True
                for row in table_data:
                    if col_idx < len(row) and row[col_idx] and str(row[col_idx]).strip():
                        is_empty = False
                        break
                if is_empty:
                    empty_columns.add(col_idx)

            # Remove empty columns
            if empty_columns:
                cleaned_data = []
                for row in table_data:
                    cleaned_row = []
                    for col_idx, cell in enumerate(row):
                        if col_idx not in empty_columns:
                            cleaned_row.append(cell)
                    cleaned_data.append(cleaned_row)
                table_data = cleaned_data

        return table_data

    def _is_valid_table(self, headers: List[str], rows: List[List[str]]) -> bool:
        """Check if a table is valid and should be included"""
        # Filter out single-column tables that only contain "(b) (4)"
        if len(headers) == 1 and headers[0].strip() == "(b) (4)":
            return False

        # Filter out tables with only "(b) (4)" content
        if len(headers) == 1:
            all_content = " ".join(headers + [cell for row in rows for cell in row])
            if all_content.strip() == "(b) (4)":
                return False

        # Must have at least 2 columns for a meaningful table
        if len(headers) < 2:
            return False

        return True


class CsvTableExtractor(BaseTableExtractor):
    """Extract table from CSV files"""
    
    def supports_format(self, format: DocumentFormat) -> bool:
        return format == DocumentFormat.CSV
    
    def extract_tables(self, document_path: str) -> DocumentTables:
        try:
            df = pd.read_csv(document_path)
            
            headers = df.columns.tolist()
            rows = df.astype(str).values.tolist()
            
            table = TableData(
                headers=headers,
                rows=rows,
                source_document=document_path,
                table_index=0
            )
            
            return DocumentTables(
                document_path=document_path,
                format=DocumentFormat.CSV,
                tables=[table]
            )
        except Exception as e:
            logger.error(f"Error reading CSV file {document_path}: {e}")
            return DocumentTables(
                document_path=document_path,
                format=DocumentFormat.CSV,
                tables=[]
            )


class ExcelTableExtractor(BaseTableExtractor):
    """Extract tables from Excel files"""
    
    def supports_format(self, format: DocumentFormat) -> bool:
        return format == DocumentFormat.XLSX and EXCEL_AVAILABLE
    
    def extract_tables(self, document_path: str) -> DocumentTables:
        if not EXCEL_AVAILABLE:
            raise ImportError("openpyxl is required for Excel support. Install with: pip install openpyxl")
        
        tables = []
        
        try:
            # Read all sheets
            excel_file = pd.ExcelFile(document_path)
            
            for sheet_index, sheet_name in enumerate(excel_file.sheet_names):
                df = pd.read_excel(document_path, sheet_name=sheet_name)
                
                if df.empty:
                    continue
                
                headers = df.columns.tolist()
                rows = df.astype(str).values.tolist()
                
                table = TableData(
                    headers=headers,
                    rows=rows,
                    source_document=f"{document_path}#{sheet_name}",
                    table_index=sheet_index
                )
                tables.append(table)
                
        except Exception as e:
            logger.error(f"Error reading Excel file {document_path}: {e}")
        
        return DocumentTables(
            document_path=document_path,
            format=DocumentFormat.XLSX,
            tables=tables
        )


class TableExtractorFactory:
    """Factory for creating appropriate table extractors"""
    
    def __init__(self):
        self.extractors = [
            DocxTableExtractor(),
            PdfTableExtractor(),
            CsvTableExtractor(),
            ExcelTableExtractor()
        ]
    
    def get_extractor(self, document_path: str) -> Optional[BaseTableExtractor]:
        """Get appropriate extractor based on file extension"""
        path = Path(document_path)
        extension = path.suffix.lower()
        
        format_mapping = {
            '.docx': DocumentFormat.DOCX,
            '.pdf': DocumentFormat.PDF,
            '.csv': DocumentFormat.CSV,
            '.xlsx': DocumentFormat.XLSX,
            '.xls': DocumentFormat.XLSX
        }
        
        doc_format = format_mapping.get(extension)
        if not doc_format:
            return None
        
        for extractor in self.extractors:
            if extractor.supports_format(doc_format):
                return extractor
        
        return None
    
    def extract_from_document(self, document_path: str) -> Optional[DocumentTables]:
        """Extract tables from a document using appropriate extractor"""
        extractor = self.get_extractor(document_path)
        if not extractor:
            logger.error(f"No suitable extractor found for {document_path}")
            return None
        
        try:
            return extractor.extract_tables(document_path)
        except Exception as e:
            logger.error(f"Error extracting tables from {document_path}: {e}")
            return None
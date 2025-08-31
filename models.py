from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class DocumentFormat(str, Enum):
    DOCX = "docx"
    PDF = "pdf" 
    CSV = "csv"
    XLSX = "xlsx"


class TableCell(BaseModel):
    value: str = Field(description="Cell content as string")
    row_index: int = Field(description="Zero-based row index")
    col_index: int = Field(description="Zero-based column index")


class TableRow(BaseModel):
    cells: List[str] = Field(description="List of cell values in the row")
    row_index: int = Field(description="Zero-based row index")


class TableData(BaseModel):
    model_config = ConfigDict(frozen=False)
    
    headers: List[str] = Field(description="Column headers")
    rows: List[List[str]] = Field(description="Table data rows")
    source_document: str = Field(description="Source document path")
    table_index: int = Field(default=0, description="Table index within document")
    
    def to_dict_records(self) -> List[Dict[str, str]]:
        """Convert table to list of dictionaries"""
        return [
            {header: row[i] if i < len(row) else "" for i, header in enumerate(self.headers)}
            for row in self.rows
        ]


class DocumentTables(BaseModel):
    document_path: str = Field(description="Path to the source document")
    format: DocumentFormat = Field(description="Document format")
    tables: List[TableData] = Field(description="Extracted tables from the document")


class MergeStrategy(str, Enum):
    SMART_DEDUP = "smart_dedup"
    SIMPLE_CONCAT = "simple_concat"
    COLUMN_MERGE = "column_merge"


class AgentConfiguration(BaseModel):
    model_config = ConfigDict(frozen=False)
    
    openai_api_key: Optional[str] = Field(default=None, description="OpenAI API key")
    model_name: str = Field(default="gpt-4o", description="OpenAI model to use")
    merge_strategy: MergeStrategy = Field(default=MergeStrategy.SMART_DEDUP, description="Table merging strategy")
    similarity_threshold: float = Field(default=0.8, description="Row similarity threshold for deduplication")
    max_tokens: int = Field(default=4000, description="Maximum tokens for OpenAI requests")
    temperature: float = Field(default=0.1, description="Temperature for OpenAI requests")


class RowSimilarity(BaseModel):
    row1_index: int = Field(description="Index of first row")
    row2_index: int = Field(description="Index of second row") 
    similarity_score: float = Field(description="Similarity score between 0 and 1")
    matching_columns: List[str] = Field(description="Columns that match between rows")


class MergedTableResult(BaseModel):
    headers: List[str] = Field(description="Final merged table headers")
    rows: List[List[str]] = Field(description="Final merged table rows")
    source_documents: List[str] = Field(description="List of source documents")
    duplicate_rows_removed: int = Field(description="Number of duplicate rows removed")
    total_original_rows: int = Field(description="Total rows before merging")
    merge_summary: str = Field(description="Summary of the merge process")
    
    def to_markdown(self) -> str:
        """Convert merged table to markdown format"""
        if not self.headers or not self.rows:
            return "Empty table"
            
        # Create header row
        header_row = "| " + " | ".join(self.headers) + " |"
        separator = "|" + "|".join([" --- " for _ in self.headers]) + "|"
        
        # Create data rows
        data_rows = []
        for row in self.rows:
            padded_row = row + [""] * (len(self.headers) - len(row))  # Pad short rows
            data_rows.append("| " + " | ".join(padded_row[:len(self.headers)]) + " |")
        
        return "\n".join([header_row, separator] + data_rows)


class ProcessingResult(BaseModel):
    success: bool = Field(description="Whether processing was successful")
    merged_table: Optional[MergedTableResult] = Field(default=None, description="Merged table result")
    error_message: Optional[str] = Field(default=None, description="Error message if processing failed")
    processing_time_seconds: float = Field(description="Time taken to process")
"""
Table Summarizer Agent

A powerful Python agent that extracts tables from multiple documents and 
intelligently merges them using OpenAI's language models.

Built with Pydantic for type safety and structured data handling.
"""

from .agent import (
    TableSummarizerAgent,
    create_agent,
    process_documents_quick
)

from .models import (
    AgentConfiguration,
    MergeStrategy,
    TableData,
    MergedTableResult,
    ProcessingResult,
    DocumentFormat
)

from .extractors import (
    TableExtractorFactory,
    BaseTableExtractor,
    DocxTableExtractor,
    PdfTableExtractor,
    CsvTableExtractor,
    ExcelTableExtractor
)

from .table_merger import (
    TableMerger,
    RowAnalysis
)

__version__ = "1.0.0"
__author__ = "Your Name"

# Main exports for easy importing
__all__ = [
    # Main classes
    "TableSummarizerAgent",
    "create_agent", 
    "process_documents_quick",
    
    # Models
    "AgentConfiguration",
    "MergeStrategy",
    "TableData",
    "MergedTableResult", 
    "ProcessingResult",
    "DocumentFormat",
    
    # Extractors
    "TableExtractorFactory",
    "BaseTableExtractor",
    
    # Table merger
    "TableMerger",
    
    # Version info
    "__version__"
]
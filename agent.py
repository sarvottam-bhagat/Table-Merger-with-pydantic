import os
import time
import logging
from typing import List, Optional, Union
from pathlib import Path

from models import (
    AgentConfiguration, ProcessingResult, MergedTableResult,
    TableData, DocumentTables, MergeStrategy
)
from extractors import TableExtractorFactory
from table_merger import TableMerger
from pdf_generator import generate_pdf_from_result

logger = logging.getLogger(__name__)


class TableSummarizerAgent:
    """
    Main agent class for summarizing and merging tables from multiple documents.
    
    Features:
    - Extracts tables from DOCX, PDF, CSV, and Excel files
    - Uses OpenAI for intelligent row deduplication and header mapping
    - Supports multiple merge strategies
    - Returns structured results with Pydantic models
    """
    
    def __init__(self, config: Optional[AgentConfiguration] = None):
        """
        Initialize the TableSummarizerAgent.
        
        Args:
            config: Configuration object. If None, uses default configuration.
        """
        self.config = config or AgentConfiguration()
        
        # Set up OpenAI API key from config or environment
        if not self.config.openai_api_key:
            self.config.openai_api_key = os.getenv('OPENAI_API_KEY')
        
        if not self.config.openai_api_key:
            raise ValueError(
                "OpenAI API key is required. Either pass it in config or set OPENAI_API_KEY environment variable."
            )
        
        self.extractor_factory = TableExtractorFactory()
        self.merger = TableMerger(self.config)
        
        logger.info(f"Initialized TableSummarizerAgent with model: {self.config.model_name}")
    
    def process_documents(
        self, 
        document_paths: List[Union[str, Path]], 
        output_path: Optional[str] = None
    ) -> ProcessingResult:
        """
        Process multiple documents and merge their tables into a single summary table.
        
        Args:
            document_paths: List of paths to documents to process
            output_path: Optional path to save the merged table as markdown
            
        Returns:
            ProcessingResult with merged table or error information
        """
        start_time = time.time()
        
        try:
            logger.info(f"Processing {len(document_paths)} documents")
            
            # Extract tables from all documents
            all_tables = []
            processed_docs = []
            
            for doc_path in document_paths:
                doc_path_str = str(doc_path)
                logger.info(f"Extracting tables from: {doc_path_str}")
                
                if not Path(doc_path_str).exists():
                    logger.warning(f"Document not found: {doc_path_str}")
                    continue
                
                document_tables = self.extractor_factory.extract_from_document(doc_path_str)
                
                if document_tables and document_tables.tables:
                    all_tables.extend(document_tables.tables)
                    processed_docs.append(doc_path_str)
                    logger.info(f"Extracted {len(document_tables.tables)} tables from {doc_path_str}")
                else:
                    logger.warning(f"No tables found in: {doc_path_str}")
            
            if not all_tables:
                return ProcessingResult(
                    success=False,
                    error_message="No tables found in any of the provided documents",
                    processing_time_seconds=time.time() - start_time
                )
            
            logger.info(f"Total tables extracted: {len(all_tables)}")
            
            # Merge tables
            logger.info("Starting table merge process")
            merged_result = self.merger.merge_tables(all_tables)
            
            # Save to file if output path provided
            if output_path:
                self._save_merged_table(merged_result, output_path)
            
            processing_time = time.time() - start_time
            logger.info(f"Processing completed in {processing_time:.2f} seconds")
            
            return ProcessingResult(
                success=True,
                merged_table=merged_result,
                processing_time_seconds=processing_time
            )
            
        except Exception as e:
            logger.error(f"Error during processing: {e}", exc_info=True)
            return ProcessingResult(
                success=False,
                error_message=str(e),
                processing_time_seconds=time.time() - start_time
            )
    
    def process_single_document(self, document_path: Union[str, Path]) -> ProcessingResult:
        """
        Process a single document and extract its tables.
        
        Args:
            document_path: Path to the document to process
            
        Returns:
            ProcessingResult with extracted tables
        """
        return self.process_documents([document_path])
    
    def get_supported_formats(self) -> List[str]:
        """Get list of supported document formats."""
        return ['.docx', '.pdf', '.csv', '.xlsx', '.xls']
    
    def update_config(self, **kwargs) -> None:
        """
        Update agent configuration.
        
        Args:
            **kwargs: Configuration parameters to update
        """
        for key, value in kwargs.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
                logger.info(f"Updated config: {key} = {value}")
            else:
                logger.warning(f"Unknown config parameter: {key}")
        
        # Recreate merger if OpenAI-related settings changed
        if any(key in kwargs for key in ['openai_api_key', 'model_name', 'temperature', 'max_tokens']):
            self.merger = TableMerger(self.config)
    
    def set_merge_strategy(self, strategy: MergeStrategy) -> None:
        """
        Set the merge strategy for combining tables.
        
        Args:
            strategy: Merge strategy to use
        """
        self.config.merge_strategy = strategy
        logger.info(f"Merge strategy set to: {strategy.value}")
    
    def get_table_preview(self, document_path: Union[str, Path], max_rows: int = 5) -> Optional[str]:
        """
        Get a preview of tables in a document.
        
        Args:
            document_path: Path to the document
            max_rows: Maximum number of rows to include in preview
            
        Returns:
            Markdown preview of the tables or None if no tables found
        """
        try:
            document_tables = self.extractor_factory.extract_from_document(str(document_path))
            
            if not document_tables or not document_tables.tables:
                return None
            
            preview_lines = [f"# Tables in {Path(document_path).name}", ""]
            
            for i, table in enumerate(document_tables.tables):
                preview_lines.append(f"## Table {i + 1}")
                preview_lines.append("")
                
                # Headers
                header_row = "| " + " | ".join(table.headers) + " |"
                separator = "|" + "|".join([" --- " for _ in table.headers]) + "|"
                preview_lines.extend([header_row, separator])
                
                # Sample rows
                for row in table.rows[:max_rows]:
                    padded_row = row + [""] * (len(table.headers) - len(row))
                    row_str = "| " + " | ".join(padded_row[:len(table.headers)]) + " |"
                    preview_lines.append(row_str)
                
                if len(table.rows) > max_rows:
                    preview_lines.append(f"... and {len(table.rows) - max_rows} more rows")
                
                preview_lines.append("")
            
            return "\n".join(preview_lines)
            
        except Exception as e:
            logger.error(f"Error generating preview for {document_path}: {e}")
            return None
    
    def _save_merged_table(self, merged_result: MergedTableResult, output_path: str) -> None:
        """Save merged table to file (supports .md and .pdf formats)."""
        try:
            output_path = Path(output_path)

            # Create directory if it doesn't exist
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Determine output format based on file extension
            if output_path.suffix.lower() == '.pdf':
                # Generate PDF
                success = generate_pdf_from_result(
                    merged_result,
                    str(output_path),
                    title="Table Merge Report",
                    orientation='landscape'
                )
                if success:
                    logger.info(f"PDF report saved to: {output_path}")
                else:
                    logger.error(f"Failed to generate PDF: {output_path}")
            else:
                # Generate Markdown (default)
                content_lines = [
                    "# Merged Table Summary",
                    "",
                    f"**Source Documents:** {', '.join(merged_result.source_documents)}",
                    f"**Total Original Rows:** {merged_result.total_original_rows}",
                    f"**Duplicate Rows Removed:** {merged_result.duplicate_rows_removed}",
                    f"**Final Rows:** {len(merged_result.rows)}",
                    "",
                    f"**Merge Summary:** {merged_result.merge_summary}",
                    "",
                    "## Merged Table",
                    "",
                    merged_result.to_markdown()
                ]

                output_path.write_text("\n".join(content_lines), encoding='utf-8')
                logger.info(f"Markdown report saved to: {output_path}")

        except Exception as e:
            logger.error(f"Error saving merged table: {e}")
    
    def __str__(self) -> str:
        return f"TableSummarizerAgent(model={self.config.model_name}, strategy={self.config.merge_strategy.value})"
    
    def __repr__(self) -> str:
        return self.__str__()


# Convenience functions for quick usage
def create_agent(
    api_key: Optional[str] = None,
    model: str = "gpt-4o",
    strategy: MergeStrategy = MergeStrategy.SMART_DEDUP
) -> TableSummarizerAgent:
    """
    Create a TableSummarizerAgent with common configuration.
    
    Args:
        api_key: OpenAI API key (will use environment variable if not provided)
        model: OpenAI model to use
        strategy: Merge strategy
        
    Returns:
        Configured TableSummarizerAgent
    """
    config = AgentConfiguration(
        openai_api_key=api_key,
        model_name=model,
        merge_strategy=strategy
    )
    return TableSummarizerAgent(config)


def process_documents_quick(
    document_paths: List[Union[str, Path]], 
    output_path: Optional[str] = None,
    **agent_kwargs
) -> ProcessingResult:
    """
    Quick function to process documents with minimal setup.
    
    Args:
        document_paths: List of document paths to process
        output_path: Optional output path for merged table
        **agent_kwargs: Arguments passed to create_agent()
        
    Returns:
        ProcessingResult
    """
    agent = create_agent(**agent_kwargs)
    return agent.process_documents(document_paths, output_path)
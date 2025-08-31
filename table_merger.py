import json
import logging
from typing import List, Dict, Any, Tuple, Optional
from difflib import SequenceMatcher
import openai
from pydantic import BaseModel, Field

from models import (
    TableData, MergedTableResult, AgentConfiguration, 
    MergeStrategy, RowSimilarity
)

logger = logging.getLogger(__name__)


class RowAnalysis(BaseModel):
    """Pydantic model for OpenAI to analyze row similarities"""
    similar_rows: List[Dict[str, Any]] = Field(description="List of similar row pairs with similarity scores")
    merge_recommendation: str = Field(description="Recommendation for merging strategy")
    header_mapping: Dict[str, str] = Field(description="Mapping of column headers across tables")


class TableMerger:
    """Intelligent table merger using OpenAI for similarity analysis"""
    
    def __init__(self, config: AgentConfiguration):
        self.config = config
        if config.openai_api_key:
            openai.api_key = config.openai_api_key
        self.client = openai.OpenAI(api_key=config.openai_api_key)
    
    def merge_tables(self, tables: List[TableData]) -> MergedTableResult:
        """Main method to merge multiple tables intelligently"""
        if not tables:
            return MergedTableResult(
                headers=[],
                rows=[],
                source_documents=[],
                duplicate_rows_removed=0,
                total_original_rows=0,
                merge_summary="No tables to merge"
            )
        
        if len(tables) == 1:
            return self._single_table_result(tables[0])
        
        logger.info(f"Merging {len(tables)} tables using strategy: {self.config.merge_strategy}")
        
        if self.config.merge_strategy == MergeStrategy.SMART_DEDUP:
            return self._smart_deduplicate_merge(tables)
        elif self.config.merge_strategy == MergeStrategy.SIMPLE_CONCAT:
            return self._simple_concatenate(tables)
        elif self.config.merge_strategy == MergeStrategy.COLUMN_MERGE:
            return self._column_based_merge(tables)
        else:
            raise ValueError(f"Unknown merge strategy: {self.config.merge_strategy}")
    
    def _single_table_result(self, table: TableData) -> MergedTableResult:
        """Handle case with single table"""
        return MergedTableResult(
            headers=table.headers,
            rows=table.rows,
            source_documents=[table.source_document],
            duplicate_rows_removed=0,
            total_original_rows=len(table.rows),
            merge_summary=f"Single table from {table.source_document}"
        )
    
    def _smart_deduplicate_merge(self, tables: List[TableData]) -> MergedTableResult:
        """Intelligently merge tables with deduplication using OpenAI"""
        
        # Align headers across all tables
        unified_headers = self._unify_headers(tables)
        
        # Collect all rows with source tracking
        all_rows = []
        source_docs = []
        total_original = 0
        
        for table in tables:
            source_docs.append(table.source_document)
            total_original += len(table.rows)
            
            # Normalize rows to match unified headers
            for row in table.rows:
                normalized_row = self._normalize_row_to_headers(row, table.headers, unified_headers)
                all_rows.append({
                    'data': normalized_row,
                    'source': table.source_document,
                    'original_index': len(all_rows)
                })
        
        logger.info(f"Total rows before deduplication: {len(all_rows)}")

        # First pass: Remove exact duplicates
        all_rows = self._remove_exact_duplicates(all_rows)
        logger.info(f"Rows after exact duplicate removal: {len(all_rows)}")

        # Use OpenAI to find similar rows
        similar_pairs = self._find_similar_rows_with_ai(all_rows, unified_headers)
        
        # Deduplicate based on similarity
        deduplicated_rows = self._deduplicate_rows(all_rows, similar_pairs)
        
        duplicates_removed = len(all_rows) - len(deduplicated_rows)
        
        return MergedTableResult(
            headers=unified_headers,
            rows=[row['data'] for row in deduplicated_rows],
            source_documents=list(set(source_docs)),
            duplicate_rows_removed=duplicates_removed,
            total_original_rows=total_original,
            merge_summary=f"Smart deduplication: removed {duplicates_removed} duplicates from {len(all_rows)} total rows"
        )
    
    def _simple_concatenate(self, tables: List[TableData]) -> MergedTableResult:
        """Simple concatenation of all tables"""
        unified_headers = self._unify_headers(tables)
        all_rows = []
        source_docs = []
        total_original = 0
        
        for table in tables:
            source_docs.append(table.source_document)
            total_original += len(table.rows)
            
            for row in table.rows:
                normalized_row = self._normalize_row_to_headers(row, table.headers, unified_headers)
                all_rows.append(normalized_row)
        
        return MergedTableResult(
            headers=unified_headers,
            rows=all_rows,
            source_documents=list(set(source_docs)),
            duplicate_rows_removed=0,
            total_original_rows=total_original,
            merge_summary=f"Simple concatenation of {len(tables)} tables"
        )
    
    def _column_based_merge(self, tables: List[TableData]) -> MergedTableResult:
        """Merge tables by matching key columns"""
        # This would implement more sophisticated column-based merging
        # For now, fall back to smart deduplication
        return self._smart_deduplicate_merge(tables)
    
    def _unify_headers(self, tables: List[TableData]) -> List[str]:
        """Create unified header list using OpenAI to match similar headers"""
        all_headers = []
        for table in tables:
            all_headers.extend(table.headers)
        
        # Remove obvious duplicates first
        unique_headers = list(dict.fromkeys(all_headers))
        
        if len(unique_headers) <= len(tables[0].headers):
            return unique_headers
        
        # Use OpenAI to intelligently group similar headers
        try:
            header_mapping = self._get_header_mapping_from_ai(all_headers)
            unified = list(header_mapping.values())
            return list(dict.fromkeys(unified))  # Remove duplicates while preserving order
        except Exception as e:
            logger.warning(f"Failed to get AI header mapping: {e}, using first table headers")
            return tables[0].headers
    
    def _get_header_mapping_from_ai(self, headers: List[str]) -> Dict[str, str]:
        """Use OpenAI to map similar headers together"""
        
        prompt = f"""
        Analyze these column headers and group similar ones together. Return a JSON mapping where each original header maps to a standardized version.
        
        Headers: {headers}
        
        Rules:
        1. Group headers that refer to the same concept (e.g., "Name", "Full Name", "Customer Name" -> "Name")
        2. Use the most common or clearest version as the standard
        3. Keep distinct concepts separate
        4. Return valid JSON only
        
        Example format: {{"Original Header": "Standard Header", "Another Header": "Standard Header"}}
        """
        
        try:
            response = self.client.chat.completions.create(
                model=self.config.model_name,
                messages=[
                    {"role": "system", "content": "You are a data analyst expert in standardizing column headers. Return only valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens
            )
            
            result_text = response.choices[0].message.content.strip()
            # Remove markdown code block if present
            if result_text.startswith('```'):
                result_text = result_text.split('\n', 1)[1].rsplit('\n', 1)[0]
            
            return json.loads(result_text)
            
        except Exception as e:
            logger.error(f"Error getting header mapping from AI: {e}")
            # Fallback: map each header to itself
            return {header: header for header in headers}
    
    def _normalize_row_to_headers(self, row: List[str], original_headers: List[str], target_headers: List[str]) -> List[str]:
        """Normalize a row to match target headers"""
        normalized = [""] * len(target_headers)
        
        for i, header in enumerate(original_headers):
            if i < len(row):
                # Find matching header in target
                if header in target_headers:
                    target_index = target_headers.index(header)
                    normalized[target_index] = row[i]
                else:
                    # Try to find similar header using fuzzy matching
                    best_match = max(target_headers, key=lambda x: SequenceMatcher(None, header.lower(), x.lower()).ratio())
                    if SequenceMatcher(None, header.lower(), best_match.lower()).ratio() > 0.8:
                        target_index = target_headers.index(best_match)
                        normalized[target_index] = row[i]
        
        return normalized
    
    def _find_similar_rows_with_ai(self, rows: List[Dict[str, Any]], headers: List[str]) -> List[Tuple[int, int, float]]:
        """Use OpenAI to find similar rows"""
        if len(rows) < 2:
            return []
        
        # Sample rows for AI analysis (to avoid token limits)
        sample_size = min(20, len(rows))
        sample_rows = rows[:sample_size]
        
        # Prepare data for AI analysis
        row_data = []
        for i, row in enumerate(sample_rows):
            row_dict = {header: row['data'][j] if j < len(row['data']) else "" for j, header in enumerate(headers)}
            row_data.append({"index": i, "data": row_dict})
        
        prompt = f"""
        Analyze these table rows and identify pairs that represent the EXACT SAME entity (true duplicates).

        Headers: {headers}
        Rows: {json.dumps(row_data, indent=2)}

        CRITICAL RULES:
        1. If the first column contains lot numbers, batch IDs, or unique identifiers, treat them as PRIMARY KEYS
        2. Rows with different lot numbers/IDs are NEVER duplicates, even if other fields are similar
        3. Only mark rows as duplicates if they have identical or nearly identical key identifying fields
        4. Similar data with different identifiers represents different entities, not duplicates

        Return a JSON list of TRUE duplicate pairs with similarity scores (0-1).
        Format: [{{"row1_index": 0, "row2_index": 1, "similarity": 0.95, "reason": "explanation"}}]

        Only include pairs with similarity > 0.9 AND identical primary identifiers.
        Be very conservative - when in doubt, do NOT mark as duplicate.
        """
        
        try:
            response = self.client.chat.completions.create(
                model=self.config.model_name,
                messages=[
                    {"role": "system", "content": "You are a data analyst expert. Return only valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens
            )
            
            result_text = response.choices[0].message.content.strip()
            if result_text.startswith('```'):
                result_text = result_text.split('\n', 1)[1].rsplit('\n', 1)[0]
            
            similar_pairs_data = json.loads(result_text)
            
            # Convert to tuple format
            similar_pairs = []
            for pair in similar_pairs_data:
                if isinstance(pair, dict) and all(k in pair for k in ['row1_index', 'row2_index', 'similarity']):
                    similar_pairs.append((pair['row1_index'], pair['row2_index'], pair['similarity']))
            
            return similar_pairs
            
        except Exception as e:
            logger.error(f"Error finding similar rows with AI: {e}")
            # Fallback to simple string comparison
            return self._find_similar_rows_simple(sample_rows)
    
    def _find_similar_rows_simple(self, rows: List[Dict[str, Any]]) -> List[Tuple[int, int, float]]:
        """Fallback method for finding similar rows using simple string matching"""
        similar_pairs = []

        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                row1_str = ' '.join(rows[i]['data'])
                row2_str = ' '.join(rows[j]['data'])

                similarity = SequenceMatcher(None, row1_str.lower(), row2_str.lower()).ratio()

                # More aggressive deduplication for exact matches
                if similarity >= 1.0:  # Exact match
                    similar_pairs.append((i, j, similarity))
                elif similarity > 0.95:  # Very high similarity
                    # Check if first column (ID) is identical - if so, likely duplicate
                    if (len(rows[i]['data']) > 0 and len(rows[j]['data']) > 0 and
                        rows[i]['data'][0].strip() == rows[j]['data'][0].strip()):
                        similar_pairs.append((i, j, similarity))

        return similar_pairs

    def _remove_exact_duplicates(self, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove exact duplicate rows based on data content"""
        seen_rows = {}
        unique_rows = []

        for i, row in enumerate(rows):
            # Create a key from the row data
            row_key = tuple(str(cell).strip() for cell in row['data'])

            if row_key not in seen_rows:
                seen_rows[row_key] = i
                unique_rows.append(row)
            else:
                logger.debug(f"Removing exact duplicate row {i}: {row['data']}")

        return unique_rows

    def _deduplicate_rows(self, rows: List[Dict[str, Any]], similar_pairs: List[Tuple[int, int, float]]) -> List[Dict[str, Any]]:
        """Remove duplicate rows based on similarity pairs"""
        to_remove = set()
        
        # Sort pairs by similarity score (highest first)
        sorted_pairs = sorted(similar_pairs, key=lambda x: x[2], reverse=True)
        
        for row1_idx, row2_idx, similarity in sorted_pairs:
            if row1_idx not in to_remove and row2_idx not in to_remove:
                # Keep the first row, remove the second
                to_remove.add(row2_idx)
                logger.debug(f"Marking row {row2_idx} for removal (similar to {row1_idx}, score: {similarity:.2f})")
        
        # Return rows not marked for removal
        return [row for i, row in enumerate(rows) if i not in to_remove]
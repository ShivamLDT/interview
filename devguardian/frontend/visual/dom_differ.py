import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Any, Set
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class DOMDiffer:
    """Compares DOM structures for changes."""
    
    def __init__(self, ignore_selectors: Optional[List[str]] = None):
        """Initialize DOM differ.
        
        Args:
            ignore_selectors: CSS selectors for elements to ignore in comparison.
        """
        self.ignore_selectors = ignore_selectors or []
    
    async def compare_dom(
        self,
        baseline_path: Path,
        current_path: Path,
    ) -> Dict[str, Any]:
        """Compare two DOM snapshots.
        
        Args:
            baseline_path: Path to baseline DOM snapshot.
            current_path: Path to current DOM snapshot.
            
        Returns:
            Dictionary with diff results.
        """
        try:
            # Load DOM files
            baseline_html = baseline_path.read_text(encoding="utf-8")
            current_html = current_path.read_text(encoding="utf-8")
            
            # Parse and compare
            baseline_tree = self._parse_html(baseline_html)
            current_tree = self._parse_html(current_html)
            
            # Calculate differences
            diff = self._calculate_diff(baseline_tree, current_tree)
            
            return diff
        
        except Exception as e:
            logger.error(f"DOM comparison failed: {e}")
            return {
                "nodes_added": 0,
                "nodes_removed": 0,
                "nodes_modified": 0,
                "attributes_changed": 0,
                "classes_changed": 0,
                "has_changes": True,
                "error": str(e),
            }
    
    def _parse_html(self, html: str) -> Dict[str, Any]:
        """Parse HTML into a tree structure.
        
        Args:
            html: HTML content.
            
        Returns:
            Parsed tree structure.
        """
        try:
            # Use ElementTree for parsing
            root = ET.fromstring(html)
            return self._build_tree(root)
        except ET.ParseError:
            # Fallback to simple parsing
            return self._simple_parse(html)
    
    def _build_tree(self, element: ET.Element) -> Dict[str, Any]:
        """Build tree structure from ElementTree element.
        
        Args:
            element: ElementTree element.
            
        Returns:
            Tree dictionary.
        """
        tree = {
            "tag": element.tag,
            "attributes": dict(element.attrib),
            "text": element.text.strip() if element.text else None,
            "children": [],
        }
        
        for child in element:
            tree["children"].append(self._build_tree(child))
        
        return tree
    
    def _simple_parse(self, html: str) -> Dict[str, Any]:
        """Simple HTML parsing fallback.
        
        Args:
            html: HTML content.
            
        Returns:
            Basic tree structure.
        """
        # Extract basic structure
        import re
        
        tags = re.findall(r'<(\w+)[^>]*>', html)
        classes = re.findall(r'class="([^"]*)"', html)
        ids = re.findall(r'id="([^"]*)"', html)
        
        return {
            "tag": "root",
            "attributes": {},
            "text": None,
            "children": [],
            "stats": {
                "total_tags": len(tags),
                "total_classes": len(classes),
                "total_ids": len(ids),
            },
        }
    
    def _calculate_diff(
        self,
        baseline_tree: Dict[str, Any],
        current_tree: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Calculate differences between trees.
        
        Args:
            baseline_tree: Baseline tree structure.
            current_tree: Current tree structure.
            
        Returns:
            Diff results.
        """
        nodes_added = 0
        nodes_removed = 0
        nodes_modified = 0
        attributes_changed = 0
        classes_changed = 0
        
        # Simple comparison based on structure
        baseline_tags = self._extract_tags(baseline_tree)
        current_tags = self._extract_tags(current_tree)
        
        nodes_added = len(current_tags - baseline_tags)
        nodes_removed = len(baseline_tags - current_tags)
        nodes_modified = len(baseline_tags & current_tags)  # Simplified
        
        # Compare attributes
        baseline_attrs = self._extract_attributes(baseline_tree)
        current_attrs = self._extract_attributes(current_tree)
        
        for tag, attrs in baseline_attrs.items():
            if tag in current_attrs:
                current_tag_attrs = current_attrs[tag]
                for attr, value in attrs.items():
                    if attr in current_tag_attrs:
                        if current_tag_attrs[attr] != value:
                            attributes_changed += 1
                            if attr == "class":
                                classes_changed += 1
        
        has_changes = (
            nodes_added > 0 or
            nodes_removed > 0 or
            nodes_modified > 0 or
            attributes_changed > 0
        )
        
        return {
            "nodes_added": nodes_added,
            "nodes_removed": nodes_removed,
            "nodes_modified": nodes_modified,
            "attributes_changed": attributes_changed,
            "classes_changed": classes_changed,
            "has_changes": has_changes,
        }
    
    def _extract_tags(self, tree: Dict[str, Any]) -> Set[str]:
        """Extract all tags from tree.
        
        Args:
            tree: Tree structure.
            
        Returns:
            Set of tag names.
        """
        tags = {tree.get("tag", "")}
        
        for child in tree.get("children", []):
            tags.update(self._extract_tags(child))
        
        return tags
    
    def _extract_attributes(self, tree: Dict[str, Any]) -> Dict[str, Dict[str, str]]:
        """Extract attributes from tree.
        
        Args:
            tree: Tree structure.
            
        Returns:
            Dictionary mapping tags to their attributes.
        """
        attrs = {}
        tag = tree.get("tag", "")
        
        if tag and tree.get("attributes"):
            attrs[tag] = tree["attributes"]
        
        for child in tree.get("children", []):
            attrs.update(self._extract_attributes(child))
        
        return attrs


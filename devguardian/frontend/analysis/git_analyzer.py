import asyncio
from pathlib import Path
from typing import List, Set, Optional, Dict
from subprocess import run as subprocess_run
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class GitAnalyzer:
    """Analyzes git changes to determine affected frontend files."""
    
    # Frontend file patterns
    FRONTEND_PATTERNS = [
        "*.tsx", "*.jsx", "*.ts", "*.js",
        "*.css", "*.scss", "*.sass", "*.less",
        "*.html", "*.vue", "*.svelte",
    ]
    
    def __init__(self, repo_path: Optional[Path] = None):
        """Initialize git analyzer.
        
        Args:
            repo_path: Path to git repository. Defaults to current directory.
        """
        self.repo_path = repo_path or Path.cwd()
        self.repo_path = self.repo_path.resolve()
    
    async def get_changed_files(
        self,
        base_ref: str = "HEAD",
        target_ref: Optional[str] = None,
    ) -> List[Path]:
        """Get list of changed files between refs.
        
        Args:
            base_ref: Base reference (default: HEAD).
            target_ref: Target reference. If None, compares with working directory.
            
        Returns:
            List of changed file paths.
        """
        try:
            if target_ref:
                # Compare two commits
                cmd = ["git", "diff", "--name-only", base_ref, target_ref]
            else:
                # Compare working directory with base
                cmd = ["git", "diff", "--name-only", base_ref]
            
            result = await asyncio.to_thread(
                subprocess_run,
                cmd,
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                check=False,
            )
            
            if result.returncode != 0:
                logger.warning(f"Git diff failed: {result.stderr}")
                return []
            
            files = []
            for line in result.stdout.strip().split("\n"):
                if line:
                    file_path = self.repo_path / line.strip()
                    if file_path.exists():
                        files.append(file_path)
            
            return files
        
        except Exception as e:
            logger.error(f"Failed to get changed files: {e}")
            return []
    
    async def get_frontend_changes(
        self,
        base_ref: str = "HEAD",
        target_ref: Optional[str] = None,
    ) -> List[Path]:
        """Get changed frontend files.
        
        Args:
            base_ref: Base reference.
            target_ref: Target reference.
            
        Returns:
            List of changed frontend file paths.
        """
        all_changes = await self.get_changed_files(base_ref, target_ref)
        
        frontend_changes = []
        for file_path in all_changes:
            if self._is_frontend_file(file_path):
                frontend_changes.append(file_path)
        
        logger.info(f"Found {len(frontend_changes)} changed frontend files")
        return frontend_changes
    
    def _is_frontend_file(self, file_path: Path) -> bool:
        """Check if file is a frontend file.
        
        Args:
            file_path: File path to check.
            
        Returns:
            True if file matches frontend patterns.
        """
        file_str = str(file_path)
        return any(file_path.match(pattern) for pattern in self.FRONTEND_PATTERNS)
    
    async def get_staged_files(self) -> List[Path]:
        """Get staged files.
        
        Returns:
            List of staged file paths.
        """
        try:
            result = await asyncio.to_thread(
                subprocess_run,
                ["git", "diff", "--cached", "--name-only"],
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                check=False,
            )
            
            if result.returncode != 0:
                return []
            
            files = []
            for line in result.stdout.strip().split("\n"):
                if line:
                    file_path = self.repo_path / line.strip()
                    if file_path.exists() and self._is_frontend_file(file_path):
                        files.append(file_path)
            
            return files
        
        except Exception as e:
            logger.error(f"Failed to get staged files: {e}")
            return []
    
    async def get_uncommitted_changes(self) -> List[Path]:
        """Get uncommitted changes.
        
        Returns:
            List of changed file paths.
        """
        return await self.get_changed_files(base_ref="HEAD")


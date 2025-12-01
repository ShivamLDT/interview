"""Hash utilities for file hashing."""
import hashlib
from pathlib import Path


def calculate_file_hash(file_path: Path, algorithm: str = "sha256") -> str:
    """Calculate hash of a file.
    
    Args:
        file_path: Path to file.
        algorithm: Hash algorithm (sha256, md5, etc.).
        
    Returns:
        Hexadecimal hash string.
    """
    hash_obj = hashlib.new(algorithm)
    
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_obj.update(chunk)
    
    return hash_obj.hexdigest()


from pathlib import Path
from typing import Union

def path_exists(path_str: str) -> bool:
    """
    Check if a given path exists.

    :param path_str: The path to check.
    :type path_str: str
    
    :rtype bool: True if the path exists, False otherwise.
    """
    path = Path(path_str).expanduser().resolve()
    
    return path.exists()
    
def to_path(file_path: Union[str, Path]) -> Path:
    """
    Convert a string or Path to a resolved Path object.

    Parameters:
        file_path (Union[str, Path]): The file path to convert.

    Returns:
        Path: A resolved Path object representing the file path.
    """
    if isinstance(file_path, str):
        assert path_exists(file_path), f"Path does not exist: {file_path}"
    
    return Path(file_path).expanduser().resolve()
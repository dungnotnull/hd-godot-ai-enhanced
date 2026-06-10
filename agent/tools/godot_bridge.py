"""
godot_bridge.py â€” GDScript â†” Python HTTP bridge helper (request validation, response serialization)
"""

import json
from typing import Any, Dict

def validate_request(data: Dict[str, Any], required_fields: list) -> Dict[str, Any]:
    """Validate incoming request data.
    
    Args:
        data: The request data as a dictionary.
        required_fields: List of field names that must be present in data.
    
    Returns:
        The validated data dictionary.
    
    Raises:
        ValueError: If any required field is missing.
    """
    missing = [field for field in required_fields if field not in data]
    if missing:
        raise ValueError(f"Missing required fields: {missing}")
    return data

def serialize_response(data: Any) -> str:
    """Serialize response data to JSON string.
    
    Args:
        data: The data to serialize.
    
    Returns:
        JSON string representation of the data.
    """
    return json.dumps(data, ensure_ascii=False)

def deserialize_request(json_str: str) -> Dict[str, Any]:
    """Deserialize JSON string to dictionary.
    
    Args:
        json_str: JSON string from the request.
    
    Returns:
        Dictionary representation of the JSON.
    """
    return json.loads(json_str)

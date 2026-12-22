"""
db.py - JSON Flash Storage for IR Remote Key -> Pulse Array Mapping
"""

import json


class CodeDB:
    """JSON flash storage mapping key_id -> IR pulse array."""

    def __init__(self, path="ir_codes.json"):
        self.path = path
        self.data = {}
        self.load()

    def load(self):
        """Load saved key -> pulses mapping from flash."""
        try:
            with open(self.path, "r") as f:
                loaded = json.load(f)
                self.data = loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            self.data = {}
            self.save()
        return self.data

    def save(self):
        """Persist key -> pulses mapping to flash."""
        try:
            with open(self.path, "w") as f:
                json.dump(self.data, f)
            return True
        except Exception:
            return False

    def get(self, key_id):
        """Look up pulse array for key_id, or None."""
        return self.data.get(key_id, None)

    def save_code(self, key_id, pulses):
        """Store pulse array for key_id and write to flash."""
        self.data[key_id] = pulses
        return self.save()

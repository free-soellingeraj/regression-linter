"""Print every count's reading of this checkout's tree as JSON (`registry.Readings.at` reads it)."""
from __future__ import annotations

from tools.ci.quality.counts.registry import Readings

if __name__ == "__main__":
    print(Readings.here().model_dump_json())

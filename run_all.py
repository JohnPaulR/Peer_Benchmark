"""Run every stage in order. Stages stop at their gate; later stages are added as they are approved."""
import runpy
from pathlib import Path

STAGES = ["00_discovery.py", "01_profile.py", "02_main_lines.py", "03_match.py"]

if __name__ == "__main__":
    for script in STAGES:
        print(f"=== {script}")
        runpy.run_path(str(Path(__file__).resolve().parent / script), run_name="__main__")

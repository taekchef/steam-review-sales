#!/usr/bin/env python3
"""Run separately logged conservative reconciliation, then independent raw QA.

The checker is audit_gap_raw_coverage_check.py and never changes its inputs.
"""
import subprocess,sys
from pathlib import Path
BASE=Path(__file__).resolve().parent
if __name__=='__main__':
    subprocess.run([sys.executable,str(BASE/'reconcile_gap_coverage_rules.py'),*sys.argv[1:]],check=True)
    subprocess.run([sys.executable,str(BASE/'audit_gap_raw_coverage_check.py'),*sys.argv[1:]],check=True)

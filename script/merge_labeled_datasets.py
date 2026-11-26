#!/usr/bin/env python3
import os
import sys

script_dir = os.path.dirname(os.path.abspath(__file__))
target = os.path.join(script_dir, "02_processamento", "merge_labeled_datasets.py")
os.execv(sys.executable, [sys.executable, target] + sys.argv[1:])

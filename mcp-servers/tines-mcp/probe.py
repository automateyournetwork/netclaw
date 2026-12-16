#!/usr/bin/env python3
"""Run tines_mcp.probe from a checkout: python3 mcp-servers/tines-mcp/probe.py --help"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tines_mcp.probe import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())

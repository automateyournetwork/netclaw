#!/usr/bin/env python3
"""Run panorama_mcp.keygen from a checkout: python3 mcp-servers/panorama-mcp/keygen.py --help"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from panorama_mcp.keygen import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())

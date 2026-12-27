---
name: aws-architecture-diagram
description: "AWS architecture diagrams — generate visual network topology diagrams from supplied AWS resource data. Use when drawing AWS network diagrams, visualizing VPCs, mapping Transit Gateway topology, or generating architecture documentation."
version: 1.0.0
license: Apache-2.0
tags: [aws, diagram, architecture, visualization, topology]
---

# AWS Architecture Diagram

## MCP Server

Use `aws-diagram-mcp` and its local `generate_diagram` tool. Supply `nodes` as
1–40 printable resource labels of up to 36 characters each. Supply `edges` as up
to 80 directed pairs of zero-based node indexes. The tool returns SVG text.
It does not call AWS, run Python supplied by the caller or write output files.

## Workflow

1. Use topology the user supplied or separately authorized read-only results
   from `aws-network-ops`. Confirm ambiguous links. Never invent live state.
2. Shorten labels and omit secrets and unnecessary identifiers. Split large
   networks into smaller views. Keep node indexes consistent within each view.
3. Call `generate_diagram` with structured data. For example,
   `{"nodes":["VPC","Private subnet","Transit gateway"],"edges":[[0,1],[0,2]]}`.
4. Return the SVG and describe the data source and omissions. Save or share
   topology only at the user's request.

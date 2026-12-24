# Research

Five registrations use floating releases. Five explicitly forward access keys. The legacy installer only prints package names and scoped setup only checks uvx. IAM 1.1.5 defaults to read-only and accepts --allow-write rather than the old --readonly. Diagram and Cost Explorer still import the MCP 1.x FastMCP API.

PyPI marked every release of both original packages as yanked. Their notices
identify [Billing and Cost Management](https://pypi.org/project/awslabs.billing-cost-management-mcp-server/0.0.49/)
and a non-MCP agent skill as replacements. See the release metadata for
[Cost Explorer](https://pypi.org/pypi/awslabs.cost-explorer-mcp-server/0.0.21/json)
and [Diagram](https://pypi.org/pypi/awslabs.aws-diagram-mcp-server/1.0.23/json).
The new binding starts only the billing package's Cost Explorer subserver.
The local renderer keeps the diagram registration and accepts data only.
All six now use a single MCP 2.3.0 and FastMCP 4.1.2 wheel lock.

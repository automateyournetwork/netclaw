FROM python:3.12-slim AS builder

# Keep the compiler and headers out of the runtime image.
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc libffi-dev && \
    rm -rf /var/lib/apt/lists/*
COPY requirements.txt /build/requirements.txt
RUN python -m venv /opt/venv && \
    /opt/venv/bin/python -m pip install --no-cache-dir -r /build/requirements.txt

FROM python:3.12-slim

LABEL maintainer="NetClaw" \
      description="gNMI Streaming Telemetry MCP Server" \
      version="1.0.0"

RUN groupadd --gid 10001 gnmi && \
    useradd --uid 10001 --gid gnmi --create-home --shell /usr/sbin/nologin gnmi
WORKDIR /app
COPY --from=builder --chown=0:0 /opt/venv /opt/venv
COPY --chown=0:0 --chmod=0444 gnmi_client.py gnmi_mcp_server.py itsm_gate.py \
    models.py subscription_manager.py vendor_dialects.py yang_utils.py /app/

USER 10001:10001
# Check imports in the final image with the runtime identity and no device calls.
RUN /opt/venv/bin/python -I -B -c "import sys; sys.path.insert(0, '/app'); import gnmi_client, itsm_gate, subscription_manager, fastmcp_tasks"
ENTRYPOINT ["/opt/venv/bin/python", "-I", "-B", "-u", "/app/gnmi_mcp_server.py"]

# NetClaw on an Itential Gateway 5 (spec 222, NetClaw 2.1, experimental).
# The upstream gateway stays exactly as Itential ships it; NetClaw (a fresh Border
# and its Risk members) is installed on the same container and supervised beside it.
# Build with deploy/itential-gateway/build.sh (stages a context with tracked files only).
# Layer order: runtimes install from deps/ (dependency manifests only), the full source
# is copied last, so source edits do not rebuild the slow runtime layers.
ARG GATEWAY5_IMAGE
FROM ${GATEWAY5_IMAGE}

ARG OPENCLAW_VERSION=2026.7.1-2
# OpenClaw Slack channel plugin matching the OpenClaw pin (loaded only when a gateway has slack.env).
ARG OPENCLAW_SLACK_VERSION=2026.7.1
# NetBox MCP pinned to the commit scripts/netbox-compat.py has reviewed.
ARG NETBOX_MCP_REF=c2538cc9579a76e31a5fd87a472194207fbcdea4
# pyATS: NetClaw's managed pyATS MCP at its pinned revision and layout (upstream/ + marker).
# Alpine (musl) override: pyats 26.9 has no musllinux wheels, so pyats[full] is 26.11 here only.
ARG PYATS_MCP_REVISION=35c2fbbe58835133cc71aa203d1ffc25b71e544e
ARG PYATS_MUSL_VERSION=26.11
# Itential MCP and skills, fetched at pinned commits (GPL; not vendored into NetClaw).
ARG ITENTIAL_MCP_REF=fea0fd7da2691e3a9978f47d7773dc9db63ebf44
ARG ITENTIAL_ADMIN_SKILLS_REF=1b6cc83913330a05b8fb03af8e0180fb4a0e6866
ARG ITENTIAL_BUILDER_SKILLS_REF=dae09c6ed5360ed20feef9cb538987524bbd6fa5
ARG ITENTIAL_OPERATOR_SKILLS_REF=9e8e0822fdc83dec45666515ac4901d1573b8374
# Subnet calculator MCP at the commit config/fastmcp-external-patches.json reviewed.
ARG SUBNET_MCP_REF=5178da6f83ebd894fa7331a62e1087ec9550751b

USER root
RUN apk add --no-cache nodejs npm git tini supervisor bash openssh-client py3-bcrypt curl jq \
 && node --version && /usr/local/bin/python3.12 --version

COPY --chown=root:root deps/ /opt/netclaw/deps/

# Border/protocol runtime and the NetBox member runtime.
RUN set -eux; cd /opt/netclaw/deps; \
    /usr/local/bin/python3.12 -m venv /opt/netclaw/venvs/n2n; \
    /opt/netclaw/venvs/n2n/bin/pip install --no-cache-dir -q --upgrade pip; \
    /opt/netclaw/venvs/n2n/bin/pip install --no-cache-dir -q \
        -r mcp-servers/n2n-mcp/requirements.txt -r mcp-servers/protocol-mcp/requirements.txt \
        -r mcp-servers/netclaw-border-mcp/requirements.txt uvicorn \
        -c config/python-components/n2n.txt; \
    N=/opt/netclaw/netbox-mcp-server; git init -q $N; \
    git -C $N fetch -q --depth 1 https://github.com/netboxlabs/netbox-mcp-server.git "${NETBOX_MCP_REF}"; \
    git -C $N checkout -q FETCH_HEAD; \
    /opt/netclaw/venvs/n2n/bin/python scripts/netbox-compat.py --source $N; \
    /usr/local/bin/python3.12 -m venv /opt/netclaw/venvs/netbox; \
    /opt/netclaw/venvs/netbox/bin/pip install --no-cache-dir -q httpx "fastmcp==4.1.2" "fastmcp-tasks==4.1.2" requests pydantic pydantic-settings "certifi>=2026.10.18"; \
    /opt/netclaw/venvs/n2n/bin/python -c "import fastmcp, mcp, cryptography, websockets"

# OpenClaw (qualified pin) and HUD dependencies (installed for this platform: linux-x64-musl).
RUN set -eux; mkdir -p /opt/netclaw/openclaw; \
    npm install --no-fund --no-audit -q --prefix /opt/netclaw/openclaw "openclaw@${OPENCLAW_VERSION}"; \
    /opt/netclaw/openclaw/node_modules/.bin/openclaw --version; \
    mkdir -p /opt/netclaw/openclaw-plugins; \
    npm install --no-fund --no-audit -q --prefix /opt/netclaw/openclaw-plugins "@openclaw/slack@${OPENCLAW_SLACK_VERSION}"; \
    grep -q '"id": *"slack"' /opt/netclaw/openclaw-plugins/node_modules/@openclaw/slack/openclaw.plugin.json; \
    cd /opt/netclaw/deps/ui/netclaw-visual && npm ci --no-fund --no-audit -q; \
    npm cache clean --force

# CML, pyATS and Itential member runtimes.
RUN set -eux; cd /opt/netclaw/deps; \
    fetch() { git init -q "$3"; git -C "$3" fetch -q --depth 1 "$1" "$2"; git -C "$3" checkout -q FETCH_HEAD; rm -rf "$3/.git"; }; \
    /usr/local/bin/python3.12 -m venv /opt/netclaw/venvs/tools; \
    /opt/netclaw/venvs/tools/bin/pip install --no-cache-dir -q uv; \
    UV=/opt/netclaw/venvs/tools/bin/uv; export UV_CACHE_DIR=/tmp/uv; \
    git clone -q https://github.com/xorrkaz/cml-mcp.git /opt/netclaw/cml-mcp; \
    /usr/local/bin/python3.12 -m venv /opt/netclaw/venvs/cml; \
    /opt/netclaw/venvs/cml/bin/pip install --no-cache-dir -q -c config/python-components/cml.txt -e /opt/netclaw/cml-mcp; \
    /opt/netclaw/venvs/cml/bin/python -c "import importlib.util as u; assert u.find_spec('cml_mcp')"; \
    P=/opt/netclaw/venvs/pyats; /usr/local/bin/python3.12 -m venv $P; \
    fetch https://github.com/automateyournetwork/pyATS_MCP.git "$PYATS_MCP_REVISION" $P/upstream; \
    echo "pyats[full]==${PYATS_MUSL_VERSION}" > /tmp/pyats-override.txt; \
    $UV pip install -q --python $P/bin/python --override /tmp/pyats-override.txt -r $P/upstream/requirements.txt "mcp==2.3.0"; \
    $P/bin/python -c "import pyats, genie, unicon; from mcp.client.client import Client"; \
    printf '{"revision": "%s", "musl_pyats": "%s"}\n' "$PYATS_MCP_REVISION" "$PYATS_MUSL_VERSION" > $P/.netclaw-pyats-generation; \
    fetch https://github.com/itential/itential-mcp.git "$ITENTIAL_MCP_REF" /opt/netclaw/itential-mcp; \
    /usr/local/bin/python3.12 -m venv /opt/netclaw/venvs/itential; \
    $UV pip install -q --python /opt/netclaw/venvs/itential/bin/python /opt/netclaw/itential-mcp; \
    /opt/netclaw/venvs/itential/bin/itential-mcp --help >/dev/null; \
    mkdir -p /opt/netclaw/itential-skills; \
    fetch https://github.com/itential/admin-skills.git "$ITENTIAL_ADMIN_SKILLS_REF" /opt/netclaw/itential-skills/admin-skills; \
    fetch https://github.com/itential/builder-skills.git "$ITENTIAL_BUILDER_SKILLS_REF" /opt/netclaw/itential-skills/builder-skills; \
    fetch https://github.com/itential/operator-skills.git "$ITENTIAL_OPERATOR_SKILLS_REF" /opt/netclaw/itential-skills/operator-skills; \
    test "$(ls /opt/netclaw/itential-skills/*/skills/*/SKILL.md | wc -l)" -ge 20; \
    fetch https://github.com/automateyournetwork/GeminiCLI_SubnetCalculator_Extension.git "$SUBNET_MCP_REF" /opt/netclaw/ext/mcp-servers/subnet-calculator-mcp; \
    /usr/local/bin/python3.12 -m venv /opt/netclaw/venvs/subnet; \
    $UV pip install -q --python /opt/netclaw/venvs/subnet/bin/python -r config/python-components/subnet-calc.txt; \
    rm -rf /tmp/uv /tmp/pyats-override.txt

ARG NETCLAW_VERSION=dev

# NetClaw source last. Runtime-installed components are linked where NetClaw expects them.
COPY --chown=root:root source/ /opt/netclaw/source/
RUN set -eux; S=/opt/netclaw/source; \
    ln -s /opt/netclaw/netbox-mcp-server $S/mcp-servers/netbox-mcp-server; \
    ln -s /opt/netclaw/cml-mcp $S/mcp-servers/cml-mcp; \
    /opt/netclaw/venvs/n2n/bin/python $S/scripts/apply-fastmcp-patches.py --root /opt/netclaw/ext --component subnet-calc; \
    ln -s /opt/netclaw/ext/mcp-servers/subnet-calculator-mcp $S/mcp-servers/subnet-calculator-mcp; \
    mv /opt/netclaw/deps/ui/netclaw-visual/node_modules $S/ui/netclaw-visual/node_modules; \
    rm -rf /opt/netclaw/deps; \
    cp -R $S/itential/gateway-services /opt/netclaw/gateway-services; \
    cd /opt/netclaw/gateway-services; git init -q -b main; git add -A; \
    git -c user.name=netclaw -c user.email=netclaw@localhost commit -q -m "NetClaw gateway services ${NETCLAW_VERSION}"; \
    echo "${NETCLAW_VERSION}" > $S/VERSION; \
    mkdir -p /var/lib/netclaw /run/netclaw-secrets; \
    chown -R itential:itential /var/lib/netclaw /opt/netclaw/gateway-services $S/ui/netclaw-visual; \
    chmod 700 /var/lib/netclaw; chmod 755 $S/deploy/itential-gateway/entrypoint.sh

ENV NETCLAW_IMAGE_VERSION=${NETCLAW_VERSION} \
    PATH=/opt/netclaw/openclaw/node_modules/.bin:/opt/netclaw/venvs/n2n/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin

LABEL org.netclaw.spec="219" org.netclaw.version="${NETCLAW_VERSION}" \
      org.netclaw.openclaw="${OPENCLAW_VERSION}" org.netclaw.role="itential-gateway-border" \
      org.netclaw.pyats-musl-override="${PYATS_MUSL_VERSION}"

USER itential
VOLUME ["/etc/gateway", "/var/lib/netclaw"]
EXPOSE 1179 3080
ENTRYPOINT ["/sbin/tini", "--", "/opt/netclaw/source/deploy/itential-gateway/entrypoint.sh"]

# Quickstart: NerdGram with NetClaw (spec 201)

## 1. Run NerdGram (operator, NerdGram host)

```bash
docker run -d --name nerdgram1337 --restart unless-stopped \
  -p 127.0.0.1:8787:8787 \
  -e NERDGRAM_DATA_DIR=/data -e NERDGRAM_INSTALL=docker \
  -v nerdgram-data:/data \
  ghcr.io/networknerd1337/nerdgram1337:latest
```

NerdGram also runs on Node.js 20 or later; see the
[NerdGram install guide](https://github.com/NetworkNerd1337/nerdgram1337/blob/main/docs/install.md).
The npm package `nerdgram1337` is only the `nerdgram` client command, not the app.

## 2. Create a token (on the NerdGram host only)

```bash
docker exec nerdgram1337 nerdgram token create --name netclaw --scope read
# --scope read-write only when NetClaw must create or change diagrams
```

On Node.js use Settings -> Tokens at `http://127.0.0.1:8787/settings#tokens` (Settings cannot create a token in Docker). The token is shown once.

## 3. Configure NetClaw

```bash
./scripts/install.sh            # choose the "NerdGram" component (Analysis & Diagrams)
# put the token in ~/.openclaw/.env:
#   NERDGRAM_TOKEN=<token>
# only for a NerdGram on another host:
#   NERDGRAM_MCP_URL=http://<host>:8787/mcp
openclaw gateway restart
```

For a NerdGram on another host, the NerdGram side must opt in: `HOST=0.0.0.0` on Node.js, or publish `<lan-ip>:8787:8787` and set `NERDGRAM_ALLOWED_HOSTS` on Docker. `/mcp` is plain HTTP; keep it on a trusted network.

## 4. Check

- Ask NetClaw: "List my NerdGram diagrams." Expect `nerdgram_list`.
- A read token exposes 8 tools; a read-write token exposes 21.
- Optional DefenseClaw allowlist: `specs/201-nerdgram-skill/contracts/registration.md`.

## 5. Validate offline

```bash
bash tests/nerdgram/run-tests.sh
python3 scripts/run-contract-tests.py --suite nerdgram
```

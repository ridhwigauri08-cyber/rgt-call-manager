# rgt-mcp — Sarvam voice agent ke liye MCP server

Sarvam ke **Integrations → MCP** me yeh server add hota hai, taaki `08064269488` par
aane wali call ke dauraan agent live data se jawab de sake.

## Tools

| Tool | Kab call hota hai | Data kahan se |
|---|---|---|
| `plot_rate(size)` | rate / kimat / price poochhne par | `kb_entries` (category `price`) |
| `available_plots()` | availability / possession | `kb_entries` (category `availability`) |
| `office_info()` | address / timing / site visit | `kb_entries` (location, general) |
| `customer_balance(phone)` | payment / kist / baaki paisa | `customers.outstanding` (Khatabook) |
| `customer_history(phone)` | "pehle baat hui thi" | `calls` + `enquiries` |
| `save_query(phone, question)` | jawab na mile to sawaal darj | `enquiries` (status `open`) |

Sab tools **wahi Neon database** use karte hain jo call manager app use karta hai — koi alag copy nahi.

## Deploy (Render)

1. Render → **New → Web Service** → isi repo me root directory `rgt-mcp` rakhein
2. Runtime: **Docker** (ya Python 3.12 + `python server.py`)
3. Health check path: `/api/health`
4. Environment:

| Name | Value |
|---|---|
| `DATABASE_URL` | Neon pooled connection string |
| `MCP_TOKEN` | lamba random string (recommended) |
| `MCP_PATH` | `/mcp` (default) |

5. Deploy ke baad check:
```bash
curl https://<service>.onrender.com/api/health
# {"status":"ok","server":"rgt-mcp","auth":true,"database":true,"tools":[...]}
```

## Sarvam me add karna

1. Sarvam dashboard → **Integrations** → **Add MCP server**
2. Endpoint URL: `https://<service>.onrender.com/mcp`
3. Auth header (agar console support kare): `Authorization: Bearer <MCP_TOKEN>`
4. Save → tools list dikhni chahiye
5. Agent editor → **Add a tool → MCP** → server chunein → jo actions chahiye tick karein
6. Parameter mapping:
   - `customer_balance.phone` → agent variable (caller ka number)
   - `save_query.phone` → agent variable, `question` → conversation se
   - `plot_rate.size` → conversation se

## Local test

```bash
export DATABASE_URL="postgresql://user:pass@host/db"
pip install -r requirements.txt
python server.py          # http://127.0.0.1:8000
curl localhost:8000/api/health
```

MCP handshake test:
```bash
curl -s localhost:8000/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize",
       "params":{"protocolVersion":"2025-06-18","capabilities":{},
                 "clientInfo":{"name":"curl","version":"1"}}}'
```

## Security

- `MCP_TOKEN` set karein — warna koi bhi tool call kar sakta hai (write tool `save_query` bhi)
- DB user ko sirf `public` schema par `SELECT/INSERT` chahiye
- Sarvam URL ko configure karte waqt check karta hai ki address public ho — Render ka URL theek hai

# Samvaad tool: `get_live_instruction` (Shubh ke liye)

Is tool se Shubh **call ke dauraan** console se bheja gaya live instruction padh sakta hai.

## Endpoint

```
GET https://rgt-call-manager.onrender.com/api/mcp/agent/instruction
```

Query parameters (koi ek):

| Param | Kya bhejein | Kab |
|---|---|---|
| `call_uuid` | Samvaad ka interaction id (`sarvam-<id>` bhi chal jata hai) | normally yahi |
| `interaction_id` | sirf id (bina `sarvam-` prefix) | agar uuid na ho |
| `call_id` | call manager ka internal id | console se test karte waqt |

## Response

```json
{
  "ok": true,
  "call_id": 8,
  "instruction": "Payment ka hisaab poochho",
  "speak": "Payment ka hisaab poochho"
}
```

Instruction khaali ho to:

```json
{ "ok": true, "call_id": 8, "instruction": "", "speak": "Abhi koi naya instruction nahi hai." }
```

Call na mile to:

```json
{ "ok": false, "instruction": "", "note": "call nahi mili" }
```

## Samvaad me tool kaise banayein

Agent (Conversation Agent 9397) → **Tools** → Add tool → HTTP:

| Field | Value |
|---|---|
| Name | `get_live_instruction` |
| Method | `GET` |
| URL | `https://rgt-call-manager.onrender.com/api/mcp/agent/instruction` |
| Query param | `call_uuid` = `{{interaction_id}}` (ya jo variable Samvaad de) |
| Runs | During call |
| Auth | koi nahi (public read-only, sirf instruction text) |

Tool description (agent ko batane ke liye):

> Call ke dauraan supervisor ka live instruction laata hai. Har 2-3 turn ke baad ek baar
> call karein. `speak` field ko hi bolna hai. Agar instruction khaali ho to purane kaam
> par hi chalein — naya instruction nahi hai.

## Agent ke instructions me add karein

```
Live instruction:
- Call ke beech me har 2-3 turn par tool:get_live_instruction call karein.
- Agar instruction mile to usko priority se follow karein, par caller ko rukna na batao.
- Instruction khaali ho to apne normal flow par chalein.
```

## Kaam kaise karta hai

```
Console (Live calls tab)  ->  POST /api/mcp/live/{call_id}/instruction
                              (call_instructions + call_events me save)
Shubh (Samvaad)           ->  GET  /api/mcp/agent/instruction?call_uuid=...
                              (latest instruction padhta hai)
```

## Test

```bash
curl "https://rgt-call-manager.onrender.com/api/mcp/agent/instruction?call_uuid=sarvam-int-2001"
```

## Note

- Instruction sirf usi call ke liye hai; agli call par naya instruction bhejna hoga.
- Console ke "AI suggestion" se bana text bhi isi raaste se Shubh tak pahunchta hai.

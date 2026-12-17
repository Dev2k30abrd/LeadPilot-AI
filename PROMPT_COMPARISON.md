# LeadPilot AI — Gemini Prompt Comparison

- Model: gemini-3.5-flash-lite
- Total synthetic cases: 30
- Comparison: qualification V1 vs V2

## Results

| Metric | V1 | V2 |
|---|---:|---:|
| JSON parse success | 56.7% | 0.0% |
| Schema validity | 56.7% | 0.0% |
| Mean latency (ms) | 2243.49 | N/A |
| P95 latency (ms) | 4948.16 | N/A |
| Prompt tokens | 12679 | N/A |
| Output tokens | 2408 | N/A |
| Total tokens | 15087 | N/A |
| API errors | 13 | 30 |

## Interpretation and limitations

- JSON parsing success measures whether the response can be parsed.
- Schema validity measures whether the response passes Pydantic validation.
- Neither metric proves that extracted facts are correct.
- Extraction accuracy requires human-reviewed gold field labels.
- Token counts are reported when returned by the API.
- API cost is not estimated because pricing is not hardcoded.
- Latency is measured locally and includes network/API response time.
- This is a synthetic benchmark, not a production evaluation.

## Individual outputs

See `PROMPT_COMPARISON.json` for per-case outputs and errors.

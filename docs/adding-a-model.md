# Adding a model to SightRead

1. Copy `models.example.yaml` to `models.yaml` (gitignored).
2. Add an entry - any OpenAI-compatible endpoint works, including local
   llama-server / vLLM:

```yaml
models:
  - label: your-model-77b
    provider: yourlab          # pricing key in sightread/cost.py (add yours!)
    base_url: https://api.yourlab.com/v1
    api_key_env: YOURLAB_API_KEY
    model: your-model-77b
    max_tokens: 16384
    timeout_s: 900
    params: { temperature: 1.0, top_p: 0.95 }
```

3. `sightread run --pack packs/mahjong --models models.yaml --runs 3`

Rules of the benchmark:

- **Recommended settings verbatim.** Use the provider's recommended sampling
  settings; the 3 runs measure variance, not tuning.
- **No image pre-processing.** Send the screenshot as-is.
- **Local models welcome and encouraged** - they cost $0 and the original
  run's best tile-reader was local.
- Failed calls are recorded, not hidden; they appear as failures in the report.

To make your result official on the public leaderboard, open a PR with your
`results/leaderboard.md` + `results.csv` and the model config (keys redacted)
- CI re-scores `calls.jsonl` to verify.

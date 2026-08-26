# Stage 8 Evaluation + Quality Assurance

Run from the Stage 5 project root:

```cmd
pip install openai python-dotenv
python -m stage8.run_eval
echo %ERRORLEVEL%
```

Add to `.env`:

```env
JUDGE_MODEL=openrouter/free
STAGE8_JUDGE_MAX_REQUESTS=20
STAGE8_REGRESSION_TOLERANCE=0.0
```

Uses the existing `OPENROUTER_API_KEY`.

The harness:
- runs exactly 25 versioned cases
- tests prompt v1 and v2
- performs deterministic checks first
- supports exact-match, schema validity, citation support, refusal correctness and unsupported-claim checks
- uses OpenRouter Free as an optional qualitative judge
- creates a baseline on the first run
- compares later runs against baseline
- exits 1 on regression and 0 otherwise

The first run creates `baseline/baseline.json`. Review it before treating it as a known-good baseline.

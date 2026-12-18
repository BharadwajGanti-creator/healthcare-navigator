# Engineering case study (portfolio)

## Problem

Help users navigate Irish GP Visit Card eligibility **indicatively** without issuing HSE decisions, while keeping policy evidence, rules and reasoning auditable.

## Architecture

- **Scheduled ingestion** (CLI) → human-approved corpus + rules  
- **Per-request LangGraph** (deterministic) → retrieval → gates → optional LLM explanation  
- **FastAPI** stateless API  

Component classification: **one deterministic workflow graph** (not multiple autonomous agents); **optional LLM adapter** for narration only; standard services for ingestion, FTS, rules storage.

## Trade-offs

- Fail-closed gates vs coverage — unknown effective dates block narrative  
- Conservative citation verification vs fluent LLM prose — unverified claims → fallback  
- Synthetic fixtures enable CI; production remains blocked without HSE approval  

## Evaluation

- 10 golden synthetic scenarios with explicit denominators  
- Metamorphic means-test boundary at synthetic €300  
- Adversarial LLM tests offline  

## Failures found and fixed

- Clarify path used for incomplete requests in negative tests (G06–G09) — fixed scenario inputs  
- Golden `trace_excludes: fallback` did not match node name `fallback_response` — YAML corrected  
- Token-overlap-only citation check — replaced with phrase + negation guards  

## AI-assisted development

Built with Cursor/LLM-assisted iteration; requirements and gates were specified explicitly; **no claim of commercial production AI operations**. Human review required before any live HSE policy activation.
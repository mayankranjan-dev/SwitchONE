# SwitchOne: Implementation Tasks

- [x] 1. Project skeleton and packaging
  - requirements.txt (pinned), .gitignore, .env.example, pytest.ini, run.bat, run.sh
  - _Requirements: R2.1, R8.1_

- [x] 2. Config, logging, database and settings store
  - app/config.py, app/logging_setup.py, app/db.py, app/settings_store.py, app/prices.py
  - Key masking, DB > env > default precedence, keys never logged
  - _Requirements: R5.2, R5.3_

- [x] 3. Classifier
  - data/labeled_prompts.csv (~150 rows), app/classifier/features.py, app/classifier/model.py
  - scripts/train_classifier.py with CV accuracy and confusion matrix
  - _Requirements: R4.1, R4.2, R4.4_

- [x] 4. Routing decision
  - app/router/decision.py with commented thresholds, low-confidence bump, top features
  - _Requirements: R4.3_

- [x] 5. Providers
  - base interface, simulated (tiered templates, latency, quirks), ollama, gemini (generateContent), premium (openai / anthropic), registry
  - _Requirements: R3.1-R3.5_

- [x] 6. Router engine
  - Fallback order, one-step escalation, timeouts, cost + token accounting, logging to SQLite
  - _Requirements: R1.1, R1.3, R3.6, R3.7, R5.4_

- [x] 7. Stats, traffic, eval services
  - app/services/costs.py, stats.py, traffic.py, evaluation.py; scripts/eval_router.py
  - _Requirements: R5.1, R6_

- [x] 8. API and app wiring
  - All endpoints, CSV export, lifespan seeding and background eval, static serving, optional admin token
  - _Requirements: R1, R2.2, R5_

- [x] 9. Frontend
  - index.html, app.css, JS modules: shell, overview (metrics, tier bars, SVG chart, tables, events), playground, request log with drawer, providers & settings
  - _Requirements: R7_

- [x] 10. Deployment files
  - Dockerfile, .dockerignore, render.yaml
  - _Requirements: R8.1_

- [x] 11. Tests
  - decision, costs, fallback/escalation, stats, settings masking, API smoke
  - _Requirements: R8.2_

- [x] 12. README
  - _Requirements: R8.3_

- [x] 13. Verification
  - Run tests, train classifier, start server via run script from a clean state, call every endpoint, load each view's data, fix failures

- [x] 14. Fallback rule correction
  - Simulated stand-in with no real provider set up is the configured route (route_note), not a fallback; migration for old databases; stats, logs, UI and tests updated

- [x] 15. Model names
  - Editable model names with Test model (one tiny request, provider's own error text); model errors degrade to the next available provider with the reason logged; tests

# Financial Fraud Analysis Platform

Fraud detection platform combining MongoDB (transaction storage) and Neo4j (graph analysis of accounts, devices and beneficiaries), with an explainable rule engine and a Streamlit dashboard.

```
fictitious transactions → MongoDB → projection to Neo4j → rule engine → alert dashboard
```

## Project structure

| Folder / file | Role |
|---|---|
| `config.py` | Reads the configuration from `.env` and stops with a clear message if a variable is missing. |
| `data/` | Transaction generator and the generated dataset (`data/generated/`). |
| `mongo/` | MongoDB access: connection, `transactions` schema, validation, indexes, aggregations. |
| `graph/` | Neo4j access: connection, graph model, constraints, MongoDB → Neo4j synchronisation. |
| `rules/` | Explainable detection rules (R1 shared device, R2 common beneficiary, R3 transfer chain). |
| `app/` | Streamlit interface: login, dashboard, filters, admin CRUD, PDF export. |
| `scripts/` | Command-line utilities (connection check, database initialisation, import). |
| `tests/` | Automated tests (pytest), positive and negative cases. |
| `docs/` | Data model, graph model and other documentation. |

## Requirements

- Python 3.11 or later
- MongoDB Community (local install, port 27017)
- Neo4j Community 5 (local install, Bolt port 7687)

## Setup

```bash
# 1. Virtual environment and dependencies
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt

# 2. Configuration: copy the example and put your own Neo4j password
copy .env.example .env         # Windows
# cp .env.example .env         # macOS / Linux

# 3. Start MongoDB and Neo4j, then check both connections
python scripts/check_connections.py

# 4. Create the collections (validators, indexes) and graph constraints
python scripts/init_databases.py

# 5. Generate the 500 fictitious transactions and import them into MongoDB
python -m data.generator
python scripts/import_transactions.py

# 6. Project the transactions into the Neo4j graph
python scripts/sync_graph.py

# 7. Run an analysis (rules R1, R2, R3): alerts are stored in MongoDB
python scripts/run_analysis.py

# 7b. Check that Neo4j matches MongoDB (add --repair to rebuild the graph if not)
python scripts/check_consistency.py

# 8. Create the first administrator (the password is asked, then stored as a bcrypt hash)
python scripts/create_user.py <username> admin

# 9. Start the dashboard, then sign in at http://localhost:8501
streamlit run app/streamlit_app.py

# 10. Run the tests (integration tests against the real databases: set RUN_INTEGRATION=1)
pytest
```

`.env` is ignored by Git: passwords never go into the repository.

## Documentation

- [MongoDB transaction schema](docs/transaction_schema.md)
- [Neo4j graph model](docs/graph_model.md)
- [Sample transactions](docs/sample_transaction.json)
- [Fictitious dataset and import](docs/dataset.md)
- [Detection rules, priorities and analysis history](docs/rules.md)
- [Analysis queries (MongoDB aggregations, Cypher traversals)](docs/queries.md)
- [Streamlit interface: pages and roles](app/README.md)
- [PDF report of an analysis](docs/pdf_report.md)

## Git workflow

- `main`: stable version, updated by a pull request from `dev` at the end of each sprint.
- `dev`: daily work.

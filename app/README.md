# app/

Streamlit interface. Start it from the project root:

```bash
streamlit run app/streamlit_app.py
```

Users sign in with an account stored in MongoDB (`users` collection, bcrypt hash). The first
administrator is created with `python scripts/create_user.py <username> admin`; the others from the
Users page.

| Page | Roles | Content |
|---|---|---|
| Overview | admin, analyst | Export PDF and Run analysis buttons, KPIs, entity network (Neo4j), alerts by rule and by priority, last analysis, daily activity, priority queue |
| Alerts | admin, analyst | Filters by rule, priority and period (combinable), Export PDF of the filtered alerts; selecting an alert shows the suspicious path dot by dot, why it was raised, the entities and the alert graph |
| Network explorer | admin, analyst | Neighbourhood of an account, device or merchant, 1 to 3 steps away |
| Analyses | admin, analyst | History of every analysis run and a Run analysis button |
| Transactions | admin | Search and list; create, edit and delete a transaction; import a JSON or CSV file with a report of imported, duplicate and rejected rows. Every change updates MongoDB, then Neo4j |
| Users | admin | Create accounts, change role, disable, reset password |

The role is checked on every page, not only hidden in the menu (`app/permissions.py`).

| File | Role |
|---|---|
| `streamlit_app.py` | Entry point: login gate, navigation by role, logout |
| `theme.py`, `assets/`, `../.streamlit/config.toml` | Colours, fonts and styles of the interface |
| `queries.py` | Data read by the pages (MongoDB and Neo4j), without Streamlit code so it can be tested |
| `network.py` | Network drawing with pyvis (small dots on a dark background) |
| `data.py` | Connections shared by all sessions |
| `views/` | One file per page |

## PDF report

`reports/pdf_report.py` builds the report with reportlab: cover with the context (analysis, date, author,
filters), summary (key figures, alerts by rule and by priority), one page per alert (why, path drawn dot
by dot, entities, transactions) and an appendix with the rules. On the Alerts page the report contains only
the alerts that match the filters.

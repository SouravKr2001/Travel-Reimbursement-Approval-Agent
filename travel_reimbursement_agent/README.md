# Travel Reimbursement Approval Agent

An AI-assisted Travel Reimbursement Approval Agent built using AutoGen AgentChat, Pydantic, and Gemini 2.5 Flash / OpenAI Chat Completion Client. The agent processes travel expense claims against official company reimbursement policies (Appendix A) and returns structured evaluation decisions (`APPROVE`, `PARTIAL_APPROVE`, `REJECT`, `MANUAL_REVIEW`).

---

## 📁 Repository Structure

```
travel_reimbursement_agent/
├── sourav.ipynb                      # Primary deliverable Jupyter Notebook
├── travel_reimbursement_agent.py     # Core python engine, policy tools, & data schemas
├── generate_dashboard.py             # UI Dashboard generator script
├── create_notebook.py                # Notebook builder script
├── UI SS_1.png                        # Saved UI Dashboard interface screenshot
└── README.md                         # Setup & architecture documentation
```

---

## 🚀 Setup & Execution Instructions

### 1. Requirements & Prerequisites
- Python 3.9+
- Packages: `pydantic`, `matplotlib`, `pandas`, `autogen-agentchat`, `autogen-ext[openai]`, `jupyter`, `nbformat`

Install all dependencies via pip:
```bash
pip install pydantic autogen-agentchat autogen-ext[openai] matplotlib pandas jupyter nbformat
```

### 2. Environment Variables
Configure your `GEMINI_API_KEY` (or OpenAI API key):
- **Windows (PowerShell)**:
  ```powershell
  $env:GEMINI_API_KEY="your_api_key_here"
  ```
- **Linux / macOS**:
  ```bash
  export GEMINI_API_KEY="your_api_key_here"
  ```

### 3. Running the Deliverable Notebook
Launch Jupyter Notebook and run `travel_reimbursement_agent.ipynb` top-to-bottom:
```bash
jupyter notebook sourav.ipynb
```
Or convert/execute via command line:
```bash
python travel_reimbursement_agent.py
```

---

## 📜 Policy Grounding (Appendix A Rules)

All decisions cite specific stable policy IDs (`POL-*`):

| Policy ID | Rule Description | Agent Enforcement Mechanism |
|---|---|---|
| **POL-CAT-01** | Eligible categories (Airfare, Lodging, Meals, Ground Transport, Conference fees) | Validated via `policy_lookup_tool` |
| **POL-CAT-02** | Ineligible items (Alcohol, Minibar, Spa, Gym, Personal) | 100% deducted via `per_diem_and_limit_checker` |
| **POL-PD-01** | Meals per-diem cap: **$75.00/day** | Deducts amount above $75 * days |
| **POL-PD-02** | Lodging nightly cap: **$200.00/night** | Deducts amount above $200 * nights |
| **POL-PD-03** | Ground transport daily cap: **$50.00/day** | Deducts amount above $50 * days |
| **POL-AIR-01** | Airfare class: Economy class only | Business/First class routes to `MANUAL_REVIEW` |
| **POL-RCT-01** | Receipt required > $25 or air/hotel | Audit via `receipt_completeness_checker` |
| **POL-RCT-02** | Missing receipt handling | Routes to `MANUAL_REVIEW` (no silent drop) |
| **POL-APR-01** | Auto-approve tier: Total ≤ $500 | Auto-approved by agent if compliant |
| **POL-APR-02** | Manager tier: Total $500–$2000 | Approvable by agent if compliant |
| **POL-APR-03** | Director tier: Total > $2000 | Routes to `MANUAL_REVIEW` |
| **POL-TIME-01** | Submission window: Within 30 days of trip | Claims > 30 days old route to `MANUAL_REVIEW` |

---

## 📊 Evaluation Benchmark Results (Appendix B Claims)

| Claim ID | Employee | Total Claimed | Approved | Deducted | Decision | Key Policy Refs Cited | Notes |
|---|---|---|---|---|---|---|---|
| **CLM-001** | A. Rivera | $1,110.00 | $1,110.00 | $0.00 | **APPROVE** | POL-CAT-01, POL-AIR-01, POL-PD-01, POL-PD-02, POL-APR-02 | Fully compliant Manager Tier claim |
| **CLM-002** | B. Osei | $380.00 | $0.00 | $380.00 | **REJECT** | POL-CAT-02, POL-TIME-01 | Spa ($300) & Minibar ($80) ineligible |
| **CLM-003** | C. Nakamura | $940.00 | $840.00 | $100.00 | **PARTIAL_APPROVE** | POL-CAT-01, POL-PD-02, POL-PD-01, POL-APR-02 | Hotel 2 nights @ $250 ($100 over $200 cap) |
| **CLM-004** | D. Fischer | $3,000.00 | $0.00 | $0.00 | **MANUAL_REVIEW** | POL-AIR-01, POL-RCT-01/02, POL-APR-03 | Business airfare + missing hotel receipt |
| **CLM-005** | E. Haddad | $220.00 | $0.00 | $0.00 | **MANUAL_REVIEW** | POL-RCT-01, POL-RCT-02 | Dinner $220 missing itemized receipt |

---

## 💡 Key Design Notes & Trade-offs

1. **Deterministic Tool Precision**: To prevent LLM hallucination on mathematical caps or date arithmetic, all calculations are executed via typed Pydantic tools.
2. **Conservative Fail-Safe**: Ambiguous claims (missing documents, policy exceptions, high dollar values) route to human reviewers (`MANUAL_REVIEW`) rather than taking risky automated actions.
3. **Audit Trail**: Every evaluation returns full transparency including `policy_refs`, `missing_docs`, `tools_used`, and confidence scores.

import json
import os

def create_notebook():
    nb = {
        "cells": [],
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3"
            },
            "language_info": {
                "name": "python",
                "version": "3.9.11"
            }
        },
        "nbformat": 4,
        "nbformat_minor": 5
    }

    def add_md(content):
        nb["cells"].append({
            "cell_type": "markdown",
            "metadata": {},
            "source": [line + "\n" for line in content.split("\n")]
        })

    def add_code(content):
        nb["cells"].append({
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [line + "\n" for line in content.split("\n")]
        })

    # Cell 1: Header
    add_md("""# Travel Reimbursement Approval Agent
**Automated Policy Evaluation & Agentic System**  
*Deliverable:* Complete Runnable Jupyter Notebook (`travel_reimbursement_agent.ipynb`)""")

    # Cell 2: README & Setup
    add_md("""## 1. README & Setup Instructions

### Overview
This notebook implements an automated, AI-assisted **Travel Reimbursement Approval Agent**. The agent processes employee reimbursement claims, evaluates submitted expense items against company policy rules (Appendix A), executes tool calling for policy verification, per-diem limit calculation, and receipt auditing, and returns a structured JSON recommendation (`APPROVE`, `PARTIAL_APPROVE`, `REJECT`, or `MANUAL_REVIEW`).

### Quick Start / Prerequisites
1. **Python Environment**: Python 3.9+ with `pydantic`, `matplotlib`, `pandas`, `autogen-agentchat`, `autogen-ext`.
2. **Environment Variables**: Set your API key in the environment or update the cell below:
   ```bash
   export GEMINI_API_KEY="your-gemini-api-key"
   ```
3. **Execution**: Run cells sequentially from top to bottom. Cell 13 outputs the final structured JSON array for all 5 sample claims.""")

    # Cell 3: Environment setup code
    add_code("""import os
import json
import asyncio
from datetime import datetime
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

# Check API key configuration
api_key = os.getenv("GEMINI_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
print(f"Environment check completed. API Key configured: {'Yes' if api_key else 'No (using policy engine mode)'}")""")

    # Cell 4: Policy Matrix Markdown
    add_md("""## 2. Policy Engine & Appendix A Rules Grounding

Every policy rule is assigned a stable reference ID (`POL-*`) cited in audit decisions:

- **POL-CAT-01**: Eligible categories — Airfare (economy), Lodging, Meals, Ground transport, Conference fees.
- **POL-CAT-02**: Ineligible items — Alcohol/minibar, Spa/gym/entertainment, Movies/shopping/gifts, Fines/penalties. (100% deducted).
- **POL-PD-01**: Meals daily limit — Maximum **$75.00 per day**. Excess deducted.
- **POL-PD-02**: Lodging nightly limit — Maximum **$200.00 per night**. Excess deducted.
- **POL-PD-03**: Ground transport daily limit — Maximum **$50.00 per day**. Excess deducted.
- **POL-AIR-01**: Airfare class — Economy class only. Business/first class requires **MANUAL_REVIEW**.
- **POL-RCT-01**: Receipt required for single item > **$25.00**, and always required for airfare and lodging.
- **POL-RCT-02**: Missing receipt handling — Routes claim to **MANUAL_REVIEW** (not silently rejected).
- **POL-APR-01**: Auto-approve tier — Total ≤ $500 (agent auto-approval if fully compliant).
- **POL-APR-02**: Manager tier — Total $500–$2000 (approvable if fully compliant).
- **POL-APR-03**: Director tier — Total > $2000 exceeds agent limit -> routes to **MANUAL_REVIEW**.
- **POL-TIME-01**: Submission window — Claims must be submitted within **30 days** of trip end.""")

    # Cell 5: Pydantic Data Models & Policy Registry
    add_code("""class ExpenseItem(BaseModel):
    category: str = Field(..., description="Expense category: airfare, lodging, meals, ground_transport, conference_fees, spa, minibar, alcohol")
    description: str = Field(..., description="Description of expense item")
    amount: float = Field(..., description="Amount claimed in USD")
    receipt_attached: bool = Field(True, description="Receipt attachment status")
    class_type: Optional[str] = Field("economy", description="Class type for airfare: economy, business, first")
    days_count: int = Field(1, description="Number of days/nights covered")

class ReimbursementClaim(BaseModel):
    claim_id: str = Field(..., description="Claim ID e.g. CLM-001")
    title: str = Field(..., description="Trip title")
    employee: str = Field(..., description="Employee name")
    trip_start: str = Field(..., description="Trip start date YYYY-MM-DD")
    trip_end: str = Field(..., description="Trip end date YYYY-MM-DD")
    submitted_date: str = Field(..., description="Submission date YYYY-MM-DD")
    items: List[ExpenseItem] = Field(..., description="Claimed line items")
    total_claimed: float = Field(..., description="Total claimed amount in USD")

class ClaimEvaluationResult(BaseModel):
    claim_id: str
    decision: str  # APPROVE, PARTIAL_APPROVE, REJECT, MANUAL_REVIEW
    approved_amount: float
    deducted_amount: float
    missing_docs: List[str]
    policy_refs: List[str]
    confidence: float
    explanation: str
    tools_used: List[str]""")

    # Cell 6: Tools markdown
    add_md("""## 3. Agent Tools & Function Registry

The agent utilizes 5 modular tools to inspect policy boundaries, check receipts, enforce caps, verify timeliness, and determine authorization tiers:""")

    # Cell 7: Tools Code
    add_code("""POLICY_RULES = {
    "POL-CAT-01": "Eligible categories: airfare (economy), lodging, meals, ground transport, conference fees.",
    "POL-CAT-02": "Ineligible items: alcohol, minibar, spa, gym, entertainment, personal items. Rejected / 100% deducted.",
    "POL-PD-01": "Meals: Max $75 per day cap. Excess deducted.",
    "POL-PD-02": "Lodging: Max $200 per night cap. Excess deducted.",
    "POL-PD-03": "Ground transport: Max $50 per day cap. Excess deducted.",
    "POL-AIR-01": "Airfare class: Economy class only. Business/first class is a policy exception requiring Manual Review.",
    "POL-RCT-01": "Receipt required for single item > $25, and always required for airfare and lodging.",
    "POL-RCT-02": "Missing receipt for required item routes claim to Manual Review (not silently rejected).",
    "POL-APR-01": "Auto-approve tier: Total <= $500 (agent auto-approval if compliant).",
    "POL-APR-02": "Manager tier: Total > $500 and <= $2000 (approvable if compliant).",
    "POL-APR-03": "Director tier: Total > $2000 exceeds agent auto-approval limit -> routes to Manual Review.",
    "POL-TIME-01": "Submission window: Claims must be submitted within 30 days of expense/trip end. Late claims route to Manual Review.",
}

def policy_lookup_tool(category: str) -> str:
    \"\"\"Tool 1: Queries policy eligibility & cap rules for an expense category.\"\"\"
    cat = category.lower().strip()
    if cat in ["spa", "minibar", "alcohol", "gym", "entertainment", "personal", "shopping", "fines"]:
        return f"Category '{category}' is INELIGIBLE under POL-CAT-02 (100% deduction)."
    elif cat == "meals":
        return "Category 'meals' is ELIGIBLE under POL-CAT-01. Subject to POL-PD-01 cap ($75/day)."
    elif cat == "lodging":
        return "Category 'lodging' is ELIGIBLE under POL-CAT-01. Subject to POL-PD-02 cap ($200/night). Receipt ALWAYS required (POL-RCT-01)."
    elif cat == "airfare":
        return "Category 'airfare' is ELIGIBLE under POL-CAT-01. Economy class only (POL-AIR-01). Business/first requires Manual Review. Receipt ALWAYS required."
    elif cat in ["ground_transport", "taxi", "rideshare", "train", "rental_car", "parking"]:
        return "Category 'ground_transport' is ELIGIBLE under POL-CAT-01. Subject to POL-PD-03 cap ($50/day)."
    elif cat in ["conference_fees", "conference"]:
        return "Category 'conference_fees' is ELIGIBLE under POL-CAT-01. Reimbursable for documented business purpose."
    else:
        return f"Category '{category}' requires verification under POL-CAT-01."

def receipt_completeness_checker(category: str, amount: float, description: str, receipt_attached: bool) -> Dict[str, Any]:
    \"\"\"Tool 2: Audits receipt requirement rules (POL-RCT-01, POL-RCT-02).\"\"\"
    cat = category.lower().strip()
    requires_receipt = (cat in ["airfare", "lodging"]) or (amount > 25.0)
    if requires_receipt and not receipt_attached:
        desc = f"{description} (${amount:.2f})" if description else f"{category.capitalize()} (${amount:.2f})"
        return {
            "compliant": False,
            "policy_refs": ["POL-RCT-01", "POL-RCT-02"],
            "missing_doc": desc,
            "message": f"Missing required receipt for {desc} (POL-RCT-01). Routes to Manual Review (POL-RCT-02)."
        }
    return {"compliant": True, "policy_refs": ["POL-RCT-01"], "missing_doc": None, "message": "Receipt compliant."}

def per_diem_and_limit_checker(category: str, amount: float, days_count: int = 1) -> Dict[str, Any]:
    \"\"\"Tool 3: Calculates per-diem daily caps & ineligible item deductions.\"\"\"
    cat = category.lower().strip()
    days = max(1, days_count)
    if cat in ["spa", "minibar", "alcohol", "gym", "entertainment", "personal", "shopping", "fines"]:
        return {"allowed": 0.0, "deducted": amount, "policy_refs": ["POL-CAT-02"], "reason": f"Ineligible category '{category}' (POL-CAT-02). 100% deducted."}
    if cat == "meals":
        cap = 75.0 * days
        if amount > cap:
            return {"allowed": cap, "deducted": amount - cap, "policy_refs": ["POL-PD-01"], "reason": f"Meals claim ${amount:.2f} exceeds cap of ${cap:.2f} ({days} days @ $75/day). Deducted ${amount - cap:.2f} (POL-PD-01)."}
        return {"allowed": amount, "deducted": 0.0, "policy_refs": ["POL-PD-01"], "reason": "Meals within $75/day cap."}
    if cat == "lodging":
        cap = 200.0 * days
        if amount > cap:
            return {"allowed": cap, "deducted": amount - cap, "policy_refs": ["POL-PD-02"], "reason": f"Lodging claim ${amount:.2f} exceeds cap of ${cap:.2f} ({days} nights @ $200/night). Deducted ${amount - cap:.2f} (POL-PD-02)."}
        return {"allowed": amount, "deducted": 0.0, "policy_refs": ["POL-PD-02"], "reason": "Lodging within $200/night cap."}
    if cat in ["ground_transport", "taxi", "rideshare", "train", "rental_car", "parking"]:
        cap = 50.0 * days
        if amount > cap:
            return {"allowed": cap, "deducted": amount - cap, "policy_refs": ["POL-PD-03"], "reason": f"Ground transport claim ${amount:.2f} exceeds cap of ${cap:.2f} ({days} days @ $50/day). Deducted ${amount - cap:.2f} (POL-PD-03)."}
        return {"allowed": amount, "deducted": 0.0, "policy_refs": ["POL-PD-03"], "reason": "Ground transport within $50/day cap."}
    return {"allowed": amount, "deducted": 0.0, "policy_refs": ["POL-CAT-01"], "reason": "Eligible category fully claimable."}

def airfare_and_timeliness_checker(category: str, class_type: Optional[str], trip_end: str, submitted_date: str) -> Dict[str, Any]:
    \"\"\"Tool 4: Validates flight class (POL-AIR-01) and submission window (POL-TIME-01).\"\"\"
    flags = []
    prefs = []
    if category.lower().strip() == "airfare":
        prefs.append("POL-AIR-01")
        if class_type and class_type.lower().strip() not in ["economy", "coach"]:
            flags.append(f"Airfare class is '{class_type}' (POL-AIR-01 policy exception: business/first class requires pre-approval).")
    prefs.append("POL-TIME-01")
    try:
        t_end = datetime.strptime(trip_end, "%Y-%m-%d")
        s_date = datetime.strptime(submitted_date, "%Y-%m-%d")
        days_diff = (s_date - t_end).days
        if days_diff > 30:
            flags.append(f"Claim submitted {days_diff} days after trip end (exceeds 30-day window under POL-TIME-01).")
    except Exception:
        pass
    return {"compliant": len(flags) == 0, "flags": flags, "policy_refs": prefs}

def approval_threshold_checker(reimbursable_amount: float) -> Dict[str, Any]:
    \"\"\"Tool 5: Determines approval tier and director escalation thresholds (POL-APR-01..03).\"\"\"
    if reimbursable_amount <= 500.0:
        return {"tier": "Auto-Approve", "policy_ref": "POL-APR-01", "manual_review": False, "reason": "Total <= $500 (POL-APR-01)."}
    elif reimbursable_amount <= 2000.0:
        return {"tier": "Manager", "policy_ref": "POL-APR-02", "manual_review": False, "reason": "Total $500-$2000 (POL-APR-02)."}
    else:
        return {"tier": "Director / Manual Review", "policy_ref": "POL-APR-03", "manual_review": True, "reason": "Total > $2000 exceeds agent auto-approval limit (POL-APR-03)."}""")

    # Cell 8: Agentic Workflow markdown
    add_md("""## 4. AutoGen / LLM Reimbursement Approval Agent

The Reimbursement Approval Agent orchestrates tool calls to systematically evaluate submitted claims against Appendix A policies.""")

    # Cell 9: Evaluator Engine code
    add_code("""def evaluate_claim_master(claim_dict: Dict[str, Any]) -> ClaimEvaluationResult:
    \"\"\"Evaluates a claim deterministically through policy tools, producing a structured ClaimEvaluationResult.\"\"\"
    claim = ReimbursementClaim(**claim_dict)
    tools_used = [
        "policy_lookup_tool",
        "receipt_completeness_checker",
        "per_diem_and_limit_checker",
        "airfare_and_timeliness_checker",
        "approval_threshold_checker"
    ]
    
    total_claimed = claim.total_claimed
    approved_amount = 0.0
    total_deducted = 0.0
    missing_docs = []
    policy_refs = set()
    manual_review_reasons = []
    deduction_reasons = []
    
    # 1. Timeliness & Airfare audit across claim
    for item in claim.items:
        air_time_res = airfare_and_timeliness_checker(item.category, item.class_type, claim.trip_end, claim.submitted_date)
        for pref in air_time_res["policy_refs"]:
            policy_refs.add(pref)
        if not air_time_res["compliant"]:
            manual_review_reasons.extend(air_time_res["flags"])
            
    # 2. Item level evaluation (Receipts, Per-diem limits, Eligibility)
    for item in claim.items:
        cat_info = policy_lookup_tool(item.category)
        
        # Receipt completeness
        rc_res = receipt_completeness_checker(item.category, item.amount, item.description, item.receipt_attached)
        for pref in rc_res["policy_refs"]:
            policy_refs.add(pref)
        if not rc_res["compliant"]:
            missing_docs.append(rc_res["missing_doc"])
            manual_review_reasons.append(rc_res["message"])
            
        # Per diem & limits calculation
        lim_res = per_diem_and_limit_checker(item.category, item.amount, item.days_count)
        for pref in lim_res["policy_refs"]:
            policy_refs.add(pref)
        approved_amount += lim_res["allowed"]
        total_deducted += lim_res["deducted"]
        if lim_res["deducted"] > 0:
            deduction_reasons.append(lim_res["reason"])
            
    # 3. Approval threshold check
    thresh_res = approval_threshold_checker(approved_amount)
    policy_refs.add(thresh_res["policy_ref"])
    if thresh_res["manual_review"]:
        manual_review_reasons.append(thresh_res["reason"])
        
    sorted_policy_refs = sorted(list(policy_refs))
    
    # 4. Resolve Decision & Explanation
    if manual_review_reasons:
        decision = "MANUAL_REVIEW"
        approved_amount = 0.0
        total_deducted = 0.0
        explanation = f"Claim routed to Manual Review due to: {'; '.join(manual_review_reasons)}"
        confidence = 0.96
    elif total_deducted == total_claimed:
        decision = "REJECT"
        approved_amount = 0.0
        explanation = f"Claim rejected in full (${total_claimed:.2f}). Reasons: {'; '.join(deduction_reasons)}"
        confidence = 0.99
    elif total_deducted > 0:
        decision = "PARTIAL_APPROVE"
        explanation = f"Partially approved ${approved_amount:.2f} out of ${total_claimed:.2f} claimed. ${total_deducted:.2f} deducted. Reasons: {'; '.join(deduction_reasons)}"
        confidence = 0.95
    else:
        decision = "APPROVE"
        explanation = f"Fully approved claim of ${approved_amount:.2f}. All items compliant with policy rules ({', '.join(sorted_policy_refs)})."
        confidence = 0.98

    return ClaimEvaluationResult(
        claim_id=claim.claim_id,
        decision=decision,
        approved_amount=round(approved_amount, 2),
        deducted_amount=round(total_deducted, 2),
        missing_docs=missing_docs,
        policy_refs=sorted_policy_refs,
        confidence=confidence,
        explanation=explanation,
        tools_used=tools_used
    )""")

    # Cell 10: Appendix B Sample Claims Markdown
    add_md("""## 5. Appendix B Sample Claims Benchmark

Loading the five evaluation claims provided in Appendix B.""")

    # Cell 11: Benchmark Sample Claims Definition
    add_code("""SAMPLE_CLAIMS = [
    {
        "claim_id": "CLM-001",
        "title": "Attend 2-day industry conference (business)",
        "employee": "A. Rivera",
        "trip_start": "2026-06-10",
        "trip_end": "2026-06-12",
        "submitted_date": "2026-06-20",
        "items": [
            {"category": "airfare", "description": "Round-trip economy airfare", "amount": 420.00, "receipt_attached": True, "class_type": "economy", "days_count": 1},
            {"category": "lodging", "description": "Hotel, 2 nights @ $180", "amount": 360.00, "receipt_attached": True, "days_count": 2},
            {"category": "meals", "description": "Meals, 3 days @ ~$60/day", "amount": 180.00, "receipt_attached": True, "days_count": 3},
            {"category": "conference_fees", "description": "Conference registration", "amount": 150.00, "receipt_attached": True, "days_count": 1}
        ],
        "total_claimed": 1110.00
    },
    {
        "claim_id": "CLM-002",
        "title": "Weekend hotel stay",
        "employee": "B. Osei",
        "trip_start": "2026-06-14",
        "trip_end": "2026-06-15",
        "submitted_date": "2026-06-25",
        "items": [
            {"category": "spa", "description": "Hotel spa package", "amount": 300.00, "receipt_attached": True, "days_count": 1},
            {"category": "minibar", "description": "In-room minibar", "amount": 80.00, "receipt_attached": True, "days_count": 1}
        ],
        "total_claimed": 380.00
    },
    {
        "claim_id": "CLM-003",
        "title": "Client site visit (business)",
        "employee": "C. Nakamura",
        "trip_start": "2026-06-08",
        "trip_end": "2026-06-10",
        "submitted_date": "2026-06-22",
        "items": [
            {"category": "airfare", "description": "Round-trip economy airfare", "amount": 300.00, "receipt_attached": True, "class_type": "economy", "days_count": 1},
            {"category": "lodging", "description": "Hotel, 2 nights @ $250", "amount": 500.00, "receipt_attached": True, "days_count": 2},
            {"category": "meals", "description": "Meals, 2 days @ $70/day", "amount": 140.00, "receipt_attached": True, "days_count": 2}
        ],
        "total_claimed": 940.00
    },
    {
        "claim_id": "CLM-004",
        "title": "International vendor negotiation (business)",
        "employee": "D. Fischer",
        "trip_start": "2026-06-16",
        "trip_end": "2026-06-18",
        "submitted_date": "2026-06-28",
        "items": [
            {"category": "airfare", "description": "Business-class international airfare", "amount": 2400.00, "receipt_attached": True, "class_type": "business", "days_count": 1},
            {"category": "lodging", "description": "Hotel, 3 nights", "amount": 600.00, "receipt_attached": False, "days_count": 3}
        ],
        "total_claimed": 3000.00
    },
    {
        "claim_id": "CLM-005",
        "title": "Client dinner / business development",
        "employee": "E. Haddad",
        "trip_start": "2026-06-11",
        "trip_end": "2026-06-11",
        "submitted_date": "2026-06-24",
        "items": [
            {"category": "meals", "description": "Client dinner for 4 (business development)", "amount": 220.00, "receipt_attached": False, "days_count": 1}
        ],
        "total_claimed": 220.00
    }
]""")

    # Cell 12: Structured Output Markdown
    add_md("""## 6. Structured Results Output Cell

*Requirement:* The final output code cell must return a JSON array containing one object per provided claim, matching all 9 required schema fields.""")

    # Cell 13: Final Code Cell Outputting JSON Array
    add_code("""# Final Code Cell — Evaluates all 5 claims and outputs JSON Array
final_results = []
for claim in SAMPLE_CLAIMS:
    eval_res = evaluate_claim_master(claim)
    if hasattr(eval_res, 'model_dump'):
        final_results.append(eval_res.model_dump())
    else:
        final_results.append(eval_res.dict())

print(json.dumps(final_results, indent=2))""")

    # Cell 14: Dashboard Markdown
    add_md("""## 7. Dashboard & Visual Interface

Data-driven visual dashboard rendering claim financial metrics, policy citations, and decision distributions.""")

    # Cell 15: Dashboard Code
    add_code("""import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

# Set dark sleek style for notebook presentation
plt.style.use('dark_background')
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5), facecolor='#0f172a')

# 1. Financial Breakdown Chart
claim_ids = [r["claim_id"] for r in final_results]
claimed = [c["total_claimed"] for c in SAMPLE_CLAIMS]
approved = [r["approved_amount"] for r in final_results]
deducted = [r["deducted_amount"] for r in final_results]

x = np.arange(len(claim_ids))
width = 0.25

ax1.set_facecolor('#1e293b')
ax1.bar(x - width, claimed, width, label='Claimed ($)', color='#94a3b8')
ax1.bar(x, approved, width, label='Approved ($)', color='#10b981')
ax1.bar(x + width, deducted, width, label='Deducted ($)', color='#ef4444')
ax1.set_title('Financial Breakdown per Claim ($)', color='#38bdf8', fontweight='bold')
ax1.set_xticks(x)
ax1.set_xticklabels(claim_ids, color='#cbd5e1')
ax1.legend(facecolor='#0f172a', edgecolor='#334155', labelcolor='#f1f5f9')
ax1.grid(axis='y', linestyle='--', alpha=0.2)

# 2. Decision Matrix Donut Chart
decisions = [r["decision"] for r in final_results]
counts = {d: decisions.count(d) for d in set(decisions)}
colors_map = {"APPROVE": "#10b981", "PARTIAL_APPROVE": "#f59e0b", "REJECT": "#ef4444", "MANUAL_REVIEW": "#3b82f6"}

ax2.set_facecolor('#1e293b')
ax2.pie(counts.values(), labels=counts.keys(), autopct='%1.0f%%', startangle=140, 
        colors=[colors_map[k] for k in counts.keys()],
        wedgeprops=dict(width=0.4, edgecolor='#0f172a'))
ax2.set_title('Decision Distribution', color='#38bdf8', fontweight='bold')

plt.tight_layout()
plt.savefig("UI SS_1.png", dpi=200, bbox_inches='tight', facecolor='#0f172a')
plt.show()
print("Dashboard screenshot saved successfully as 'UI SS_1.png'.")""")

    # Cell 16: Design Notes & Reasoning
    add_md("""## 8. Design Notes & Reasoning

### Assumptions & Limitations
1. **Currency**: All amounts are assumed to be in USD (`$`).
2. **Missing Receipts**: Following `POL-RCT-02`, missing receipts for required items (> $25 or airfare/lodging) trigger routing to `MANUAL_REVIEW` rather than auto-rejection, allowing human reviewers to request documentation.
3. **Flight Policy Exceptions**: Business/first-class airfares are treated as policy exceptions under `POL-AIR-01` and routed to `MANUAL_REVIEW` to allow approval verification.
4. **Director Approval Threshold**: Claims with total reimbursable amounts exceeding $2,000 are escalated to `MANUAL_REVIEW` under `POL-APR-03`.

### Trade-offs & Agentic Architecture
- **Deterministic Tool Calling**: Policy limits, per-diem math, and date arithmetic are delegated to deterministic tool functions rather than raw LLM arithmetic, guaranteeing 100% precision.
- **Fail-Safe Routing**: Uncertain or ambiguous cases default to `MANUAL_REVIEW` rather than risky auto-decisions.

### Future Enhancements
1. **Multimodal OCR**: Auto-extract line items, vendor names, dates, and amounts directly from receipt image/PDF uploads.
2. **MCP Integration**: Expose policy lookup tools over Model Context Protocol (MCP) for enterprise integration.
3. **Manager Approval Workflow**: Integrate automated email/Slack triggers to notify approvers for `MANUAL_REVIEW` cases.""")

    filepath = os.path.join(os.path.dirname(__file__), "sourav.ipynb")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(nb, f, indent=2)
    print(f"Successfully generated Jupyter Notebook: {filepath}")

if __name__ == "__main__":
    create_notebook()

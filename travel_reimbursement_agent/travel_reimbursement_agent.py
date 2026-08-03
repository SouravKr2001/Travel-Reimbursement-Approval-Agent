import os
import json
import asyncio
from datetime import datetime
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# 1. Core Data Schemas
# ---------------------------------------------------------------------------

class ExpenseItem(BaseModel):
    category: str = Field(..., description="Category: airfare, lodging, meals, ground_transport, conference_fees, spa, minibar, alcohol, etc.")
    description: str = Field(..., description="Item description")
    amount: float = Field(..., description="Claimed amount in USD")
    receipt_attached: bool = Field(True, description="Whether receipt is attached")
    class_type: Optional[str] = Field("economy", description="Class type for airfare: economy, business, first")
    days_count: int = Field(1, description="Number of days/nights this expense covers")

class ReimbursementClaim(BaseModel):
    claim_id: str = Field(..., description="Unique claim ID, e.g. CLM-001")
    title: str = Field(..., description="Trip or expense title")
    employee: str = Field(..., description="Employee name")
    trip_start: str = Field(..., description="Trip start date YYYY-MM-DD")
    trip_end: str = Field(..., description="Trip end date YYYY-MM-DD")
    submitted_date: str = Field(..., description="Submission date YYYY-MM-DD")
    items: List[ExpenseItem] = Field(..., description="List of claimed expense items")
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
    tools_used: List[str]

# ---------------------------------------------------------------------------
# 2. Policy Matrix & Rules Engine Tools
# ---------------------------------------------------------------------------

POLICY_RULES = {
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
    """Tool 1: Looks up category rules, limits, and policy IDs for a given expense category."""
    cat = category.lower().strip()
    if cat in ["spa", "minibar", "alcohol", "gym", "entertainment", "personal", "shopping", "fines"]:
        return f"Category '{category}' is INELIGIBLE under POL-CAT-02. Items under this category must be deducted in full (100% deduction)."
    elif cat == "meals":
        return "Category 'meals' is ELIGIBLE under POL-CAT-01. Subject to POL-PD-01 cap of $75.00/day. Receipts required if > $25 (POL-RCT-01)."
    elif cat == "lodging":
        return "Category 'lodging' is ELIGIBLE under POL-CAT-01. Subject to POL-PD-02 cap of $200.00/night. Receipt ALWAYS required (POL-RCT-01)."
    elif cat == "airfare":
        return "Category 'airfare' is ELIGIBLE under POL-CAT-01. Economy class only (POL-AIR-01). Business/first class requires Manual Review. Receipt ALWAYS required (POL-RCT-01)."
    elif cat in ["ground_transport", "taxi", "rideshare", "train", "rental_car", "parking"]:
        return "Category 'ground_transport' is ELIGIBLE under POL-CAT-01. Subject to POL-PD-03 cap of $50.00/day. Receipts required if > $25 (POL-RCT-01)."
    elif cat in ["conference_fees", "conference"]:
        return "Category 'conference_fees' is ELIGIBLE under POL-CAT-01. Reimbursable for documented business purpose. Receipts required if > $25 (POL-RCT-01)."
    else:
        return f"Category '{category}' requires verification under POL-CAT-01 and POL-RCT-01."

def receipt_completeness_checker(category: str, amount: float, description: str, receipt_attached: bool) -> Dict[str, Any]:
    """Tool 2: Audits receipt requirement rules (POL-RCT-01, POL-RCT-02)."""
    cat = category.lower().strip()
    requires_receipt = (cat in ["airfare", "lodging"]) or (amount > 25.0)
    
    if requires_receipt and not receipt_attached:
        missing_desc = f"{description} (${amount:.2f})" if description else f"{category.capitalize()} (${amount:.2f})"
        return {
            "compliant": False,
            "policy_refs": ["POL-RCT-01", "POL-RCT-02"],
            "missing_doc": missing_desc,
            "message": f"Missing required receipt for {missing_desc} (POL-RCT-01). Routes claim to Manual Review (POL-RCT-02)."
        }
    return {
        "compliant": True,
        "policy_refs": ["POL-RCT-01"],
        "missing_doc": None,
        "message": "Receipt requirement satisfied."
    }

def per_diem_and_limit_checker(category: str, amount: float, days_count: int = 1) -> Dict[str, Any]:
    """Tool 3: Calculates per-diem / category limits and computes allowed vs deducted amounts (POL-PD-01, POL-PD-02, POL-PD-03, POL-CAT-02)."""
    cat = category.lower().strip()
    days = max(1, days_count)
    
    # POL-CAT-02: Ineligible items
    if cat in ["spa", "minibar", "alcohol", "gym", "entertainment", "personal", "shopping", "fines"]:
        return {
            "allowed": 0.0,
            "deducted": amount,
            "policy_refs": ["POL-CAT-02"],
            "reason": f"Ineligible category '{category}' (POL-CAT-02). 100% deducted."
        }
    
    # POL-PD-01: Meals cap ($75/day)
    if cat == "meals":
        cap = 75.0 * days
        if amount > cap:
            deduction = amount - cap
            return {
                "allowed": cap,
                "deducted": deduction,
                "policy_refs": ["POL-PD-01"],
                "reason": f"Meals claim ${amount:.2f} exceeds cap of ${cap:.2f} ({days} days @ $75/day). Deducted ${deduction:.2f} (POL-PD-01)."
            }
        return {"allowed": amount, "deducted": 0.0, "policy_refs": ["POL-PD-01"], "reason": "Meals within $75/day cap."}
        
    # POL-PD-02: Lodging cap ($200/night)
    if cat == "lodging":
        cap = 200.0 * days
        if amount > cap:
            deduction = amount - cap
            return {
                "allowed": cap,
                "deducted": deduction,
                "policy_refs": ["POL-PD-02"],
                "reason": f"Lodging claim ${amount:.2f} exceeds cap of ${cap:.2f} ({days} nights @ $200/night). Deducted ${deduction:.2f} (POL-PD-02)."
            }
        return {"allowed": amount, "deducted": 0.0, "policy_refs": ["POL-PD-02"], "reason": "Lodging within $200/night cap."}

    # POL-PD-03: Ground transport cap ($50/day)
    if cat in ["ground_transport", "taxi", "rideshare", "train", "rental_car", "parking"]:
        cap = 50.0 * days
        if amount > cap:
            deduction = amount - cap
            return {
                "allowed": cap,
                "deducted": deduction,
                "policy_refs": ["POL-PD-03"],
                "reason": f"Ground transport claim ${amount:.2f} exceeds cap of ${cap:.2f} ({days} days @ $50/day). Deducted ${deduction:.2f} (POL-PD-03)."
            }
        return {"allowed": amount, "deducted": 0.0, "policy_refs": ["POL-PD-03"], "reason": "Ground transport within $50/day cap."}

    # Default eligible category (e.g. conference fees, economy airfare)
    return {"allowed": amount, "deducted": 0.0, "policy_refs": ["POL-CAT-01"], "reason": "Eligible category fully claimable."}

def airfare_and_timeliness_checker(category: str, class_type: Optional[str], trip_end: str, submitted_date: str) -> Dict[str, Any]:
    """Tool 4: Checks airfare class policy (POL-AIR-01) and submission timeliness (POL-TIME-01)."""
    flags = []
    policy_refs = []
    
    # Check airfare class
    if category.lower().strip() == "airfare":
        policy_refs.append("POL-AIR-01")
        if class_type and class_type.lower().strip() not in ["economy", "coach"]:
            flags.append(f"Airfare class is '{class_type}' (POL-AIR-01 policy exception: business/first class requires pre-approval).")

    # Check submission timeline (30 days limit)
    policy_refs.append("POL-TIME-01")
    try:
        t_end = datetime.strptime(trip_end, "%Y-%m-%d")
        s_date = datetime.strptime(submitted_date, "%Y-%m-%d")
        days_diff = (s_date - t_end).days
        if days_diff > 30:
            flags.append(f"Claim submitted {days_diff} days after trip end (exceeds 30-day window under POL-TIME-01).")
    except Exception as e:
        pass
        
    return {
        "compliant": len(flags) == 0,
        "flags": flags,
        "policy_refs": policy_refs
    }

def approval_threshold_checker(reimbursable_amount: float) -> Dict[str, Any]:
    """Tool 5: Determines approval tier thresholds (POL-APR-01, POL-APR-02, POL-APR-03)."""
    if reimbursable_amount <= 500.0:
        return {"tier": "Auto-Approve", "policy_ref": "POL-APR-01", "manual_review": False, "reason": "Total reimbursable amount <= $500 (POL-APR-01)."}
    elif reimbursable_amount <= 2000.0:
        return {"tier": "Manager", "policy_ref": "POL-APR-02", "manual_review": False, "reason": "Total reimbursable amount > $500 and <= $2000 (POL-APR-02)."}
    else:
        return {"tier": "Director / Manual Review", "policy_ref": "POL-APR-03", "manual_review": True, "reason": "Total reimbursable amount > $2000 exceeds agent auto-approval limit (POL-APR-03)."}

# ---------------------------------------------------------------------------
# 3. Master Claim Evaluator Engine
# ---------------------------------------------------------------------------

def evaluate_claim_master(claim_dict: Dict[str, Any]) -> ClaimEvaluationResult:
    """
    Evaluates a claim deterministically through policy tools, producing a structured ClaimEvaluationResult.
    """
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
        # Policy lookup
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
        
    # Format sorted policy references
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
    )

# ---------------------------------------------------------------------------
# 4. Appendix B Benchmark Claims Data
# ---------------------------------------------------------------------------

SAMPLE_CLAIMS = [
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
]

def run_all_evaluations() -> List[Dict[str, Any]]:
    """Evaluates all sample claims and returns JSON-compatible dictionary objects."""
    results = []
    for claim_dict in SAMPLE_CLAIMS:
        res = evaluate_claim_master(claim_dict)
        if hasattr(res, 'model_dump'):
            results.append(res.model_dump())
        else:
            results.append(res.dict())
    return results

if __name__ == "__main__":
    results = run_all_evaluations()
    print(json.dumps(results, indent=2))

import os
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from travel_reimbursement_agent import run_all_evaluations, SAMPLE_CLAIMS

def generate_ui_dashboard():
    results = run_all_evaluations()
    
    # Setup Figure with dark/modern styling
    plt.style.use('dark_background')
    fig = plt.figure(figsize=(16, 10), facecolor='#0f172a') # Tailwind slate-900 background
    gs = fig.add_gridspec(2, 3, height_ratios=[1.2, 1], wspace=0.3, hspace=0.35)
    
    # 1. Header Title Banner
    fig.suptitle("AI Travel Reimbursement Approval Agent — Execution Dashboard", 
                 fontsize=20, fontweight='bold', color='#f8fafc', y=0.96)
    
    # Color palette
    colors = {
        "APPROVE": "#10b981",       # Emerald green
        "PARTIAL_APPROVE": "#f59e0b",# Amber yellow
        "REJECT": "#ef4444",        # Red
        "MANUAL_REVIEW": "#3b82f6"   # Blue
    }
    
    # Data extraction
    claim_ids = [r["claim_id"] for r in results]
    employees = [c["employee"] for c in SAMPLE_CLAIMS]
    labels = [f"{cid}\n({emp})" for cid, emp in zip(claim_ids, employees)]
    
    claimed = [c["total_claimed"] for c in SAMPLE_CLAIMS]
    approved = [r["approved_amount"] for r in results]
    deducted = [r["deducted_amount"] for r in results]
    decisions = [r["decision"] for r in results]
    
    # Subplot 1: Financial Breakdown Bar Chart (Claimed vs Approved vs Deducted)
    ax1 = fig.add_subplot(gs[0, 0:2])
    ax1.set_facecolor('#1e293b')
    x = np.arange(len(claim_ids))
    width = 0.25
    
    rects1 = ax1.bar(x - width, claimed, width, label='Total Claimed ($)', color='#94a3b8', alpha=0.9)
    rects2 = ax1.bar(x, approved, width, label='Approved ($)', color='#10b981', alpha=0.95)
    rects3 = ax1.bar(x + width, deducted, width, label='Deducted ($)', color='#ef4444', alpha=0.95)
    
    ax1.set_ylabel('Amount in USD ($)', fontsize=12, color='#e2e8f0')
    ax1.set_title('Financial Audit: Claimed vs. Approved vs. Deducted Amounts', fontsize=14, fontweight='bold', color='#38bdf8', pad=12)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=10, color='#cbd5e1')
    ax1.legend(facecolor='#0f172a', edgecolor='#334155', labelcolor='#f1f5f9')
    ax1.grid(axis='y', linestyle='--', alpha=0.2, color='#94a3b8')
    
    # Add data labels on bars
    for bar in rects1:
        height = bar.get_height()
        if height > 0:
            ax1.annotate(f'${height:.0f}', xy=(bar.get_x() + bar.get_width() / 2, height),
                         xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=8, color='#cbd5e1')
    for bar in rects2:
        height = bar.get_height()
        if height > 0:
            ax1.annotate(f'${height:.0f}', xy=(bar.get_x() + bar.get_width() / 2, height),
                         xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=8, color='#34d399', fontweight='bold')
    for bar in rects3:
        height = bar.get_height()
        if height > 0:
            ax1.annotate(f'${height:.0f}', xy=(bar.get_x() + bar.get_width() / 2, height),
                         xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=8, color='#f87171', fontweight='bold')

    # Subplot 2: Decision Distribution Pie Chart
    ax2 = fig.add_subplot(gs[0, 2])
    ax2.set_facecolor('#1e293b')
    decision_counts = {}
    for d in decisions:
        decision_counts[d] = decision_counts.get(d, 0) + 1
        
    pie_labels = list(decision_counts.keys())
    pie_values = list(decision_counts.values())
    pie_colors = [colors[d] for d in pie_labels]
    
    wedges, texts, autotexts = ax2.pie(
        pie_values, 
        labels=pie_labels, 
        autopct='%1.0f%%',
        startangle=140, 
        colors=pie_colors,
        textprops=dict(color="#f8fafc", fontweight='bold'),
        wedgeprops=dict(width=0.4, edgecolor='#0f172a', linewidth=2) # Donut chart style
    )
    ax2.set_title('Decision Distribution Matrix', fontsize=14, fontweight='bold', color='#38bdf8', pad=12)

    # Subplot 3: Summary Audit Table
    ax3 = fig.add_subplot(gs[1, :])
    ax3.set_facecolor('#1e293b')
    ax3.axis('off')
    
    table_data = []
    headers = ["Claim ID", "Employee", "Decision", "Claimed", "Approved", "Deducted", "Policy Refs Cited", "Missing Docs"]
    
    for r, c in zip(results, SAMPLE_CLAIMS):
        docs = ", ".join(r["missing_docs"]) if r["missing_docs"] else "None"
        refs = ", ".join(r["policy_refs"])
        table_data.append([
            r["claim_id"],
            c["employee"],
            r["decision"],
            f"${c['total_claimed']:.2f}",
            f"${r['approved_amount']:.2f}",
            f"${r['deducted_amount']:.2f}",
            refs,
            docs
        ])
        
    table = ax3.table(cellText=table_data, colLabels=headers, loc='center', cellLoc='center')
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1.1, 1.8)
    
    # Format table cells
    for (row, col), cell in table.get_celld().items():
        cell.set_edgecolor("#334155")
        if row == 0:
            cell.set_facecolor("#0f172a")
            cell.get_text().set_color("#38bdf8")
            cell.get_text().set_weight("bold")
        else:
            cell.set_facecolor("#1e293b")
            cell.get_text().set_color("#f1f5f9")
            # Highlight decision column
            if col == 2:
                dec = table_data[row-1][2]
                cell.get_text().set_color(colors[dec])
                cell.get_text().set_weight("bold")

    plt.tight_layout()
    output_path = os.path.join(os.path.dirname(__file__), "UI SS_1.png")
    plt.savefig(output_path, dpi=200, bbox_inches='tight', facecolor='#0f172a')
    plt.close()
    print(f"Successfully generated UI Dashboard image: {output_path}")

if __name__ == "__main__":
    generate_ui_dashboard()

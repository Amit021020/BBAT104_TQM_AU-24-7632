
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt


BASE_DIR = Path(__file__).resolve().parent

REPORT_PATH = BASE_DIR / "test_results.xml"

OUTPUT_DIR = BASE_DIR / "results"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================
# 1. Extract actual automated test results
# ==========================================

if not REPORT_PATH.exists():
    raise FileNotFoundError(
        "Generate test_results.xml using pytest first."
    )

root = ET.parse(REPORT_PATH).getroot()

records = []

for test in root.iter("testcase"):

    status = "Passed"

    if test.find("error") is not None:
        status = "Error"

    elif test.find("failure") is not None:
        status = "Failed"

    elif test.find("skipped") is not None:
        status = "Skipped"

    records.append({
        "Test Name": test.attrib.get("name", ""),
        "Module": test.attrib.get("classname", ""),
        "Status": status,
        "Execution Time": float(
            test.attrib.get("time", 0)
        ),
    })


if not records:
    raise RuntimeError("No test cases found in report.")

df = pd.DataFrame(records)

df.to_csv(
    OUTPUT_DIR / "test_results.csv",
    index=False,
)


# ==========================================
# 2. Calculate quality metrics
# ==========================================

total = len(df)

passed = int(
    (df["Status"] == "Passed").sum()
)

failed = int(
    (df["Status"] == "Failed").sum()
)

errors = int(
    (df["Status"] == "Error").sum()
)

skipped = int(
    (df["Status"] == "Skipped").sum()
)

executed = passed + failed + errors

pass_rate = (
    passed / executed * 100
    if executed else 0
)

failure_rate = (
    (failed + errors) / executed * 100
    if executed else 0
)

execution_time = df["Execution Time"].sum()


metrics = pd.DataFrame({
    "Metric": [
        "Total Test Cases",
        "Executed Test Cases",
        "Passed Tests",
        "Failed Tests",
        "Test Errors",
        "Skipped Tests",
        "Test Pass Rate (%)",
        "Unsuccessful Test Rate (%)",
        "Summed Test Duration (seconds)",
    ],
    "Value": [
        total,
        executed,
        passed,
        failed,
        errors,
        skipped,
        round(pass_rate, 2),
        round(failure_rate, 2),
        round(execution_time, 3),
    ],
})

metrics.to_csv(
    OUTPUT_DIR / "quality_metrics.csv",
    index=False,
)


# ==========================================
# 3. Test result distribution
# ==========================================

status_counts = pd.Series({
    "Passed": passed,
    "Failed": failed,
    "Errors": errors,
    "Skipped": skipped,
})

fig, ax = plt.subplots(figsize=(9, 5))

bars = ax.bar(
    status_counts.index,
    status_counts.values,
    color=[
        "#16a34a",
        "#dc2626",
        "#f59e0b",
        "#64748b",
    ],
)

ax.bar_label(bars, padding=4)

ax.set_title(
    "MediCare HMS - Automated Test Results",
    fontweight="bold",
)

ax.set_ylabel("Number of Test Cases")

ax.set_ylim(
    0,
    max(status_counts.max() * 1.2, 1),
)

ax.grid(
    axis="y",
    alpha=0.2,
)

fig.tight_layout()

fig.savefig(
    OUTPUT_DIR / "test_distribution.png",
    dpi=300,
)

plt.close(fig)


# ==========================================
# 4. Test pass rate pie chart
# ==========================================

if executed > 0:

    pie_values = pd.Series({
        "Passed": passed,
        "Unsuccessful": failed + errors,
    })

    pie_values = pie_values[
        pie_values > 0
    ]

    colors = [
        "#16a34a" if label == "Passed"
        else "#dc2626"
        for label in pie_values.index
    ]

    fig, ax = plt.subplots(figsize=(7, 6))

    ax.pie(
        pie_values.values,
        labels=pie_values.index,
        autopct="%1.1f%%",
        startangle=90,
        colors=colors,
        wedgeprops={
            "edgecolor": "white",
        },
    )

    ax.set_title(
        "Executed Test Pass Rate",
        fontweight="bold",
    )

    fig.tight_layout()

    fig.savefig(
        OUTPUT_DIR / "test_pass_rate.png",
        dpi=300,
    )

    plt.close(fig)


# ==========================================
# 5. Module-wise test analysis
# ==========================================

module_summary = pd.crosstab(
    df["Module"],
    df["Status"],
)

module_summary = module_summary.reindex(
    columns=[
        "Passed",
        "Failed",
        "Error",
        "Skipped",
    ],
    fill_value=0,
)

module_summary.to_csv(
    OUTPUT_DIR / "module_summary.csv"
)

fig, ax = plt.subplots(
    figsize=(12, 7)
)

module_summary.plot(
    kind="barh",
    stacked=True,
    color=[
        "#16a34a",
        "#dc2626",
        "#f59e0b",
        "#64748b",
    ],
    ax=ax,
)

ax.set_title(
    "Module-wise Test Performance",
    fontweight="bold",
)

ax.set_xlabel("Number of Test Cases")
ax.set_ylabel("Test Module")

ax.grid(
    axis="x",
    alpha=0.2,
)

fig.tight_layout()

fig.savefig(
    OUTPUT_DIR / "module_performance.png",
    dpi=300,
)

plt.close(fig)


# ==========================================
# 6. Reliability quality goal verification
# ==========================================

quality_goals = {

    "Q01.1 Automatic Backup": [
        "test_backup_creation",
        "test_unique_backup_names",
        "test_backup_integrity",
        "test_backup_failure_prevents_write",
    ],

    "Q01.2 Audit Logging": [
        "test_successful_operation_creates_audit",
        "test_audit_failure_rolls_back_operation",
    ],

    "Q01.3 Input Validation": [
        "test_invalid_bill_amounts",
        "test_invalid_payment_status",
        "test_valid_bill",
    ],

    "Q01.4 Error Recovery": [
        "test_database_rollback",
        "test_false_result_is_not_success",
    ],

    "Q01.5 Role-Based Access": [
        "test_admin_permissions",
        "test_doctor_billing_restriction",
        "test_staff_admin_restriction",
        "test_unauthorized_operation",
    ],
}

expected_counts = [4, 2, 7, 2, 4]

quality_records = []

hardening_tests = df[
    df["Module"].str.contains(
        "test_reliability_hardening",
        regex=False,
    )
]

for (goal, names), expected in zip(
    quality_goals.items(),
    expected_counts,
):

    selected = hardening_tests[
        hardening_tests["Test Name"]
        .str.split("[", n=1, regex=False)
        .str[0]
        .isin(names)
    ]

    goal_total = len(selected)

    goal_passed = int(
        (selected["Status"] == "Passed").sum()
    )

    goal_failed = int(
        selected["Status"].isin(
            ["Failed", "Error"]
        ).sum()
    )

    goal_skipped = int(
        (selected["Status"] == "Skipped").sum()
    )

    goal_rate = (
        goal_passed / expected * 100
    )

    if (
        goal_total == expected
        and goal_passed == expected
    ):
        verification = "Verified"

    elif goal_failed > 0:
        verification = "Failed"

    else:
        verification = "Incomplete"

    quality_records.append({
        "Quality Goal": goal,
        "Expected Tests": expected,
        "Collected Tests": goal_total,
        "Passed": goal_passed,
        "Unsuccessful": goal_failed,
        "Skipped": goal_skipped,
        "Verification Rate (%)": round(
            goal_rate, 2
        ),
        "Verification": verification,
    })

quality_df = pd.DataFrame(
    quality_records
)

quality_df.to_csv(
    OUTPUT_DIR / "quality_goal_verification.csv",
    index=False,
)

fig, ax = plt.subplots(
    figsize=(11, 6)
)

colors = [
    "#16a34a" if status == "Verified"
    else "#dc2626" if status == "Failed"
    else "#f59e0b"
    for status in quality_df["Verification"]
]

bars = ax.barh(
    quality_df["Quality Goal"],
    quality_df["Verification Rate (%)"],
    color=colors,
)

ax.bar_label(
    bars,
    fmt="%.1f%%",
    padding=4,
)

ax.set_xlim(
    0,
    max(
        110,
        quality_df[
            "Verification Rate (%)"
        ].max() * 1.1,
    ),
)

ax.set_title(
    "Q01 Reliability Goal Verification",
    fontweight="bold",
)

ax.set_xlabel(
    "Expected Tests Passed (%)"
)

ax.grid(
    axis="x",
    alpha=0.2,
)

fig.tight_layout()

fig.savefig(
    OUTPUT_DIR / "reliability_goals.png",
    dpi=300,
)

plt.close(fig)


# ==========================================
# 7. Pareto analysis of unsuccessful tests
# ==========================================

unsuccessful = df[
    df["Status"].isin(
        ["Failed", "Error"]
    )
]

if not unsuccessful.empty:

    pareto = (
        unsuccessful.groupby("Module")
        .size()
        .sort_values(ascending=False)
    )

    cumulative = (
        pareto.cumsum() / pareto.sum()
    ) * 100

    pareto_df = pd.DataFrame({
        "Unsuccessful Tests": pareto,
        "Cumulative Percentage": cumulative,
    })

    pareto_df.to_csv(
        OUTPUT_DIR / "pareto_data.csv"
    )

    fig, ax1 = plt.subplots(
        figsize=(11, 6)
    )

    ax1.bar(
        pareto.index,
        pareto.values,
        color="#2563eb",
    )

    ax1.set_ylabel(
        "Unsuccessful Tests"
    )

    ax1.tick_params(
        axis="x",
        labelrotation=30,
    )

    ax2 = ax1.twinx()

    ax2.plot(
        pareto.index,
        cumulative.values,
        color="#dc2626",
        marker="o",
    )

    ax2.set_ylabel(
        "Cumulative Percentage (%)"
    )

    ax2.set_ylim(0, 110)

    ax2.axhline(
        80,
        linestyle="--",
        color="gray",
    )

    ax1.set_title(
        "Pareto Analysis of Unsuccessful Tests"
    )

    fig.tight_layout()

    fig.savefig(
        OUTPUT_DIR / "pareto_chart.png",
        dpi=300,
    )

    plt.close(fig)

else:

    for filename in (
        "pareto_chart.png",
        "pareto_data.csv",
    ):
        (OUTPUT_DIR / filename).unlink(
            missing_ok=True
        )

    print(
        "Pareto chart not generated: "
        "no unsuccessful tests in this run."
    )


# ==========================================
# 8. Display final quality report
# ==========================================

print("\n" + "=" * 65)

print("MEDICARE HMS - SOFTWARE QUALITY REPORT")

print("=" * 65)

print(metrics.to_string(index=False))

print("\nRELIABILITY QUALITY GOALS\n")

print(quality_df.to_string(index=False))

print("\nReports saved to:")

print(OUTPUT_DIR)

print("\nSQC analysis completed.")

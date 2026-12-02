"""Locations of analysis outputs. Paths only; existence is not required."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Output folders (data files) of each analysis
SOURCES = {
    "drivers": REPO_ROOT / "02_exploratory_analysis" / "output",
    "extended": REPO_ROOT / "02_extended_analysis" / "output",
    "neglect": REPO_ROOT / "02_platform_neglect" / "output",
    "graph": REPO_ROOT / "03_graph_analysis" / "output",
    "revenue": REPO_ROOT / "02_extended_analysis" / "2.9_revenue_drivers" / "2.9.1_dashboard",
    "staging": REPO_ROOT / "04_dashboard_staging" / "output",
    "revenue_final": REPO_ROOT / "02_extended_analysis" / "2.9_revenue_drivers" / "2.9.4_final" / "output",
}

# Analysis folders whose .py chart builders can be imported later
CODE_DIRS = {
    "neglect": REPO_ROOT / "02_platform_neglect",
    "extended": REPO_ROOT / "02_extended_analysis",
    "graph": REPO_ROOT / "03_graph_analysis",
    "staging": REPO_ROOT / "04_dashboard_staging",
    "revenue": REPO_ROOT / "02_extended_analysis" / "2.9_revenue_drivers" / "2.9.1_dashboard",
}

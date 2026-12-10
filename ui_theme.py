import html
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PALETTE = {
    "bg": "#101827",             # Main application background (midnight navy)
    "card": "#172A35",           # Dashboard cards and panels
    "surface_alt": "#1D3440",    # Secondary dark surfaces
    "plot_bg": "#13232D",        # Chart plot canvas
    "primary": "#0F766E",        # Primary accent (deep teal)
    "bright_teal": "#34D399",    # Bright teal highlights / positive
    "gold": "#D6A85F",           # Secondary premium accent (champagne gold)
    "border": "#263746",         # Card & control borders
    "text": "#F1F5F9",           # Main text
    "text_muted": "#A8B8C7",     # Secondary text
    "positive": "#34D399",       # Positive status
    "warning": "#FBBF24",        # Warning status
    "critical": "#F87171",       # Critical status
    "sky": "#38BDF8",            # Transfer / info highlight
}

ACTION_STYLES = {
    "Keep": {
        "bg": "rgba(52, 211, 153, 0.14)",
        "fg": "#34D399",
        "border": "rgba(52, 211, 153, 0.42)",
        "icon": "✓",
        "color": "#34D399",
        "desc": "Retain & sell at full retail price",
    },
    "Markdown": {
        "bg": "rgba(251, 191, 36, 0.14)",
        "fg": "#FBBF24",
        "border": "rgba(251, 191, 36, 0.42)",
        "icon": "％",
        "color": "#FBBF24",
        "desc": "Apply 25% discount to accelerate sell-through",
    },
    "Transportation": {
        "bg": "rgba(214, 168, 95, 0.16)",
        "fg": "#D6A85F",
        "border": "rgba(214, 168, 95, 0.48)",
        "icon": "⇄",
        "color": "#D6A85F",
        "desc": "Reallocate stock to higher-demand branch",
    },
    "Distributor Return": {
        "bg": "rgba(248, 113, 113, 0.14)",
        "fg": "#F87171",
        "border": "rgba(248, 113, 113, 0.42)",
        "icon": "↩",
        "color": "#F87171",
        "desc": "Return near-expiry stock for supplier refund",
    },
    "Partial Allocation": {
        "bg": "rgba(56, 189, 248, 0.16)",
        "fg": "#38BDF8",
        "border": "rgba(56, 189, 248, 0.45)",
        "icon": "⊞",
        "color": "#38BDF8",
        "desc": "Split batch units across feasible recovery actions",
    },
    "No Feasible Recovery": {
        "bg": "rgba(148, 163, 184, 0.16)",
        "fg": "#CBD5E1",
        "border": "rgba(148, 163, 184, 0.42)",
        "icon": "⊘",
        "color": "#94A3B8",
        "desc": "Expired/damaged or non-recoverable — log disposition",
    },
}

STATUS_STYLES = {
    "Pending": {
        "bg": "rgba(251, 191, 36, 0.14)",
        "fg": "#FBBF24",
        "border": "rgba(251, 191, 36, 0.42)",
        "color": "#FBBF24",
    },
    "Accepted": {
        "bg": "rgba(56, 189, 248, 0.14)",
        "fg": "#38BDF8",
        "border": "rgba(56, 189, 248, 0.42)",
        "color": "#38BDF8",
    },
    "In Progress": {
        "bg": "rgba(214, 168, 95, 0.16)",
        "fg": "#D6A85F",
        "border": "rgba(214, 168, 95, 0.48)",
        "color": "#D6A85F",
    },
    "Completed": {
        "bg": "rgba(52, 211, 153, 0.14)",
        "fg": "#34D399",
        "border": "rgba(52, 211, 153, 0.42)",
        "color": "#34D399",
    },
    "Approved": {
        "bg": "rgba(52, 211, 153, 0.14)",
        "fg": "#34D399",
        "border": "rgba(52, 211, 153, 0.42)",
        "color": "#34D399",
    },
    "Rejected": {
        "bg": "rgba(248, 113, 113, 0.14)",
        "fg": "#F87171",
        "border": "rgba(248, 113, 113, 0.42)",
        "color": "#F87171",
    },
}

BRANCH_COLORS = ["#34D399", "#D6A85F", "#38BDF8", "#FBBF24", "#A8B8C7"]
BRANCH_FILLS = [
    "rgba(52, 211, 153, 0.16)",
    "rgba(214, 168, 95, 0.15)",
    "rgba(56, 189, 248, 0.14)",
    "rgba(251, 191, 36, 0.12)",
    "rgba(168, 184, 199, 0.12)",
]


def inject_custom_css():
    """Apply the dark Midnight Emerald + Deep Teal theme across the entire Streamlit 1.67 DOM."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        :root {
            --me-bg: #101827;
            --me-card: #172A35;
            --me-surface: #1D3440;
            --me-teal: #0F766E;
            --me-emerald: #34D399;
            --me-gold: #D6A85F;
            --me-border: #263746;
            --me-text: #F1F5F9;
            --me-muted: #A8B8C7;
            --me-warn: #FBBF24;
            --me-crit: #F87171;
            --ease-smooth: cubic-bezier(0.22, 1, 0.36, 1);
        }

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            color: var(--me-text) !important;
            -webkit-font-smoothing: antialiased;
        }

        /* Full Dark Midnight Navy Background across ALL root Streamlit containers */
        html, body,
        .stApp,
        [data-testid="stAppViewContainer"],
        [data-testid="stMain"],
        section.main,
        [data-testid="stBottom"] {
            background: radial-gradient(circle at 88% 6%, rgba(15, 118, 110, 0.18), transparent 40%),
                        radial-gradient(circle at 10% 10%, rgba(214, 168, 95, 0.08), transparent 36%),
                        #101827 !important;
            background-color: #101827 !important;
            color: #F1F5F9 !important;
        }

        /* Sidebar dark theme & collapse */
        [data-testid="stSidebar"] {
            display: none !important;
            background-color: #172A35 !important;
            border-right: 1px solid #263746 !important;
            color: #F1F5F9 !important;
        }

        [data-testid="collapsedControl"],
        [data-testid="stExpandSidebarButton"] {
            display: none !important;
        }

        header[data-testid="stHeader"],
        [data-testid="stAppHeader"] {
            background: transparent !important;
            height: 0.45rem !important;
        }

        [data-testid="stMainBlockContainer"],
        .main .block-container {
            max-width: 1380px !important;
            padding-top: 1.1rem !important;
            padding-bottom: 3.2rem !important;
            padding-left: 2rem !important;
            padding-right: 2rem !important;
            background: transparent !important;
        }

        /* Headings, Paragraphs, Labels, Captions */
        h1, h2, h3, h4, h5, h6,
        [data-testid="stMarkdownContainer"] h1,
        [data-testid="stMarkdownContainer"] h2,
        [data-testid="stMarkdownContainer"] h3,
        [data-testid="stMarkdownContainer"] h4 {
            color: #F1F5F9 !important;
        }

        p, span, label,
        [data-testid="stWidgetLabel"] label,
        [data-testid="stWidgetLabel"] p {
            color: #F1F5F9;
        }

        [data-testid="stCaptionContainer"],
        [data-testid="stCaptionContainer"] p {
            color: #A8B8C7 !important;
        }

        /* Top Navigation Shell */
        .top-shell {
            background: linear-gradient(125deg, #0D1623 0%, #172A35 55%, #0F766E 100%);
            border: 1px solid #263746;
            border-bottom: 2.5px solid #D6A85F;
            border-radius: 16px;
            padding: 1rem 1.4rem;
            color: #F1F5F9;
            box-shadow: 0 16px 36px -12px rgba(0, 0, 0, 0.55);
            margin-bottom: 0.85rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.9rem;
        }

        .brand-group {
            display: flex;
            align-items: center;
            gap: 0.9rem;
        }

        .brand-mark {
            width: 44px;
            height: 44px;
            border-radius: 12px;
            background: linear-gradient(135deg, rgba(52, 211, 153, 0.22), rgba(214, 168, 95, 0.20));
            border: 1.5px solid #D6A85F;
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.3rem;
            flex-shrink: 0;
        }

        .brand-title {
            font-size: 1.16rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: #F1F5F9;
            margin: 0;
            line-height: 1.25;
        }

        .brand-subtitle {
            font-size: 0.78rem;
            color: #A8B8C7;
            margin: 0.12rem 0 0 0;
        }

        .user-meta {
            display: flex;
            align-items: center;
            gap: 0.55rem;
            flex-wrap: wrap;
        }

        .meta-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            padding: 0.36rem 0.85rem;
            border-radius: 9999px;
            font-size: 0.77rem;
            font-weight: 600;
            background: rgba(29, 52, 64, 0.85);
            border: 1px solid #263746;
            color: #F1F5F9;
        }

        .meta-pill.role-admin {
            background: rgba(214, 168, 95, 0.18);
            border-color: #D6A85F;
            color: #FDE68A;
        }

        /* Buttons — Primary = Bright Teal / Deep Teal, Secondary = #1D3440 Dark Surface */
        button[data-testid="stBaseButton-primary"],
        button[data-testid="stBaseButton-secondary"],
        [data-testid="stFormSubmitButton"] button,
        [data-testid="stDownloadButton"] button,
        .stButton > button {
            border-radius: 10px !important;
            font-weight: 600 !important;
            font-size: 0.86rem !important;
            padding: 0.52rem 1.05rem !important;
            transition: all 0.2s var(--ease-smooth) !important;
        }

        button[data-testid="stBaseButton-primary"],
        [data-testid="stFormSubmitButton"] button {
            background: linear-gradient(180deg, #109588 0%, #0F766E 100%) !important;
            color: #FFFFFF !important;
            border: 1px solid #34D399 !important;
            box-shadow: 0 4px 14px -2px rgba(15, 118, 110, 0.50) !important;
        }

        button[data-testid="stBaseButton-primary"]:hover,
        [data-testid="stFormSubmitButton"] button:hover {
            background: linear-gradient(180deg, #34D399 0%, #0F766E 100%) !important;
            color: #08121B !important;
            border-color: #D6A85F !important;
            transform: translateY(-1px);
            box-shadow: 0 8px 20px -4px rgba(52, 211, 153, 0.40) !important;
        }

        button[data-testid="stBaseButton-secondary"],
        [data-testid="stDownloadButton"] button {
            background-color: #1D3440 !important;
            color: #F1F5F9 !important;
            border: 1px solid #263746 !important;
            box-shadow: 0 2px 6px rgba(0, 0, 0, 0.22) !important;
        }

        button[data-testid="stBaseButton-secondary"]:hover,
        [data-testid="stDownloadButton"] button:hover {
            background-color: #24404F !important;
            color: #34D399 !important;
            border-color: #34D399 !important;
            transform: translateY(-1px);
        }

        /* Active & Inactive Top Navigation Pills */
        [data-testid="stColumn"]:has(.nav-active-flag) button,
        [data-testid="stColumn"]:has(.nav-active-flag) button[data-testid="stBaseButton-primary"] {
            background: linear-gradient(180deg, #16836B 0%, #0F766E 100%) !important;
            color: #FFFFFF !important;
            border: 1.5px solid #D6A85F !important;
            box-shadow: 0 6px 18px -4px rgba(214, 168, 95, 0.36) !important;
        }

        [data-testid="stColumn"]:has(.nav-inactive-flag) button {
            background-color: #172A35 !important;
            color: #A8B8C7 !important;
            border: 1px solid #263746 !important;
        }

        [data-testid="stColumn"]:has(.nav-inactive-flag) button:hover {
            background-color: #1D3440 !important;
            color: #F1F5F9 !important;
            border-color: #34D399 !important;
        }

        [data-testid="stColumn"]:has(.logout-flag) button {
            background-color: #172A35 !important;
            color: #F1F5F9 !important;
            border: 1.5px solid #D6A85F !important;
            font-weight: 600 !important;
        }

        [data-testid="stColumn"]:has(.logout-flag) button:hover {
            background-color: rgba(248, 113, 113, 0.18) !important;
            color: #F87171 !important;
            border-color: #F87171 !important;
        }

        .nav-active-flag,
        .nav-inactive-flag,
        .logout-flag {
            display: none;
        }

        /* Page Header */
        .page-header {
            background: linear-gradient(180deg, #172A35 0%, #152530 100%);
            border: 1px solid #263746;
            border-left: 5px solid #34D399;
            border-radius: 14px;
            padding: 1.05rem 1.35rem;
            margin: 0.85rem 0 1.25rem 0;
            box-shadow: 0 8px 20px -8px rgba(0, 0, 0, 0.45);
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.75rem;
        }

        .page-header h1 {
            font-size: 1.48rem;
            font-weight: 700;
            color: #F1F5F9 !important;
            margin: 0;
            letter-spacing: -0.025em;
        }

        .page-header p {
            font-size: 0.88rem;
            color: #A8B8C7 !important;
            margin: 0.22rem 0 0 0;
        }

        .header-badge {
            font-size: 0.77rem;
            font-weight: 600;
            padding: 0.34rem 0.82rem;
            border-radius: 9999px;
            background: #1D3440;
            color: #D6A85F;
            border: 1px solid rgba(214, 168, 95, 0.45);
            display: inline-flex;
            align-items: center;
            gap: 0.3rem;
        }

        /* Section Title */
        .section-title {
            font-size: 1.06rem;
            font-weight: 700;
            color: #F1F5F9;
            margin: 1.2rem 0 0.65rem 0;
            display: flex;
            align-items: center;
            gap: 0.5rem;
            letter-spacing: -0.015em;
        }

        .section-subtitle {
            font-size: 0.83rem;
            color: #A8B8C7;
            margin: -0.35rem 0 0.8rem 0;
        }

        /* Enhanced Dark KPI Cards */
        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 1rem;
            margin-bottom: 1.25rem;
        }

        .kpi-card {
            background: linear-gradient(180deg, #172A35 0%, #14242E 100%);
            border: 1px solid #263746;
            border-radius: 14px;
            padding: 1.05rem 1.2rem;
            box-shadow: 0 6px 18px -6px rgba(0, 0, 0, 0.42);
            border-top: 3px solid #0F766E;
            transition: transform 0.22s var(--ease-smooth),
                        box-shadow 0.22s var(--ease-smooth),
                        border-color 0.22s var(--ease-smooth);
            position: relative;
            overflow: hidden;
        }

        .kpi-card:hover {
            transform: translateY(-3px);
            box-shadow: 0 14px 28px -10px rgba(0, 0, 0, 0.60);
            border-color: #34D399;
        }

        .kpi-card.tone-teal { border-top-color: #34D399; }
        .kpi-card.tone-amber { border-top-color: #FBBF24; }
        .kpi-card.tone-red { border-top-color: #F87171; }
        .kpi-card.tone-slate { border-top-color: #D6A85F; }
        .kpi-card.tone-navy { border-top-color: #0F766E; }

        .kpi-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 0.55rem;
        }

        .kpi-label {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.055em;
            color: #A8B8C7;
        }

        .kpi-icon {
            font-size: 1.05rem;
            width: 34px;
            height: 34px;
            border-radius: 10px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            background: #1D3440;
            color: #34D399;
            border: 1px solid #263746;
        }

        .kpi-card.tone-teal .kpi-icon {
            background: rgba(52, 211, 153, 0.14);
            color: #34D399;
            border-color: rgba(52, 211, 153, 0.35);
        }

        .kpi-card.tone-amber .kpi-icon {
            background: rgba(251, 191, 36, 0.14);
            color: #FBBF24;
            border-color: rgba(251, 191, 36, 0.35);
        }

        .kpi-card.tone-red .kpi-icon {
            background: rgba(248, 113, 113, 0.14);
            color: #F87171;
            border-color: rgba(248, 113, 113, 0.35);
        }

        .kpi-card.tone-slate .kpi-icon {
            background: rgba(214, 168, 95, 0.15);
            color: #D6A85F;
            border-color: rgba(214, 168, 95, 0.38);
        }

        .kpi-value {
            font-size: 1.75rem;
            font-weight: 800;
            color: #F1F5F9;
            line-height: 1.15;
            letter-spacing: -0.02em;
            font-variant-numeric: tabular-nums;
        }

        .kpi-sub {
            font-size: 0.78rem;
            color: #A8B8C7;
            margin-top: 0.35rem;
            font-weight: 500;
        }

        .kpi-bar-track {
            margin-top: 0.65rem;
            height: 5px;
            width: 100%;
            background: #1D3440;
            border-radius: 9999px;
            overflow: hidden;
        }

        .kpi-bar-fill {
            height: 100%;
            border-radius: 9999px;
            background: linear-gradient(90deg, #0F766E, #34D399);
            transition: width 0.35s var(--ease-smooth);
        }

        .tone-amber .kpi-bar-fill { background: linear-gradient(90deg, #D6A85F, #FBBF24); }
        .tone-red .kpi-bar-fill { background: linear-gradient(90deg, #DC2626, #F87171); }
        .tone-slate .kpi-bar-fill { background: linear-gradient(90deg, #B88B44, #D6A85F); }

        /* Strategy Cards */
        .strategy-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 0.85rem;
            margin-bottom: 1.15rem;
        }

        .strategy-card {
            background: #172A35;
            border: 1px solid #263746;
            border-radius: 13px;
            padding: 0.92rem 1.08rem;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.30);
            transition: transform 0.2s var(--ease-smooth), border-color 0.2s var(--ease-smooth);
        }

        .strategy-card:hover {
            transform: translateY(-2px);
            border-color: #D6A85F;
        }

        .strategy-card-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 0.45rem;
        }

        .strategy-count {
            font-size: 1.35rem;
            font-weight: 800;
            color: #F1F5F9;
            font-variant-numeric: tabular-nums;
        }

        .strategy-meta {
            font-size: 0.78rem;
            color: #F1F5F9;
            font-weight: 600;
            margin-top: 0.15rem;
        }

        .strategy-desc {
            font-size: 0.74rem;
            color: #A8B8C7;
            margin-top: 0.25rem;
        }

        /* Action & Status Pills */
        .pill {
            display: inline-flex;
            align-items: center;
            gap: 0.32rem;
            padding: 0.24rem 0.68rem;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 600;
            border: 1px solid transparent;
            white-space: nowrap;
        }

        /* Chart & Surface Cards */
        .surface-card {
            background: #172A35;
            border: 1px solid #263746;
            border-radius: 14px;
            padding: 1rem 1.15rem;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.32);
            margin-bottom: 1rem;
        }

        [data-testid="stPlotlyChart"] {
            background: #172A35 !important;
            border: 1px solid #263746 !important;
            border-radius: 14px !important;
            padding: 0.45rem 0.55rem 0.2rem 0.55rem !important;
            box-shadow: 0 6px 18px -6px rgba(0, 0, 0, 0.42) !important;
            transition: border-color 0.2s var(--ease-smooth);
        }

        [data-testid="stPlotlyChart"]:hover {
            border-color: #34D399 !important;
        }

        /* Forms, Inputs, Dropdowns, File Uploaders */
        [data-testid="stForm"] {
            background: #172A35 !important;
            border: 1px solid #263746 !important;
            border-top: 3px solid #0F766E !important;
            border-radius: 14px !important;
            padding: 1.3rem !important;
            box-shadow: 0 6px 18px -6px rgba(0, 0, 0, 0.40) !important;
        }

        [data-testid="stTextInputRootElement"] > div,
        [data-testid="stNumberInputContainer"],
        [data-testid="stDateInputField"],
        [data-testid="stSelectbox"] > div > div,
        [data-testid="stTextArea"] textarea,
        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input {
            background-color: #1D3440 !important;
            border-color: #263746 !important;
            color: #F1F5F9 !important;
            border-radius: 9px !important;
        }

        [data-testid="stTextInput"] input::placeholder,
        [data-testid="stTextArea"] textarea::placeholder {
            color: #A8B8C7 !important;
            opacity: 0.78 !important;
        }

        [data-testid="stTextInputRootElement"] > div:focus-within,
        [data-testid="stNumberInputContainer"]:focus-within,
        [data-testid="stSelectbox"] > div > div:focus-within,
        [data-testid="stTextArea"] textarea:focus {
            border-color: #34D399 !important;
            box-shadow: 0 0 0 2px rgba(52, 211, 153, 0.20) !important;
        }

        /* Dropdown popovers & menus */
        [data-baseweb="popover"],
        [data-baseweb="menu"],
        [role="listbox"] {
            background-color: #172A35 !important;
            border: 1px solid #263746 !important;
            color: #F1F5F9 !important;
        }

        [role="option"] {
            background-color: #172A35 !important;
            color: #F1F5F9 !important;
        }

        [role="option"]:hover,
        [aria-selected="true"][role="option"] {
            background-color: #1D3440 !important;
            color: #34D399 !important;
        }

        [data-testid="stFileUploader"] section {
            background-color: #1D3440 !important;
            border: 1.5px dashed #D6A85F !important;
            border-radius: 12px !important;
            color: #F1F5F9 !important;
        }

        [data-testid="stFileUploader"] small {
            color: #A8B8C7 !important;
        }

        /* Bordered Containers */
        [data-testid="stVerticalBlockBorderWrapper"] {
            background: #172A35 !important;
            border-radius: 14px !important;
            border: 1px solid #263746 !important;
            box-shadow: 0 6px 18px -6px rgba(0, 0, 0, 0.42) !important;
            transition: border-color 0.2s var(--ease-smooth);
        }

        [data-testid="stVerticalBlockBorderWrapper"]:hover {
            border-color: #D6A85F !important;
        }

        /* Expanders */
        [data-testid="stExpander"] {
            background: #172A35 !important;
            border: 1px solid #263746 !important;
            border-radius: 14px !important;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.32) !important;
            overflow: hidden;
            margin-bottom: 0.7rem;
            transition: border-color 0.2s var(--ease-smooth);
        }

        [data-testid="stExpander"]:hover {
            border-color: #D6A85F !important;
        }

        [data-testid="stExpander"] summary {
            font-weight: 600 !important;
            color: #F1F5F9 !important;
            background-color: #1D3440 !important;
            padding-top: 0.45rem;
            padding-bottom: 0.45rem;
        }

        [data-testid="stExpanderDetails"] {
            background-color: #172A35 !important;
        }

        /* Tables, DataFrames & Data Editors */
        [data-testid="stDataFrame"],
        [data-testid="stDataEditor"],
        [data-testid="stTable"] {
            background: #172A35 !important;
            border: 1px solid #263746 !important;
            border-top: 3px solid #0F766E !important;
            border-radius: 14px !important;
            padding: 0.45rem !important;
            box-shadow: 0 6px 18px -6px rgba(0, 0, 0, 0.40) !important;
            overflow-x: auto;
        }

        [data-testid="stTable"] thead th {
            background-color: #1D3440 !important;
            color: #34D399 !important;
            font-weight: 600 !important;
            border-bottom: 1px solid #263746 !important;
        }

        [data-testid="stTable"] tbody td {
            background-color: #172A35 !important;
            color: #F1F5F9 !important;
            border-bottom: 1px solid #263746 !important;
        }

        /* Native Metric Polish */
        [data-testid="stMetric"] {
            background: linear-gradient(180deg, #172A35 0%, #1D3440 100%) !important;
            border: 1px solid #263746 !important;
            border-top: 3px solid #D6A85F !important;
            border-radius: 12px !important;
            padding: 0.8rem 0.95rem !important;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.28) !important;
        }

        [data-testid="stMetricLabel"],
        [data-testid="stMetricLabel"] p {
            font-size: 0.74rem !important;
            font-weight: 700 !important;
            color: #A8B8C7 !important;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }

        [data-testid="stMetricValue"] {
            font-size: 1.35rem !important;
            font-weight: 700 !important;
            color: #F1F5F9 !important;
        }

        /* Tabs */
        [data-testid="stTabs"] [role="tablist"],
        [data-baseweb="tab-list"] {
            gap: 0.45rem;
            border-bottom: 2px solid #263746 !important;
            padding-bottom: 0.2rem;
            background: transparent !important;
        }

        [data-testid="stTabs"] [role="tab"],
        [data-baseweb="tab"] {
            border-radius: 10px 10px 0 0 !important;
            font-weight: 600 !important;
            color: #A8B8C7 !important;
            background-color: #172A35 !important;
            padding: 0.58rem 1.1rem !important;
            border: 1px solid #263746 !important;
            border-bottom: none !important;
            transition: all 0.18s ease !important;
        }

        [data-testid="stTabs"] [role="tab"][aria-selected="true"],
        [data-baseweb="tab"][aria-selected="true"] {
            color: #34D399 !important;
            background-color: #1D3440 !important;
            border-bottom: 3px solid #D6A85F !important;
        }

        /* Alerts & Notifications */
        [data-testid="stAlert"] {
            background-color: #1D3440 !important;
            color: #F1F5F9 !important;
            border-radius: 12px !important;
            border: 1px solid #263746 !important;
            border-left: 4px solid #34D399 !important;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.30) !important;
        }

        [data-testid="stAlert"] p {
            color: #F1F5F9 !important;
        }

        /* Dividers */
        hr {
            border-color: #263746 !important;
        }

        /* Notification Status Stepper */
        .step-track {
            display: flex;
            align-items: center;
            gap: 0.4rem;
            flex-wrap: wrap;
            margin: 0.45rem 0 0.65rem 0;
        }

        .step-node {
            font-size: 0.72rem;
            font-weight: 600;
            padding: 0.18rem 0.55rem;
            border-radius: 9999px;
            background: #1D3440;
            color: #A8B8C7;
            border: 1px solid #263746;
        }

        .step-node.done {
            background: rgba(52, 211, 153, 0.14);
            color: #34D399;
            border-color: rgba(52, 211, 153, 0.42);
        }

        .step-node.current {
            background: #0F766E;
            color: #FFFFFF;
            border-color: #D6A85F;
        }

        .step-node.rejected {
            background: rgba(248, 113, 113, 0.14);
            color: #F87171;
            border-color: rgba(248, 113, 113, 0.42);
        }

        /* Login Page Hero */
        .login-hero {
            background: linear-gradient(135deg, #0D1623 0%, #172A35 55%, #0F766E 100%);
            border: 1px solid #263746;
            border-bottom: 3px solid #D6A85F;
            border-radius: 18px;
            padding: 2.1rem 1.85rem;
            color: #F1F5F9;
            box-shadow: 0 20px 42px -12px rgba(0, 0, 0, 0.60);
            margin-bottom: 1.25rem;
        }

        .login-hero h1 {
            font-size: 1.72rem;
            font-weight: 800;
            margin: 0.5rem 0 0.45rem 0;
            color: #F1F5F9 !important;
            letter-spacing: -0.025em;
        }

        .login-hero p {
            color: #A8B8C7;
            font-size: 0.92rem;
            margin: 0;
            line-height: 1.55;
        }

        .login-tag {
            display: inline-block;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            padding: 0.28rem 0.75rem;
            border-radius: 9999px;
            background: rgba(214, 168, 95, 0.18);
            border: 1px solid #D6A85F;
            color: #D6A85F;
        }

        /* Responsive adjustments */
        @media (max-width: 900px) {
            [data-testid="stMainBlockContainer"],
            .main .block-container {
                padding-left: 1rem !important;
                padding-right: 1rem !important;
            }
            .top-shell {
                padding: 0.9rem 1rem;
            }
            .kpi-grid, .strategy-grid {
                grid-template-columns: repeat(2, minmax(150px, 1fr));
            }
        }

        @media (max-width: 640px) {
            .kpi-grid, .strategy-grid {
                grid-template-columns: 1fr;
            }
            .page-header h1 {
                font-size: 1.25rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def action_badge_html(action: str) -> str:
    style = ACTION_STYLES.get(
        action,
        {"bg": "#1D3440", "fg": "#F1F5F9", "border": "#263746", "icon": "•"},
    )
    safe_action = html.escape(str(action))
    return (
        f'<span class="pill" style="background:{style["bg"]};color:{style["fg"]};'
        f'border-color:{style["border"]};">{style["icon"]} {safe_action}</span>'
    )


def status_badge_html(status: str) -> str:
    style = STATUS_STYLES.get(
        status,
        {"bg": "#1D3440", "fg": "#F1F5F9", "border": "#263746"},
    )
    safe_status = html.escape(str(status))
    return (
        f'<span class="pill" style="background:{style["bg"]};color:{style["fg"]};'
        f'border-color:{style["border"]};">{safe_status}</span>'
    )


def urgency_label(days_left: int) -> str:
    if days_left <= 3:
        return "🔴 Critical (0–3d)"
    if days_left <= 7:
        return "🟠 Warning (4–7d)"
    if days_left <= 30:
        return "🔵 Watch (8–30d)"
    return "🟢 Healthy (>30d)"


def render_notification_stepper(current_status: str):
    if current_status == "Rejected":
        st.markdown(
            '<div class="step-track">'
            '<span class="step-node done">Pending</span>'
            '<span style="color:#A8B8C7;">→</span>'
            '<span class="step-node rejected">✕ Rejected</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        return

    order = ["Pending", "Accepted", "In Progress", "Completed"]
    curr_idx = order.index(current_status) if current_status in order else 0
    nodes = []
    for idx, step in enumerate(order):
        if idx < curr_idx or (step == "Completed" and current_status == "Completed"):
            cls = "done"
            prefix = "✓ "
        elif idx == curr_idx:
            cls = "current"
            prefix = "● "
        else:
            cls = ""
            prefix = ""
        nodes.append(f'<span class="step-node {cls}">{prefix}{html.escape(step)}</span>')
    st.markdown(
        f'<div class="step-track">{"<span style=\'color:#A8B8C7;\'>→</span>".join(nodes)}</div>',
        unsafe_allow_html=True,
    )


def render_top_navbar(username: str, role: str, assigned_branch: str | None, pages: list[str], current_page: str) -> str:
    """Render enterprise top header + horizontal responsive page navigation bar."""
    role_text = "Main Admin • All 5 Branches" if role == "admin" else f"Branch Manager • {assigned_branch}"
    role_class = "role-admin" if role == "admin" else ""
    safe_user = html.escape(username)
    safe_role = html.escape(role_text)

    col_brand, col_logout = st.columns([6, 1.2])
    with col_brand:
        st.markdown(
            f"""
            <div class="top-shell">
                <div class="brand-group">
                    <div>
                        <div class="brand-title">Near-Expiry Inventory Recovery</div>
                    </div>
                </div>
                <div class="user-meta">
                    <span class="meta-pill">{safe_user}</span>
                    <span class="meta-pill {role_class}">{safe_role}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_logout:
        st.markdown('<span class="logout-flag"></span><div style="height: 0.72rem;"></div>', unsafe_allow_html=True)
        if st.button("Sign Out", key="topbar_logout_btn", width="stretch"):
            for key in ["logged_in", "username", "role", "branch", "current_page"]:
                st.session_state.pop(key, None)
            st.rerun()

    nav_cols = st.columns(len(pages))
    for idx, page_name in enumerate(pages):
        is_active = page_name == current_page
        with nav_cols[idx]:
            marker_cls = "nav-active-flag" if is_active else "nav-inactive-flag"
            st.markdown(f'<span class="{marker_cls}"></span>', unsafe_allow_html=True)
            if st.button(
                page_name,
                key=f"topnav_{page_name}",
                width="stretch",
                type="primary" if is_active else "secondary",
            ):
                st.session_state.current_page = page_name
                st.rerun()

    return st.session_state.get("current_page", pages[0])


def render_page_header(title: str, subtitle: str | None = None, badge_text: str | None = None):
    safe_title = html.escape(title)
    sub_html = f"<p>{html.escape(subtitle)}</p>" if subtitle else ""
    badge_html = f'<span class="header-badge">{html.escape(badge_text)}</span>' if badge_text else ""
    st.markdown(
        f'<div class="page-header"><div><h1>{safe_title}</h1>{sub_html}</div>{badge_html}</div>',
        unsafe_allow_html=True,
    )


def render_section_header(title: str, subtitle: str | None = None):
    st.markdown(f'<div class="section-title">{html.escape(title)}</div>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<div class="section-subtitle">{html.escape(subtitle)}</div>', unsafe_allow_html=True)


def render_kpi_cards(items: list[dict]):
    """Render a responsive grid of dark Midnight Emerald KPI cards."""
    cards_html = []
    for item in items:
        tone = html.escape(item.get("tone", "navy"))
        label = html.escape(str(item["label"]))
        value = html.escape(str(item["value"]))
        sub = html.escape(str(item.get("sub", "")))
        icon = html.escape(str(item.get("icon", "")))
        icon_html = f'    <span class="kpi-icon">{icon}</span>' if icon else ""
        sub_html = f'<div class="kpi-sub">{sub}</div>' if sub else ""
        progress = item.get("progress")
        progress_html = ""
        if progress is not None:
            pct = max(0.0, min(100.0, float(progress)))
            progress_html = (
                f'<div class="kpi-bar-track">'
                f'<div class="kpi-bar-fill" style="width:{pct:.1f}%;"></div>'
                f'</div>'
            )
        cards_html.append(
            f'<div class="kpi-card tone-{tone}">'
            f'  <div class="kpi-top">'
            f'    <span class="kpi-label">{label}</span>'
            f'{icon_html}'
            f'  </div>'
            f'  <div class="kpi-value">{value}</div>'
            f'  {sub_html}'
            f'  {progress_html}'
            f'</div>'
        )
    st.markdown(f'<div class="kpi-grid">{"".join(cards_html)}</div>', unsafe_allow_html=True)


def render_strategy_cards(recommendations: pd.DataFrame):
    """Render dark visual summary cards for all active recovery strategies."""
    actions = ["Keep", "Markdown", "Transportation", "Distributor Return"]
    if "Partial Allocation" in set(recommendations["Recommended Action"].astype(str)):
        actions.append("Partial Allocation")
    if "No Feasible Recovery" in set(recommendations["Recommended Action"].astype(str)):
        actions.append("No Feasible Recovery")
    cards = []
    for act in actions:
        style = ACTION_STYLES[act]
        subset = recommendations[recommendations["Recommended Action"] == act]
        count = len(subset)
        rec_val = float(subset["Expected Recovery (₹)"].sum()) if count else 0.0
        units_val = int(subset["Quantity"].sum()) if count else 0
        cards.append(
            f'<div class="strategy-card" style="border-top: 3.5px solid {style["color"]};">'
            f'  <div class="strategy-card-top">'
            f'    {action_badge_html(act)}'
            f'    <span class="strategy-count">{count}</span>'
            f'  </div>'
            f'  <div class="strategy-meta">₹{rec_val:,.2f} expected • {units_val:,} units</div>'
            f'  <div class="strategy-desc">{html.escape(style["desc"])}</div>'
            f'</div>'
        )
    st.markdown(f'<div class="strategy-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def _apply_plotly_theme(fig: go.Figure, title: str = "", height: int = 340) -> go.Figure:
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=14, color=PALETTE["text"], family="Inter, sans-serif"),
            x=0.01,
        )
        if title
        else None,
        height=height,
        margin=dict(l=24, r=24, t=48 if title else 22, b=58),
        paper_bgcolor=PALETTE["card"],
        plot_bgcolor=PALETTE["plot_bg"],
        font=dict(family="Inter, sans-serif", color=PALETTE["text_muted"], size=12),
        hoverlabel=dict(bgcolor="#101827", font_color="#F1F5F9", font_size=12, bordercolor=PALETTE["gold"]),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.20,
            xanchor="center",
            x=0.5,
            font=dict(color=PALETTE["text"], size=11),
            bgcolor="rgba(23, 42, 53, 0.85)",
        ),
        xaxis=dict(
            showgrid=False,
            linecolor=PALETTE["border"],
            tickfont=dict(color=PALETTE["text_muted"], size=11),
            title_font=dict(color=PALETTE["text_muted"], size=12),
        ),
        yaxis=dict(
            gridcolor=PALETTE["border"],
            gridwidth=1,
            zerolinecolor=PALETTE["border"],
            tickfont=dict(color=PALETTE["text_muted"], size=11),
            title_font=dict(color=PALETTE["text_muted"], size=12),
        ),
    )
    return fig


def build_sales_wave_chart(sales_df: pd.DataFrame, assigned_branch: str | None = None) -> go.Figure:
    """Smooth spline gradient area chart of real historical daily sales on dark surface."""
    fig = go.Figure()
    if sales_df is None or sales_df.empty:
        return _apply_plotly_theme(fig, "Daily Sales Demand Trend (No Data)", height=320)

    df = sales_df.copy()
    if assigned_branch:
        df = df[df["Branch"] == assigned_branch]

    df["Date_dt"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Units Sold"] = pd.to_numeric(df["Units Sold"], errors="coerce").fillna(0)
    df = df.dropna(subset=["Date_dt"])

    if df.empty:
        return _apply_plotly_theme(fig, "Daily Sales Demand Trend", height=320)

    grouped = (
        df.groupby(["Date_dt", "Branch"], as_index=False)["Units Sold"]
        .sum()
        .sort_values("Date_dt")
    )
    branches = sorted(grouped["Branch"].unique().tolist())

    for idx, branch in enumerate(branches):
        b_df = grouped[grouped["Branch"] == branch]
        color = PALETTE["bright_teal"] if assigned_branch else BRANCH_COLORS[idx % len(BRANCH_COLORS)]
        fillcolor = "rgba(52, 211, 153, 0.18)" if assigned_branch else BRANCH_FILLS[idx % len(BRANCH_FILLS)]
        fig.add_trace(
            go.Scatter(
                name=branch,
                x=b_df["Date_dt"].dt.strftime("%b %d"),
                y=b_df["Units Sold"],
                mode="lines+markers",
                line=dict(color=color, width=2.8, shape="spline", smoothing=1.1),
                marker=dict(size=7, color=color, line=dict(width=1.5, color=PALETTE["card"])),
                fill="tozeroy",
                fillcolor=fillcolor,
                hovertemplate="<b>%{fullData.name}</b><br>Date: %{x}<br>Units Sold: %{y}<extra></extra>",
            )
        )

    title = (
        f"Daily Sales Demand Wave — {assigned_branch}"
        if assigned_branch
        else "Daily Sales Demand Wave Across Branches"
    )
    fig = _apply_plotly_theme(fig, title, height=340)
    fig.update_yaxes(title_text="Units Sold")
    return fig


def build_urgency_donut_chart(inventory_df: pd.DataFrame) -> go.Figure:
    """Modern dark-theme donut chart for batch shelf-life urgency distribution."""
    critical = int(inventory_df["Days Left"].between(0, 3).sum()) if not inventory_df.empty else 0
    warning = int(inventory_df["Days Left"].between(4, 7).sum()) if not inventory_df.empty else 0
    watch = int(inventory_df["Days Left"].between(8, 30).sum()) if not inventory_df.empty else 0
    healthy = int((inventory_df["Days Left"] > 30).sum()) if not inventory_df.empty else 0

    all_items = [
        ("Critical (0–3d)", critical, PALETTE["critical"]),
        ("Warning (4–7d)", warning, PALETTE["warning"]),
        ("Watch (8–30d)", watch, PALETTE["gold"]),
        ("Healthy (>30d)", healthy, PALETTE["positive"]),
    ]
    nonzero = [(lbl, val, clr) for lbl, val, clr in all_items if val > 0]
    if not nonzero:
        nonzero = all_items

    labels = [x[0] for x in nonzero]
    values = [x[1] for x in nonzero]
    colors = [x[2] for x in nonzero]

    total = critical + warning + watch + healthy
    at_risk_total = critical + warning + watch

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.64,
                marker=dict(colors=colors, line=dict(color=PALETTE["card"], width=2.5)),
                textinfo="value+percent",
                textposition="outside",
                textfont=dict(color=PALETTE["text"]),
                hovertemplate="<b>%{label}</b><br>Batches: %{value}<br>Share: %{percent}<extra></extra>",
                sort=False,
            )
        ]
    )
    fig = _apply_plotly_theme(fig, "Expiry Urgency Breakdown", height=340)
    fig.update_layout(
        showlegend=True,
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="center", x=0.5),
        annotations=[
            dict(
                text=f"<b>{at_risk_total}/{total}</b><br><span style='font-size:11px;color:#A8B8C7;'>At-Risk</span>",
                x=0.5,
                y=0.5,
                font=dict(size=18, color=PALETTE["text"]),
                showarrow=False,
            )
        ],
    )
    return fig


def build_branch_summary_chart(summary_df: pd.DataFrame) -> go.Figure:
    """Horizontal branch exposure chart comparing Total Batches vs At-Risk Batches."""
    df = summary_df.sort_values("At_Risk_Batches", ascending=True)
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Total Batches",
            y=df["Branch"],
            x=df["Total_Batches"],
            orientation="h",
            marker=dict(color=PALETTE["primary"], line=dict(color=PALETTE["bright_teal"], width=1)),
            text=df["Total_Batches"],
            textposition="auto",
            textfont=dict(color=PALETTE["text"]),
            hovertemplate="<b>%{y}</b><br>Total Batches: %{x}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="At-Risk Batches (≤30d)",
            y=df["Branch"],
            x=df["At_Risk_Batches"],
            orientation="h",
            marker=dict(color=PALETTE["gold"]),
            text=df["At_Risk_Batches"],
            textposition="auto",
            textfont=dict(color="#101827"),
            hovertemplate="<b>%{y}</b><br>At-Risk Batches: %{x}<extra></extra>",
        )
    )
    fig.update_layout(barmode="group", bargap=0.25)
    fig = _apply_plotly_theme(fig, "Branch Batch Volume vs. Near-Expiry Exposure", height=330)
    fig.update_xaxes(showgrid=True, gridcolor=PALETTE["border"], title_text="Batches")
    fig.update_yaxes(showgrid=False)
    return fig


def build_branch_expiry_bubble_chart(at_risk_df: pd.DataFrame) -> go.Figure:
    """Bubble scatter showing Days Left vs Quantity for branch near-expiry products."""
    fig = go.Figure()
    if at_risk_df is None or at_risk_df.empty:
        return _apply_plotly_theme(fig, "Shelf-Life Exposure by Product", height=320)

    df = at_risk_df.sort_values("Days Left").copy()
    colors = [
        PALETTE["critical"] if d <= 3 else PALETTE["warning"] if d <= 7 else PALETTE["bright_teal"]
        for d in df["Days Left"]
    ]
    max_q = max(1, int(df["Quantity"].max()))
    sizes = [max(16, min(42, (q / max_q) * 38)) for q in df["Quantity"]]

    fig.add_trace(
        go.Scatter(
            x=df["Days Left"],
            y=df["Quantity"],
            mode="markers+text",
            text=df["Product"],
            textposition="top center",
            textfont=dict(color=PALETTE["text"]),
            marker=dict(
                size=sizes,
                color=colors,
                opacity=0.90,
                line=dict(width=2, color=PALETTE["card"]),
            ),
            customdata=df[["Batch ID", "Selling Price (₹)"]].values,
            hovertemplate=(
                "<b>%{text}</b> (Batch %{customdata[0]})<br>"
                "Days Left: %{x}d<br>Quantity: %{y} units<br>"
                "Selling Price: ₹%{customdata[1]:.2f}<extra></extra>"
            ),
        )
    )
    fig = _apply_plotly_theme(fig, "Near-Expiry Shelf-Life vs. Stock Volume", height=330)
    fig.update_xaxes(title_text="Days Left Until Expiry", showgrid=True, gridcolor=PALETTE["border"])
    fig.update_yaxes(title_text="Batch Quantity (Units)")
    return fig


def build_strategy_mix_donut(recommendations: pd.DataFrame) -> go.Figure:
    """Donut chart of recommended recovery actions across analysed batches."""
    counts = recommendations["Recommended Action"].value_counts()
    labels = list(counts.index)
    values = list(counts.values)
    colors = [ACTION_STYLES.get(lbl, {}).get("color", PALETTE["text_muted"]) for lbl in labels]
    total_rec = float(recommendations["Expected Recovery (₹)"].sum())

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.64,
                marker=dict(colors=colors, line=dict(color=PALETTE["card"], width=2.5)),
                textinfo="label+value",
                textfont=dict(color=PALETTE["text"]),
                hovertemplate="<b>%{label}</b><br>Batches: %{value} (%{percent})<extra></extra>",
            )
        ]
    )
    fig = _apply_plotly_theme(fig, "Recommended Strategy Mix", height=340)
    fig.update_layout(
        showlegend=False,
        annotations=[
            dict(
                text=f"<b>₹{total_rec:,.0f}</b><br><span style='font-size:11px;color:#A8B8C7;'>Est. Recovery</span>",
                x=0.5,
                y=0.5,
                font=dict(size=15, color=PALETTE["bright_teal"]),
                showarrow=False,
            )
        ],
    )
    return fig


def build_recovery_risk_wave_chart(recommendations: pd.DataFrame) -> go.Figure:
    """Smooth gradient spline chart showing Expected Recovery vs Risk-Aware Score vs Worst-Case across batches."""
    df = recommendations.sort_values("Days Left").copy()
    df["BatchLabel"] = df["Batch ID"].astype(str) + " (" + df["Days Left"].astype(str) + "d)"

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            name="Expected Recovery (₹)",
            x=df["BatchLabel"],
            y=df["Expected Recovery (₹)"],
            mode="lines+markers",
            line=dict(color=PALETTE["bright_teal"], width=3, shape="spline", smoothing=1.0),
            marker=dict(size=7, color=PALETTE["bright_teal"], line=dict(width=1.5, color=PALETTE["card"])),
            fill="tozeroy",
            fillcolor="rgba(52, 211, 153, 0.15)",
            hovertemplate="<b>%{x}</b><br>Expected Recovery: ₹%{y:,.2f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Risk-Aware Score (₹)",
            x=df["BatchLabel"],
            y=df["Risk-Aware Score (₹)"],
            mode="lines+markers",
            line=dict(color=PALETTE["sky"], width=2.6, shape="spline", smoothing=1.0),
            marker=dict(size=6, color=PALETTE["sky"]),
            fill="tonexty",
            fillcolor="rgba(56, 189, 248, 0.08)",
            hovertemplate="<b>%{x}</b><br>Risk-Aware Score: ₹%{y:,.2f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Worst-Case Recovery (₹)",
            x=df["BatchLabel"],
            y=df["Worst-Case Recovery (₹)"],
            mode="lines+markers",
            line=dict(color=PALETTE["gold"], width=2.2, dash="dot", shape="spline", smoothing=1.0),
            marker=dict(size=6, color=PALETTE["gold"], symbol="diamond"),
            hovertemplate="<b>%{x}</b><br>Worst-Case Recovery: ₹%{y:,.2f}<extra></extra>",
        )
    )

    fig = _apply_plotly_theme(fig, "Batch Recovery Potential vs. Downside Risk Profile (Sorted by Expiry)", height=340)
    fig.update_yaxes(title_text="Value (₹)")
    return fig


def build_sold_unsold_chart(recommendations: pd.DataFrame) -> go.Figure:
    """Horizontal stacked bar chart showing Sold vs Unsold unit proportions per batch."""
    chart_df = recommendations.sort_values("Days Left", ascending=False).copy()
    chart_df["Batch"] = chart_df["Batch ID"].astype(str) + " — " + chart_df["Product"].astype(str)

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Estimated Units Sold",
            y=chart_df["Batch"],
            x=chart_df["Estimated Units Sold"],
            orientation="h",
            marker=dict(color=PALETTE["positive"]),
            hovertemplate="<b>%{y}</b><br>Sold: %{x} units<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Estimated Unsold Units",
            y=chart_df["Batch"],
            x=chart_df["Estimated Unsold Units"],
            orientation="h",
            marker=dict(color=PALETTE["critical"], opacity=0.90),
            hovertemplate="<b>%{y}</b><br>Unsold/Expired: %{x} units<extra></extra>",
        )
    )
    fig.update_layout(barmode="stack", bargap=0.25)
    height = max(320, min(520, 120 + len(chart_df) * 28))
    fig = _apply_plotly_theme(fig, "Batch-Wise Estimated Sold vs. Unsold Units", height=height)
    fig.update_xaxes(showgrid=True, gridcolor=PALETTE["border"], title_text="Units")
    fig.update_yaxes(showgrid=False)
    return fig


def build_action_scores_chart(action_df: pd.DataFrame, title: str = "Monte Carlo Confidence & Risk-Range Comparison (₹)") -> go.Figure:
    """Confidence-range dumbbell & risk-profile chart across Monte Carlo recovery metrics."""
    df = action_df.sort_values("Risk-Aware Score (₹)", ascending=True).copy()
    fig = go.Figure()

    for _, r in df.iterrows():
        act = str(r["Action"])
        span_color = ACTION_STYLES.get(act, {}).get("color", PALETTE["text_muted"])
        fig.add_trace(
            go.Scatter(
                x=[r["Worst-Case Recovery (₹)"], r["Expected Recovery (₹)"]],
                y=[act, act],
                mode="lines",
                line=dict(color=span_color, width=5),
                opacity=0.35,
                showlegend=False,
                hoverinfo="skip",
            )
        )

    fig.add_trace(
        go.Scatter(
            name="Worst-Case",
            x=df["Worst-Case Recovery (₹)"],
            y=df["Action"],
            mode="markers",
            marker=dict(color=PALETTE["critical"], size=10, symbol="diamond"),
            hovertemplate="<b>%{y}</b><br>Worst-Case: ₹%{x:,.2f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="CVaR 10%",
            x=df["CVaR 10% (₹)"],
            y=df["Action"],
            mode="markers",
            marker=dict(color=PALETTE["warning"], size=10, symbol="square"),
            hovertemplate="<b>%{y}</b><br>CVaR 10%: ₹%{x:,.2f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Risk-Aware Score",
            x=df["Risk-Aware Score (₹)"],
            y=df["Action"],
            mode="markers",
            marker=dict(color=PALETTE["gold"], size=14, symbol="star", line=dict(width=1, color=PALETTE["bg"])),
            hovertemplate="<b>%{y}</b><br>Risk-Aware Score: ₹%{x:,.2f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Expected Recovery",
            x=df["Expected Recovery (₹)"],
            y=df["Action"],
            mode="markers",
            marker=dict(color=PALETTE["bright_teal"], size=11, symbol="circle", line=dict(width=1.5, color=PALETTE["bg"])),
            hovertemplate="<b>%{y}</b><br>Expected Recovery: ₹%{x:,.2f}<extra></extra>",
        )
    )

    fig = _apply_plotly_theme(fig, title, height=340)
    fig.update_layout(
        margin=dict(l=24, r=24, t=48, b=72),
        legend=dict(orientation="h", yanchor="top", y=-0.26, xanchor="center", x=0.5),
    )
    fig.update_xaxes(showgrid=True, gridcolor=PALETTE["border"], title_text="Recovery Value / Score (₹)")
    fig.update_yaxes(showgrid=False)
    return fig


def build_sell_through_gauge(expected_expired: float, total_qty: int) -> go.Figure:
    """Radial progress indicator for expected sell-through / recovery efficiency on dark surface."""
    qty = max(1, int(total_qty))
    sold_pct = max(0.0, min(100.0, ((qty - float(expected_expired)) / qty) * 100.0))
    gauge_color = PALETTE["positive"] if sold_pct >= 70 else PALETTE["warning"] if sold_pct >= 40 else PALETTE["critical"]

    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=round(sold_pct, 1),
            number={"suffix": "%", "font": {"size": 26, "color": PALETTE["text"], "family": "Inter, sans-serif"}},
            title={"text": "Expected Utilization Rate", "font": {"size": 12, "color": PALETTE["text_muted"]}},
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": PALETTE["border"], "tickfont": {"color": PALETTE["text_muted"]}},
                "bar": {"color": gauge_color},
                "bgcolor": PALETTE["surface_alt"],
                "borderwidth": 1,
                "bordercolor": PALETTE["border"],
                "steps": [
                    {"range": [0, 40], "color": "rgba(248, 113, 113, 0.12)"},
                    {"range": [40, 70], "color": "rgba(251, 191, 36, 0.12)"},
                    {"range": [70, 100], "color": "rgba(52, 211, 153, 0.12)"},
                ],
            },
        )
    )
    fig.update_layout(
        height=230,
        margin=dict(l=18, r=18, t=38, b=12),
        paper_bgcolor=PALETTE["card"],
        font=dict(family="Inter, sans-serif", color=PALETTE["text"]),
    )
    return fig


def build_whatif_comparison_chart(comparison_df: pd.DataFrame) -> go.Figure:
    """Dual-series spline & comparison profile for Original vs What-If Risk Score and Recovery."""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            name="Original Risk Score (₹)",
            x=comparison_df["Action"],
            y=comparison_df["Original Risk Score (₹)"],
            mode="lines+markers",
            line=dict(color=PALETTE["sky"], width=2.8, shape="spline", smoothing=0.9),
            marker=dict(size=9, color=PALETTE["sky"]),
            fill="tozeroy",
            fillcolor="rgba(56, 189, 248, 0.10)",
            hovertemplate="<b>%{x}</b><br>Original Risk Score: ₹%{y:,.2f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="What-If Risk Score (₹)",
            x=comparison_df["Action"],
            y=comparison_df["What-If Risk Score (₹)"],
            mode="lines+markers",
            line=dict(color=PALETTE["bright_teal"], width=3, shape="spline", smoothing=0.9),
            marker=dict(size=9, color=PALETTE["bright_teal"], line=dict(width=1.5, color=PALETTE["bg"])),
            fill="tonexty",
            fillcolor="rgba(52, 211, 153, 0.14)",
            hovertemplate="<b>%{x}</b><br>What-If Risk Score: ₹%{y:,.2f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="What-If Expected Recovery (₹)",
            x=comparison_df["Action"],
            y=comparison_df["What-If Expected Recovery (₹)" if "What-If Expected Recovery (₹)" in comparison_df.columns else "What-If Recovery (₹)"],
            mode="lines+markers",
            line=dict(color=PALETTE["gold"], width=2.2, dash="dot", shape="spline", smoothing=0.9),
            marker=dict(size=7, color=PALETTE["gold"], symbol="diamond"),
            hovertemplate="<b>%{x}</b><br>What-If Recovery: ₹%{y:,.2f}<extra></extra>",
        )
    )
    fig = _apply_plotly_theme(fig, "Original vs. What-If Risk & Recovery Profile (₹)", height=330)
    fig.update_yaxes(title_text="Score / Recovery (₹)")
    return fig


def build_notification_status_chart(status_counts: pd.Series) -> go.Figure:
    """Donut chart for Manager Notification Status Breakdown."""
    labels = list(status_counts.index)
    values = list(status_counts.values)
    colors = [STATUS_STYLES.get(status, {}).get("color", PALETTE["text_muted"]) for status in labels]
    total = int(sum(values))

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.62,
                marker=dict(colors=colors, line=dict(color=PALETTE["card"], width=2.5)),
                textinfo="label+value",
                textfont=dict(color=PALETTE["text"]),
                hovertemplate="<b>%{label}</b><br>Count: %{value} (%{percent})<extra></extra>",
            )
        ]
    )
    fig = _apply_plotly_theme(fig, "Manager Notification Status Breakdown", height=320)
    fig.update_layout(
        showlegend=True,
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="center", x=0.5),
        annotations=[
            dict(
                text=f"<b>{total}</b><br><span style='font-size:11px;color:#A8B8C7;'>Alerts</span>",
                x=0.5,
                y=0.5,
                font=dict(size=18, color=PALETTE["text"]),
                showarrow=False,
            )
        ],
    )
    return fig


def build_product_sales_history_chart(sales_df: pd.DataFrame, product: str, branch: str) -> go.Figure:
    """Spline area chart of daily sales history for a single product in a branch."""
    fig = go.Figure()
    title = f"Sales History — {product} ({branch})"

    if sales_df is None or sales_df.empty:
        return _apply_plotly_theme(fig, f"{title} (No Data)", height=330)

    df = sales_df.copy()
    df = df[
        (df["Branch"].astype(str) == str(branch))
        & (df["Product"].astype(str).str.strip().str.casefold() == str(product).strip().casefold())
    ].copy()
    df["Date_dt"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Units Sold"] = pd.to_numeric(df["Units Sold"], errors="coerce").fillna(0)
    df = df.dropna(subset=["Date_dt"])

    if df.empty:
        return _apply_plotly_theme(fig, f"{title} (No Data)", height=330)

    grouped = (
        df.groupby("Date_dt", as_index=False)["Units Sold"]
        .sum()
        .sort_values("Date_dt")
    )

    fig.add_trace(
        go.Scatter(
            name=str(product),
            x=grouped["Date_dt"].dt.strftime("%b %d"),
            y=grouped["Units Sold"],
            customdata=grouped["Date_dt"].dt.strftime("%Y-%m-%d"),
            mode="lines+markers",
            line=dict(color=PALETTE["bright_teal"], width=2.8, shape="spline", smoothing=1.1),
            marker=dict(size=8, color=PALETTE["bright_teal"], line=dict(width=1.5, color=PALETTE["card"])),
            fill="tozeroy",
            fillcolor="rgba(52, 211, 153, 0.18)",
            hovertemplate="<b>%{fullData.name}</b><br>Date: %{customdata}<br>Units Sold: %{y}<extra></extra>",
        )
    )

    fig = _apply_plotly_theme(fig, title, height=330)
    fig.update_layout(showlegend=False)
    fig.update_xaxes(title_text="Date")
    fig.update_yaxes(title_text="Units Sold", rangemode="tozero")
    return fig

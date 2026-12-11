"""Bespoke editorial, high-contrast, mobile-friendly, emoji-free CSS styles for IntraSocial."""

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&family=Space+Grotesk:wght@600;700&display=swap');

    :root {
        --bg-canvas: #f4f7f8;
        --bg-surface: #ffffff;
        --bg-subtle: #e6f0f2;
        --ink-primary: #0f172a;
        --ink-secondary: #334155;
        --ink-muted: #475569;
        --accent-slate: #0b2530;
        --accent-copper: #0d9488;
        --accent-copper-soft: #ccfbf1;
        --accent-coral: #ea580c;
        --border-hairline: #cbd5e1;
    }

    /* App canvas */
    .stApp {
        background-color: var(--bg-canvas);
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        color: var(--ink-primary);
    }

    .block-container {
        max-width: 920px;
        padding-top: 1.25rem;
        padding-bottom: 3.5rem;
        padding-left: 1.25rem;
        padding-right: 1.25rem;
    }

    /* Hide default Streamlit chrome */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header[data-testid="stHeader"] {
        background: transparent;
        height: 0.5rem;
    }
    [data-testid="stSidebar"] {
        display: none;
    }
    [data-testid="collapsedControl"] {
        display: none;
    }

    /* Explicit high-contrast overrides for all Streamlit native widgets */
    [data-testid="stWidgetLabel"] p,
    [data-testid="stWidgetLabel"] label,
    .stMarkdown p,
    .stCaption,
    [data-testid="stCaptionContainer"] p {
        color: var(--ink-primary) !important;
    }

    [data-testid="stWidgetLabel"] p {
        font-weight: 600 !important;
        font-size: 0.86rem !important;
    }

    [data-testid="stForm"] {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 12px;
        padding: 1.25rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }

    /* Inputs, textareas, and selectboxes */
    .stTextInput input,
    .stTextArea textarea {
        background-color: #faf9f6 !important;
        color: var(--ink-primary) !important;
        border: 1px solid var(--border-hairline) !important;
        border-radius: 8px !important;
    }
    .stTextInput input::placeholder,
    .stTextArea textarea::placeholder {
        color: #71717a !important;
        opacity: 1 !important;
    }
    .stTextInput input:focus,
    .stTextArea textarea:focus {
        border-color: var(--accent-copper) !important;
        box-shadow: 0 0 0 1px var(--accent-copper) !important;
    }
    [data-baseweb="select"] > div {
        background-color: #faf9f6 !important;
        color: var(--ink-primary) !important;
        border: 1px solid var(--border-hairline) !important;
        border-radius: 8px !important;
    }

    /* Tabs */
    [data-baseweb="tab-list"] {
        gap: 0.5rem;
        border-bottom: 1px solid var(--border-hairline);
    }
    [data-baseweb="tab"] {
        color: var(--ink-secondary) !important;
        font-weight: 600 !important;
        font-size: 0.92rem !important;
    }
    [aria-selected="true"][data-baseweb="tab"] {
        color: var(--accent-copper) !important;
    }

    /* Expanders */
    [data-testid="stExpander"] {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 10px;
    }
    [data-testid="stExpander"] summary p {
        color: var(--ink-primary) !important;
        font-weight: 600 !important;
    }

    /* Top architectural masthead */
    .masthead {
        background: linear-gradient(135deg, #0b2530 0%, #134e4a 100%);
        color: #f8fafc;
        border-radius: 12px;
        padding: 1.1rem 1.35rem;
        margin-bottom: 1rem;
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.75rem;
        border-bottom: 3px solid var(--accent-coral);
    }
    .masthead-brand {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.45rem;
        font-weight: 700;
        letter-spacing: -0.03em;
        margin: 0;
        color: #ffffff;
    }
    .masthead-sub {
        font-size: 0.78rem;
        color: #cbd5e1;
        margin: 0.15rem 0 0 0;
        letter-spacing: 0.02em;
        text-transform: uppercase;
    }
    .masthead-user {
        text-align: right;
        font-size: 0.82rem;
        color: #e2e8f0;
    }
    .status-pill {
        display: inline-block;
        background-color: rgba(13, 148, 136, 0.28);
        border: 1px solid #2dd4bf;
        color: #ccfbf1;
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.7rem;
        padding: 0.15rem 0.5rem;
        border-radius: 999px;
        margin-top: 0.2rem;
    }

    /* Network pulse metrics strip */
    .pulse-grid {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 0.65rem;
        margin-bottom: 1rem;
    }
    .pulse-card {
        background: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-radius: 10px;
        padding: 0.65rem 0.9rem;
    }
    .pulse-label {
        font-size: 0.7rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: var(--ink-muted);
        font-weight: 600;
    }
    .pulse-value {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.15rem;
        font-weight: 700;
        color: var(--ink-primary);
        margin-top: 0.1rem;
    }

    /* Editorial post & directory cards */
    .editorial-card {
        background-color: var(--bg-surface);
        border: 1px solid var(--border-hairline);
        border-left: 3px solid var(--accent-slate);
        border-radius: 10px;
        padding: 1.05rem 1.2rem;
        margin-bottom: 0.65rem;
        transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    .editorial-card:hover {
        border-left-color: var(--accent-copper);
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
    }
    .card-header-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.5rem;
        margin-bottom: 0.55rem;
    }
    .author-cluster {
        display: flex;
        align-items: center;
        gap: 0.6rem;
    }
    .monogram {
        width: 34px;
        height: 34px;
        border-radius: 8px;
        background-color: var(--accent-slate);
        color: #ffffff;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 0.82rem;
        font-weight: 700;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }
    .author-name {
        font-weight: 600;
        font-size: 0.9rem;
        color: var(--ink-primary);
        line-height: 1.2;
    }
    .author-dept {
        font-size: 0.75rem;
        color: var(--ink-muted);
    }
    .meta-right {
        display: flex;
        align-items: center;
        gap: 0.45rem;
    }
    .cat-tag {
        background-color: var(--bg-subtle);
        color: var(--ink-primary);
        border: 1px solid var(--border-hairline);
        border-radius: 6px;
        padding: 0.14rem 0.5rem;
        font-size: 0.7rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }
    .cat-tag-accent {
        background-color: var(--accent-copper-soft);
        color: #115e59;
        border-color: #5eead4;
    }
    .mono-time {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        color: var(--ink-muted);
    }
    .card-title {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.1rem;
        font-weight: 700;
        color: var(--ink-primary);
        margin: 0.15rem 0 0.4rem 0;
        letter-spacing: -0.01em;
    }
    .card-body {
        font-size: 0.93rem;
        color: #27272a;
        line-height: 1.55;
        white-space: pre-wrap;
        word-break: break-word;
    }

    /* E2EE banner & chat bubbles */
    .e2ee-strip {
        background-color: #0b2530;
        color: #e2e8f0;
        border-left: 4px solid #0d9488;
        border-radius: 8px;
        padding: 0.7rem 0.95rem;
        font-size: 0.8rem;
        margin-bottom: 1rem;
    }
    .msg-row {
        display: flex;
        flex-direction: column;
        margin-bottom: 0.55rem;
    }
    .msg-bubble {
        border-radius: 10px;
        padding: 0.7rem 0.95rem;
        max-width: 82%;
        word-break: break-word;
        font-size: 0.92rem;
        line-height: 1.45;
    }
    .msg-mine {
        background-color: #0f172a;
        color: #f8fafc;
        margin-left: auto;
        border-bottom-right-radius: 2px;
    }
    .msg-peer {
        background-color: #ffffff;
        border: 1px solid var(--border-hairline);
        color: var(--ink-primary);
        margin-right: auto;
        border-bottom-left-radius: 2px;
    }
    .msg-sender {
        font-size: 0.72rem;
        font-weight: 600;
        opacity: 0.78;
        margin-bottom: 0.2rem;
    }
    .msg-time {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.68rem;
        opacity: 0.65;
        margin-top: 0.3rem;
    }

    /* Buttons */
    .stButton > button {
        border-radius: 8px;
        border: 1px solid var(--border-hairline);
        background-color: var(--bg-surface);
        color: var(--ink-primary);
        font-weight: 600;
        font-size: 0.84rem;
        transition: all 0.15s ease;
    }
    .stButton > button:hover {
        border-color: var(--accent-slate);
        background-color: var(--bg-subtle);
        color: var(--ink-primary);
    }
    button[kind="primary"] {
        background-color: var(--accent-copper) !important;
        border-color: var(--accent-copper) !important;
        color: #ffffff !important;
    }
    [data-testid="stFormSubmitButton"] button {
        background-color: var(--accent-slate) !important;
        border-color: var(--accent-slate) !important;
        color: #ffffff !important;
        font-weight: 600 !important;
        border-radius: 8px !important;
    }
    [data-testid="stFormSubmitButton"] button:hover {
        background-color: var(--accent-copper) !important;
        border-color: var(--accent-copper) !important;
    }

    /* Mobile responsiveness */
    @media (max-width: 640px) {
        .block-container {
            padding-top: 0.65rem;
            padding-left: 0.65rem;
            padding-right: 0.65rem;
        }
        .masthead {
            padding: 0.9rem 1rem;
        }
        .masthead-user {
            text-align: left;
        }
        .pulse-grid {
            grid-template-columns: 1fr;
        }
        .editorial-card {
            padding: 0.85rem 0.95rem;
        }
        .msg-bubble {
            max-width: 94%;
        }
        .stButton > button {
            width: 100%;
            min-height: 2.5rem;
        }
    }
</style>
"""

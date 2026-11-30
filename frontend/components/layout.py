"""Shared visual styling for the TechZone Streamlit pages."""

import streamlit as st


def apply_layout() -> None:
    """Apply spacing and surface treatments to the native Streamlit UI."""
    st.html("""
    <style>
    [data-testid="stMainBlockContainer"] {
        padding-top: clamp(3.25rem, 6vw, 5rem);
    }
    [data-testid="stSidebarNavLink"] {
        border-radius: .55rem;
    }
    [data-testid="stSidebarNavLink"][aria-current="page"] {
        background: color-mix(in srgb, #4C9C86 22%, transparent);
        color: inherit;
        font-weight: 650;
    }
    .tz-hero {
        border: 1px solid color-mix(in srgb, currentColor 16%, transparent);
        border-radius: 1.25rem;
        padding: clamp(1.5rem, 4vw, 3.5rem);
        background: linear-gradient(115deg, transparent 30%, color-mix(in srgb, #4C9C86 16%, transparent));
    }
    .tz-hero h1, .tz-chat-heading h1 {
        padding: 0;
        margin: 0 0 .5rem;
        color: inherit;
        letter-spacing: -.045em;
        line-height: 1.08;
    }
    .tz-hero h1 { font-size: clamp(2.5rem, 7vw, 4.5rem); }
    .tz-hero p, .tz-chat-heading p {
        max-width: 35rem;
        margin: 0;
        color: inherit;
        opacity: .82;
    }
    .tz-chat-heading {
        padding: 1.15rem 0 1.25rem;
        border-bottom: 1px solid color-mix(in srgb, currentColor 16%, transparent);
    }
    .tz-chat-heading h1 { font-size: clamp(1.95rem, 5vw, 3rem); }
    .tz-attachment {
        display: inline-flex;
        gap: .4rem;
        align-items: center;
        margin: .125rem .375rem .125rem 0;
        max-width: 100%;
        overflow-wrap: anywhere;
        padding: .25rem .65rem;
        background: color-mix(in srgb, #4C9C86 17%, transparent);
        border: 1px solid color-mix(in srgb, currentColor 16%, transparent);
        border-radius: .55rem;
        color: inherit;
        font-size: .84rem;
    }
    .tz-attachment-label { font-weight: 650; }
    [data-testid="stChatMessage"], [data-testid="stMetric"] {
        border: 1px solid color-mix(in srgb, currentColor 16%, transparent);
        border-radius: .85rem;
        padding: .9rem 1rem;
        background: color-mix(in srgb, currentColor 4%, transparent);
    }
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        background: color-mix(in srgb, #4C9C86 14%, transparent);
    }
    [data-testid="stChatInput"] {
        border-radius: .85rem;
    }
    [data-testid="stBottom"]:not(:has([data-testid="stChatInput"])) {
        display: none;
    }
    </style>
    """)

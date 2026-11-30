"""Streamlit entry point for the TechZone management and support app."""

import streamlit as st

from api_client import ApiClientError, check_health
from components.layout import apply_layout

st.set_page_config(
    page_title="TechZone",
    page_icon=":material/storefront:",
    layout="wide",
)


def home() -> None:
    """Show the main workflows and their connection status."""
    st.html("""
        <div class="tz-hero">
            <h1>TechZone</h1>
            <p>Quản lý cửa hàng và hỗ trợ khách hàng qua một giao diện.</p>
        </div>
    """)

    operations, support = st.columns(2)
    with operations.container(border=True):
        st.subheader("Vận hành")
        for page in operations_pages:
            st.page_link(page, width="stretch")
    with support.container(border=True):
        st.subheader("Hỗ trợ")
        for page in support_pages:
            st.page_link(page, width="stretch")

    try:
        if check_health().get("status") == "ok":
            st.caption("● Đã kết nối máy chủ TechZone")
    except ApiClientError as exc:
        st.error(str(exc))


operations_pages = [
    st.Page("pages/1_Dashboard.py", title="Dashboard", icon=":material/space_dashboard:", url_path="Dashboard"),
    st.Page("pages/2_San_pham.py", title="Sản phẩm", icon=":material/devices:", url_path="San_pham"),
    st.Page("pages/3_Don_hang.py", title="Đơn hàng", icon=":material/shopping_bag:", url_path="Don_hang"),
]
support_pages = [
    st.Page("pages/5_Tro_ly_AI.py", title="Trợ lý AI", icon=":material/chat:", url_path="Tro_ly_AI"),
    st.Page("pages/4_Tai_lieu.py", title="Tài liệu", icon=":material/folder_open:", url_path="Tai_lieu"),
    st.Page("pages/6_Ticket.py", title="Ticket hỗ trợ", icon=":material/support_agent:", url_path="Ticket"),
]

navigation = st.navigation({
    "TechZone": [st.Page(home, title="Trang chủ", icon=":material/home:", default=True)],
    "Vận hành": operations_pages,
    "Hỗ trợ": support_pages,
})
apply_layout()
page_path = navigation.url_path or "home"
if page_path != "Tro_ly_AI":
    st.bottom.empty()
if page_path == "home":
    st.sidebar.empty()
with st.container(key=f"techzone-page-{page_path}"):
    navigation.run()

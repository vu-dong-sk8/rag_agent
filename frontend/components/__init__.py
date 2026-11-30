"""Shared Streamlit controls."""

import streamlit as st

CATEGORY_LABELS = {
    "phone": "Điện thoại", "laptop": "Laptop",
}
STATUS_LABELS = {
    "cho_xac_nhan": "Chờ xác nhận", "dang_giao": "Đang giao", "da_giao": "Đã giao",
    "da_huy": "Đã hủy", "hoan_tra": "Hoàn trả",
}
DOCUMENT_CATEGORIES = {
    "doi_tra": "Đổi trả", "bao_hanh": "Bảo hành", "tra_gop": "Trả góp", "van_chuyen": "Vận chuyển",
    "khuyen_mai": "Khuyến mãi", "thanh_toan": "Thanh toán", "bao_mat": "Bảo mật", "faq": "Hỏi đáp",
}


def staff_token() -> str:
    """Reuse the access code across staff pages in this browser session."""
    with st.sidebar.container(key="techzone-staff-controls"):
        with st.expander("Quyền nhân viên"):
            token = st.text_input(
                "Mã truy cập API", value=st.session_state.get("staff_api_token", ""),
                type="password", help="Điền mã khi máy chủ yêu cầu xác thực.",
            )
    st.session_state["staff_api_token"] = token
    return token


def pagination(resource: str, listing: dict) -> None:
    """Render previous and next controls for a paginated response."""
    state_key = f"{resource}_page"
    page = st.session_state.get(state_key, 1)
    first, second, caption = st.columns([1, 1, 4])
    if first.button("Trang trước", key=f"{resource}_prev", disabled=not listing["previous"]):
        st.session_state[state_key] = page - 1
        st.rerun()
    if second.button("Trang sau", key=f"{resource}_next", disabled=not listing["next"]):
        st.session_state[state_key] = page + 1
        st.rerun()
    caption.caption(f"Trang {page} · {listing['count']} kết quả")


def show_notice(resource: str) -> None:
    notice = st.session_state.pop(f"{resource}_notice", None)
    if notice:
        st.success(notice)


def refresh_after_mutation(resource: str, message: str) -> None:
    st.session_state[f"{resource}_notice"] = message
    st.session_state[f"{resource}_page"] = 1
    st.cache_data.clear()
    st.rerun()

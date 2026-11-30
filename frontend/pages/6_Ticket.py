"""Staff queue for issues that need human assistance."""

import streamlit as st

from api_client import ApiClientError, delete_record, list_records, save_record
from components import pagination, refresh_after_mutation, show_notice, staff_token

RESOURCE = "tickets"
STATUSES = {"open": "Mở", "in_progress": "Đang xử lý", "closed": "Đã đóng"}
PRIORITIES = {"low": "Thấp", "normal": "Bình thường", "high": "Cao"}

st.set_page_config(page_title="Ticket TechZone", page_icon="🎫", layout="wide")
st.title("Ticket hỗ trợ")
token = staff_token()
show_notice(RESOURCE)


def reset_page() -> None:
    st.session_state["tickets_page"] = 1


first, second, third, fourth = st.columns(4)
search = first.text_input("Tìm tóm tắt hoặc lý do", on_change=reset_page)
status = second.selectbox(
    "Trạng thái", ["", *STATUSES], format_func=lambda value: STATUSES.get(value, "Tất cả"), on_change=reset_page,
)
priority = third.selectbox(
    "Độ ưu tiên", ["", *PRIORITIES], format_func=lambda value: PRIORITIES.get(value, "Tất cả"), on_change=reset_page,
)
order_options = {"-created_at": "Mới nhất", "created_at": "Cũ nhất", "status": "Theo trạng thái"}
ordering = fourth.selectbox("Sắp xếp", order_options, format_func=order_options.get, on_change=reset_page)

try:
    listing = list_records(
        RESOURCE, token=token, search=search, status=status, priority=priority,
        ordering=ordering, page=st.session_state.get("tickets_page", 1),
    )
except ApiClientError as exc:
    st.error(str(exc))
    st.stop()

rows = listing["results"]
if rows:
    st.dataframe(
        [
            {"Mã": item["id"], "Nội dung": item["summary"], "Lý do": item["reason"],
             "Trạng thái": STATUSES[item["status"]], "Ưu tiên": PRIORITIES[item["priority"]],
             "Ngày tạo": item["created_at"], "Hội thoại": item["conversation"]}
            for item in rows
        ], width="stretch", hide_index=True,
    )
else:
    st.info("Không có ticket khớp bộ lọc.")
pagination(RESOURCE, listing)

by_id = {row["id"]: row for row in rows}
selected = st.selectbox(
    "Thêm hoặc chọn ticket để sửa", [None, *by_id],
    format_func=lambda value: "Thêm ticket" if value is None else f"#{value} · {by_id[value]['summary']}",
)
current = by_id.get(selected, {})

with st.form(f"ticket_{selected}"):
    summary = st.text_input("Tóm tắt yêu cầu", value=current.get("summary", ""), max_chars=255)
    reason = st.text_area("Lý do cần xử lý", value=current.get("reason", ""), max_chars=255)
    left, right = st.columns(2)
    new_status = left.selectbox(
        "Trạng thái ticket", STATUSES, index=list(STATUSES).index(current.get("status", "open")), format_func=STATUSES.get,
    )
    new_priority = right.selectbox(
        "Mức ưu tiên", PRIORITIES, index=list(PRIORITIES).index(current.get("priority", "normal")), format_func=PRIORITIES.get,
    )
    saved = st.form_submit_button("Lưu ticket", type="primary")

if saved:
    try:
        save_record(RESOURCE, {"summary": summary, "reason": reason, "status": new_status, "priority": new_priority}, selected, token)
        refresh_after_mutation(RESOURCE, "Đã lưu ticket.")
    except ApiClientError as exc:
        st.error(str(exc))

if selected is not None:
    confirm = st.checkbox("Xác nhận xóa ticket này", key=f"confirm_ticket_{selected}")
    if st.button("Xóa ticket", disabled=not confirm, key=f"delete_ticket_{selected}"):
        try:
            delete_record(RESOURCE, selected, token)
            refresh_after_mutation(RESOURCE, "Đã xóa ticket.")
        except ApiClientError as exc:
            st.error(str(exc))

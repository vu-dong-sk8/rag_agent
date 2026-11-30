"""Create, edit and filter orders with multiple line items."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from api_client import ApiClientError, all_records, delete_record, list_records, save_record
from components import STATUS_LABELS, pagination, refresh_after_mutation, show_notice, staff_token

RESOURCE = "orders"
st.set_page_config(page_title="Đơn hàng TechZone", page_icon="📦", layout="wide")
st.title("Đơn hàng")
token = staff_token()
show_notice(RESOURCE)


def reset_page() -> None:
    st.session_state["orders_page"] = 1


@st.cache_data(ttl=30, show_spinner=False)
def catalog_options(access_code: str) -> dict:
    return {row["id"]: row for row in all_records("products", token=access_code, ordering="name")}


left, mid, right = st.columns(3)
search = left.text_input("Tìm mã đơn, tên khách hoặc số điện thoại", on_change=reset_page)
status = mid.selectbox(
    "Lọc theo trạng thái", ["", *STATUS_LABELS], format_func=lambda value: STATUS_LABELS.get(value, "Tất cả"),
    on_change=reset_page,
)
order_options = {"-order_date": "Ngày đặt mới nhất", "order_date": "Ngày đặt cũ nhất", "-total_amount": "Giá trị cao nhất"}
ordering = right.selectbox("Sắp xếp", order_options, format_func=order_options.get, on_change=reset_page)

try:
    listing = list_records(
        RESOURCE, token=token, search=search, status=status, ordering=ordering, page=st.session_state.get("orders_page", 1),
    )
    catalog = catalog_options(token)
except ApiClientError as exc:
    st.error(str(exc))
    st.stop()

rows = listing["results"]
if rows:
    st.dataframe(
        [
            {"Mã": item["order_code"], "Khách hàng": item["customer_name"], "Điện thoại": item["customer_phone"],
             "Trạng thái": STATUS_LABELS[item["status"]], "Ngày đặt": item["order_date"],
             "Ngày giao": item["delivered_date"], "Tổng tiền (₫)": item["total_amount"]}
            for item in rows
        ],
        width="stretch", hide_index=True,
    )
else:
    st.info("Không có đơn hàng khớp bộ lọc.")
pagination(RESOURCE, listing)
by_id = {row["id"]: row for row in rows}
selected = st.selectbox(
    "Thêm hoặc chọn đơn để sửa", [None, *by_id],
    format_func=lambda value: "Thêm đơn hàng" if value is None else by_id[value]["order_code"],
)
current = by_id.get(selected, {})
today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
products = {f"#{code} · {item['name']}": code for code, item in catalog.items()}
product_names = {code: label for label, code in products.items()}
item_rows = [
    {"product": product_names[entry["product"]], "quantity": entry["quantity"], "unit_price": entry["unit_price"]}
    for entry in current.get("items", [])
] or [{"product": None, "quantity": 1, "unit_price": None}]

with st.form(f"order_{selected}"):
    left, right = st.columns(2)
    code = left.text_input("Mã đơn", current.get("order_code", ""), max_chars=32)
    customer = right.text_input("Tên khách", current.get("customer_name", ""), max_chars=120)
    phone = left.text_input("Số điện thoại", current.get("customer_phone", ""), max_chars=20)
    new_status = right.selectbox(
        "Trạng thái", STATUS_LABELS, index=list(STATUS_LABELS).index(current.get("status", "cho_xac_nhan")),
        format_func=STATUS_LABELS.get,
    )
    ordered = left.date_input("Ngày đặt", date.fromisoformat(current["order_date"]) if current else today, max_value=today)
    delivered = right.date_input(
        "Ngày giao", date.fromisoformat(current["delivered_date"]) if current.get("delivered_date") else None,
        max_value=today,
    )
    st.markdown("**Sản phẩm trong đơn**")
    edited = st.data_editor(
        pd.DataFrame(item_rows).astype({"product": "string", "quantity": "Int64", "unit_price": "Int64"}),
        width="stretch", hide_index=True, num_rows="dynamic",
        column_config={
            "product": st.column_config.SelectboxColumn("Sản phẩm", options=list(products)),
            "quantity": st.column_config.NumberColumn("Số lượng", min_value=1, step=1, default=1),
            "unit_price": st.column_config.NumberColumn("Đơn giá (₫)", min_value=1, step=1000),
        },
    )
    st.caption("Để trống đơn giá của dòng thêm mới nếu muốn dùng giá hiện tại của sản phẩm.")
    saved = st.form_submit_button("Lưu đơn hàng", type="primary", disabled=not catalog)

if saved:
    try:
        items = []
        for row in edited.itertuples(index=False):
            if pd.isna(row.product):
                continue
            product = products[row.product]
            items.append({
                "product": product, "quantity": int(row.quantity) if pd.notna(row.quantity) else 1,
                "unit_price": int(row.unit_price) if pd.notna(row.unit_price) else catalog[product]["price"],
            })
        save_record(RESOURCE, {
            "order_code": code, "customer_name": customer, "customer_phone": phone,
            "status": new_status, "order_date": ordered.isoformat(),
            "delivered_date": delivered.isoformat() if delivered else None, "items": items,
        }, selected, token)
        refresh_after_mutation(RESOURCE, "Đã lưu đơn hàng.")
    except ApiClientError as exc:
        st.error(str(exc))

if selected is not None:
    confirm = st.checkbox("Xác nhận xóa đơn này", key=f"confirm_order_{selected}")
    if st.button("Xóa đơn", disabled=not confirm, key=f"delete_order_{selected}"):
        try:
            delete_record(RESOURCE, selected, token)
            refresh_after_mutation(RESOURCE, "Đã xóa đơn hàng.")
        except ApiClientError as exc:
            st.error(str(exc))

"""Browse and maintain the TechZone product catalog."""

from datetime import date

import streamlit as st

from api_client import ApiClientError, delete_record, list_records, save_record
from components import CATEGORY_LABELS, pagination, refresh_after_mutation, show_notice, staff_token

RESOURCE = "products"
st.set_page_config(page_title="Sản phẩm TechZone", page_icon="📱", layout="wide")
st.title("Sản phẩm")
token = staff_token()
show_notice(RESOURCE)


def reset_page() -> None:
    st.session_state["products_page"] = 1


first, second, third = st.columns(3)
search = first.text_input("Tìm tên, hãng hoặc mã ngoài", on_change=reset_page)
brand = second.text_input("Lọc theo hãng", on_change=reset_page)
category = third.selectbox(
    "Danh mục", ["", *CATEGORY_LABELS], format_func=lambda value: CATEGORY_LABELS.get(value, "Tất cả"), on_change=reset_page,
)
first, second, third = st.columns(3)
min_price = first.number_input("Giá tối thiểu (₫)", min_value=0, value=None, step=100_000, on_change=reset_page)
max_price = second.number_input("Giá tối đa (₫)", min_value=0, value=None, step=100_000, on_change=reset_page)
ordering_labels = {"id": "Mã tăng dần", "price": "Giá thấp đến cao", "-price": "Giá cao đến thấp", "name": "Tên A–Z"}
ordering = third.selectbox("Sắp xếp", ordering_labels, format_func=ordering_labels.get, on_change=reset_page)

try:
    listing = list_records(
        RESOURCE, token=token, search=search, brand=brand, category=category, min_price=min_price,
        max_price=max_price, ordering=ordering, page=st.session_state.get("products_page", 1),
    )
except ApiClientError as exc:
    st.error(str(exc))
    st.stop()

rows = listing["results"]
if rows:
    st.dataframe(
        [
            {"ID": item["id"], "Tên": item["name"], "Hãng": item["brand"], "Danh mục": CATEGORY_LABELS[item["category"]],
             "Giá (₫)": item["price"], "RAM (GB)": item["ram_gb"], "Lưu trữ (GB)": item["rom_gb"], "Tồn": item["stock"]}
            for item in rows
        ],
        width="stretch", hide_index=True,
    )
else:
    st.info("Không có sản phẩm khớp bộ lọc.")
pagination(RESOURCE, listing)
row_by_id = {row["id"]: row for row in rows}
selected = st.selectbox(
    "Thêm hoặc chọn sản phẩm để sửa", [None, *row_by_id],
    format_func=lambda value: "Thêm sản phẩm" if value is None else f"#{value} · {row_by_id[value]['name']}",
)
current = row_by_id.get(selected, {})

with st.form(f"product_{selected}"):
    left, right = st.columns(2)
    name = left.text_input("Tên sản phẩm", value=current.get("name", ""), max_chars=255)
    item_brand = right.text_input("Hãng sản xuất", value=current.get("brand", ""), max_chars=80)
    item_category = left.selectbox(
        "Loại", CATEGORY_LABELS, index=list(CATEGORY_LABELS).index(current.get("category", "phone")),
        format_func=CATEGORY_LABELS.get,
    )
    price = right.number_input("Giá bán (₫)", min_value=1, max_value=10**12, value=current.get("price", 1), step=100_000)
    ram = left.number_input("RAM (GB)", min_value=0, value=current.get("ram_gb"), step=1)
    rom = right.number_input("Lưu trữ (GB)", min_value=0, value=current.get("rom_gb"), step=1)
    screen = left.number_input(
        "Màn hình (inch)", min_value=3.0, max_value=30.0, step=0.1,
        value=float(current["screen_size"]) if current.get("screen_size") else None,
    )
    stock = right.number_input("Tồn kho", min_value=0, value=current.get("stock", 0), step=1)
    url = left.text_input("Liên kết sản phẩm", value=current.get("url", ""), max_chars=500)
    source = right.text_input("Nguồn", value=current.get("source", ""), max_chars=120)
    external = left.text_input("Mã ngoài", value=current.get("external_id", ""), max_chars=80)
    scraped = right.date_input(
        "Ngày thu thập", value=date.fromisoformat(current["scraped_at"]) if current.get("scraped_at") else None,
    )
    saved = st.form_submit_button("Lưu sản phẩm", type="primary")

if saved:
    try:
        save_record(RESOURCE, {
            "name": name, "brand": item_brand, "category": item_category, "price": price,
            "ram_gb": ram, "rom_gb": rom, "screen_size": f"{screen:.2f}" if screen is not None else None,
            "stock": stock, "url": url, "source": source, "external_id": external,
            "scraped_at": scraped.isoformat() if scraped else None,
        }, selected, token)
        refresh_after_mutation(RESOURCE, "Đã lưu sản phẩm.")
    except ApiClientError as exc:
        st.error(str(exc))

if selected is not None:
    confirm = st.checkbox("Xác nhận xóa sản phẩm này", key=f"confirm_product_{selected}")
    if st.button("Xóa sản phẩm", disabled=not confirm, key=f"delete_product_{selected}"):
        try:
            delete_record(RESOURCE, selected, token)
            refresh_after_mutation(RESOURCE, "Đã xóa sản phẩm.")
        except ApiClientError as exc:
            st.error(str(exc))

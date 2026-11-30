"""Upload policy versions and manage semantic indexing."""

from datetime import date
from pathlib import PurePosixPath

import streamlit as st

from api_client import ApiClientError, list_records, reindex_documents, upload_document
from components import DOCUMENT_CATEGORIES, pagination, refresh_after_mutation, show_notice, staff_token

RESOURCE = "documents"
st.set_page_config(page_title="Tài liệu TechZone", page_icon="📚", layout="wide")
st.title("Tài liệu chính sách")
token = staff_token()
show_notice(RESOURCE)

try:
    listing = list_records(RESOURCE, token=token, page=st.session_state.get("documents_page", 1))
except ApiClientError as exc:
    st.error(str(exc))
    st.stop()

if listing["results"]:
    st.dataframe(
        [
            {"Tiêu đề": item["title"], "Nhóm": DOCUMENT_CATEGORIES[item["category"]],
             "Phiên bản": item["version"], "Hiệu lực": item["effective_date"],
             "Tệp": PurePosixPath(item["file"]).name, "Nguồn": item["source"],
             "FAISS": "Đã lập chỉ mục" if item["is_indexed"] else "Chưa lập chỉ mục"}
            for item in listing["results"]
        ],
        width="stretch", hide_index=True, column_config={"Nguồn": st.column_config.LinkColumn("Nguồn")},
    )
else:
    st.info("Chưa có tài liệu.")
pagination(RESOURCE, listing)

if st.button("Xây lại index", type="primary"):
    try:
        with st.spinner("Đang đọc tài liệu và tạo chỉ mục FAISS…"):
            result = reindex_documents(token)
        refresh_after_mutation(RESOURCE, f"Đã tạo chỉ mục gồm {result['chunks']} đoạn.")
    except ApiClientError as exc:
        st.error(str(exc))

with st.form("upload_policy", clear_on_submit=True):
    st.subheader("Tải tài liệu lên")
    left, right = st.columns(2)
    title = left.text_input("Tiêu đề", max_chars=200)
    category = right.selectbox("Chủ đề", DOCUMENT_CATEGORIES, format_func=DOCUMENT_CATEGORIES.get)
    version = left.text_input("Phiên bản", value="1.0", max_chars=32)
    effective = right.date_input("Ngày hiệu lực", value=date.today())
    source = st.text_input("URL nguồn tham khảo", max_chars=500)
    uploaded = st.file_uploader("Tệp PDF hoặc DOCX, tối đa 10 MB", type=["pdf", "docx"])
    submitted = st.form_submit_button("Tải lên")

if submitted:
    if uploaded is None:
        st.error("Hãy chọn một tài liệu PDF hoặc DOCX.")
    else:
        try:
            upload_document({
                "title": title, "category": category, "version": version,
                "effective_date": effective.isoformat(), "source": source,
            }, uploaded, token)
            refresh_after_mutation(RESOURCE, "Đã tải lên tài liệu. Bấm Xây lại index để đưa vào truy xuất.")
        except ApiClientError as exc:
            st.error(str(exc))

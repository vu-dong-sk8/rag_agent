"""Overview of the catalog, fulfillment and assistant performance."""

from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from api_client import ApiClientError, get_metric
from components import CATEGORY_LABELS, STATUS_LABELS, staff_token
from components.charts import bar_chart, order_trend

st.set_page_config(page_title="Dashboard TechZone", page_icon="📊", layout="wide")
st.title("Dashboard TechZone")
token = staff_token()


@st.cache_data(ttl=30, show_spinner=False)
def dashboard_metrics(access_code: str, options: dict) -> dict:
    metrics = (
        "overview", "price-by-brand", "price-distribution", "products-by-category", "orders-by-status",
        "orders-over-time", "agent-stats", "top-questions",
    )
    with ThreadPoolExecutor(max_workers=3) as executor:
        requests = {metric: executor.submit(get_metric, metric, access_code, **options) for metric in metrics}
        return {metric: request.result() for metric, request in requests.items()}


filters_left, filters_mid, filters_right = st.columns(3)
brand = filters_left.text_input("Hãng", placeholder="Ví dụ Apple")
category = filters_mid.selectbox(
    "Loại sản phẩm", ["", *CATEGORY_LABELS], format_func=lambda value: CATEGORY_LABELS.get(value, "Tất cả")
)
status = filters_right.selectbox(
    "Trạng thái đơn", ["", *STATUS_LABELS], format_func=lambda value: STATUS_LABELS.get(value, "Tất cả")
)
period = st.date_input("Khoảng ngày của đơn và chat", value=())
options = {"brand": brand.strip(), "category": category, "status": status}
if len(period) == 2:
    options.update(date_from=period[0].isoformat(), date_to=period[1].isoformat())
elif len(period) == 1:
    options["date_from"] = period[0].isoformat()

try:
    with st.spinner("Đang tải số liệu…"):
        metrics = dashboard_metrics(token, options)
except ApiClientError as exc:
    st.error(str(exc))
    st.stop()

overview = metrics["overview"]
cards = st.columns(4)
cards[0].metric("Sản phẩm", overview["product_count"])
cards[1].metric("Giá trung bình", f"{overview['average_price']:,} ₫".replace(",", "."))
cards[2].metric("Đơn hàng", overview["order_count"])
cards[3].metric("Tỷ lệ chuyển người", f"{overview['escalation_rate']:.1%}")


def show_chart(title: str, rows: list[dict], build) -> None:
    st.subheader(title)
    if rows and any(row.get("count", 0) for row in rows):
        st.plotly_chart(build(rows), width="stretch")
    else:
        st.caption("Chưa có dữ liệu phù hợp với bộ lọc.")


catalog, orders, agent = st.tabs(["Sản phẩm", "Đơn hàng", "Trợ lý AI"])
with catalog:
    left, right = st.columns(2)
    with left:
        show_chart("Giá trung bình theo hãng", metrics["price-by-brand"][:12], lambda rows: bar_chart(rows, "brand", "average_price", "VND", horizontal=True))
    with right:
        show_chart("Phân bố nhóm giá", metrics["price-distribution"], lambda rows: bar_chart(rows, "band", "count", "Sản phẩm"))
    by_category = metrics["products-by-category"]
    for item in by_category:
        item["category"] = CATEGORY_LABELS.get(item["category"], item["category"])
    show_chart("Sản phẩm theo danh mục", by_category, lambda rows: bar_chart(rows, "category", "count", "Sản phẩm"))

with orders:
    left, right = st.columns(2)
    with left:
        by_status = metrics["orders-by-status"]
        for item in by_status:
            item["status"] = STATUS_LABELS.get(item["status"], item["status"])
        show_chart("Đơn theo trạng thái", by_status, lambda rows: bar_chart(rows, "status", "count", "Đơn"))
    with right:
        show_chart("Đơn theo ngày", metrics["orders-over-time"], order_trend)

with agent:
    assistant = metrics["agent-stats"]
    cards = st.columns(4)
    cards[0].metric("Lượt trả lời", assistant["turns"])
    cards[1].metric("Bước trung bình", f"{assistant['average_steps']:.2f}")
    cards[2].metric("Độ trễ trung bình", f"{assistant['average_latency_ms']} ms")
    cards[3].metric("Tool dùng nhiều nhất", assistant["most_used_tool"] or "—")
    show_chart("Số lượt gọi tool", assistant["tools"], lambda rows: bar_chart(rows, "tool_name", "count", "Lượt", horizontal=True))
    st.subheader("Câu hỏi thường gặp")
    top_questions = metrics["top-questions"]
    if top_questions:
        st.dataframe(top_questions, hide_index=True, width="stretch", column_config={"question": "Câu hỏi", "count": "Số lượt"})
    else:
        st.caption("Chưa có lượt chat phù hợp với bộ lọc.")

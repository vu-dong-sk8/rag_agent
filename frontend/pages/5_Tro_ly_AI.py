"""Customer support chat with files, photos, voice and grounded citations."""

from concurrent.futures import ThreadPoolExecutor, wait
from html import escape
from pathlib import Path
from uuid import uuid4

import streamlit as st
from streamlit.typing import UploadedFile

from api_client import ApiClientError, send_chat, stop_chat

IMAGE_TYPES = {"png", "jpg", "jpeg", "webp"}
AUDIO_TYPES = {"wav", "mp3", "m4a", "ogg", "webm", "flac"}
FILE_TYPES = sorted(IMAGE_TYPES | AUDIO_TYPES | {"pdf", "docx", "txt", "csv", "md"})
ASSISTANT_AVATAR = ":material/auto_awesome:"
STARTERS = (
    ("Đổi trả", "Chính sách đổi trả của TechZone áp dụng như thế nào?"),
    ("Tra đơn hàng", "Cần thông tin gì để tra cứu đơn hàng?"),
    ("Bảo mật", "Chính sách bảo mật của TechZone như thế nào?"),
)

st.set_page_config(page_title="Trợ lý AI TechZone", page_icon=":material/chat:", layout="centered")
st.html("""
    <style>
    .tz-thinking {
        display: inline-flex;
        align-items: center;
        gap: .7rem;
        min-height: 1.6rem;
        color: inherit;
        font-size: .9rem;
    }
    .tz-thinking-dots {
        display: inline-flex;
        gap: .22rem;
        color: color-mix(in srgb, #4C9C86 70%, currentColor);
    }
    .tz-thinking-dots span {
        width: .34rem;
        height: .34rem;
        border-radius: 50%;
        background: currentColor;
        animation: tz-thinking-pulse 1.4s ease-in-out infinite;
    }
    .tz-thinking-dots span:nth-child(2) { animation-delay: .16s; }
    .tz-thinking-dots span:nth-child(3) { animation-delay: .32s; }
    @keyframes tz-thinking-pulse {
        0%, 60%, 100% { opacity: .4; transform: translateY(0); }
        30% { opacity: 1; transform: translateY(-.2rem); }
    }
    @media (prefers-reduced-motion: reduce) {
        .tz-thinking-dots span { animation: none; opacity: .75; }
    }
    /* Native Stop may end the run before Python can replace the placeholder. */
    [data-testid="stApp"][data-test-script-state]:not([data-test-script-state="running"])
        [data-testid="stChatMessage"]:has(.tz-thinking),
    [data-testid="stChatMessage"]:has([data-stale="true"] .tz-thinking) {
        display: none;
    }
    [data-testid="stSidebar"] .st-key-techzone-show-tools[data-stale="true"],
    [data-testid="stSidebar"]:has(.st-key-techzone-show-tools[data-stale="false"])
        [data-testid="stElementContainer"][data-stale="true"]:has([data-testid="stCheckbox"]),
    [data-testid="stElementContainer"][data-stale="true"]:has([data-testid="stException"]) {
        display: none;
    }
    </style>
    <div class="tz-chat-heading">
        <h1>Trợ lý AI TechZone</h1>
        <p>Hỏi về chính sách, tra đơn hàng hoặc gửi nội dung cần hỗ trợ.</p>
    </div>
""")


def new_conversation() -> None:
    st.session_state["techzone_chat_session"] = str(uuid4())
    st.session_state["techzone_chat_messages"] = []


if "techzone_chat_session" not in st.session_state:
    new_conversation()

with st.sidebar.container(key="techzone-chat-controls"):
    st.button("Cuộc trò chuyện mới", icon=":material/add:", on_click=new_conversation)
    show_tools = st.checkbox("Hiện các tool đã gọi", key="techzone-show-tools")
messages = st.session_state["techzone_chat_messages"]


def show_message(message: dict) -> None:
    role = message["role"]
    with st.chat_message(role, avatar=ASSISTANT_AVATAR if role == "assistant" else None):
        content = message.get("content", "")
        if role == "user" and content:
            st.text(content)
        if role == "assistant":
            st.markdown(content.partition("\n\n(Nguồn:")[0])

        attachments = message.get("attachments", [])
        if attachments:
            st.html("".join(
                f'<span class="tz-attachment"><span class="tz-attachment-label">{escape(kind)}</span>'
                f'{escape(name)}</span>'
                for kind, name in attachments
            ))
        if transcript := message.get("transcript"):
            st.caption("Bản chép lời")
            st.text(transcript)
        if error := message.get("error"):
            st.error(error)
        if message.get("stopped"):
            st.caption("Đã dừng trả lời.")

        result = message.get("result", {})
        if result.get("escalated"):
            st.warning(f"Đã chuyển nhân viên. Mã ticket #{result['ticket_id']}.")

        sources = result.get("sources", [])
        if sources:
            with st.expander("Nguồn trích dẫn"):
                for source in sources:
                    title = f"{source['title']} · Mục {source['section']}"
                    if source.get("page"):
                        title += f" · Trang {source['page']}"
                    if source.get("version"):
                        title += f" · Phiên bản {source['version']}"
                    st.write(title)
                    if source.get("source"):
                        st.link_button("Trang tham khảo công khai", source["source"], icon=":material/open_in_new:")

        if show_tools and result.get("tool_calls"):
            with st.expander("Các tool đã gọi", expanded=True):
                st.dataframe(
                    [
                        {"Tool": tool["name"], "Kết quả": "OK" if tool["success"] else "Cần xử lý",
                         "Độ trễ (ms)": tool["latency_ms"]}
                        for tool in result["tool_calls"]
                    ], width="stretch", hide_index=True,
                )


def package_upload(upload: UploadedFile) -> tuple[str, bytes, str]:
    return upload.name, upload.getvalue(), upload.type or "application/octet-stream"


def upload_label(upload: UploadedFile) -> tuple[str, str]:
    extension = Path(upload.name).suffix.lower().lstrip(".")
    kind = "Ảnh" if extension in IMAGE_TYPES else "Âm thanh" if extension in AUDIO_TYPES else "Tệp"
    return kind, upload.name


@st.cache_resource
def chat_workers() -> ThreadPoolExecutor:
    return ThreadPoolExecutor(max_workers=12, thread_name_prefix="techzone-chat")


def show_reply(user_message: dict, result: dict) -> None:
    if result.get("cancelled"):
        user_message["stopped"] = True
        return
    user_message["transcript"] = result.get("transcript", "")
    messages.append({"role": "assistant", "content": result["answer"], "result": result})


def submit_message(text: str, files: list[UploadedFile], audio: UploadedFile | None) -> None:
    labels = [upload_label(upload) for upload in files]
    if audio is not None:
        labels.append(("Âm thanh", "Bản ghi từ micro"))
    user_message = {"role": "user", "content": text, "attachments": labels}
    messages.append(user_message)
    show_message(user_message)
    session_id = st.session_state["techzone_chat_session"]
    turn_id = str(uuid4())
    future = chat_workers().submit(
        send_chat, session_id, text, turn_id=turn_id,
        attachments=[package_upload(upload) for upload in files],
        audio=package_upload(audio) if audio is not None else None,
    )
    settled = False
    try:
        thinking = st.empty()
        if not wait((future,), timeout=0.15).done:
            with thinking.container(), st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
                st.html("""
                    <div class="tz-thinking" role="status" aria-live="polite">
                        <span class="tz-thinking-dots" aria-hidden="true"><span></span><span></span><span></span></span>
                        <span>Đang chuẩn bị câu trả lời…</span>
                    </div>
                """)
        checkpoint = st.empty()
        # Streamlit observes the native stop request at widget updates while the HTTP call runs separately.
        while not future.done():
            checkpoint.empty()
            wait((future,), timeout=0.15)
        thinking.empty()
        show_reply(user_message, future.result())
        settled = True
    except ApiClientError as exc:
        user_message["error"] = str(exc)
        settled = True
    finally:
        if not settled:
            try:
                if future.cancel() or stop_chat(session_id, turn_id):
                    user_message["stopped"] = True
                else:
                    show_reply(user_message, future.result(timeout=3))
            except (ApiClientError, TimeoutError) as exc:
                user_message["error"] = str(exc) or "Chưa xác nhận được trạng thái của lượt chat."
    st.rerun()


selected_question = None
if not messages:
    with st.container(horizontal=True, gap="small"):
        for label, question in STARTERS:
            if st.button(label, key=f"starter-{label}"):
                selected_question = question
    st.caption("Dùng nút đính kèm hoặc micro để gửi tệp, ảnh hay ghi âm. Tối đa 8 MB mỗi tệp.")
    st.caption("Ảnh và ghi âm được chuyển đến dịch vụ AI để xử lý.")

for message in messages:
    show_message(message)

with st.bottom:
    prompt = st.chat_input(
        "Nhập câu hỏi hoặc gửi nội dung đính kèm…",
        key="techzone_chat_input", max_chars=2000, max_upload_size=8,
        accept_file="multiple", file_type=FILE_TYPES, accept_audio=True, submit_mode="stop",
    )
if prompt is not None:
    if isinstance(prompt, str):
        submit_message(prompt, [], None)
    else:
        submit_message(prompt.text, prompt.files or [], prompt.audio)
elif selected_question:
    submit_message(selected_question, [], None)

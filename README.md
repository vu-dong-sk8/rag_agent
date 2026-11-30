# TechZone

Ứng dụng tiếng Việt để quản lý điện thoại, laptop, đơn hàng và yêu cầu hỗ trợ. Nhân viên theo dõi số liệu bằng dashboard Plotly. Khách hàng hỏi chính sách có trích nguồn, tra đơn sau xác minh và nhận mã ticket khi cần trao đổi với nhân viên.

## Kiến trúc

```mermaid
flowchart LR
    Raw["Danh mục CellphoneS"] --> ETL["ETL pandas"]
    ETL --> DB[("PostgreSQL / SQLite")]
    UI["Streamlit · Trang chủ và 6 trang chức năng"] <-->|REST JSON / multipart| API["Django REST Framework"]
    API <--> DB
    API --> Agent["Vòng lặp agent · 5 tool"]
    Agent <-->|Function calling| LLM["Groq Qwen / OpenAI"]
    Docs["Tài liệu PDF / DOCX"] --> RAG["Tách mục và bảng · BGE-M3"]
    RAG --> FAISS[("FAISS IndexFlatIP")]
    Agent --> FAISS
    Agent --> API
```

- `frontend/api_client.py` xử lý mọi kết nối HTTP từ Streamlit. Backend tính thống kê, kiểm tra dữ liệu nhập và trả phân trang.
- `backend/agent/` chạy bằng Python thuần. Django cung cấp hàm đọc đơn và lưu các lượt chat đã hoàn tất cùng dấu vết gọi công cụ và ticket trong một giao dịch.
- Chunking theo cấu trúc tài liệu. Nội dung được nhóm theo mục đánh số và trang PDF, giữ nguyên từng bảng. Đoạn văn bản dài được chia tại khoảng trắng khi có thể, với ngưỡng mặc định 1.200 ký tự và các đoạn liền nhau.
- BGE-M3 mã hóa văn bản Việt thành vector chuẩn hóa. Tích vô hướng trong FAISS cho điểm tương đồng cosine. Nguồn có tiêu đề, mục, phiên bản, ngày hiệu lực và số trang nếu trích từ PDF. [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3)
- Django làm nóng FAISS và mô hình embedding ở luồng nền khi khởi động. Các truy vấn lặp dùng lại vector trong bộ nhớ. Truy xuất đọc bản chỉ mục đang hoạt động sau mỗi lần xây lại.
- LLM chọn công cụ và đọc kết quả để quyết định bước kế tiếp. `MAX_AGENT_STEPS` mặc định là 5. Khi cần chuyển nhân viên, backend có thể tạo thêm ticket. Model chat mặc định là `qwen/qwen3.8-27b` trên Groq. [Groq Tool Use](https://console.groq.com/docs/tool-use/overview)
- Khi nhận ra chủ đề nhưng thiếu quy định cho chi tiết được hỏi, trợ lý giới thiệu các mục liên quan trong chỉ mục hiện tại và trích nguồn từng mục.

## Nguồn dữ liệu

| Dữ liệu | Nguồn và ngày | Số lượng |
|---|---|---:|
| Điện thoại và laptop | Danh mục công khai CellphoneS, thu thập 26/11/2026 | 180 dòng thô |
| Danh mục sau làm sạch | `data/processed/products.csv` và [báo cáo chất lượng](data/processed/data_quality_report.md) | 178 sản phẩm |
| Đơn hàng | Dữ liệu **mô phỏng**, giá lấy từ danh mục thật, mốc mẫu 26/11/2026 | 60 đơn |
| Chính sách | **Bản biên soạn mô phỏng TechZone**, phiên bản 1.0, hiệu lực 26/11/2026 | 8 DOCX |

Các sản phẩm được lấy từ endpoint danh mục công khai của CellphoneS. Script giai đoạn 1 lưu JSON và CSV trong `data/raw/`, dùng User-Agent nhận diện dự án và chờ 1,5 giây giữa các request. Trước một lần thu thập mới, đối chiếu phạm vi được phép trong robots.txt và điều khoản hiện hành. [CellphoneS](https://cellphones.com.vn/) · [robots.txt](https://cellphones.com.vn/robots.txt) · [Điều khoản](https://cellphones.com.vn/chinh-sach-su-dung)

[Metadata tài liệu](data/metadata.json) ghi link tham khảo của từng bản biên soạn. Các con số trong chính sách TechZone phục vụ bài demo. Ví dụ, đổi trả tính 30 ngày, bảo hành tiêu chuẩn tính 365 ngày, hoàn dự kiến 80% khi đổi ý trong hạn và đủ phụ kiện. [Đổi trả](https://cellphones.com.vn/huong-dan-huy-giao-dich-doi-tra) · [Bảo hành](https://cellphones.com.vn/quy-che-hoat-dong-ung-dung-cellphones/chinh-sach-bao-hanh)

## Chạy cục bộ trên Windows

Dùng Python 3.11 trở lên. Mở PowerShell tại thư mục gốc `rag_agent`. Các lệnh dưới đây dùng trực tiếp Python của venv.

```powershell
python -m venv .venv
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.venv/Scripts/python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r frontend/requirements.txt
```

Các biến thường dùng trong [`.env.example`](.env.example) gồm:

| Biến | Công dụng |
|---|---|
| `LLM_PROVIDER` | Chọn `groq` hoặc `openai`. Điền `GROQ_API_KEY` hoặc `OPENAI_API_KEY` tương ứng, và dùng biến `*_MODEL` để đổi model chat. |
| `DATABASE_URL` | Mặc định `sqlite:///db.sqlite3` lưu ở `backend/db.sqlite3`. Dùng URL PostgreSQL khi cần. |
| `BACKEND_URL` | Địa chỉ API mà Streamlit gọi, mặc định `http://localhost:8000`. |
| `FRONTEND_URL` | Địa chỉ giao diện mà Django chuyển đến từ trang gốc, mặc định `http://localhost:8501`. |
| `ADMIN_API_TOKEN` | Mã chung cho các trang quản trị. Cách nhập mã được mô tả ở phần Quyền nhân viên. |
| `RETRIEVAL_THRESHOLD` | Điểm tương đồng tối thiểu của đoạn trích. Để trống để đọc kết quả hiệu chỉnh từ `threshold.json` của mô hình đang dùng. |

Lần đầu thiết lập, khởi tạo cơ sở dữ liệu và nạp bộ demo đã có trong repo.

```powershell
.venv/Scripts/python.exe backend/manage.py migrate
.venv/Scripts/python.exe backend/manage.py load_data --reindex
```

Bước xây chỉ mục tải BGE-M3 nếu bộ nhớ đệm Hugging Face chưa có model. Sau khi nạp dữ liệu, mở hai cửa sổ PowerShell ở thư mục gốc và giữ cả hai cửa sổ chạy trong lúc sử dụng.

**Cửa sổ 1 · Django**

```powershell
.venv/Scripts/python.exe backend/manage.py runserver 127.0.0.1:8000
```

**Cửa sổ 2 · Streamlit**

```powershell
.venv/Scripts/python.exe -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```

Mở [trang chủ TechZone](http://127.0.0.1:8501/) để vào các trang chức năng. Kiểm tra Django tại [`/api/health/`](http://127.0.0.1:8000/api/health/). Nếu trình duyệt báo `ERR_CONNECTION_REFUSED`, xem lỗi khởi động ở cửa sổ tương ứng. Nếu cổng đã được sử dụng, kiểm tra phiên đang chạy trước khi mở thêm một phiên.

Khi cần tái tạo bộ demo từ dữ liệu thô, chạy các lệnh ETL bên dưới, rồi nạp lại với `load_data --reindex`.

```powershell
.venv/Scripts/python.exe -m backend.etl.clean_products
.venv/Scripts/python.exe -m backend.etl.generate_orders --count 60 --as-of 2026-11-26
.venv/Scripts/python.exe -m backend.etl.scrape_policies
```

### Quyền nhân viên

Mở **Quyền nhân viên** trong thanh bên của Dashboard, Sản phẩm, Đơn hàng, Tài liệu hoặc Ticket hỗ trợ. Nhập giá trị `ADMIN_API_TOKEN` đã đặt trong `.env`. Streamlit dùng mã này để gọi các API quản trị qua tiêu đề `Authorization: Bearer …`.

- Khi `DEBUG=True` và `ADMIN_API_TOKEN` để trống, có thể dùng các trang quản trị cục bộ với ô mã để trống.
- Khi đã đặt `ADMIN_API_TOKEN`, nhập đúng mã kể cả với `DEBUG=True`. Với `DEBUG=False`, các API quản trị cần mã đã cấu hình.
- Khách có thể dùng **Trợ lý AI** trực tiếp. Tra cứu đơn cần mã đơn và bốn số cuối điện thoại đặt hàng.

### Chat, tệp đính kèm và nút Dừng

Trong **Trợ lý AI**, dùng nút đính kèm để chọn tệp hoặc dùng micro để ghi âm. Có thể gửi riêng nội dung đính kèm hoặc thêm câu hỏi. Sau khi xử lý giọng nói, giao diện hiển thị bản chép lời trong lượt chat.

- Khi agent đang chuẩn bị câu trả lời, giao diện hiển thị ba chấm chuyển động và đổi nút **Gửi** thành **■ Dừng**. Khi dừng thành công, TechZone bỏ phản hồi đến muộn. Chỉ lượt hoàn tất mới được lưu câu trả lời và có thể tạo ticket. Yêu cầu đã gửi có thể tiếp tục chạy ở phía nhà cung cấp AI.
- Mở **Nguồn trích dẫn** dưới câu trả lời để xem tài liệu. Bật **Hiện các tool đã gọi** ở thanh bên để xem công cụ, kết quả và độ trễ từng lần gọi.
- **PyMuPDF** đọc PDF có lớp chữ, **python-docx** đọc DOCX. TXT, CSV và Markdown dùng UTF-8. Trợ lý đọc tối đa 4.000 ký tự đầu mỗi tệp. Với PDF scan, gửi trang cần hỏi dưới dạng ảnh.
- Ảnh hỗ trợ JPG, PNG và WebP. Âm thanh hỗ trợ WAV, MP3, M4A, OGG, WebM và FLAC. Có thể chọn tối đa ba tệp và ghi một lượt từ micro. Mỗi tệp hoặc bản ghi tối đa 8 MB, mỗi lượt dùng một nguồn âm thanh.
- **Pillow** chuẩn hóa ảnh trước khi gửi đến model đọc ảnh. Với cấu hình Groq mặc định, **Whisper Large V3 Turbo** chuyển giọng nói thành văn bản. Các biến `GROQ_VISION_MODEL`, `GROQ_TRANSCRIPTION_MODEL`, `OPENAI_VISION_MODEL` và `OPENAI_TRANSCRIPTION_MODEL` cho phép đổi model. Tệp đính kèm chat chỉ dùng trong lượt gửi. [Groq Vision](https://console.groq.com/docs/vision) · [Groq Speech to Text](https://console.groq.com/docs/speech-to-text)

Tích hợp riêng dùng `POST /api/chat/` với JSON cho văn bản hoặc `multipart/form-data` khi đính kèm. Để hỗ trợ dừng, gửi UUID `turn_id` cùng `session_id` khi tạo lượt rồi gọi `POST /api/chat/<session_id>/<turn_id>/stop/` với cùng cặp UUID.

## Kiểm tra theo giai đoạn

| Giai đoạn | Kết quả | Cách kiểm tra |
|---|---|---|
| 2 · Làm sạch | Chuẩn hóa giá VND, hãng, RAM, ROM, màn hình và ghi tỷ lệ thiếu | Chạy `python -m backend.etl.clean_products`, mở `data/processed/` |
| 3 · DB | Migrations và lệnh nạp theo mã sản phẩm, mã đơn và phiên bản tài liệu | `python backend/manage.py migrate` rồi `python backend/manage.py load_data` |
| 4 · Sản phẩm | CRUD, sắp xếp, phân trang và lọc theo hãng, loại, giá | Dùng trang **Sản phẩm** và `GET /api/products/?category=phone&ordering=price` |
| 5 · Đơn hàng | 60 đơn đủ trạng thái, nhiều dòng hàng, tổng tiền tính từ giá lúc đặt | Dùng trang **Đơn hàng** hoặc `GET /api/orders/?search=TZ-1001` |
| 6 · Analytics | Thống kê danh mục, đơn hàng theo trạng thái và theo ngày | Lọc trên **Dashboard**, mở `GET /api/analytics/overview/` |
| 7 · RAG | 8 DOCX, tách theo mục và giữ nguyên từng bảng, lưu snapshot FAISS | Chạy ví dụ truy xuất bên dưới |
| 8 · Baseline | 52 câu có nhãn, trong đó 16 câu hiệu chỉnh | `python -m eval.run_eval --retrieval-only --calibrate` |
| 9 · Tool | Tra chính sách, xác minh đơn, tính hạn, tính hoàn tiền và chuyển yêu cầu | `python -m pytest tests/test_tools.py -q` |
| 10 · Agent | Lặp gọi tool theo lựa chọn LLM, hỏi lại và chuyển nhân viên | Chạy ví dụ agent bên dưới và `python -m pytest tests/test_guardrails.py -q` |
| 11 · Chat và Ticket | Phiên chat, nút Dừng, nguồn, độ trễ, từng lượt gọi tool và ticket liên kết hội thoại | Hỏi trên **Trợ lý AI**, thử **Dừng** khi agent đang xử lý, rồi mở danh sách **Ticket** |
| 12 · Đánh giá | Dashboard hiển thị độ trễ, số bước, tỷ lệ chuyển, tool phổ biến và câu hỏi thường gặp | `python -m eval.run_eval --calibrate` |
| 13 · Đóng gói | PostgreSQL, Gunicorn, Streamlit, hướng dẫn VPS và demo | Làm theo phần Docker và kịch bản bên dưới |

```powershell
.venv/Scripts/python.exe -m backend.agent.rag.retriever "Đổi ý thì được hoàn bao nhiêu?" --category doi_tra
.venv/Scripts/python.exe -m backend.agent.graph "Đơn TZ-1001, 4 số cuối 1201, đổi ý và còn đủ hộp. Tính hoàn dự kiến." --orders data/processed/orders.json --today 2026-11-26
.venv/Scripts/python.exe -m pytest -q
```

Thử `TZ-1001 / 1201` vừa giao, `TZ-1003 / 1203` quá hạn bảo hành, `TZ-1004 / 1204` đang chờ xác nhận hoặc `TZ-1007 / 1207` quá 30 ngày đổi trả ở mốc dữ liệu mẫu.

## Đánh giá định lượng

```powershell
.venv/Scripts/python.exe -m eval.run_eval --retrieval-only --calibrate
.venv/Scripts/python.exe -m eval.run_eval --calibrate
```

Script quét điểm truy xuất trên 16 câu hiệu chỉnh, chọn ngưỡng có balanced accuracy cao nhất và lưu vào `threshold.json`. Backend ưu tiên giá trị `RETRIEVAL_THRESHOLD` trong `.env` nếu đã đặt. Bộ đánh giá chuẩn có 36 câu kiểm thử agent. Hit@k yêu cầu đúng cả tên tài liệu và mục. Điểm câu trả lời yêu cầu khớp ít nhất một cụm trong mỗi nhóm từ khóa chấp nhận được. Chuỗi tool được đối chiếu theo tên và thứ tự. Độ trễ gồm thời gian truy xuất và LLM, trừ thời gian chờ chủ động giữa các request đánh giá. Các câu về đơn hàng tính theo ngày của fixture, có thể ghi đè bằng `--as-of`.

Bảng dưới ghi kết quả của lần đo chuẩn đã lưu. Mỗi lần chạy tạo kết quả mới theo model, chỉ mục và cấu hình đang dùng.

| Chỉ số | Kết quả |
|---|---:|
| Hit@1 trên 20 câu chính sách kiểm thử | 95% |
| Hit@3 và Hit@5 | 100% |
| Ngưỡng BGE-M3 từ 16 câu hiệu chỉnh | 0,518793 |
| Trả lời đạt bộ từ khóa trên 36 câu agent | 91,7% |
| Chuỗi tool đúng | 97,2% |
| Trích đúng tài liệu và mục trên 25 câu có nguồn kỳ vọng | 92,0% |
| Số bước trung bình | 1,00 |
| Độ trễ trung bình | 1.794 ms |
| Chuyển người đúng / thừa / thiếu | 3 / 0 / 0 |

Để thử cách nói đời thường, tình huống sát hạn, câu hỏi nhiều ý và xác minh đơn, chạy [bộ 20 câu khó](eval/questions_stress.jsonl). Đáp án đối chiếu với chính sách mô phỏng TechZone.

```powershell
.venv/Scripts/python.exe -m eval.run_eval --questions eval/questions_stress.jsonl --out-dir eval/results/stress --interval 5
```

Kết quả mặc định ghi vào `eval/results/`. `retrieval.csv` ghi thứ hạng nguồn. `threshold_sweep.csv` được tạo khi dùng `--calibrate`. `agent.csv` ghi từng câu trả lời, kết quả trích nguồn và truy vấn đã gửi tới tool trong cột `tool_trace`. `summary.json` ghi số lượt có thể chấm (`rated`), số lỗi nhà cung cấp (`provider_errors`) và các tỷ lệ. Tỷ lệ trả lời đúng tính trên các lượt có thể chấm. Lượt Qwen chọn riêng 9 ca khó ghi nhận 4/8 câu đạt tiêu chí tự động và 1 lỗi HTTP 429.

## Docker Compose

Tạo `.env` từ mẫu nếu cần, sau đó chạy ở thư mục gốc.

```bash
docker compose config -q
docker compose up --build -d --wait
docker compose exec backend python manage.py load_data --reindex
docker compose ps
```

Compose dùng PostgreSQL mặc định và chờ database sẵn sàng trước khi khởi động Gunicorn. Policy upload, chỉ mục và cache mô hình nằm trên volume riêng. Dùng `COMPOSE_DATABASE_URL` nếu backend kết nối PostgreSQL được quản lý. [Docker Compose health checks](https://docs.docker.com/compose/how-tos/startup-order/)

Nếu để trống `RETRIEVAL_THRESHOLD`, tạo ngưỡng cho volume Docker sau khi xây chỉ mục.

```bash
docker compose exec -w /app backend python -m eval.run_eval --retrieval-only --calibrate
```

### Triển khai VPS

1. Đưa repo lên VPS Linux có Docker Engine và Compose. Dành dung lượng đĩa cho cache model BGE-M3 và volume dữ liệu.
2. Đặt `DEBUG=False`, `SECRET_KEY` ngẫu nhiên, `ADMIN_API_TOKEN` mạnh và khóa LLM trong `.env`. Đặt mật khẩu Postgres riêng. Nếu dùng Neon hoặc Supabase, lấy URL kết nối TLS từ bảng điều khiển dịch vụ rồi gán `COMPOSE_DATABASE_URL`. [Kết nối TLS của Neon](https://neon.com/blog/postgres-needs-better-connection-security-defaults)
3. Chạy các lệnh Docker Compose và nạp dữ liệu. Các cổng Compose lắng nghe trên loopback. Đặt reverse proxy HTTPS cho `127.0.0.1:8501` và bật chuyển tiếp WebSocket. [Đưa Streamlit lên tên miền](https://docs.streamlit.io/knowledge-base/deploy/deploy-streamlit-domain-port-80)
4. Kiểm tra trang chủ, các trang nhân viên với token, một câu RAG và một ticket. Sao lưu Postgres và volume tài liệu nếu lưu thêm dữ liệu ngoài bộ demo.

## Demo trong 2 phút

| Thời gian | Thao tác |
|---|---|
| 0:00–0:25 | Mở Dashboard, đổi bộ lọc và chỉ ra số liệu đến từ API |
| 0:25–0:45 | Tìm một sản phẩm và cập nhật tồn kho |
| 0:45–1:10 | Hỏi “Đổi ý và máy đủ phụ kiện thì hoàn bao nhiêu phần trăm?” và mở nguồn mục 2.1. Thử **■ Dừng** ở một lượt mới nếu agent còn đang xử lý. |
| 1:10–1:40 | Hỏi về hoàn tiền với `TZ-1001`, bốn số cuối `1201` và lý do đổi ý, rồi mở danh sách tool |
| 1:40–2:00 | Gửi “Cho mình gặp nhân viên”, đọc mã ticket và mở ticket trong trang nhân viên |

Mốc ngày ảnh hưởng đến kết quả của đơn mô phỏng. Khi cần làm mới tình huống demo, sinh fixture với ngày demo và nạp vào một database demo mới.

## Ảnh giao diện

Ảnh minh họa từ các lượt chạy demo.

![Dashboard TechZone với danh mục sản phẩm và đơn hàng mô phỏng](eval/results/dashboard.png)

![Trợ lý TechZone đọc các tệp văn bản và ảnh đính kèm](eval/results/tro-ly-ai.png)

## Giới hạn

- Tập kiểm thử nhỏ và bám theo chính sách mô phỏng. Điểm từ khóa dùng cho báo cáo học phần, còn chất lượng triển khai thật cần thêm câu khách hàng, câu nhiều ý và đánh giá thủ công.
- Agent gọi API của nhà cung cấp khi xử lý chat. Khi nhà cung cấp trả lỗi giới hạn tần suất, trợ lý có thể giới thiệu các mục sẵn có nếu xác định được nhóm chính sách. Các yêu cầu còn lại được chuyển nhân viên. Dùng mã đơn và bốn số cuối của dữ liệu mô phỏng cho buổi demo. Thông tin xác minh được che trong lịch sử lưu và log tool.
- Trích xuất PDF cần lớp văn bản. DOCX hỗ trợ trích dẫn theo mục vì số trang phụ thuộc phần mềm dàn trang.
- Bảo hành và hoàn tiền là ước tính dựa trên dữ liệu mô phỏng. Nhân viên xác nhận tình trạng hàng và xử lý yêu cầu trong ticket.

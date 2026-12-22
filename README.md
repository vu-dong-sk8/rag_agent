# TechZone

<p align="center">
  <video controls preload="metadata" poster="./docs/techzone-demo.jpg" width="100%">
    <source src="./docs/techzone-demo.mp4" type="video/mp4">
    Trình xem này không phát video nội tuyến. <a href="./docs/techzone-demo.mp4">Mở video demo MP4</a>.
  </video>
</p>

[![Mở video demo TechZone (MP4)](./docs/techzone-demo.jpg)](./docs/techzone-demo.mp4)

[Mở video demo MP4, 1 phút 08 giây](./docs/techzone-demo.mp4) · Hỏi chính sách → tra đơn → xác minh → chuyển nhân viên.

Ứng dụng tiếng Việt để quản lý điện thoại, laptop, đơn hàng và yêu cầu hỗ trợ. Nhân viên theo dõi số liệu bằng dashboard Plotly. Khách hàng hỏi chính sách có trích nguồn, tra đơn sau xác minh và nhận mã ticket khi cần trao đổi với nhân viên.

**Dữ liệu demo.** Các chính sách là bản biên soạn mô phỏng của TechZone. Mã đơn, thông tin xác minh, đơn hàng và tình huống trong bộ eval đều dùng dữ liệu mô phỏng.

## Chức năng

- **Dashboard:** lọc theo hãng, danh mục, trạng thái đơn và khoảng ngày; xem số liệu danh mục, giá, đơn hàng, hoạt động trợ lý, lượt gọi tool và câu hỏi thường gặp.
- **Sản phẩm:** tìm kiếm và lọc theo hãng, danh mục, khoảng giá; sắp xếp, phân trang, thêm, sửa và xóa sản phẩm.
- **Đơn hàng:** tìm theo mã đơn, khách hàng hoặc số điện thoại; lọc trạng thái, sắp xếp và quản lý đơn nhiều sản phẩm. Giá từng dòng được lưu tại đơn và tổng tiền được tính từ số lượng cùng đơn giá.
- **Trợ lý AI:** tạo cuộc trò chuyện mới, hỏi chính sách có nguồn, tra đơn sau xác minh, gửi tệp/ảnh/ghi âm, xem bản chép lời và các tool đã gọi; có thể dừng lượt đang chạy.
- **Tài liệu chính sách:** xem phiên bản và trạng thái chỉ mục, tải PDF/DOCX tối đa 10 MB kèm chủ đề, ngày hiệu lực và nguồn tham khảo, rồi chủ động xây lại chỉ mục FAISS.
- **Ticket hỗ trợ:** tìm theo nội dung, lọc trạng thái và độ ưu tiên; thêm, sửa, sắp xếp và xóa ticket. Ticket do trợ lý tạo liên kết với cuộc trò chuyện.

Các trang nội bộ yêu cầu `ADMIN_API_TOKEN` theo hướng dẫn ở mục **Quyền nhân viên**. Khách có thể dùng Trợ lý AI mà không cần mã nhân viên.

## Kiến trúc

![Sơ đồ TechZone. Streamlit gọi Django REST API và agent gọi Groq hoặc OpenAI. ETL nạp sản phẩm vào PostgreSQL hoặc SQLite. BGE-M3 mã hóa tài liệu để agent truy xuất qua FAISS.](./docs/architecture.png)

- `frontend/api_client.py` xử lý mọi kết nối HTTP từ Streamlit. Backend tính thống kê, kiểm tra dữ liệu nhập và trả phân trang.
- `backend/agent/` chạy bằng Python thuần. Django cung cấp hàm đọc đơn và lưu các lượt chat đã hoàn tất cùng dấu vết gọi công cụ và ticket trong một giao dịch.
- Django làm nóng FAISS và mô hình embedding ở luồng nền khi khởi động. Các truy vấn lặp dùng lại vector trong bộ nhớ. Truy xuất đọc bản chỉ mục đang hoạt động sau mỗi lần xây lại.
- LLM chọn công cụ và đọc kết quả để quyết định bước kế tiếp. `MAX_AGENT_STEPS` mặc định là 5. Khi cần chuyển nhân viên, backend có thể tạo thêm ticket. Model chat mặc định là `qwen/qwen3.8-27b` trên Groq. [Groq Tool Use](https://console.groq.com/docs/tool-use/overview)
- Khi nhận ra chủ đề nhưng thiếu quy định cho chi tiết được hỏi, trợ lý giới thiệu các mục liên quan trong chỉ mục hiện tại và trích nguồn từng mục.

## Nguyên lý hoạt động của RAG

TechZone xử lý tài liệu và xây chỉ mục trước. Khi khách hỏi về chính sách, agent tìm các đoạn phù hợp trong chỉ mục rồi dùng nội dung tìm được để trả lời và trích nguồn.

### Hybrid chunking theo cấu trúc và độ dài

Phương pháp kết hợp **chia theo cấu trúc tài liệu** (*structure-aware chunking*) với **chia theo giới hạn ký tự** (*length-based splitting*). Cấu trúc xác định nội dung nào nên đi cùng nhau. Giới hạn độ dài giúp mỗi đoạn văn bản tập trung vào một phần của mục.

1. **Đọc tài liệu theo thứ tự.** PyMuPDF đọc văn bản và bảng trong PDF, kèm số trang. `python-docx` đọc đoạn văn và bảng theo thứ tự trong DOCX. [loaders.py](backend/agent/rag/loaders.py)
2. **Gom văn bản theo mục.** Tiêu đề đánh số như `2.1 Các mức hoàn dự kiến` mở một mục mới. Nội dung trước mục đầu tiên thuộc phần `Mở đầu`. Với PDF, mỗi trang là một ranh giới bổ sung, kể cả khi một mục trải qua nhiều trang.
3. **Chia phần văn bản dài.** Trong cùng mục và trang, hệ thống gộp các khối văn bản liền nhau. Nếu nội dung vượt **1.200 ký tự** mặc định, nó cắt tại khoảng trắng gần cuối đoạn khi có thể. Nếu không có điểm cắt phù hợp, nó cắt đúng giới hạn. Các đoạn nối tiếp nhau với **overlap bằng 0**.
4. **Giữ trọn từng bảng.** Mỗi bảng được lưu thành một chunk riêng, giữ các hàng và dùng dấu `|` giữa các ô. Bảng có thể vượt 1.200 ký tự để giữ tiêu đề cột cùng các điều kiện và mức áp dụng. [chunking.py](backend/agent/rag/chunking.py)

### Dense retriever với BGE-M3 và FAISS

1. **Lập chỉ mục.** BGE-M3 mã hóa `tiêu đề tài liệu + tiêu đề mục + nội dung chunk` thành vector chuẩn hóa. Tiêu đề giúp bổ sung ngữ cảnh cho từng đoạn. FAISS lưu vector, còn `chunks.json` lưu nội dung và metadata tương ứng để trích nguồn, gồm nhóm chính sách, mục, phiên bản, ngày hiệu lực, nguồn và số trang PDF nếu có. [BGE-M3](https://huggingface.co/BAAI/bge-m3) · [embedder.py](backend/agent/rag/embedder.py) · [vector_store.py](backend/agent/rag/vector_store.py)
2. **Hiểu câu hỏi.** LLM có thể diễn đạt lại câu hỏi đời thường thành truy vấn tập trung vào điều khoản cần tìm và truyền nhóm chính sách, chẳng hạn `doi_tra`, khi gọi `search_policy`. Câu hỏi có nhiều ý có thể dẫn tới nhiều lượt tìm. [prompts.py](backend/agent/prompts.py)
3. **Xếp hạng đoạn.** Retriever mã hóa truy vấn bằng cùng mô hình dùng để xây chỉ mục. `FAISS IndexFlatIP` tính tích vô hướng trên các vector đã chuẩn hóa, tương đương **độ tương đồng cosine**, rồi xếp điểm từ cao xuống thấp. Nếu có `category`, retriever chỉ giữ các đoạn thuộc đúng nhóm đó. Mặc định nó trả tối đa **5 đoạn**. Cách xếp hạng này gọi là *dense retrieval có lọc metadata*. [retriever.py](backend/agent/rag/retriever.py) · [Tài liệu FAISS](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances)
4. **Chọn căn cứ trả lời.** `search_policy` chuyển tối đa **3 đoạn** đạt ngưỡng tương đồng cho agent. Hệ thống ưu tiên ngưỡng `RETRIEVAL_THRESHOLD` nếu được cấu hình, sau đó mới dùng ngưỡng hiệu chỉnh khớp với mô hình của chỉ mục. Khi các đoạn đều dưới ngưỡng, công cụ có thể gửi tên mục gần nhất để agent thử truy vấn lại. Các đoạn được chọn làm căn cứ cung cấp metadata để giao diện hiển thị nguồn trích dẫn. [search_policy.py](backend/agent/tools/search_policy.py) · [guardrails.py](backend/agent/guardrails.py) · [graph.py](backend/agent/graph.py)

### Ví dụ truy xuất chính sách đổi trả

Sau khi xây chỉ mục, có thể kiểm tra riêng bước truy xuất bằng PowerShell.

```powershell
.\.venv\Scripts\python.exe -m backend.agent.rag.retriever "Đổi ý và còn đủ hộp, phụ kiện thì được hoàn bao nhiêu?" --category doi_tra --top-k 2
```

Trong lần chạy với bộ chính sách mẫu, bảng ở mục **2.1 Các mức hoàn dự kiến** đứng đầu với điểm cosine `0.700270`, tiếp theo là mục **2 Thời hạn đổi trả** với `0.623593`. Dòng **Đổi ý** trong bảng cho biết mức hoàn dự kiến là **80% giá trị sản phẩm đã thanh toán** nếu gửi yêu cầu trong 30 ngày kể từ khi nhận máy và còn đủ hộp, phụ kiện. Agent có thể dùng các đoạn đạt ngưỡng để trả lời và dẫn nguồn theo từng mục.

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
- Ảnh hỗ trợ JPG, PNG và WebP. Âm thanh hỗ trợ WAV, MP3, M4A, OGG, WebM và FLAC. Có thể chọn tối đa ba tệp và ghi một lượt từ micro. Mỗi tệp hoặc bản ghi tối đa 8 MB, mỗi lượt dùng một nguồn âm thanh.

### Tài liệu, ảnh và giọng nói được xử lý thế nào?

| Đầu vào | Xử lý trước khi agent trả lời | Thư viện hoặc model |
|---|---|---|
| PDF, DOCX, TXT, CSV, MD | Backend trích văn bản và bảng từ PDF có lớp chữ và từ DOCX. TXT, CSV và MD được đọc bằng UTF-8. Mỗi tệp cung cấp tối đa 4.000 ký tự ngữ cảnh cho lượt chat. Với PDF scan, gửi trang cần hỏi dưới dạng ảnh để model thị giác đọc chữ. | PyMuPDF, `python-docx`, giải mã UTF-8 bằng Python |
| Ảnh PNG, JPEG, WebP | Pillow chỉnh hướng, thu ảnh về tối đa 2.048 px mỗi chiều và chuyển sang JPEG. Model thị giác nhận ảnh cùng câu hỏi, rồi trả mô tả và chép phần chữ liên quan. Agent nhận tối đa 4.000 ký tự từ mô tả đó. | Groq `qwen/qwen3.8-27b` · OpenAI `gpt-4o-mini` |
| Giọng nói | Backend kiểm tra chữ ký định dạng rồi gửi bản ghi đến `/audio/transcriptions`. Agent nhận tối đa 2.000 ký tự bản chép lời và ghép với câu hỏi gõ tay nếu có. | Groq `whisper-large-v3-turbo` · OpenAI `gpt-4o-mini-transcribe` |

`LLM_PROVIDER` chọn nhà cung cấp. Các biến `GROQ_VISION_MODEL`, `GROQ_TRANSCRIPTION_MODEL`, `OPENAI_VISION_MODEL` và `OPENAI_TRANSCRIPTION_MODEL` cho phép đổi model từng bước. Với cấu hình Groq mặc định, **Qwen 3.8 27B** có hai vai trò qua hai lượt gọi riêng. Lượt thị giác đọc ảnh và tạo mô tả. Lượt chat dùng câu hỏi, bản chép lời và các đoạn trích để trả lời hoặc gọi công cụ như `search_policy` và `lookup_order`. **BGE-M3** chỉ mã hóa văn bản để tìm các đoạn trong chỉ mục chính sách. Tệp đính kèm chat được dùng trong lượt gửi, còn tài liệu chính sách đi qua luồng nạp và lập chỉ mục riêng. [Luồng đính kèm](backend/apps/chat/media.py) · [Cấu hình model](backend/agent/llm.py) · [Groq Vision](https://console.groq.com/docs/vision) · [Groq Speech to Text](https://console.groq.com/docs/speech-to-text) · [OpenAI Transcription](https://developers.openai.com/api/docs/models/gpt-4o-mini-transcribe)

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

Lần chạy ngày **05/12/2026** dùng **BGE-M3** cho truy xuất và **Qwen 3.8 27B qua Groq** cho agent. Bộ chuẩn gồm **52 câu** trên dữ liệu mô phỏng, với **16 câu hiệu chỉnh** và **36 câu kiểm thử agent**. Bước đánh giá truy xuất gồm **22 câu kiểm thử** trong tập này, trong đó **20 câu có tài liệu và mục kỳ vọng**. [Bộ câu hỏi](eval/questions.jsonl) · [Kết quả chạy](eval/results/summary.json)

| Chỉ số | Cỡ mẫu | Kết quả |
|---|---:|---:|
| Truy xuất đúng tài liệu và mục ở vị trí 1 | 20 | 19/20 (95%) |
| Truy xuất đúng tài liệu và mục trong top 3 / top 5 | 20 | 20/20 (100%) / 20/20 (100%) |
| Ngưỡng cosine hiệu chỉnh | 16 | 0,518793 |
| Balanced accuracy của ngưỡng hiệu chỉnh trên tập kiểm thử truy xuất | 22 | 100% |
| Lượt agent chấm được | 36 | 32/36 |
| Lỗi nhà cung cấp | 36 | 4/36 |
| Câu trả lời đạt tiêu chí từ khóa | 32 | 29/32 (90,6%) |
| Chuỗi công cụ đúng tên và thứ tự | 32 | 25/32 (78,1%) |
| Trích đúng tài liệu và mục | 22 | 18/22 (81,8%) |
| Số bước công cụ trung bình | 32 | 1,50 |
| Độ trễ trung bình | 32 | 2.947 ms |
| Chuyển nhân viên đúng / thừa / thiếu | 32 (3 cần chuyển) | 3 / 1 / 0 |

Hit@k tính khi đoạn đúng xuất hiện trong k kết quả đầu. Điểm trả lời là tỷ lệ đạt tiêu chí từ khóa trên lượt chấm được. Tỷ lệ trích nguồn tính trên các lượt chấm được có nguồn kỳ vọng. Độ trễ loại thời gian chờ chủ động giữa các lần gọi API. Các lỗi ghi nhận gồm 2 `http_400`, 2 `http_429`.

Lần chạy agent dùng `RETRIEVAL_THRESHOLD=0.6`. Giá trị này được ưu tiên hơn ngưỡng đo từ 16 câu hiệu chỉnh. Ngày tính hạn của đơn lấy theo mốc fixture. Dùng `--as-of` để đặt ngày cụ thể.

```powershell
$env:RETRIEVAL_THRESHOLD = "0.6"
.venv/Scripts/python.exe -m eval.run_eval --calibrate --interval 3
```

Để thử thêm cách nói đời thường, tình huống sát hạn, câu hỏi nhiều ý và xác minh đơn, chạy bộ 20 câu khó. [Bộ câu khó](eval/questions_stress.jsonl)

```powershell
.venv/Scripts/python.exe -m eval.run_eval --questions eval/questions_stress.jsonl --out-dir eval/results/stress --interval 5
```

Kết quả mặc định ghi vào `eval/results/`. `retrieval.csv` ghi thứ hạng truy xuất, `threshold_sweep.csv` ghi các ngưỡng thử, `agent.csv` ghi từng lượt cùng dấu vết công cụ và `summary.json` ghi số liệu tổng hợp.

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

## Kịch bản demo

1. **Hỏi chính sách.** Hỏi thời hạn đổi trả điện thoại mới và mở **Nguồn trích dẫn** để đọc điều khoản.
2. **Tra đơn.** Hỏi tình trạng đơn mô phỏng `TZ-1001`. Trợ lý yêu cầu bổ sung bốn số cuối điện thoại đặt hàng.
3. **Xác minh.** Gửi mã đơn cùng bốn số cuối mô phỏng `1201` để xem trạng thái đơn.
4. **Chuyển nhân viên.** Gửi “Cho mình gặp nhân viên hỗ trợ nhé” và xem mã ticket được tạo trong cùng cuộc trò chuyện.

Mốc ngày ảnh hưởng đến kết quả của đơn mô phỏng. Khi cần làm mới tình huống demo, sinh fixture với ngày demo và nạp vào một database demo mới.

## Ảnh giao diện

Ảnh minh họa từ các lượt chạy demo.

![Dashboard TechZone với danh mục sản phẩm và đơn hàng mô phỏng](./eval/results/dashboard.png)

![Trợ lý TechZone đọc các tệp văn bản và ảnh đính kèm](./eval/results/tro-ly-ai.png)

## Giới hạn

- Tập kiểm thử nhỏ và bám theo chính sách mô phỏng. Điểm từ khóa dùng cho báo cáo học phần, còn chất lượng triển khai thật cần thêm câu khách hàng, câu nhiều ý và đánh giá thủ công.
- Agent gọi API của nhà cung cấp khi xử lý chat. Khi nhà cung cấp trả lỗi giới hạn tần suất, trợ lý có thể giới thiệu các mục sẵn có nếu xác định được nhóm chính sách. Các yêu cầu còn lại được chuyển nhân viên. Dùng mã đơn và bốn số cuối của dữ liệu mô phỏng cho buổi demo. Thông tin xác minh được che trong lịch sử lưu và log tool.
- Trích xuất PDF cần lớp văn bản. DOCX hỗ trợ trích dẫn theo mục vì số trang phụ thuộc phần mềm dàn trang.
- Bảo hành và hoàn tiền là ước tính dựa trên dữ liệu mô phỏng. Nhân viên xác nhận tình trạng hàng và xử lý yêu cầu trong ticket.

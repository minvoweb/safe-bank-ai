# SAFE BANK AI – Trợ lý an toàn số trong ngân hàng

Nền tảng web ứng dụng AI hỗ trợ **phát hiện, cảnh báo và phòng tránh lừa đảo** trong ngân hàng số. Đây là **bản demo phục vụ cuộc thi**: mô hình được huấn luyện trên dữ liệu giả lập, không phải hệ thống ngân hàng thật.

| Chức năng | Mô tả | Mô hình |
|---|---|---|
| **AI Scam Checker** | Phân tích tin nhắn, đường link lừa đảo | TF-IDF (từ + ký tự) + Logistic Regression; Random Forest cho URL |
| **Fraud Detection** | **Tải sao kê (Excel/CSV/PDF) hoặc ảnh chụp giao dịch**, chấm rủi ro từng giao dịch; hoặc nhập tay | Random Forest + Isolation Forest; Groq vision / EasyOCR đọc ảnh |
| **Trust Check** | Phân tích cuộc gọi (gõ nội dung, **tải file ghi âm** hoặc **ghi âm trực tiếp**), cảnh báo giả danh | Whisper (giọng nói → văn bản) + TF-IDF + Logistic Regression + bộ luật |
| **Kiểm tra ảnh AI** | Phát hiện ảnh do AI tạo / chỉnh sửa (Deepfake) | Siêu dữ liệu C2PA/EXIF + ELA + phổ Fourier + mô hình Swin (tùy chọn) |
| **Tra cứu** | Số điện thoại, số tài khoản (so tên người nhận), **mã QR thanh toán VietQR**, trang mạng xã hội, email | Cơ sở dữ liệu cảnh báo + báo cáo cộng đồng + luật + RDAP tuổi tên miền + giải mã EMVCo/CRC |
| **Kiểm tra hóa đơn** | Phát hiện **bill chuyển khoản giả / bị chỉnh sửa** | ELA, siêu dữ liệu, so số tiền bằng chữ với bằng số, mã giao dịch, thời gian, trạng thái |
| **SAFE AI** | Chatbot trợ lý an toàn giao dịch, gọi các công cụ kiểm tra | Groq LLM (tùy chọn) hoặc luật + kho kiến thức |
| **Báo cáo lừa đảo** | Người dùng gửi phản ánh cho cộng đồng | SQLite / Supabase |
| **Anti-Scam Game** | 10 tình huống mô phỏng lừa đảo, tính điểm và combo | (giao diện) |

**Mô hình bảo vệ 3 lớp:** (1) Cơ sở dữ liệu cảnh báo, (2) AI phát hiện dấu hiệu, (3) Cộng đồng báo cáo.

Mỗi lần kiểm tra trả về **mức cảnh báo: Rủi ro thấp (0–29) / Cần xác minh (30–59) / Rủi ro cao (60–79) / Rủi ro rất cao (80–100)**, điểm rủi ro 0–100, **kiến thức liên quan lấy từ Knowledge Base**, **danh sách dấu hiệu đáng ngờ kèm bằng chứng**, từ khóa AI chú ý và **đề xuất xử lý**.

---

## 1. Cấu trúc thư mục

```
safe-bank-ai/
├── backend/                 # Python + FastAPI + scikit-learn
│   ├── app/
│   │   ├── main.py          # Các API
│   │   ├── analyzers.py     # Kết hợp ML + luật → điểm rủi ro, giải thích, lời khuyên
│   │   ├── features.py      # NLP tiếng Việt (bỏ dấu), 13 nhóm dấu hiệu, đặc trưng URL
│   │   ├── data_gen.py      # Sinh dữ liệu giả lập (tin nhắn, cuộc gọi, link, giao dịch)
│   │   ├── train.py         # Huấn luyện + kiểm thử, xuất models/metrics.json
│   │   ├── db.py            # Lưu lịch sử vào Supabase (tùy chọn) hoặc bộ nhớ tạm
│   │   ├── speech.py        # Chuyển ghi âm thành văn bản tiếng Việt (Groq / PhoWhisper)
│   │   ├── statement.py     # Đọc sao kê CSV/Excel/PDF, ảnh giao dịch → chấm rủi ro từng giao dịch
│   │   ├── image_check.py   # Kiểm tra ảnh AI / Deepfake
│   │   ├── bill_check.py    # Kiểm tra bill chuyển khoản giả
│   │   ├── lookup.py        # Tra cứu SĐT, STK, tên miền, QR VietQR, mạng xã hội, email
│   │   ├── reports.py       # Danh sách cảnh báo + báo cáo cộng đồng (SQLite / Supabase)
│   │   └── chat.py          # Chatbot SAFE AI
│   ├── data/scam_db_mau.json        # Danh sách cảnh báo MẪU (dữ liệu giả lập)
│   ├── data/kien_thuc_an_toan.json  # Kho kiến thức cho SAFE AI
│   ├── scripts/tao_file_mau.py  # Tạo sao kê, ảnh mẫu để demo
│   ├── requirements-ai.txt  # Thư viện AI nặng, tùy chọn (torch, transformers, easyocr)
│   ├── tests/               # Kiểm thử tự động (pytest)
│   ├── train_colab.ipynb    # Notebook huấn luyện trên Google Colab
│   ├── supabase.sql         # Lệnh tạo bảng trên Supabase
│   └── requirements.txt
├── frontend/                # Next.js + React + Tailwind CSS
│   └── src/app/             # Trang chủ, tra-cuu, scam-checker, fraud-detection, trust-check, image-check, safe-ai, bao-cao, game, about
├── screenshots/             # Ảnh chụp màn hình demo
├── render.yaml              # Cấu hình deploy backend lên Render
├── chay-backend.bat / chay-frontend.bat   # Chạy nhanh trên Windows
└── cai-them-ai.bat      # (Tùy chọn) cài mô hình phát hiện ảnh AI + OCR
```

---

## 2. Chạy trên máy cá nhân

### Cần cài trước
- **Python 3.10 trở lên** (khuyên dùng 3.12) – https://www.python.org/downloads/ (Windows: nhớ tick “Add Python to PATH”)
- **Node.js 20 trở lên** – https://nodejs.org (bản LTS)

### Cách nhanh (Windows)
1. Giải nén file zip.
2. Bấm đúp **`chay-backend.bat`** → chờ đến khi thấy `Uvicorn running on http://127.0.0.1:8000`.
   Lần đầu chạy, hệ thống tự sinh dữ liệu và huấn luyện mô hình (~10–30 giây).
3. Bấm đúp **`chay-frontend.bat`** (cửa sổ thứ hai, để nguyên cửa sổ backend).
4. Mở trình duyệt: **http://localhost:3000**

(macOS/Linux: chạy `./chay-backend.sh` và `./chay-frontend.sh`.)

### Cách thủ công
```bash
# Cửa sổ 1 – backend
cd backend
py -m venv .venv                  # máy không có lệnh py thì dùng: python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m app.train               # huấn luyện mô hình (có thể bỏ qua, server tự train lần đầu)
uvicorn app.main:app --reload --port 8000

# Cửa sổ 2 – frontend
cd frontend
npm install
npm run dev
```

- Web: http://localhost:3000
- Tài liệu API tự động (Swagger): http://localhost:8000/docs

### Chạy kiểm thử
```bash
cd backend
pip install -r requirements-dev.txt
pytest -q          # 84 bài kiểm thử: tin nhắn, link, cuộc gọi, ghi âm, sao kê, ảnh AI, bill giả, tra cứu, QR, báo cáo, chatbot...
```

---

## 2b. Phân tích ghi âm cuộc gọi (Trust Check)

Trang **Trust Check** có 3 cách nhập:
- **✍️ Nhập nội dung**: gõ lại lời người gọi.
- **📁 Tải ghi âm**: chọn file ghi âm cuộc gọi (mp3, m4a, wav, ogg, aac, amr…; tối đa 25MB, 10 phút).
- **🎙️ Ghi âm trực tiếp**: bật loa ngoài cuộc gọi gần micro rồi bấm ghi âm. Trên **Chrome/Edge**, chữ hiện ngay khi đang nói (dùng nhận dạng giọng nói tiếng Việt có sẵn của trình duyệt, cần Internet). Bấm dừng là AI phân tích ngay. Trình duyệt khác thì ghi âm xong mới gửi lên máy chủ.

Kết quả hiện cả **nội dung AI nghe được theo từng mốc thời gian**. Nếu nghe sai vài chữ, chuyển sang tab “Nhập nội dung” (đã điền sẵn) để sửa rồi phân tích lại.

### Chọn bộ nhận dạng giọng nói cho file ghi âm

| Cách | Độ chính xác tiếng Việt | Tốc độ (1 phút ghi âm) | Cần gì |
|---|---|---|---|
| **Groq Cloud – Whisper large-v3** (khuyên dùng) | Tốt nhất | 1–3 giây | Khóa API miễn phí, có Internet |
| **PhoWhisper-small** chạy trên máy (mặc định) | Khá tốt (VinAI huấn luyện riêng cho tiếng Việt) | ~10–30 giây trên laptop | Lần đầu tải ~1GB |
| PhoWhisper-medium chạy trên máy | Tốt hơn small | Chậm hơn 2–3 lần | Lần đầu tải ~3GB |

**Bật Groq (5 phút, miễn phí):**
1. Vào https://console.groq.com, đăng nhập bằng Google.
2. Vào **API Keys → Create API Key**, copy khóa (bắt đầu bằng `gsk_`).
3. Trên máy: trong thư mục `backend`, đổi tên `.env.example` thành `.env`, điền `GROQ_API_KEY=gsk_...` rồi chạy lại backend.
4. Trên Render: Environment → thêm `GROQ_API_KEY` → Save (Render tự khởi động lại).
5. Mở `/api/health`: dòng `speech_engine` hiện `Groq whisper-large-v3` là đã bật.

> Khóa API là bí mật, **không** đưa lên GitHub (file `.env` đã nằm trong `.gitignore`). Nếu Groq lỗi hoặc hết lượt miễn phí, hệ thống tự chuyển sang chạy trên máy.

**Chạy trên máy (không cần tài khoản):** mặc định dùng PhoWhisper-small. Mô hình được nạp sẵn khi backend khởi động (cửa sổ backend báo “Mô hình nhận dạng giọng nói đã sẵn sàng”). **Lần đầu cần Internet để tải mô hình, nên chạy thử một lần trước buổi thi.** Muốn chính xác hơn, ghi `WHISPER_MODEL=qbsmlabs/PhoWhisper-medium` vào `backend/.env` (chậm hơn).

**Mẹo để AI nghe rõ:** ghi âm nơi yên tĩnh, nói rõ, để điện thoại gần micro. Âm thanh cuộc gọi qua loa ngoài thường bị rè nên khó nghe hơn ghi âm trực tiếp.

---

## 2c. Cập nhật từ bản cũ

Nếu đã chạy bản trước trên máy:
1. Tắt 2 cửa sổ backend/frontend đang chạy (Ctrl + C, hoặc đóng cửa sổ).
2. Giải nén file zip mới, **chép đè** lên thư mục `safe-bank-ai` cũ (chọn “Replace”). Giữ nguyên các thư mục `.venv` và `node_modules` để khỏi cài lại từ đầu.
3. Chạy lại `chay-backend.bat` (tự cài thêm thư viện còn thiếu), rồi `chay-frontend.bat`.

Nếu dùng **Claude Code** trên máy, chỉ cần nói: *“Giải nén file SAFE_BANK_AI_source.zip mới đè lên thư mục safe-bank-ai, chạy `pip install -r requirements.txt` trong backend bằng môi trường .venv, rồi khởi động lại backend và frontend.”*

Nếu đã đưa lên GitHub/Render/Vercel: chép code mới vào repository rồi commit, Render và Vercel tự deploy lại. **Không commit file `backend/.env`** (chứa khóa Groq; đã có sẵn trong `.gitignore`). Trên Render nên thêm biến `GROQ_API_KEY` (xem mục 2b) để phần ghi âm chạy nhanh và chính xác.

---

## 2d. Tải sao kê / ảnh chụp giao dịch (Fraud Detection)

Tab **📄 Tải sao kê / ảnh giao dịch** (mặc định) nhận:
- **Excel (.xlsx, .xls), CSV, PDF** sao kê xuất từ app hoặc internet banking. Hệ thống tự tìm các cột *Ngày giao dịch, Ghi nợ/Ghi có (hoặc Số tiền), Diễn giải/Nội dung, Người nhận*, có dấu hay không dấu, tiếng Việt hay tiếng Anh, kể cả khi phía trên có vài dòng tiêu đề của ngân hàng. PDF phải là PDF có chữ (không phải ảnh scan).
- **Ảnh chụp màn hình** (PNG/JPG): màn hình “chuyển tiền thành công” hoặc lịch sử giao dịch trong app. Ảnh được đọc bằng **Groq vision** nếu có `GROQ_API_KEY` (khuyên dùng, đọc tiếng Việt tốt). Nếu không có khóa thì dùng **EasyOCR** chạy trên máy (cài bằng `cai-them-ai.bat`).

AI tự tính từ lịch sử trong sao kê: mức chi trung bình (trung vị các giao dịch trước đó), giờ giao dịch, người nhận mới (theo số tài khoản hoặc tên trong nội dung), số giao dịch trong 24 giờ trước và nội dung chuyển khoản. Sau đó AI chấm điểm **từng giao dịch chuyển đi** và đánh dấu giao dịch đáng ngờ. Những thông tin sao kê không có (đang nghe điện thoại, thiết bị mới, tuổi tài khoản nhận...) có thể khai thêm cho giao dịch gần nhất. Bấm vào một giao dịch, chọn “Đánh giá chi tiết” để chuyển sang tab nhập tay với số liệu đã điền sẵn.

**File mẫu để demo** có sẵn ngay trên trang (nút “Sao kê mẫu”), nằm trong `frontend/public/mau/`: `sao-ke-mau.xlsx/.csv/.pdf` (52 giao dịch trong 1 tháng, cuối kỳ có 3 giao dịch lừa đảo lúc nửa đêm) và `anh-giao-dich-mau.png`. Tạo lại bằng `python scripts/tao_file_mau.py` trong thư mục backend. Đây là dữ liệu giả lập.

> Ảnh chụp chỉ có 1 giao dịch thì AI không biết thói quen chi tiêu của bạn. Hãy nhập thêm “Mức chuyển trung bình” để đánh giá chính xác hơn.

---

## 2e. Kiểm tra ảnh AI / Deepfake

Trang **Ảnh AI** nhận ảnh JPG/PNG/WEBP (tối đa 15MB) và phân tích 3 lớp:
1. **Siêu dữ liệu**: tìm dấu vân tay mà công cụ AI để lại, gồm chứng chỉ C2PA hoặc nhãn IPTC “trainedAlgorithmicMedia” (OpenAI, Google, Adobe... gắn vào ảnh AI), thông số sinh ảnh của Stable Diffusion/ComfyUI và tên Midjourney, DALL·E, Firefly, Gemini... trong EXIF/XMP. Ngược lại, thông tin máy ảnh thật (hãng, đời máy, khẩu độ, ISO) là dấu hiệu ảnh chụp thật.
2. **Dấu vết điểm ảnh**: độ nhiễu cảm biến (ảnh AI thường mịn quá mức), các đỉnh lặp lại trong phổ Fourier (dấu vết bước phóng to ảnh của mô hình sinh ảnh), kích thước mặc định của công cụ AI, và **bản đồ ELA** làm lộ vùng bị cắt ghép/chỉnh sửa.
3. **Mô hình học sâu** (tùy chọn, chạy `cai-them-ai.bat`): mô hình phân loại ảnh AI mã nguồn mở `Organika/sdxl-detector` (Swin Transformer, giấy phép phi thương mại cc-by-nc-3.0). Lần đầu tải khoảng 350MB. Đổi mô hình bằng biến `AI_IMAGE_MODEL`.

**Giới hạn cần nói rõ khi thuyết trình:** chưa có công cụ nào phát hiện ảnh AI chính xác 100%.
- Nghiên cứu năm 2026 so sánh 16 bộ phát hiện mã nguồn mở cho thấy bộ tốt nhất chỉ đúng khoảng 75%. Với ảnh từ Midjourney v7, Flux, Firefly đời mới, độ chính xác chỉ khoảng 18–30%.
- Ảnh gửi qua Zalo/Facebook bị nén và mất siêu dữ liệu.
- Không có mô hình học sâu thì kết quả chỉ tối đa ở mức “Cần xác minh”, trừ khi tìm thấy dấu vân tay AI trong file.
- Kết quả “Rủi ro thấp” **không** chứng minh ảnh là thật. Đây là công cụ cảnh báo để người dùng cẩn trọng và xác minh qua kênh khác.

Ảnh mẫu để demo: `frontend/public/mau/anh-ai-mau.png` (nút “Dùng ảnh AI mẫu”). Đây là ảnh minh họa có gắn thông số sinh ảnh kiểu Stable Diffusion.

### Cài thêm thư viện AI (tùy chọn, chỉ trên laptop)
Bấm đúp **`cai-them-ai.bat`** (sau khi đã chạy `chay-backend.bat` ít nhất một lần). Lệnh này cài `torch` (bản CPU), `transformers`, `easyocr`, khoảng 1–2GB. Sau đó chạy lại backend. **Không** cài trên Render gói miễn phí vì không đủ RAM. Trên Render, phần đọc ảnh giao dịch dùng Groq, phần kiểm tra ảnh AI dùng siêu dữ liệu và dấu vết điểm ảnh.

---

## 2f. Tra cứu: số điện thoại, số tài khoản, mã QR, mạng xã hội, email

Trang **Tra cứu** đối chiếu 3 lớp:
1. **Cơ sở dữ liệu cảnh báo** (`backend/data/scam_db_mau.json`). Đây là **dữ liệu MẪU, giả lập** để demo (vd số `0123456789`, tài khoản `0001112223334`, tên miền `vcb-xacthuc.xyz`). Khi triển khai thật có thể thay bằng nguồn chính thức.
2. **AI / luật phát hiện dấu hiệu**:
   - Số điện thoại: nhà mạng theo đầu số, số quốc tế, đầu số không hợp lệ, tổng đài 1900/1800.
   - Số tài khoản: so **tên bạn nghĩ đang chuyển** với **tên app ngân hàng hiển thị**. Ví dụ “Công an quận” mà tên chủ tài khoản là cá nhân → Rủi ro cao.
   - **Mã QR**: giải mã chuẩn VietQR/EMVCo, ra ngân hàng, số tài khoản, số tiền, nội dung, tên người nhận; kiểm tra mã CRC (QR bị sửa), số tiền lớn cài sẵn, nội dung đáng ngờ (“nộp phí xác minh”), QR dẫn tới web. Mẫu: `qr-hop-le-mau.png`, `qr-dang-ngo-mau.png`, `qr-link-gia-mau.png`.
   - Tên miền: tuổi tên miền qua RDAP (dưới 90 ngày là đáng ngờ), tên miền nhái ngân hàng.
   - Mạng xã hội: trang tự xưng “hỗ trợ ngân hàng”, “lấy lại tiền bị lừa”, nhóm đầu tư.
   - Email: gửi từ Gmail/Yahoo nhưng xưng là ngân hàng, link trong email, nội dung (dùng bộ phân tích tin nhắn). Lời mời đầu tư cũng dán vào trang Tin nhắn.
3. **Cộng đồng báo cáo** (trang **Báo cáo**): 1–2 báo cáo → “Cần xác minh”, từ 3 báo cáo → “Rủi ro cao”. Báo cáo chưa xác minh không bao giờ được coi là bằng chứng chắc chắn. Lưu vào SQLite (`backend/data/reports.db`) hoặc bảng `scam_reports` trên Supabase (chạy lại `supabase.sql`).

> Render gói miễn phí xóa ổ đĩa khi khởi động lại, nên báo cáo lưu SQLite sẽ mất. Muốn giữ lâu dài hãy bật Supabase (Bước 4 mục 3).

## 2g. Kiểm tra ảnh hóa đơn chuyển khoản (bill giả)

Trang **Ảnh & hóa đơn → Ảnh hóa đơn chuyển khoản**. Hệ thống kiểm tra:
- Dấu vết chỉnh sửa: phần mềm Photoshop/PicsArt/Canva trong siêu dữ liệu, bản đồ ELA, dấu vân tay ảnh AI.
- Nội dung (cần `GROQ_API_KEY` hoặc EasyOCR): **số tiền bằng chữ có khớp bằng số**, mã giao dịch đúng định dạng, thời gian không ở tương lai, trạng thái “thành công”, font/căn lề bất thường.

Kết quả **chỉ mang tính cảnh báo**. Cách chắc chắn duy nhất: **mở app ngân hàng của mình xem số dư / lịch sử tiền vào**. Mẫu: `bill-gia-mau.jpg` (đã sửa số tiền bằng Photoshop, chữ “Hai triệu năm trăm nghìn” nhưng số là 25.000.000) và `anh-giao-dich-mau.png` (bill hợp lệ). Không có Groq/OCR thì bill giả mẫu chỉ ra “Cần xác minh” (phát hiện Photoshop); có Groq sẽ lên “Rủi ro cao” vì số tiền chữ ≠ số.

Ảnh tải lên trang **Giao dịch** cũng được kiểm tra bill giả tự động.

### Bảng 10 tiêu chí R01–R10 và 3 câu hỏi tách riêng
Kết quả bill hiện bảng: R01 Văn bản, R02 Bố cục, R03 Số tiền (chữ ↔ số), R04 Người nhận, R05 Thời gian, R06 Mã giao dịch, R07 Logo, R08 Hình ảnh (nhiễu nền, ELA), R09 Metadata, R10 Xác minh thực tế. Mỗi dòng có trạng thái *Bất thường / Cần kiểm tra / Nhất quán / Chưa thấy bất thường / Chưa đủ dữ liệu*. Ba câu hỏi được trả lời riêng: **ảnh có dấu hiệu tạo bằng AI không? – có dấu hiệu chỉnh sửa không? – giao dịch có thật không?** Câu thứ ba luôn là “KHÔNG THỂ xác nhận bằng ảnh”, nên bill không bao giờ dưới mức “Cần xác minh”. Điểm là **điểm minh họa**, không phải xác suất ảnh giả.

### Vì sao ảnh bill tạo bằng AI trước đây ra “Rủi ro thấp”, giờ đã sửa
Ảnh chụp màn hình thật có nền một màu tuyệt đối (pixel giống hệt nhau); ảnh AI vẽ lại màn hình có nhiễu li ti ở mọi chỗ. Hệ thống đo tỉ lệ “ô nền một màu tuyệt đối” (ảnh thật ≥ 80%, ảnh bill AI của bạn chỉ 18%). Thêm: ảnh không có nguồn gốc xác thực (C2PA/EXIF máy chụp) tối thiểu là “Cần xác minh”; nếu có `GROQ_API_KEY` thì mô hình thị giác Groq xem thêm chữ méo, logo, bố cục. Ảnh bill AI của bạn giờ ra **Cần xác minh 50/100** (trang Ảnh AI) và có nút **“Kiểm tra như hóa đơn”** để chấm R01–R10. Kết luận ảnh dùng 4 cách nói: *Có nguồn gốc xác thực / Có dấu hiệu chỉnh sửa hoặc tổng hợp / Chưa xác định / Bằng chứng mâu thuẫn*.

## 2h. Chatbot SAFE AI – Trợ lý an toàn giao dịch

Trang **SAFE AI** (và nút “Hỏi SAFE AI” ở góc màn hình). Người dùng kể tình huống, SAFE AI:
- Tự gọi công cụ tra cứu khi thấy số điện thoại, số tài khoản, email, đường link trong câu hỏi; phân tích nội dung như tin nhắn/cuộc gọi.
- Trả lời theo 3 mức cảnh báo, kèm lý do và các bước xử lý; có câu hỏi gợi ý.
- Có `GROQ_API_KEY`: dùng mô hình ngôn ngữ trên Groq (thử lần lượt `openai/gpt-oss-120b`, `llama-3.3-70b-versatile`, `qwen/qwen3-32b`; đổi bằng biến `GROQ_CHAT_MODEL`). Không có khóa: trả lời bằng luật + kho kiến thức `kien_thuc_an_toan.json` (14 chủ đề).

Nguyên tắc an toàn được cài cứng: SAFE AI **không bao giờ yêu cầu OTP, mật khẩu, số thẻ**; nếu người dùng lỡ gõ, hệ thống **tự che** trước khi phân tích hoặc gửi lên Groq. SAFE AI **không khẳng định một người hay tài khoản là lừa đảo** khi chưa có trong danh sách đã xác minh, chỉ nói “có dấu hiệu đáng ngờ / đã bị phản ánh / chưa có dữ liệu”.

Câu trả lời theo khung: **Đánh giá – Bằng chứng – Việc nên làm – Xác minh – Báo cáo – Độ chắc chắn**. Tình huống khẩn cấp (đã chuyển tiền, đã lộ OTP, đã cài app lạ) thì các bước khẩn cấp lên đầu. Dưới mỗi câu trả lời có mục “Nguồn tham khảo trong Knowledge Base”. Hướng dẫn báo cáo: tổng đài 156 hoặc nhắn tin `LD [số] [nội dung]` tới 5656, nospam.vncert.vn, tinnhiemmang.vn.

## 2i. Knowledge Base – thêm tài liệu cho AI học

Thư mục `backend/knowledge/`:
- `01_fraud_overview.md` … `11_chatbot_rules.md`, `12_scenarios.jsonl`, `13_fanpage_detection.md`: bộ **SAFE TRANSFER – AI Knowledge Base** (tổng quan, loại F01–F10, dấu hiệu, phân tích theo đối tượng, chấm điểm, quy trình 5 bước, mẫu trả lời, tình huống S01–S12, quy tắc an toàn, nguồn, Fanpage G1–G6).
- `tai-lieu-them/`: tài liệu gốc bạn gửi (PDF AIC 2026 Nhóm 3, hồ sơ Fanpage, tài liệu huấn luyện AI). **Muốn AI học thêm: chép file .pdf / .docx / .md / .txt vào thư mục này.** Máy chủ tự đọc lại khi file thay đổi, không cần khởi động lại.

Hệ thống tự làm 3 việc với mỗi tài liệu:
1. **Chia đoạn và tự phân loại** theo công cụ: Cuộc gọi/ghi âm, Tin nhắn/email, Website/link, Ảnh/hóa đơn, Mã QR, Số điện thoại, Tài khoản ngân hàng, Giao dịch, Mạng xã hội/Fanpage. Mỗi công cụ chỉ lấy kiến thức đúng loại của nó (ví dụ trang Cuộc gọi lấy đoạn về cuộc gọi giả danh).
2. **RAG**: SAFE AI và mọi trang kiểm tra tìm đoạn liên quan nhất (TF-IDF ký tự, chạy được cả khi không có mạng) và hiện ở mục “📚 Kiến thức liên quan”; khi có Groq, các đoạn này được đưa cho mô hình ngôn ngữ làm căn cứ.
3. **Trích câu mẫu lừa đảo** trong ngoặc kép (ví dụ “Anh chuyển tiền vào tài khoản tạm giữ…”) vào `data/kb_examples.jsonl`; lần huấn luyện sau tự gộp vào dữ liệu (cuộc gọi được nhân thêm bản kiểu giọng nói).

**Trang Quản trị** (`/quan-tri`): xem tài liệu và số đoạn theo từng loại, tải tài liệu lên, bấm “Huấn luyện lại”, thử tìm kiếm. Tải lên và huấn luyện lại cần đặt biến môi trường `ADMIN_KEY` (một mật khẩu tự chọn) trên backend rồi nhập đúng mã đó ở trang Quản trị.
> Lưu ý Render gói free: ổ đĩa bị xóa mỗi lần deploy lại, nên tài liệu tải qua trang Quản trị sẽ mất. Tài liệu muốn giữ lâu dài thì chép vào `backend/knowledge/tai-lieu-them/` và đẩy lên GitHub.

## 2k. Phân tích Ý ĐỒ, không chỉ dò từ khóa (tin nhắn, cuộc gọi, ghi âm, SAFE AI)

**Thư viện 20 kịch bản** `backend/knowledge/14_thu_vien_kich_ban.jsonl`, tổng hợp từ cảnh báo của Bộ Công an (24 thủ đoạn), NHNN, Báo Nhân Dân, VietNamNet, Bộ TT&TT và tài liệu PDF của nhóm. Mỗi kịch bản (K01–K20) có: diễn biến theo giai đoạn, câu thoại điển hình, **điểm mấu chốt**, cách xử lý, nguồn. Ví dụ: giả công an, "bắt cóc online" qua Zoom, giả ngân hàng xin OTP, tin nhắn thương hiệu giả, người thân vay gấp, giả giáo viên báo con cấp cứu, **trúng thưởng phải nộp phí/thuế trước**, quà nước ngoài bị "hải quan giữ", việc nhẹ lương cao, đầu tư, vay phí giải ngân, giả shipper, chuyển nhầm tiền, giả điện lực/phường xã/VNeID, "lấy lại tiền bị lừa", thuê tài khoản, shop đòi cọc, tống tiền, cuộc gọi nháy máy quốc tế, chiếm tài khoản MXH.

Cách phân tích (`backend/app/intent.py`):
1. Tách nội dung thành từng câu, gán **yếu tố ý đồ**: người nói tự nhận là ai, họ **yêu cầu** gì (chuyển tiền, nộp phí trước, đọc mã, cài app, chuyển tiền "để kiểm tra rồi hoàn lại"…), **hứa** gì, gây **áp lực** gì (hối thúc, đe dọa, giữ bí mật, cô lập).
2. Đối chiếu tổ hợp yếu tố với từng kịch bản + độ giống câu thoại điển hình → **lập luận** ("Người nói tự nhận là…, yêu cầu…, kèm áp lực… → khớp kịch bản K07…") và **trích nguyên văn câu làm bằng chứng**.
3. Có `GROQ_API_KEY`: mô hình ngôn ngữ đọc toàn bộ nội dung cùng 3 kịch bản gần nhất (RAG) và tự suy luận; câu trích dẫn nó đưa ra phải có thật trong nội dung, không thì bị loại. Không có khóa / lỗi mạng: dùng bước 1–2.
4. Điểm cuối = cao nhất giữa (ML + luật) và phân tích ý đồ – phân tích ý đồ không bao giờ hạ điểm.

Nhờ vậy bắt được câu **không có từ khóa rõ**, ví dụ "em gửi nhầm tin nhắn có mấy con số vào máy chị, chị đọc lại giúp em dãy số" (xin OTP) hay "anh chuyển toàn bộ qua tài khoản bên em kiểm tra xong em hoàn lại". Bộ kiểm thử thực tế nay có **76 câu** (thêm câu trúng thưởng/quà/vay/nhiệm vụ và câu không có từ khóa): hệ thống bắt **49/49 ca lừa đảo**, nhầm **2/27 câu bình thường** thành "Cần xác minh". Lưu ý trung thực: một số mẫu huấn luyện hợp lệ được viết sau khi xem các câu nhầm, nên con số này lạc quan hơn thực tế.

## 2l. Tra số điện thoại
- Loại số: di động, cố định (mã vùng 02x), tổng đài 1800/1900, số ngắn, số quốc tế (cảnh báo riêng các mã nước từng bị gọi nháy máy: +375, +371, +381, +370, +255…), đầu số chưa được cấp.
- Nhà mạng **cấp số ban đầu** theo đầu số (Viettel, VinaPhone, MobiFone, Vietnamobile, Gmobile, iTel 087, Wintel 055; Local dùng 089 và VNSKY dùng 0777 trên hạ tầng MobiFone). Số có thể đã **chuyển mạng giữ số**, nên ghi rõ là không chắc.
- Danh sách số tổng đài/khẩn cấp đã biết (113, 156, 5656, tổng đài nhà mạng, tổng đài 10 ngân hàng lớn). Nếu số hiện là tổng đài mà lại đòi OTP/chuyển tiền → cảnh báo giả mạo hiển thị.
- Ô "Người gọi nói gì?" để kết hợp nội dung cuộc gọi khi chấm điểm.
- **"Đã đăng ký chính chủ chưa?"**: nhà mạng không công khai tên chủ thuê bao của người khác, nên **không tra được** và hệ thống không giả lập kết quả. Trang hiển thị cách tự kiểm tra số của chính mình (soạn `TTTB <số CCCD>` gửi 1414, ứng dụng My Viettel / My VNPT / My MobiFone) và cách xác minh người gọi. Mọi nhà mạng trong danh sách đều được cấp phép; nhà mạng không quyết định số đó có lừa đảo hay không.

## 2m. Kiểm tra website (Tra cứu → Website)
Chạy song song: **tuổi tên miền** qua RDAP (rdap.org); tên miền **.vn** chưa có RDAP công khai nên dùng **ngày chứng chỉ SSL đầu tiên** trong nhật ký Certificate Transparency (crt.sh) và gợi ý tra tại tracuutenmien.gov.vn; **chứng chỉ SSL hiện tại** (ai cấp, ngày cấp, có xác thực tổ chức không); **chuỗi chuyển hướng**; **đọc nội dung trang**: ô nhập mật khẩu / OTP / số thẻ / CVV / PIN / CCCD, biểu mẫu gửi dữ liệu sang tên miền khác, link tải file .apk, nhắc tên ngân hàng nhưng tên miền không chính thức, lời mời trúng thưởng/đầu tư. Mỗi nhận định kèm bằng chứng; phần nào không tra được thì ghi "Không tra được". Chỉ truy cập http/https cổng 80/443, chặn địa chỉ nội bộ, giới hạn 600 KB / 8 giây.

## 2n. Kiểm tra trang mạng xã hội
Hệ thống thử đọc **phần công khai** của trang (thẻ og:title/description, chữ hiển thị). Facebook/TikTok thường bắt đăng nhập: khi đó kết quả ghi rõ "Không đọc được", không đoán. Người dùng có thể **dán bài đăng** hoặc **tải ảnh chụp trang** (đọc chữ bằng Groq vision, hoặc EasyOCR trên máy). Hệ thống đếm **bao nhiêu câu nói về tiền** (chuyển khoản, phí/cọc, trúng thưởng, đầu tư, tuyển CTV, vay, lấy lại tiền, xin OTP…), đối chiếu thư viện kịch bản và chấm theo G1–G6.

## 2o. Ảnh: tách 2 kết luận, từng tiêu chí, bản đồ vùng nghi sửa
- **Kết luận 1 – Có bị chỉnh sửa không?** E1 phần mềm chỉnh sửa trong metadata, E2 thời gian sửa khác thời gian chụp, E3 mức nén ELA, E4 nhiễu nền giữa các vùng, E5 bản đồ vùng cần xem kỹ, E6 AI thị giác (Groq).
- **Kết luận 2 – Có do AI tạo không?** A1 dấu vân tay AI trong file, A2 thông tin máy chụp, A3 nhiễu cảm biến / nền ảnh chụp màn hình, A4 phổ tần số, A5 kích thước mặc định công cụ AI, A6 mô hình học sâu (tùy chọn), A7 AI thị giác (Groq).
- Mỗi tiêu chí hiện **Có dấu hiệu / Không thấy dấu hiệu / Không áp dụng** kèm giải thích.
- **Bản đồ**: lớp vàng là mức nén (ELA), ô đỏ là vùng lệch hẳn phần còn lại. Chữ to, logo trên ảnh chụp màn hình cũng có thể bị tô, nên đây là **chỉ báo phụ để xem bằng mắt**, không tự kết luận.
- Tốc độ: các phép đo chạy song song, ảnh được thu nhỏ một lần (≤1600px), ảnh gửi Groq thu về ≤1280px, mô hình học sâu được giữ sẵn trong bộ nhớ. Phần đo trên máy khoảng 0,1–0,3 giây; thời gian còn lại là chờ Groq.

## 2q. Risk Engine 0–100, khung xác minh 3 chiều, dán ảnh chụp màn hình (đợt 7)

**Ba thành phần tách riêng.** AI Detection (bộ luật, thư viện 20 kịch bản, phân tích ý đồ, mô hình học máy, kiểm tra kỹ thuật) chỉ phát hiện và giải thích dấu hiệu. **Risk Engine** (`backend/app/risk_engine.py`) tính điểm. **Evidence Engine** lưu bằng chứng, nguồn, thời điểm, độ tin cậy (`backend/data/evidence.db`, xem lại qua `GET /api/evidence/{mã}`).

**Công thức** `R = Σ Wᵢ × Sᵢ / 4`, S từ 0 đến 4 (0 không phát hiện … 4 được xác minh rõ ràng). Tiêu chí không có dữ liệu ghi **“Chưa xác định”**, không tính bằng 0; kết quả báo thêm “điểm có thể lên tới …”. Dưới 50% trọng số có dữ liệu mà điểm thấp thì hiện **“Chưa đủ dữ liệu để kết luận”** chứ không báo an toàn.
Thang chung toàn site: **0–24 Rủi ro thấp, 25–49 Rủi ro trung bình, 50–74 Rủi ro cao, 75–100 Rủi ro rất cao**.

**Trọng số** nằm trong `backend/app/config/risk_weights.json` (sửa là có hiệu lực, tổng mỗi đối tượng phải bằng 100). Sáu bảng Số điện thoại, Số tài khoản, Mã QR, Website, Mạng xã hội, Email lấy đúng theo đặc tả. Tin nhắn và cuộc gọi chưa có trong đặc tả nên nhóm đề xuất thêm (Khớp kịch bản 40%, Giả danh 15–20%, OTP/mật khẩu 15%, Chuyển tiền 10–15%, Link 10%, Thúc ép 10%), cần chuyên gia hiệu chỉnh.

**Cảnh báo khẩn cấp** (không chờ đủ 75 điểm): đòi OTP / mật khẩu / thông tin thẻ / cài ứng dụng điều khiển máy; link nằm trong danh sách phishing đã xác minh. Nhóm thêm 2 trường hợp: giả danh công an / cơ quan yêu cầu chuyển tiền, và “cơ quan nhà nước” nhưng tài khoản nhận đứng tên cá nhân.

**Độ tin cậy** hiển thị riêng, không nhân vào điểm: Rất cao (nguồn chính thức / an ninh mạng chuyên môn), Cao (dữ liệu kỹ thuật kiểm chứng được, nhiều nguồn độc lập), Trung bình (nhiều phản ánh chưa xác minh), Thấp (một phản ánh hoặc AI suy luận).

**Ba chiều xác minh**, mỗi chiều 4 trạng thái *Đã xác minh / Cần xác minh / Có dấu hiệu lừa đảo / Không đủ dữ liệu*: **Hợp lệ** (đúng định dạng, tồn tại), **Chính chủ** (thuộc đúng người/tổ chức), **An toàn**. Không bao giờ gộp thành “an toàn” khi các chiều mâu thuẫn (vd tên chủ tài khoản khớp nhưng có cảnh báo).

Mỗi kết quả trả đủ 5 thông tin: kết quả xác minh, dấu hiệu, nguồn đối chiếu, thời điểm cập nhật, độ tin cậy + giới hạn.

| Công cụ | Thêm trong đợt này |
|---|---|
| Website | Danh tiếng **Google Safe Browsing** (đặt `GOOGLE_SAFE_BROWSING_KEY`, miễn phí, dùng phi thương mại) và danh sách **OpenPhish** (tự tải, lưu đệm 6 giờ). PhishTank không còn cấp khóa mới; nếu có file dữ liệu thì đặt `PHISHTANK_FILE`. |
| Email | Dán **header gốc** hoặc tải **file .eml**: đọc SPF/DKIM/DMARC do máy chủ nhận ghi, tra bản ghi SPF/DMARC/MX qua DNS (dnspython), tự kiểm chữ ký DKIM khi có đủ thư (dkimpy), so From / Reply-To / Return-Path, bắt link có chữ hiển thị khác link thật. |
| Số điện thoại | Nguồn danh sách tổng đài chính thức kèm ngày cập nhật, lịch sử phản ánh (thời gian, nội dung), cảnh báo số hiển thị có thể bị giả mạo. |
| Mạng xã hội | Hướng dẫn tự xem “Tính minh bạch của Trang” (Facebook không có API công khai), ô **website chính thức** để so link trên trang. |
| Mã QR | So **số tiền** và **tên người nhận** với khoản bạn định trả; nội dung chuyển khoản kiểu “nộp phí xác minh” bị đánh dấu. |
| Số tài khoản | Tra tên thụ hưởng qua dịch vụ được cấp phép là **tùy chọn** (`VIETQR_CLIENT_ID` + `VIETQR_API_KEY`, API tra cứu của VietQR.io, chưa thử với khóa thật). Không cấu hình thì chiều Chính chủ là “Không đủ dữ liệu”, trừ khi bạn nhập tên app ngân hàng hiển thị. |

**Ảnh chụp màn hình ở mọi công cụ.** Tin nhắn, Cuộc gọi, Giao dịch, Ảnh & hóa đơn, 6 tab Tra cứu và SAFE AI đều nhận ảnh: bấm chọn, **kéo thả**, hoặc **sao chép ảnh rồi nhấn Ctrl+V (⌘+V)** là gửi và phân tích luôn. Ảnh có chữ được đọc bằng Groq vision (cần `GROQ_API_KEY`) hoặc EasyOCR trên máy (`cai-them-ai.bat`); không có cả hai thì ô ảnh báo lỗi rõ ràng.

**Trang SAFE Risk Calculator** (`/risk-calculator`): chọn đối tượng, kéo thanh 0–4 cho từng tiêu chí, đánh dấu “Không có dữ liệu” để thấy điểm tối đa có thể. Đây là công cụ minh họa, không kết nối dữ liệu thật.

**Bộ kiểm thử thực tế** sau khi chuyển sang Risk Engine: 75/76 câu đúng, bắt đủ 49/49 câu lừa đảo, 1 tin bình thường bị “Rủi ro trung bình”. Bộ này nhỏ và do nhóm tự viết nên kết quả còn lạc quan.

## 2r. Tốc độ: máy chủ ngủ, tra cứu ngoài, đo thời gian

- **Máy chủ Render miễn phí tự ngủ** sau 15 phút không dùng; mở lại mất 30–60 giây. Có 2 cách xử lý:
  - Workflow `.github/workflows/keep-awake.yml` gọi `/api/health` mỗi 10 phút để máy chủ không ngủ. Địa chỉ mặc định là `https://safe-bank-ai-api.onrender.com`; đổi trong Settings → Secrets and variables → Actions → Variables → `BACKEND_URL`. Một máy chủ chạy suốt tháng dùng khoảng 744 trong 750 giờ miễn phí/tháng của Render. GitHub tự tắt lịch chạy nếu repo không có commit mới trong 60 ngày.
  - Web gọi `/api/health` ngay khi mở trang. Nếu máy chủ đang ngủ, góc màn hình hiện “Đang đánh thức máy chủ AI…” kèm thanh tiến trình.
- **Tra cứu ngoài chạy song song, có giới hạn thời gian** (`backend/app/net.py`). Các nguồn là RDAP, crt.sh, SSL, tải trang, DNS, Google Safe Browsing và Groq.
  - Nguồn nào quá hạn thì ghi “không tra được”, không chờ cộng dồn.
  - Thời gian chờ Groq tối đa 8 giây (`LLM_BUDGET_SECONDS`). Quá hạn thì dùng phân tích ý đồ bằng luật.
  - Danh sách OpenPhish tải ở nền.
  - Kết quả được lưu đệm: kết quả tốt giữ lâu, lỗi mạng chỉ giữ 2 phút.
- **Làm nóng**: khi khởi động, máy chủ chạy thử Knowledge Base và bộ phân tích ở nền. `/api/health` có `warm`, `warm_ms`, `uptime_s`.
- **Đo thời gian**: mọi phản hồi có header `X-Process-Time-Ms`; yêu cầu trên 3 giây được ghi vào log Render.

## 2j. Nhận diện Fanpage lừa đảo (Tra cứu → Mạng xã hội)
Nhập link, có thể thêm tên trang, nội dung bài/tin nhắn, tên người nhận tiền. Chấm 6 nhóm: G1 Danh tính (25đ), G2 Nội dung bài (20), G3 Giao dịch/thanh toán (20), G4 Tương tác (15), G5 Hành vi trang (15), G6 Báo cáo cộng đồng (5). Từ đợt 7, điểm cuối cùng của trang do Risk Engine tính theo bảng E (mục 2q); các nhóm G1–G6 vẫn hiển thị để giải thích. Kết quả tách **dữ liệu quan sát được** và **suy luận**, kèm giới hạn (không xem được lịch sử đổi tên, số người theo dõi thật…). Trang mới lập hay ít tương tác không tự nó là bằng chứng lừa đảo.

### Biến môi trường Groq (tùy chọn)
| Biến | Mặc định | Dùng cho |
|---|---|---|
| `GROQ_API_KEY` | (trống) | Bật Groq cho ghi âm, đọc ảnh, chatbot |
| `GROQ_MODEL` | `whisper-large-v3` | Ghi âm |
| `GROQ_VISION_MODEL` | `qwen/qwen3.8-27b` | Đọc ảnh giao dịch / bill (đổi nếu Groq ngừng mô hình này) |
| `GROQ_CHAT_MODEL` | (danh sách ở trên) | Chatbot |
| `GOOGLE_SAFE_BROWSING_KEY` | (trống) | Danh tiếng website / link (mục 2q) |
| `OPENPHISH_FEED_URL` | `https://openphish.com/feed.txt` | Danh sách phishing cộng đồng |
| `PHISHTANK_FILE` | (trống) | File danh sách PhishTank (nếu có) |
| `VIETQR_CLIENT_ID`, `VIETQR_API_KEY` | (trống) | Tra tên thụ hưởng qua dịch vụ cấp phép (tùy chọn) |

---

## 3. Deploy lên Internet (miễn phí)

Thứ tự: **đưa code lên GitHub → deploy backend lên Render → deploy frontend lên Vercel**.

### Bước 1 – Đưa code lên GitHub
1. Tạo tài khoản https://github.com, bấm **New repository**, đặt tên `safe-bank-ai`.
2. Cách dễ nhất: trong repository mới, bấm **uploading an existing file**, kéo thả toàn bộ nội dung thư mục `safe-bank-ai` (trừ `frontend/node_modules`, `frontend/.next`, `.venv` nếu có) → **Commit changes**.
   Hoặc dùng Git:
   ```bash
   git init && git add . && git commit -m "SAFE BANK AI"
   git branch -M main
   git remote add origin https://github.com/<ten-ban>/safe-bank-ai.git
   git push -u origin main
   ```

### Bước 2 – Backend trên Render
1. Đăng nhập https://render.com bằng GitHub.
2. Chọn **New → Blueprint**, chọn repository `safe-bank-ai`. Render đọc file `render.yaml` và tự cấu hình. Bấm **Apply**.
   (Nếu muốn làm tay: **New → Web Service**, Root Directory = `backend`, Runtime = Python,
   Build Command = `pip install -r requirements.txt && python -m app.train`,
   Start Command = `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, thêm biến `PYTHON_VERSION = 3.12.8`.)
3. Chờ build xong (~3–5 phút), copy địa chỉ dạng `https://safe-bank-ai-api.onrender.com`.
4. Kiểm tra: mở `https://safe-bank-ai-api.onrender.com/api/health` thấy `{"status":"ok"}` là được.

> Gói miễn phí của Render sẽ “ngủ” sau 15 phút không dùng; lần gọi đầu tiên mất khoảng 50 giây để thức dậy. **Trước khi thuyết trình, hãy mở trang `/api/health` 1–2 phút trước** để server sẵn sàng.

### Bước 3 – Frontend trên Vercel
1. Đăng nhập https://vercel.com bằng GitHub → **Add New → Project** → chọn `safe-bank-ai`.
2. **Root Directory**: bấm Edit, chọn `frontend`. Framework tự nhận Next.js.
3. Mở **Environment Variables**, thêm:
   - Name: `NEXT_PUBLIC_API_URL`
   - Value: địa chỉ backend Render ở Bước 2 (vd `https://safe-bank-ai-api.onrender.com`, không có dấu `/` ở cuối)
4. Bấm **Deploy**. Xong sẽ có địa chỉ dạng `https://safe-bank-ai.vercel.app`.
5. (Khuyến nghị) Quay lại Render → Environment → đặt `ALLOWED_ORIGINS` = địa chỉ Vercel vừa có, rồi Save để chỉ trang web của nhóm gọi được API.

> Nếu đổi `NEXT_PUBLIC_API_URL` sau khi deploy, cần vào Vercel → Deployments → **Redeploy** thì mới có hiệu lực.

### Bước 4 (tùy chọn) – Lưu lịch sử bằng Supabase
Không có Supabase web vẫn chạy bình thường (lịch sử lưu tạm trong bộ nhớ, mất khi server khởi động lại).
1. Tạo project tại https://supabase.com.
2. Vào **SQL Editor**, dán nội dung file `backend/supabase.sql` → **Run**.
3. Vào **Project Settings → API**, copy **Project URL** và khóa **service_role**.
4. Trên Render → Environment, thêm `SUPABASE_URL` và `SUPABASE_KEY` (khóa service_role) → Save.
   Trang “Cách hoạt động” sẽ hiện “Lưu trữ: Supabase”.

> Khóa service_role chỉ đặt ở backend (Render), **không bao giờ** đưa vào frontend hay lên GitHub.

---

## 4. Cách AI hoạt động

```
Người dùng nhập dữ liệu
   → Chuẩn hóa (chữ thường, bỏ dấu tiếng Việt để bắt cả tin “không dấu”), tách link
   → Mô hình ML dự đoán xác suất lừa đảo  +  Bộ luật phát hiện hơn 25 nhóm dấu hiệu (giải thích được)
   → Ghép dấu hiệu thành kịch bản (giả công an + chuyển tiền, người thân cấp cứu + chuyển tiền…) → điểm sàn
   → Điểm rủi ro 0–100 → Rủi ro thấp (0–29) / Cần xác minh (30–59) / Rủi ro cao (60–79) / Rủi ro rất cao (80–100)
   → Danh sách dấu hiệu + bằng chứng + từ khóa AI chú ý + đề xuất xử lý
```

- **Kịch bản (mới)**: trước đây ghi âm có nhiều từ khóa vẫn ra thấp vì điểm bị pha loãng (55% ML + 45% luật). Nay khi các dấu hiệu khớp một kịch bản đã biết, điểm không thấp hơn mức sàn: xin OTP / cài app điều khiển / giả công an + chuyển tiền → ≥ 85; người thân + chuyển tiền, ngân hàng + chuyển tiền, tống tiền → ≥ 80; giữ bí mật + chuyển tiền → ≥ 75; đầu tư, việc nhẹ lương cao, “lấy lại tiền bị lừa” → ≥ 70; 4 nhóm dấu hiệu khác nhau trở lên → ≥ 65. Câu phủ định (“không yêu cầu chuyển tiền”, “không cung cấp OTP”) được nhận ra và không tính.
- **Dữ liệu cuộc gọi**: 3.016 mẫu (1.513 lừa đảo, 1.503 bình thường), một nửa viết theo kiểu giọng nói đã chuyển thành chữ (chữ thường, không dấu câu, từ đệm “ờ, à, dạ”, “ô tê pê”) để khớp với bản ghi âm thật; 35% có câu chào hỏi đầu cuộc gọi; thêm 20 kịch bản từ tài liệu PDF và 10 cuộc gọi hợp lệ dễ nhầm.
- **Bộ kiểm thử kịch bản thực tế** `backend/data/bo_kiem_thu_thuc_te.jsonl`: 49 câu nhóm tự viết (cuộc gọi, tin nhắn, kiểu giọng nói, tin hợp lệ dễ nhầm). Bỏ 6 câu trùng tài liệu huấn luyện còn 43; hệ thống đúng 43/43. Đây là bộ nhỏ, chưa phải kiểm định thực tế.
- **Tin nhắn / cuộc gọi**: 55% xác suất từ mô hình NLP + 45% điểm luật. 13 nhóm dấu hiệu: xin OTP, đòi mật khẩu/CVV, thúc giục, đe dọa khóa, trúng thưởng, yêu cầu chuyển tiền, giả danh cơ quan, giả danh ngân hàng, cài app điều khiển, giữ bí mật, sinh trắc học/định danh, việc nhẹ lương cao, kéo sang Zalo/Telegram. Có cả dấu hiệu an toàn (lời nhắc “không chia sẻ OTP”, hướng dẫn về kênh chính thức) làm giảm điểm.
- **Đường link**: 12 đặc trưng (độ dài, IP, đuôi tên miền rẻ, link rút gọn, tên miền nhái/lồng ghép, HTTPS, danh sách tên miền chính thức…).
- **Giao dịch**: tỷ lệ số tiền so với trung bình, giờ giao dịch, người nhận mới, tuổi tài khoản nhận, số giao dịch 24h, thiết bị mới, vị trí lạ, nội dung khẩn cấp, đang nghe điện thoại.

### Kết quả kiểm thử (dữ liệu giả lập, tách 80% huấn luyện / 20% kiểm thử)

| Mô hình | Accuracy | F1 |
|---|---|---|
| Tin nhắn | 96,9% | 97,0% |
| Đường link | 100% | 100% |
| Cuộc gọi (có dữ liệu kiểu giọng nói, khó hơn) | 96,5% | 96,5% |
| Giao dịch | 99,1% | 97,5% |

Số liệu chi tiết (precision, recall, ROC-AUC, ma trận nhầm lẫn) nằm trong `backend/models/metrics.json` sau khi huấn luyện, và hiển thị ở trang **Cách hoạt động**.
**Khi thuyết trình nên nói rõ**: số liệu cao vì dữ liệu giả lập có mẫu rõ ràng; với dữ liệu thực tế cần thu thập thêm và độ chính xác sẽ thấp hơn. Đây là hướng phát triển tiếp theo.

### Bổ sung dữ liệu thật
Đặt thêm file CSV vào `backend/data/` rồi chạy lại `python -m app.train`:
- `sms_real.csv`, `calls_real.csv`: cột `text,label` (label 1 = lừa đảo, 0 = bình thường)
- `urls_real.csv`: cột `url,label`
- `transactions_real.csv`: cột như file `transactions_synthetic.csv` (chạy `python -m app.data_gen` để xem mẫu)

### Huấn luyện trên Google Colab
Mở `backend/train_colab.ipynb` trên https://colab.research.google.com, làm theo hướng dẫn trong notebook.

---

## 5. API

| Phương thức | Đường dẫn | Dữ liệu gửi |
|---|---|---|
| POST | `/api/scam-check` | `{"text": "...", "url": "..."}` |
| POST | `/api/trust-check` | `{"transcript": "...", "caller": "0912..."}` |
| POST | `/api/trust-check/audio` | form-data: `file` (mp3, m4a, wav, ogg, webm, aac, amr…, tối đa 25MB / 10 phút), `caller` (tùy chọn) |
| POST | `/api/statement-check` | form-data: `file` (CSV, Excel, PDF, PNG/JPG), tùy chọn `avg_amount`, `recipient_age_days`, `new_recipient`, `new_device`, `on_call`, `location_change` |
| POST | `/api/image-check` | form-data: `file` (JPG, PNG, WEBP) |
| POST | `/api/fraud-check` | `{"amount", "avg_amount", "hour", "new_recipient", "recipient_age_days", "tx_last_24h", "new_device", "location_change", "on_call", "note"}` |
| POST | `/api/bill-check` | form-data: `file` (ảnh bill) |
| POST | `/api/check/phone` | `{"phone": "...", "context": "(tùy chọn) người gọi nói gì"}` |
| POST | `/api/check/account` | `{"account", "bank", "expected_name", "shown_name", "note", "amount"}` |
| POST | `/api/check/qr` | form-data: `file` (ảnh QR) hoặc `text`, tùy chọn `expected_name`, `expected_amount`, `purpose` |
| POST | `/api/check/social` | `{"link", "page_name", "content", "beneficiary", "official_site"}` |
| POST | `/api/check/social-image` | form-data: `file` (ảnh chụp trang), tùy chọn `link`, `page_name`, `content`, `beneficiary` |
| POST | `/api/check/website` | `{"url": "..."}` |
| POST | `/api/check/email` | `{"sender", "subject", "body"}` |
| POST | `/api/check/email-raw` | form-data: `file` (.eml) hoặc `raw` (header gốc) |
| POST | `/api/ocr` | form-data: `file` (ảnh chụp màn hình) → chữ trong ảnh |
| GET | `/api/risk/config` | Bộ trọng số Risk Engine |
| GET | `/api/evidence/{id}` | Bằng chứng đã lưu của một lần kiểm tra |
| POST | `/api/reports` | `{"type", "value", "category", "description"}` |
| GET | `/api/reports/stats` | Số liệu báo cáo (đã che bớt) |
| POST | `/api/chat` | `{"message": "...", "history": [{"role", "content"}]}` |
| GET | `/api/knowledge/status` | Tài liệu trong Knowledge Base, số đoạn theo từng loại |
| GET | `/api/knowledge/search?q=...&domain=call` | Tìm đoạn kiến thức liên quan |
| POST | `/api/admin/knowledge` | form-data `file`, header `X-Admin-Key` |
| POST / GET | `/api/admin/retrain` | Huấn luyện lại (header `X-Admin-Key`) / xem trạng thái |
| GET | `/api/metrics` | Kết quả kiểm thử mô hình |
| GET | `/api/stats` | Thống kê lượt kiểm tra |
| GET | `/api/health` | Kiểm tra server |

---

## 6. Gợi ý kịch bản demo (3–5 phút)
1. **Trang chủ** – giới thiệu vấn đề, lưới “Bạn muốn kiểm tra điều gì?” và mô hình 3 lớp.
2. **AI Scam Checker** – bấm ví dụ “Tin giả mạo ngân hàng” → Rủi ro cao, chỉ ra link .xyz, đe dọa khóa tài khoản. Sau đó bấm “Tin OTP thật” → Rủi ro thấp, nhận ra lời nhắc bảo mật.
3. **Trust Check** – “Giả danh công an” → cảnh báo giả danh, yêu cầu giữ bí mật, số di động cá nhân. Sau đó chuyển sang tab **Tải ghi âm**, tải một đoạn ghi âm cuộc gọi giả lập (nhóm tự đóng vai và thu âm bằng điện thoại) để thấy AI nghe và phân tích.
4. **Fraud Detection** – bấm “Sao kê mẫu (Excel)” → Phân tích: 52 giao dịch, AI đánh dấu đỏ 3 giao dịch chuyển tiền lúc nửa đêm vào “tài khoản tạm giữ/an toàn”, các khoản cà phê, Grab là Rủi ro thấp. Thử thêm “Ảnh chụp giao dịch mẫu”.
5. **Kiểm tra ảnh AI** – “Dùng ảnh AI mẫu” → phát hiện thông số sinh ảnh Stable Diffusion; giải thích bản đồ ELA và giới hạn của công nghệ.
6. **Tra cứu** – tab Mã QR, bấm “QR nộp phí xác minh” → Rủi ro cao (tài khoản trong danh sách mẫu, nội dung thúc giục). Tab Số tài khoản, bấm “Công an nhưng tên cá nhân” → Rủi ro cao.
7. **Ảnh & hóa đơn → Ảnh hóa đơn** – “Bill giả mẫu” → phát hiện Photoshop, nhấn mạnh cách xác minh bằng số dư.
8. **SAFE AI** – bấm câu gợi ý “Kiểm tra số 0123456789”, sau đó gõ “nó bảo đọc mã OTP 123456” → SAFE AI tự che OTP, cảnh báo Rủi ro cao.
9. **Báo cáo** – gửi 1 báo cáo, quay lại Tra cứu thấy lớp “Cộng đồng” tăng.
10. **Anti-Scam Game** – mời ban giám khảo chơi 2–3 câu.
11. **Cách hoạt động** – bảng kết quả kiểm thử, công nghệ, cách tính điểm.

---

*Lưu ý: SAFE BANK AI là sản phẩm học thuật, không thay thế cảnh báo chính thức của ngân hàng và cơ quan chức năng. Dữ liệu người dùng nhập chỉ lưu 80 ký tự đầu để thống kê.*

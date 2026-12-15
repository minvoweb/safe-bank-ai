# SAFE BANK AI – Trợ lý an toàn số trong ngân hàng

Nền tảng web ứng dụng AI hỗ trợ **phát hiện, cảnh báo và phòng tránh lừa đảo** trong ngân hàng số. Đây là **bản demo phục vụ cuộc thi**: mô hình được huấn luyện trên dữ liệu giả lập, không phải hệ thống ngân hàng thật.

| Chức năng | Mô tả | Mô hình |
|---|---|---|
| **AI Scam Checker** | Phân tích tin nhắn, đường link lừa đảo | TF-IDF (từ + ký tự) + Logistic Regression; Random Forest cho URL |
| **Fraud Detection** | Phát hiện giao dịch chuyển tiền bất thường | Random Forest + Isolation Forest |
| **Trust Check** | Phân tích cuộc gọi (gõ nội dung, **tải file ghi âm** hoặc **ghi âm trực tiếp**), cảnh báo giả danh | Whisper (giọng nói → văn bản) + TF-IDF + Logistic Regression + bộ luật |
| **Anti-Scam Game** | 10 tình huống mô phỏng lừa đảo, tính điểm và combo | (giao diện) |

Mỗi lần kiểm tra trả về **mức rủi ro Thấp / Trung bình / Cao**, điểm rủi ro 0–100, **danh sách dấu hiệu đáng ngờ kèm bằng chứng**, từ khóa AI chú ý và **đề xuất xử lý**.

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
│   │   └── speech.py        # Chuyển ghi âm thành văn bản tiếng Việt (faster-whisper)
│   ├── tests/test_api.py    # Kiểm thử tự động (pytest)
│   ├── train_colab.ipynb    # Notebook huấn luyện trên Google Colab
│   ├── supabase.sql         # Lệnh tạo bảng trên Supabase
│   └── requirements.txt
├── frontend/                # Next.js + React + Tailwind CSS
│   └── src/app/             # Trang chủ, scam-checker, fraud-detection, trust-check, game, about
├── screenshots/             # Ảnh chụp màn hình demo
├── render.yaml              # Cấu hình deploy backend lên Render
└── chay-backend.bat / chay-frontend.bat   # Chạy nhanh trên Windows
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
pytest -q          # 11 bài kiểm thử: tin lừa đảo/an toàn, link, cuộc gọi, ghi âm, giao dịch, thống kê
```

---

## 2b. Phân tích file ghi âm cuộc gọi (Trust Check)

Trang **Trust Check** có 3 cách nhập:
- **✍️ Nhập nội dung**: gõ lại lời người gọi.
- **📁 Tải ghi âm**: chọn file ghi âm cuộc gọi (mp3, m4a, wav, ogg, aac, amr…; tối đa 25MB, 10 phút).
- **🎙️ Ghi âm trực tiếp**: bật loa ngoài cuộc gọi (hoặc phát đoạn ghi âm) gần micro máy tính, bấm ghi âm, bấm dừng là AI phân tích.

Cách hoạt động: file ghi âm → **Whisper** (mô hình nhận dạng giọng nói mã nguồn mở của OpenAI, bản `faster-whisper` chạy trên CPU) chuyển thành văn bản tiếng Việt → mô hình Trust Check phân tích như bình thường. Kết quả hiện cả **nội dung AI nghe được theo từng mốc thời gian**. Nếu AI nghe sai vài chữ, chuyển sang tab “Nhập nội dung” (văn bản đã được điền sẵn) để sửa rồi phân tích lại.

- **Miễn phí, chạy ngay trên máy**, không cần API key, không cần cài ffmpeg.
- **Lần đầu** phân tích ghi âm, máy cần có Internet để tự tải mô hình giọng nói (khoảng 460MB với mô hình `small`). Mất 1–3 phút, các lần sau dùng lại. **Nên chạy thử một lần trước buổi thi.**
- Tốc độ: trên laptop thường, 1 phút ghi âm mất khoảng 15–40 giây để chuyển thành văn bản.
- Đổi mô hình bằng biến môi trường `WHISPER_MODEL` (`tiny`, `base`, `small`, `medium`). `small` là mặc định, nghe tiếng Việt khá tốt. Máy yếu có thể dùng `base` (nhanh hơn, kém chính xác hơn). Windows: trước khi chạy backend gõ `set WHISPER_MODEL=base`.
- Trên Render gói miễn phí (RAM 512MB), `render.yaml` đã đặt sẵn `WHISPER_MODEL=base`. Máy chủ miễn phí yếu nên phân tích ghi âm online sẽ chậm. **Khi demo phần ghi âm, nên chạy trên laptop.**
- Trình duyệt chỉ cho dùng micro khi trang chạy ở `localhost` hoặc `https://` (Vercel là https nên dùng được).

---

## 2c. Cập nhật từ bản cũ

Nếu đã chạy bản trước trên máy:
1. Tắt 2 cửa sổ backend/frontend đang chạy (Ctrl + C, hoặc đóng cửa sổ).
2. Giải nén file zip mới, **chép đè** lên thư mục `safe-bank-ai` cũ (chọn “Replace”). Giữ nguyên các thư mục `.venv` và `node_modules` để khỏi cài lại từ đầu.
3. Chạy lại `chay-backend.bat` (tự cài thêm thư viện mới `faster-whisper`), rồi `chay-frontend.bat`.

Nếu dùng **Claude Code** trên máy, chỉ cần nói: *“Giải nén file SAFE_BANK_AI_source.zip mới đè lên thư mục safe-bank-ai, chạy `pip install -r requirements.txt` trong backend bằng môi trường .venv, rồi khởi động lại backend và frontend.”*

Nếu đã đưa lên GitHub/Render/Vercel: chép code mới vào repository rồi commit, Render và Vercel tự deploy lại. Nếu tạo service Render thủ công thì thêm biến `WHISPER_MODEL = base`.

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
   → Mô hình ML dự đoán xác suất lừa đảo  +  Bộ luật phát hiện 13 nhóm dấu hiệu (giải thích được)
   → Điểm rủi ro 0–100 → Thấp (<35) / Trung bình (35–64) / Cao (≥65)
   → Danh sách dấu hiệu + bằng chứng + từ khóa AI chú ý + đề xuất xử lý
```

- **Tin nhắn / cuộc gọi**: 55% xác suất từ mô hình NLP + 45% điểm luật. 13 nhóm dấu hiệu: xin OTP, đòi mật khẩu/CVV, thúc giục, đe dọa khóa, trúng thưởng, yêu cầu chuyển tiền, giả danh cơ quan, giả danh ngân hàng, cài app điều khiển, giữ bí mật, sinh trắc học/định danh, việc nhẹ lương cao, kéo sang Zalo/Telegram. Có cả dấu hiệu an toàn (lời nhắc “không chia sẻ OTP”, hướng dẫn về kênh chính thức) làm giảm điểm.
- **Đường link**: 12 đặc trưng (độ dài, IP, đuôi tên miền rẻ, link rút gọn, tên miền nhái/lồng ghép, HTTPS, danh sách tên miền chính thức…).
- **Giao dịch**: tỷ lệ số tiền so với trung bình, giờ giao dịch, người nhận mới, tuổi tài khoản nhận, số giao dịch 24h, thiết bị mới, vị trí lạ, nội dung khẩn cấp, đang nghe điện thoại.

### Kết quả kiểm thử (dữ liệu giả lập, tách 80% huấn luyện / 20% kiểm thử)

| Mô hình | Accuracy | F1 |
|---|---|---|
| Tin nhắn | 96,9% | 96,9% |
| Đường link | 100% | 100% |
| Cuộc gọi | 98,6% | 98,6% |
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
| POST | `/api/fraud-check` | `{"amount", "avg_amount", "hour", "new_recipient", "recipient_age_days", "tx_last_24h", "new_device", "location_change", "on_call", "note"}` |
| GET | `/api/metrics` | Kết quả kiểm thử mô hình |
| GET | `/api/stats` | Thống kê lượt kiểm tra |
| GET | `/api/health` | Kiểm tra server |

---

## 6. Gợi ý kịch bản demo (3–5 phút)
1. **Trang chủ** – giới thiệu vấn đề và 4 chức năng.
2. **AI Scam Checker** – bấm ví dụ “Tin giả mạo ngân hàng” → Rủi ro Cao, chỉ ra link .xyz, đe dọa khóa tài khoản. Sau đó bấm “Tin OTP thật” → Rủi ro Thấp, nhận ra lời nhắc bảo mật.
3. **Trust Check** – “Giả danh công an” → cảnh báo giả danh, yêu cầu giữ bí mật, số di động cá nhân. Sau đó chuyển sang tab **Tải ghi âm**, tải một đoạn ghi âm cuộc gọi giả lập (nhóm tự đóng vai và thu âm bằng điện thoại) để thấy AI nghe và phân tích.
4. **Fraud Detection** – so sánh “Giao dịch thường ngày” (Thấp) với “Bị lừa chuyển tài khoản an toàn” (Cao).
5. **Anti-Scam Game** – mời ban giám khảo chơi 2–3 câu.
6. **Cách hoạt động** – bảng kết quả kiểm thử, công nghệ, cách tính điểm.

---

*Lưu ý: SAFE BANK AI là sản phẩm học thuật, không thay thế cảnh báo chính thức của ngân hàng và cơ quan chức năng. Dữ liệu người dùng nhập chỉ lưu 80 ký tự đầu để thống kê.*

# Motion Synchronization Evaluation Dashboard - Master Prompt

*Bạn có thể sử dụng Prompt dưới đây để gửi cho bất kỳ AI (LLM) nào nhằm tái tạo lại hoặc phát triển tiếp dự án này.*

---

**Context & Role:**
Bạn là một Kỹ sư Phần mềm và Chuyên gia UX/UI. Nhiệm vụ của bạn là lập trình một ứng dụng Web (Motion Synchronization Evaluation Dashboard) để quản lý, lưu trữ tham số và đánh giá mức độ đồng bộ chuyển động trong không gian 6 bậc tự do (6-DOF) trên bệ mô phỏng CKAS.

**Mục tiêu của phần mềm:**
Tạo ra một hệ thống thu thập dữ liệu khép kín chuyên biệt: (1) Cấu hình chi tiết các tham số của thuật toán Classical Washout Filter -> (2) Ghi nhận cảm nhận chủ quan của người dùng về tính đồng bộ giữa chuyển động vật lý và hình ảnh mô phỏng -> (3) Trực quan hóa dữ liệu để tìm ra vùng tham số tương đương và tối ưu nhất.

**Công nghệ sử dụng (Tech Stack):**
- Framework: Vite, React, TypeScript.
- Styling & UI: Tailwind CSS v4, thư viện `shadcn/ui` (Card, Button, Input, Slider, RadioGroup, Checkbox).
- Quản lý trạng thái (State): `zustand` (có sử dụng middleware `persist` lưu vào localStorage).
- Biểu đồ: `recharts` (Scatter Plot).
- Khác: `qrcode.react` (Sinh mã QR), `react-router-dom`.

**Cấu trúc Giao diện và Tính năng Yêu cầu (Core Modules):**

### 1. Module Kỹ sư (Engineer Dashboard) - `Desktop View`
- Cấu hình 24 tham số của thuật toán Washout Filter, chia làm 3 nhóm: Translational, Rotational, Tilt Coordination. Mỗi tham số có 3 thuộc tính: Scale, Damping, và Frequency.
- **Tính năng A/B Tune (Manual Tune):** Cho phép Kỹ sư chọn (tick checkbox) vào một số tham số cụ thể để ghi đè thành 2 biến thể (Variant A và Variant B) để tiến hành so sánh.
- **Tính năng Delegate to Mobile:** Cho phép Kỹ sư ủy quyền các tham số cụ thể, đẩy chúng sang màn hình của Tester để Tester tự tinh chỉnh.
- **Cấu hình Hàm mục tiêu (Cost Function Weights):** Form nhập trọng số cho thuật toán tối ưu, bao gồm các tiêu chí: 
  1. RMSE (Sai số)
  2. False Cues (Cảm giác giả)
  3. Phase Lag (Độ trễ pha)
  4. Workspace Penalty (Giới hạn hành trình)
  5. Hạn chế sai số Angular Velocity dưới ngưỡng cảm nhận (0.1 rad/s)
  6. Hạn chế sai số Angular Acceleration dưới ngưỡng (0.2 rad/s²)
  7. Tỷ lệ giữa tịnh tiến vật lý / mô phỏng lớn hơn một giá trị nhất định (mặc định 0.4).
- **Mạng LAN & QR Code:** Cấu hình Vite `--host` để chia sẻ qua LAN. Tích hợp nút tạo QR code hiển thị địa chỉ IP cục bộ để Tester dùng điện thoại/tablet quét mã truy cập.

### 2. Module Đánh giá (Tester Interface) - `Mobile/Tablet View`
Giao diện phải to, rõ ràng, thiết kế tối giản, dễ thao tác cảm ứng khi Tester đang ngồi trong buồng lái mô phỏng.
- **Chế độ Đánh giá A/B:** 
  - Lần lượt chạy và xác nhận "Completed Run A", sau đó "Completed Run B".
  - So sánh trực tiếp: Lượt chạy nào tốt hơn (A, B, hay Equal).
  - Chấm điểm trên thang Likert 7 bậc: Độ đồng bộ (Synchronization) và Cảm giác giả (False Cues).
  - Thang điểm mức độ say xe MISC từ 0 đến 6 (0: Bình thường, 6: Nôn mửa).
- **Chế độ Guided Tuning:**
  - Hiển thị các thanh trượt (Sliders) khổng lồ tương ứng với các tham số đã được Kỹ sư ủy quyền.
  - Tester vừa trượt thanh điều khiển, dữ liệu vừa được đẩy Real-time về Base Config.
  - Nút **"PSO Suggest"**: Nhấn vào để gọi thuật toán PSO (sử dụng trọng số cấu hình từ Kỹ sư) tự động sinh ra giá trị tối ưu mới để Tester đánh giá thử.

### 3. Module Phân tích (Analytics Dashboard)
- Hiển thị danh sách bảng (Table) các lượt đánh giá đã thực hiện.
- **Biểu đồ phân tán (Scatter Chart):**
  - Trục X: False Cue Score.
  - Trục Y: Synchronization Score.
  - Kích thước điểm / Trục Z: MISC Score (Mức độ say xe).
  - **Reference Areas:** Biểu đồ phải có vùng màu nền để trực quan hóa mức độ Fidelity: Xanh lá (High Fidelity), Vàng (Medium Fidelity), Đỏ (Low Fidelity).
- **Xuất file:** Nút export dữ liệu ra định dạng `.csv` và `.json` với quy tắc đặt tên file tự động theo thời gian: `mca_evaluation_YYYY-MM-DDTHH-mm-ss`.

---
*Yêu cầu triển khai: Viết code sạch, chia component rõ ràng. Ưu tiên sử dụng Tailwind thay vì viết CSS thuần. Luôn bắt đầu bằng việc thiết kế store Zustand, sau đó mới đi vào UI.*

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export default function UserGuide() {
  return (
    <div className="max-w-4xl mx-auto pb-12">
      <h1 className="text-3xl font-bold tracking-tight mb-6">Hướng Dẫn Sử Dụng (User Guide)</h1>
      
      <div className="space-y-8">
        <Card>
          <CardHeader>
            <CardTitle className="text-2xl text-primary">1. Tổng Quan Hệ Thống</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-muted-foreground leading-relaxed">
            <p>
              <strong>Motion Synchronization Evaluation Dashboard</strong> là hệ thống quản lý, lưu trữ tham số và đánh giá mức độ đồng bộ chuyển động trong không gian 6 bậc tự do (6-DOF) dành cho bệ mô phỏng CKAS.
            </p>
            <p>Hệ thống chia làm hai phân hệ chính:</p>
            <ul className="list-disc pl-6 space-y-2">
              <li><strong>Engineer Dashboard (Dành cho Kỹ sư):</strong> Điều khiển thuật toán Washout Filter, thiết lập thông số, phân phối cấu hình và theo dõi phân tích dữ liệu.</li>
              <li><strong>Tester Interface (Dành cho Người lái):</strong> Giao diện trên thiết bị di động (Mobile/Tablet) để đánh giá A/B, tự tinh chỉnh tham số, và nộp báo cáo điểm số.</li>
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-2xl text-primary">2. Chức Năng Của Kỹ Sư (Engineer)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-muted-foreground leading-relaxed">
            <h3 className="font-bold text-lg text-foreground">A. Cấu hình thuật toán Washout Filter</h3>
            <p>Kỹ sư có thể tinh chỉnh 24 tham số chia làm 3 nhóm: Translational, Rotational, Tilt Coordination. Mỗi tham số bao gồm Scale, Damping, và Frequency.</p>
            
            <h3 className="font-bold text-lg text-foreground mt-6">B. Tạo bài Test A/B</h3>
            <p>Tích vào ô <strong>A/B Tune</strong> bên cạnh một tham số để thiết lập hai giá trị khác nhau (Variant A và Variant B). Bấm nút <code>Start A/B Test Session</code> để đẩy cấu hình này sang cho Tester trải nghiệm.</p>

            <h3 className="font-bold text-lg text-foreground mt-6">C. Ủy quyền tinh chỉnh (Delegate to Mobile)</h3>
            <p>Tích vào ô <strong>Delegate to Mobile</strong>, sau đó nhấn <code>Start Guided Tuning</code>. Tham số này sẽ được chuyển thành một thanh trượt (slider) siêu lớn bên màn hình của Tester, cho phép Tester tự vuốt để cảm nhận sự thay đổi theo thời gian thực.</p>

            <h3 className="font-bold text-lg text-foreground mt-6">D. Kết nối với thiết bị của Tester</h3>
            <p>Ấn nút <code>Share with Mobile</code>. Hệ thống sẽ hiển thị địa chỉ IP nội bộ và Mã QR. Tester chỉ cần mở camera điện thoại quét mã này để vào trực tiếp màn hình đánh giá mà không cần cài đặt App.</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-2xl text-primary">3. Chức Năng Của Người Thử Nghiệm (Tester)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-muted-foreground leading-relaxed">
            <h3 className="font-bold text-lg text-foreground">A. Đánh giá A/B</h3>
            <p>Khi Kỹ sư gửi bài test, màn hình sẽ yêu cầu chạy thử Variant A. Sau khi chạy xong, bấm "Completed Run A" rồi tiếp tục chạy Variant B. Cuối cùng, Tester trả lời các câu hỏi đánh giá trực quan (Likert 7 điểm) và mức độ say xe (MISC).</p>
            
            <h3 className="font-bold text-lg text-foreground mt-6">B. Tự điều chỉnh tham số (Guided Tuning) & PSO</h3>
            <p>Trong chế độ Guided Tuning, Tester được quyền tự kéo thanh trượt để chỉnh tham số. Bất cứ khi nào Tester thả tay, bệ mô phỏng sẽ áp dụng ngay thông số mới.</p>
            <p>Nút <strong>💡 PSO Suggest</strong> là công cụ Trí Tuệ Nhân Tạo (sử dụng thuật toán Particle Swarm Optimization). Khi bấm vào, máy tính sẽ tính toán và tự động kéo thanh trượt tới một mức tối ưu dựa trên hàm Cost Function do Kỹ sư đã thiết lập từ trước.</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-2xl text-primary">4. Phân Tích Dữ Liệu (Analytics)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-muted-foreground leading-relaxed">
            <p>Mục <strong>Analytics</strong> trên thanh điều hướng cho phép xem lại toàn bộ lịch sử các lượt chạy (Log).</p>
            <ul className="list-disc pl-6 space-y-2">
              <li><strong>Biểu đồ Scatter Plot:</strong> Giúp tìm ra "điểm ngọt" của hệ thống. Trục X là điểm False Cues, Trục Y là điểm Đồng bộ (Sync). Vùng màu Xanh Lá hiển thị độ chính xác mô phỏng cao (High Fidelity). Kích thước của quả bóng nhỏ hoặc to phản ánh mức độ Say xe (MISC).</li>
              <li><strong>Xuất Dữ Liệu:</strong> Kỹ sư có thể xuất toàn bộ log ra file CSV (để mở trong Excel) hoặc file JSON phục vụ lưu trữ hệ thống.</li>
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

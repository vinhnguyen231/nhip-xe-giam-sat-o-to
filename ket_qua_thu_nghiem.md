# Kết quả thử nghiệm

Chạy lúc 24/12/2026 15:56 trên Windows, Python 3.15.3, tất cả tiến trình cùng một máy.

Kịch bản 1: mọi thành phần cùng hoạt động. Kịch bản 2: bên nhận ngừng rồi trở lại. Kịch bản 3: trung tâm ngừng rồi trở lại. Kịch bản 4: quy trình cứu hộ và vào xưởng (chạy nhanh gấp 5 lần bình thường).

| Kịch bản | Nội dung | Kết quả | Chi tiết |
|---|---|---|---|
| 1 | 3 xe cùng trực tuyến | Đạt |  |
| 1 | TCP: yêu cầu được lưu và xác nhận | Đạt | mã phiếu BD0001 |
| 1 | Tin tạm thời và bền vững tới bên đang mở máy | Đạt |  |
| 1 | Publish-Subscribe: cả hai bên đăng ký nhận cảnh báo của XE01 | Đạt | lốp mất hơi, còn 1,76 bar |
| 1 | RPC: ba hàm trả kết quả nhất quán | Đạt | 50,5 km/h; 7,7 lít/100 km; 59,4 phút cho 50 km |
| 1 | Hướng dòng: dữ liệu mọi xe tăng liên tục | Đạt | XE01 6 mẫu, XE02 6 mẫu, XE03 6 mẫu trong 3 giây |
| 2 | Tin bền vững nằm trong hàng đợi khi bên nhận tắt | Đạt | 5 tin đang chờ |
| 2 | Bên nhận trở lại: nhận đủ 5/5 tin bền vững, đúng thứ tự | Đạt |  |
| 2 | 5/5 tin tạm thời gửi lúc bên nhận tắt bị mất | Đạt |  |
| 2 | Cảnh báo lúc bên nhận tắt: đăng ký bền vững nhận bù, đăng ký thường thì mất | Đạt |  |
| 3 | Trung tâm tắt: TCP báo lỗi ngay cho bên gửi | Đạt | ConnectionRefusedError |
| 3 | Trung tâm bật lại: 3 xe tự kết nối lại | Đạt | sau 1,0 giây |
| 3 | Tin bền vững còn nguyên sau khi trung tâm khởi động lại | Đạt |  |
| 4 | Cứu hộ đang nghỉ: phiếu được giữ, chưa ai nhận | Đạt | phiếu CH0002, xe đã dừng vì xì lốp |
| 4 | Cứu hộ trực lại: làm đủ các bước, xe hết xì lốp | Đạt | xe cứu hộ đang tới, kiểm tra tại chỗ, thay lốp, chạy thử |
| 4 | Xưởng bị tắt giữa chừng: bật lại thì làm tiếp bước đang dở | Đạt | dở ở bước 3, làm tiếp từ bước 3 |
| 4 | Hủy phiếu khi xe còn trên đường tới xưởng | Đạt | phiếu BD0004 |

## Độ trễ trung bình

| Cơ chế | Cách đo | Trung bình (ms) |
|---|---|---|
| TCP yêu cầu dịch vụ | gửi và nhận xác nhận | 27,43 |
| RPC | gọi và nhận kết quả | 2,57 |
| Tin tạm thời | từ gửi tới khi bên nhận có tin | 0,20 |
| Tin bền vững | từ gửi tới khi bên nhận có tin | 4,48 |
| Publish-Subscribe | từ gửi tới khi bên nhận có tin | 0,35 |
| UDP cảm biến | một chiều | 0,59 |
| Luồng TCP | một chiều | 0,52 |

## Mất gói UDP

| Tỉ lệ giả lập | Số gói | Cố ý bỏ | Trung tâm nhận | Trung tâm phát hiện mất | Tỉ lệ đo được |
|---|---|---|---|---|---|
| 0% | 500 | 0 | 500 | 0 | 0,0% |
| 20% | 500 | 83 | 417 | 83 | 16,6% |

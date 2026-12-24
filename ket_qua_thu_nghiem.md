# Kết quả thử nghiệm

Chạy lúc 24/12/2026 13:31 trên Windows, Python 3.15.3, tất cả tiến trình cùng một máy.

Kịch bản 1: mọi thành phần cùng hoạt động. Kịch bản 2: bên nhận ngừng rồi trở lại. Kịch bản 3: trung tâm ngừng rồi trở lại.

| Kịch bản | Nội dung | Kết quả | Chi tiết |
|---|---|---|---|
| 1 | 3 xe cùng trực tuyến | Đạt |  |
| 1 | TCP: nhận được xác nhận bảo dưỡng | Đạt | BD0001 |
| 1 | Tin tạm thời và bền vững tới bên đang online | Đạt |  |
| 1 | Pub/Sub: cả hai bên đăng ký nhận cảnh báo của XE01 | Đạt | Động cơ quá nhiệt: 110.8 °C |
| 1 | RPC: ba hàm trả kết quả nhất quán | Đạt | 49.15 km/h; 7.9 lít/100 km; 61.0 phút cho 50 km |
| 1 | Hướng dòng: dữ liệu mọi xe tăng liên tục | Đạt | {'XE01': 6, 'XE02': 6, 'XE03': 6} mẫu/3 giây |
| 2 | Tin bền vững nằm trong hàng đợi khi bên nhận offline | Đạt | {'cuu-ho': 5, 'xuong': 1} |
| 2 | Bên nhận trở lại: nhận đủ 5/5 tin bền vững, đúng thứ tự | Đạt |  |
| 2 | 5/5 tin tạm thời gửi lúc offline bị mất | Đạt |  |
| 2 | Cảnh báo lúc offline: đăng ký bền vững nhận bù, đăng ký thường thì mất | Đạt |  |
| 3 | Trung tâm tắt: TCP báo lỗi ngay cho client | Đạt | ConnectionRefusedError |
| 3 | Trung tâm bật lại: 3 xe tự kết nối lại | Đạt | sau 0.6 giây |
| 3 | Tin bền vững còn nguyên sau khi trung tâm khởi động lại | Đạt |  |

## Độ trễ trung bình

| Cơ chế | Cách đo | Trung bình (ms) |
|---|---|---|
| TCP bảo dưỡng | gửi và nhận xác nhận | 23.79 |
| RPC | gọi và nhận kết quả | 0.98 |
| Tin tạm thời | từ gửi tới khi bên nhận có tin | 0.09 |
| Tin bền vững | từ gửi tới khi bên nhận có tin | 6.06 |
| Publish-Subscribe | từ gửi tới khi bên nhận có tin | 0.17 |
| UDP cảm biến | một chiều | 0.36 |
| Luồng TCP | một chiều | 0.42 |

## Mất gói UDP

| Tỉ lệ giả lập | Số gói | Cố ý bỏ | Trung tâm nhận | Trung tâm phát hiện mất | Tỉ lệ đo được |
|---|---|---|---|---|---|
| 0% | 500 | 0 | 500 | 0 | 0.0% |
| 20% | 500 | 97 | 403 | 97 | 19.4% |

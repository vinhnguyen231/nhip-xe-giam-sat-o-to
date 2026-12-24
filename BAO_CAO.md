# Báo cáo bài thực hành 03

**Ứng dụng:** Nhịp Xe

**Đề tài:** Mô phỏng trao đổi thông tin giữa ô tô (Client) và trung tâm giám sát (Server)

**Họ tên / MSSV / Lớp:** Nguyễn Văn Vịnh / 24100071 / CSE703098-2-2-26(N01)

## 1. Kiến trúc

Hệ thống gồm ba loại tiến trình: trung tâm (`trung_tam.py`), ô tô (`o_to.py`, mỗi xe một tiến trình) và bên nhận thông báo (`nguoi_nhan.py`). Trung tâm chạy mỗi dịch vụ trên một luồng và một cổng riêng. Bảng điều khiển (`bang_dieu_khien.py`) bật, tắt và ra lệnh cho các tiến trình này trên một trang web, không tham gia vào việc trao đổi dữ liệu giữa chúng. Sơ đồ trên trang vẽ lại từng lần trao đổi mà trung tâm ghi nhận.

| Yêu cầu | Cơ chế | Cổng | Vị trí trong mã nguồn |
|---|---|---|---|
| a. Yêu cầu bảo dưỡng | TCP | 5001 | `XuLyBaoDuong`, `gui_yeu_cau_bao_duong` |
| a. Dữ liệu cảm biến | UDP | 5002 | `chay_udp`, `_gui_udp` |
| b. Lời gọi thủ tục từ xa | XML-RPC | 5003 | `ThuTuc`, `goi_rpc` |
| c. Tạm thời, bền vững, Publish-Subscribe | Broker trên TCP | 5004 | `Broker`, `KhachBroker` |
| d. Hướng dòng | Luồng TCP liên tục | 5005 | `XuLyLuong`, `_gui_luong` |
| d. Hiển thị thời gian thực | HTTP và Server-Sent Events | 5000 | `XuLyWeb`, `dashboard.html`, `bang_dieu_khien.html` |

## 2. Cách triển khai

**TCP.** Mỗi thông điệp là một JSON kết thúc bằng `\n`, vì TCP là luồng byte và không giữ ranh giới thông điệp. Trung tâm lưu phiếu vào SQLite rồi mới gửi xác nhận `DA_NHAN` kèm mã phiếu.

**UDP.** Mỗi giây xe gửi một gói có số thứ tự `seq`. Trung tâm so số gói nhận được với khoảng `seq` để biết đã mất bao nhiêu gói.

**RPC.** Server cung cấp ba hàm:

- `toc_do_trung_binh` = quãng đường / thời gian.
- `muc_tieu_thu` = số lít đã dùng / quãng đường × 100. Bình xăng giả định 50 lít.
- `thoi_gian_du_kien` = quãng đường cần đi / tốc độ trung bình.

**Tạm thời.** Broker chuyển tin ngay và không lưu. Bên nhận offline thì tin bị bỏ và bên gửi được báo.

**Bền vững.** Broker ghi tin vào SQLite trước khi giao, và chỉ đánh dấu đã giao khi nhận được ACK. Tin có thể được gửi lại nếu mất ACK, nên bên nhận bỏ qua `id` đã xử lý trong lần chạy đó.

**Publish-Subscribe.** Xe phát cảnh báo lên topic `canhbao/nhietdo`, `canhbao/nhienlieu` hoặc `canhbao/apsuat` mà không cần biết ai nhận. Ngưỡng giả định: trên 110 °C, dưới 10%, dưới 1,8 bar.

**Hướng dòng.** Xe giữ một kết nối và gửi 2 mẫu mỗi giây. Dashboard cập nhật 2 lần mỗi giây.

Thời gian mô phỏng nhanh gấp 10 lần thời gian thật để số liệu thay đổi rõ.

## 3. Kết quả thử nghiệm

Chi tiết từng bước nằm trong `ket_qua_thu_nghiem.md`, tạo bởi `thu_nghiem.py`.

| Kịch bản | Kết quả |
|---|---|
| Các thành phần cùng hoạt động (3 xe, 2 bên nhận) | Mọi cơ chế hoạt động đồng thời, cả hai bên đăng ký đều nhận cảnh báo |
| Bên nhận ngừng rồi kết nối lại | Mất 5/5 tin tạm thời. Nhận đủ 5/5 tin bền vững, đúng thứ tự |
| Cảnh báo phát lúc bên nhận offline | Đăng ký bền vững nhận bù, đăng ký thường thì mất |
| Trung tâm ngừng rồi khởi động lại | TCP báo lỗi ngay, các xe tự kết nối lại, tin bền vững còn nguyên |

Số liệu đo độ trễ và tỉ lệ mất gói cũng nằm trong tệp trên. Các tiến trình chạy cùng một máy nên độ trễ rất nhỏ và không đại diện cho mạng thật.

## 4. So sánh và nhận xét

| Cơ chế | Độ tin cậy | Bên nhận phải online | Bên gửi phải chờ | Phù hợp với |
|---|---|---|---|---|
| TCP | Cao, có xác nhận | Có | Có | Yêu cầu bảo dưỡng |
| UDP | Có thể mất gói | Có, nếu không dữ liệu mất | Không | Cảm biến gửi định kỳ |
| RPC | Cao, lỗi được trả về client | Có | Có | Tính toán trên server |
| Tạm thời | Mất khi bên nhận offline | Có | Chỉ chờ broker | Tin chỉ có giá trị tức thời |
| Bền vững | Cao, tin nằm trên đĩa | Không | Chỉ chờ broker | Tin không được phép mất |
| Publish-Subscribe | Tùy kiểu đăng ký | Tùy kiểu đăng ký | Chỉ chờ broker | Một cảnh báo, nhiều bên nhận |
| Hướng dòng | Đúng thứ tự khi còn kết nối | Có | Không | Giám sát liên tục |

- UDP không báo mất gói. Với cảm biến, điều này chấp nhận được vì giá trị mới thay thế giá trị cũ. Với yêu cầu bảo dưỡng thì không, nên dùng TCP.
- Tin bền vững chậm hơn tin tạm thời vì phải ghi xuống đĩa. Đổi lại, bên gửi và bên nhận không cần hoạt động cùng lúc.
- Publish-Subscribe giúp thêm bên nhận mới mà không phải sửa chương trình của xe.
- RPC viết gọn như gọi hàm thường, nhưng client phải chờ và phải xử lý lỗi mạng.

**Hạn chế:** broker là điểm lỗi đơn, chưa có xác thực và mã hóa, mẫu dữ liệu phát lúc trung tâm ngừng thì không được gửi bù.

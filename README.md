# Nhịp Xe

Mô phỏng trao đổi thông tin giữa ô tô (Client) và trung tâm giám sát (Server) qua mạng: TCP, UDP, RPC, tin tạm thời, tin bền vững, Publish-Subscribe và hướng dòng. Bài thực hành 03, lớp CSE703098-2-2-26(N01).

## Cách 1: tải bản .exe (Windows x64)

1. Vào mục **Releases** của repo, tải `NhipXe.exe`.
2. Đặt vào một thư mục riêng rồi nhấp đúp. Trình duyệt tự mở http://127.0.0.1:5010.

Không cần cài Python. Tệp chưa ký số nên Windows có thể cảnh báo: chọn **More info > Run anyway**.

## Cách 2: chạy từ mã nguồn

1. Cài Python 3.10 trở lên từ https://www.python.org.
2. Tải mã nguồn: chọn **Code > Download ZIP** rồi giải nén, hoặc dùng `git clone`.
3. Nhấp đúp `chay_demo.bat`, hoặc chạy `py nhip_xe.py`.

Chương trình chỉ dùng thư viện chuẩn nên không cần `pip install`.

## Sử dụng

Trung tâm, 2 bên nhận và 3 xe là các tiến trình riêng chạy ẩn. Sơ đồ ở đầu trang vẽ đường đi của từng tin.

| Thao tác | Kết quả |
|---|---|
| Bảo dưỡng | Gửi yêu cầu qua TCP, nhận mã phiếu |
| Tính RPC | Tính tốc độ trung bình, mức tiêu thụ, thời gian dự kiến trên trung tâm |
| Quá nhiệt, Xì lốp, Hết xăng | Vượt ngưỡng thì xe phát cảnh báo tới các bên đăng ký |
| Gửi tạm thời, Gửi bền vững | Gửi tin tới bên nhận đã chọn |
| Tắt, Bật | Dừng hoặc chạy lại một tiến trình |
| Chạy thử nghiệm tự động | Chạy 13 bước kiểm tra trong khoảng 1 phút |

Để thấy khác biệt giữa hai loại tin: tắt Cứu hộ, gửi một tin tạm thời và một tin bền vững, rồi bật lại.

Bấm **Dừng tất cả** hoặc đóng trang (sau khoảng 10 giây) thì mọi tiến trình dừng.

## Chạy từng phần bằng dòng lệnh

Đóng Nhịp Xe trước, vì hai cách dùng chung cổng. Mỗi lệnh chạy ở một cửa sổ PowerShell riêng, trong thư mục này:

```powershell
py trung_tam.py
py nguoi_nhan.py --ten cuu-ho --topic canhbao/#
py nguoi_nhan.py --ten xuong --topic canhbao/apsuat --ben-vung
py o_to.py --id XE01
py o_to.py --id XE02 --mat-goi 0.2
```

Mở dashboard tại http://127.0.0.1:5000.

## Thử nghiệm tự động

```powershell
py thu_nghiem.py
```

Kết quả ghi vào `ket_qua_thu_nghiem.md`.

## Các tệp

| Tệp | Vai trò |
|---|---|
| `nhip_xe.py` | Điểm khởi chạy của ứng dụng |
| `bang_dieu_khien.py`, `bang_dieu_khien.html` | Bảng điều khiển trên web, quản lý các tiến trình |
| `chung.py` | Cổng, giao thức JSON theo dòng, client của broker |
| `trung_tam.py` | Server: TCP, UDP, RPC, broker, luồng, web |
| `o_to.py` | Client ô tô, có menu |
| `nguoi_nhan.py` | Bên nhận tin và cảnh báo |
| `dashboard.html` | Màn hình theo dõi thời gian thực |
| `thu_nghiem.py` | Các kịch bản thử nghiệm |
| `BAO_CAO.md` | Báo cáo |
| `Slide_Nhip_Xe.pptx` | Slide trình bày, 7 trang, có hiệu ứng |

Tin bền vững, đăng ký bền vững và phiếu bảo dưỡng lưu trong `du_lieu.db`. Xóa tệp này khi trung tâm đã tắt để bắt đầu lại từ đầu.

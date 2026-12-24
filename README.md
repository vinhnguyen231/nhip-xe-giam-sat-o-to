# Nhịp Xe

Mô phỏng trao đổi thông tin giữa ô tô (Client) và trung tâm giám sát (Server) qua mạng: TCP, UDP, RPC, tin tạm thời, tin bền vững, Publish-Subscribe và hướng dòng. Bài thực hành 03, lớp CSE703098-2-2-26(N01).

![Giao diện Nhịp Xe: một xe đang được cứu hộ thay lốp, một xe đang vào xưởng](anh/giao_dien.png)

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

Lúc mới mở, đội xe còn trống. Bấm **Thêm xe**, chọn một mã có sẵn, loại xe rồi đặt tên. Mỗi chiếc xe, trung tâm, cứu hộ và xưởng là một tiến trình riêng chạy ẩn. Trong ứng dụng, 1 giây thật bằng 1 phút mô phỏng.

| Muốn làm gì | Bấm vào đâu |
|---|---|
| Sửa tên, biển số, xóa xe | Nút ba chấm trên thẻ xe |
| Tắt máy, nổ máy | Nút nguồn trên thẻ xe |
| Gọi cứu hộ, đưa vào xưởng | Hai nút cùng tên trên thẻ xe. Tiến độ từng bước hiện ngay trên thẻ |
| Nhắn tài xế, cứu hộ, xưởng | **Nhắn tin**. Chọn giữ tin lại hoặc bỏ qua khi bên nhận đang tắt |
| Tính thời gian và lượng xăng cho một chuyến | **Tính chuyến đi** |
| Tạo tình huống để thử | Hàng nút **Giả lập tình huống** trên thẻ xe |
| Cho cứu hộ, xưởng nghỉ hoặc trực lại, ngừng trung tâm | Công tắc trong mục **Bộ phận** |
| Đổi kích thước các bảng | Kéo thanh ngăn giữa các bảng. Nhấp đúp để về mặc định |
| Tự kiểm tra, hướng dẫn, tắt hiệu ứng | **Công cụ** |

Bấm **Dừng tất cả** hoặc đóng trang (sau khoảng 10 giây) thì mọi tiến trình dừng. Đội xe được lưu lại, lần sau mở lên có nút dùng lại.

## Các loại xe

Có sáu loại: xe con, SUV 7 chỗ, bán tải, xe tải, xe khách, siêu xe. Mỗi loại có hình vẽ, tốc độ, độ bốc, dung tích bình, mức tiêu thụ, loại nhiên liệu, áp suất lốp, ngưỡng cảnh báo, chu kỳ bảo dưỡng và thời gian sửa riêng. Các thông số này là giả định, khai báo ở `LOAI_XE` trong `chung.py`. Mặt đường và bánh xe trên thẻ chạy theo đúng tốc độ của xe.

## Gợi ý trình diễn

| Bước | Cơ chế thấy được |
|---|---|
| Thêm 2 hoặc 3 xe, nhìn số liệu chạy trên sơ đồ | UDP, hướng dòng |
| Bấm **Xì lốp**: xe báo động, chạy chậm rồi dừng | Publish-Subscribe |
| Bấm **Gọi cứu hộ**, xem từng bước tới khi xe chạy lại | TCP, tin bền vững, Publish-Subscribe |
| Cho **Cứu hộ** nghỉ, gọi cứu hộ cho xe khác và nhắn cứu hộ hai loại tin, rồi cho trực lại | Tin bền vững so với tin tạm thời |
| Bấm **Tính chuyến đi** ở xe con rồi ở siêu xe, so mức tiêu thụ | RPC |
| Bấm **Sóng yếu**, mở **Chi tiết kỹ thuật** xem số gói mất | UDP |
| Ngừng **Trung tâm** vài giây rồi bật lại | Tự kết nối lại, tin bền vững còn nguyên |
| **Công cụ > Tự kiểm tra hệ thống** | 17 bước kiểm tra trong khoảng 40 giây |

## Chạy từng phần bằng dòng lệnh

Đóng Nhịp Xe trước, vì hai cách dùng chung cổng. Mỗi lệnh chạy ở một cửa sổ PowerShell riêng, trong thư mục này:

```powershell
py trung_tam.py
py dich_vu.py --ten cuu-ho
py dich_vu.py --ten xuong
py o_to.py --id XE01 --ten "Xe trình diễn" --loai sieu
py o_to.py --id XE02 --mat-goi 0.2
```

Mở trang theo dõi tại http://127.0.0.1:5000. `py nguoi_nhan.py --ten quan-ly --topic canhbao/# --ben-vung` tạo thêm một bên chỉ nhận cảnh báo.

## Thử nghiệm tự động

```powershell
py thu_nghiem.py
```

Kết quả ghi vào `ket_qua_thu_nghiem.md`.

## Các tệp

| Tệp | Vai trò |
|---|---|
| `nhip_xe.py` | Điểm khởi chạy của ứng dụng |
| `bang_dieu_khien.py` | Quản lý các tiến trình và đội xe, phục vụ trang web điều khiển |
| `chung.py` | Cổng, danh mục dịch vụ, giao thức JSON theo dòng, client của broker |
| `trung_tam.py` | Server: TCP, UDP, RPC, broker, luồng, sổ phiếu dịch vụ, web |
| `o_to.py` | Client ô tô, có menu dòng lệnh |
| `dich_vu.py` | Cứu hộ và xưởng: nhận phiếu, làm từng bước, báo tiến độ |
| `nguoi_nhan.py` | Bên chỉ nhận tin và cảnh báo, dùng khi thử nghiệm |
| `web/nhip_xe.html`, `.css`, `.js` | Trang điều khiển |
| `web/dashboard.html` | Trang chỉ xem, cập nhật thời gian thực |
| `thu_nghiem.py` | Các kịch bản thử nghiệm |
| `BAO_CAO.md` | Báo cáo |
| `Slide_Nhip_Xe.pptx` | Slide trình bày, 7 trang, có hiệu ứng |

Tin bền vững, đăng ký bền vững và phiếu dịch vụ lưu trong `du_lieu.db`, đội xe lưu trong `doi_xe.json`. Xóa hai tệp này khi ứng dụng đã tắt để bắt đầu lại từ đầu.

Biểu tượng trên trang điều khiển dựa theo bộ [Lucide](https://lucide.dev) (giấy phép ISC).

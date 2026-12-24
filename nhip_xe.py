"""Nhịp Xe: điểm khởi chạy của ứng dụng.

Không tham số: mở bảng điều khiển. Tham số đầu là tên thành phần: chạy riêng thành phần đó.
Bản .exe chỉ có một tệp, nên bảng điều khiển gọi lại chính nó với vai trò khác nhau.
"""
import importlib
import sys

VAI_TRO = ("trung_tam", "o_to", "dich_vu", "nguoi_nhan", "thu_nghiem")


def main():
    vai_tro = "bang_dieu_khien"
    if len(sys.argv) > 1 and sys.argv[1] in VAI_TRO:
        vai_tro = sys.argv.pop(1)
    # Import muộn vì thu_nghiem phải đặt cổng riêng trước khi nạp chung.py.
    importlib.import_module(vai_tro).main()


if __name__ == "__main__":
    main()

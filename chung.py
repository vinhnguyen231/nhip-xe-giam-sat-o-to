"""Phần dùng chung: cấu hình, danh mục dịch vụ, giao thức JSON theo dòng, client của broker."""
import itertools
import json
import os
import queue
import socket
import sys
import threading
import time
from pathlib import Path
from xmlrpc.client import Fault

PHIEN_BAN = "1.1.1"

HOST = os.environ.get("TT_HOST", "127.0.0.1")
CONG_GOC = int(os.environ.get("TT_CONG", "5000"))
CONG_WEB = CONG_GOC          # Dashboard (HTTP + SSE)
CONG_TCP = CONG_GOC + 1      # Yêu cầu dịch vụ (cứu hộ, vào xưởng)
CONG_UDP = CONG_GOC + 2      # Dữ liệu cảm biến
CONG_RPC = CONG_GOC + 3      # Lời gọi thủ tục từ xa
CONG_BROKER = CONG_GOC + 4   # Hướng thông điệp
CONG_LUONG = CONG_GOC + 5    # Hướng dòng

# Trên Windows, SO_REUSEADDR cho phép hai server chiếm cùng một cổng nên phải tắt.
DUNG_LAI_DIA_CHI = os.name != "nt"

# Bản .exe giải nén tài nguyên ra thư mục tạm, còn dữ liệu phải nằm cạnh tệp .exe.
DA_DONG_GOI = getattr(sys, "frozen", False)
THU_MUC_TAI_NGUYEN = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
THU_MUC_DU_LIEU = Path(sys.executable).parent if DA_DONG_GOI else THU_MUC_TAI_NGUYEN

HE_SO_THOI_GIAN = 60  # 1 giây thật = 60 giây mô phỏng (1 phút)
# Hệ số tăng tốc riêng cho công việc của cứu hộ và xưởng, chỉ dùng khi thử nghiệm tự động.
NHANH = float(os.environ.get("TT_NHANH", "1"))

NGUONG_NHIEN_LIEU = 10.0  # %

# Thông số giả định theo loại xe. Tốc độ: km/h, bình: lít, tiêu thụ: lít/100 km ở 60 km/h,
# can_gio: lượng tiêu thụ tăng thêm khi chạy lệch khỏi 60 km/h, tang_toc: 0 tới 1, càng lớn càng bốc,
# nhiet: nhiệt độ máy lúc chạy chậm (°C), lop: áp suất chuẩn (bar), bao_duong: km giữa hai lần,
# cong: hệ số thời gian sửa so với xe con. Hai mục nguong_ là mức phát cảnh báo.
LOAI_XE = {
    "con": {"ten": "Xe con", "nhien_lieu": "Xăng", "toc_do": [25, 95], "dong_ho": 160, "tang_toc": 0.15,
            "binh": 50, "tieu_thu": 6, "can_gio": 0.0008, "nhiet": 75, "nguong_nhiet": 110,
            "lop": 2.3, "nguong_lop": 1.8, "bao_duong": 5000, "cong": 1},
    "suv": {"ten": "SUV 7 chỗ", "nhien_lieu": "Xăng", "toc_do": [25, 100], "dong_ho": 180, "tang_toc": 0.13,
            "binh": 70, "tieu_thu": 8.5, "can_gio": 0.001, "nhiet": 76, "nguong_nhiet": 110,
            "lop": 2.4, "nguong_lop": 1.9, "bao_duong": 7500, "cong": 1},
    "ban_tai": {"ten": "Bán tải", "nhien_lieu": "Dầu", "toc_do": [25, 90], "dong_ho": 160, "tang_toc": 0.12,
                "binh": 80, "tieu_thu": 8, "can_gio": 0.0012, "nhiet": 77, "nguong_nhiet": 110,
                "lop": 2.6, "nguong_lop": 2.1, "bao_duong": 7500, "cong": 1.1},
    "tai": {"ten": "Xe tải", "nhien_lieu": "Dầu", "toc_do": [20, 70], "dong_ho": 120, "tang_toc": 0.07,
            "binh": 150, "tieu_thu": 16, "can_gio": 0.003, "nhiet": 78, "nguong_nhiet": 105,
            "lop": 7.0, "nguong_lop": 5.6, "bao_duong": 10000, "cong": 1.5},
    "khach": {"ten": "Xe khách", "nhien_lieu": "Dầu", "toc_do": [30, 80], "dong_ho": 140, "tang_toc": 0.08,
              "binh": 300, "tieu_thu": 25, "can_gio": 0.003, "nhiet": 78, "nguong_nhiet": 105,
              "lop": 8.0, "nguong_lop": 6.4, "bao_duong": 10000, "cong": 1.5},
    "sieu": {"ten": "Siêu xe", "nhien_lieu": "Xăng", "toc_do": [70, 190], "but_toc": 310, "dong_ho": 360,
             "tang_toc": 0.32, "binh": 80, "tieu_thu": 14, "can_gio": 0.0003, "nhiet": 82, "nguong_nhiet": 120,
             "lop": 2.2, "nguong_lop": 1.8, "bao_duong": 3000, "cong": 1.4},
}
SAP_BAO_DUONG = 0.06  # còn dưới 6% chu kỳ thì nhắc đưa vào xưởng

SU_CO = {"xi_lop": "Xì lốp", "qua_nhiet": "Máy quá nóng", "het_xang": "Hết xăng"}

# "doi" là các đội làm việc song song. Hết đội rảnh thì phiếu phải chờ tới lượt.
DON_VI = {
    "cuu-ho": {"ten": "Cứu hộ", "ma": "CH", "doi": ["Đội 1", "Đội 2"]},
    "xuong": {"ten": "Xưởng bảo dưỡng", "ma": "BD", "doi": ["Khoang 1", "Khoang 2"]},
}
# "phut" là thời gian mô phỏng, "su_co" là sự cố mà việc đó khắc phục được.
VIEC = {
    "thay_lop": {"ten": "Thay lốp", "phut": 8, "su_co": "xi_lop", "don_vi": ["cuu-ho", "xuong"]},
    "lam_mat": {"ten": "Sửa hệ thống làm mát", "phut": 9, "su_co": "qua_nhiet",
                "don_vi": ["cuu-ho", "xuong"]},
    "tiep_xang": {"ten": "Tiếp nhiên liệu", "phut": 5, "su_co": "het_xang",
                  "don_vi": ["cuu-ho", "xuong"]},
    "bao_duong": {"ten": "Bảo dưỡng định kỳ", "phut": 10, "su_co": None, "don_vi": ["xuong"]},
    "thay_dau": {"ten": "Thay dầu động cơ", "phut": 6, "su_co": None, "don_vi": ["xuong"]},
}

for _luong_ra in (sys.stdout, sys.stderr):
    if hasattr(_luong_ra, "reconfigure"):
        _luong_ra.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


_khoa_in = threading.Lock()


def in_dong(dong):
    """Ghi trọn một dòng ra stdout, không để các luồng chen chữ vào nhau."""
    if sys.stdout is not None:
        with _khoa_in:
            sys.stdout.write(dong + "\n")
            sys.stdout.flush()


def ghi(noi_dung):
    in_dong(f"[{time.strftime('%H:%M:%S')}] {noi_dung}")


def so(gia_tri, le=1):
    """Viết số theo kiểu Việt Nam: 1.74 thành '1,74'."""
    return f"{gia_tri:.{le}f}".replace(".", ",")


def lenh_chay(vai_tro, *tham_so):
    """Dòng lệnh để chạy một thành phần, ví dụ 'o_to', thành tiến trình riêng."""
    if DA_DONG_GOI:
        return [sys.executable, vai_tro, *map(str, tham_so)]
    # pythonw.exe không có stdout chuẩn, nên dùng python.exe cùng thư mục.
    python = Path(sys.executable)
    thuong = python.with_name("python.exe")
    if python.name.lower() == "pythonw.exe" and thuong.exists():
        python = thuong
    return [str(python), str(THU_MUC_TAI_NGUYEN / f"{vai_tro}.py"), *map(str, tham_so)]


def nghe_lenh(xu_ly=None):
    """Nhận lệnh từ bảng điều khiển qua stdin, trả kết quả qua stdout.

    Mỗi lệnh là một dòng JSON. Mỗi kết quả là một dòng JSON có '@' ở đầu để phân biệt với
    nhật ký. Khi bảng điều khiển đóng stdin thì tự thoát, để không còn tiến trình chạy ngầm.
    """
    def lam(yc):
        try:
            kq = {"ok": True, **(xu_ly(yc) or {})}
        except Fault as loi:
            kq = {"ok": False, "loi": loi.faultString}
        except OSError:
            kq = {"ok": False, "loi": "Không liên lạc được với trung tâm. Hãy thử lại sau."}
        except (KeyError, TypeError, ValueError) as loi:
            kq = {"ok": False, "loi": str(loi)}
        # Chỉ dùng ký tự ASCII để không phụ thuộc bảng mã của Windows.
        in_dong("@" + json.dumps({"yc": yc.get("yc"), **kq}))

    def doc():
        for dong in sys.stdin:
            if xu_ly and dong.strip():
                threading.Thread(target=lam, args=(json.loads(dong),), daemon=True).start()
        os._exit(0)
    threading.Thread(target=doc, daemon=True).start()


class KetNoi:
    """Bọc một socket TCP: mỗi thông điệp là một JSON kết thúc bằng '\\n'.

    TCP là luồng byte, không giữ ranh giới thông điệp, nên cần ký tự phân cách.
    """

    def __init__(self, sock):
        self.sock = sock
        self._doc = sock.makefile("r", encoding="utf-8", newline="\n")
        self._khoa = threading.Lock()

    def gui(self, du_lieu):
        goi = (json.dumps(du_lieu, ensure_ascii=False) + "\n").encode("utf-8")
        with self._khoa:
            self.sock.sendall(goi)

    def nhan(self):
        """Trả về dict, hoặc None khi bên kia đã đóng kết nối."""
        dong = self._doc.readline()
        return json.loads(dong) if dong else None

    def dong(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


def ket_noi_toi(cong, timeout=3):
    sock = socket.create_connection((HOST, cong), timeout=timeout)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return KetNoi(sock)


def topic_khop(mau, topic):
    """'canhbao/#' khớp mọi topic bắt đầu bằng 'canhbao/'."""
    if mau == "#":
        return True
    if mau.endswith("/#"):
        return topic.startswith(mau[:-1])
    return mau == topic


GIU_LAI = object()  # khi_nhan trả về giá trị này thì tin chưa được xác nhận


class KhachBroker:
    """Client của broker: tự kết nối lại, tự đăng ký lại topic, tự gửi ACK.

    Hàm khi_nhan chạy trong luồng đọc, nên không được gọi lại các hàm chờ trả lời của broker.
    Muốn xử lý lâu thì trả về GIU_LAI rồi gọi xac_nhan khi làm xong. Nếu bên nhận dừng giữa
    chừng, tin chưa xác nhận sẽ được giao lại.
    """

    def __init__(self, ten, khi_nhan=None, dang_ky=(), dang_ky_ben_vung=False):
        self.ten = ten
        self.khi_nhan = khi_nhan or (lambda tin: None)
        self.dang_ky = list(dang_ky)
        self.dang_ky_ben_vung = dang_ky_ben_vung
        self.san_sang = threading.Event()
        self._dung = threading.Event()
        self._kn = None
        self._dem = itertools.count(1)
        self._cho = {}          # mã yêu cầu -> Queue chờ kết quả
        self._da_nhan = set()   # id tin bền vững đã xử lý, để bỏ bản gửi lặp
        self._dang_giu = set()  # id tin đã nhận nhưng chưa làm xong
        threading.Thread(target=self._vong_lap, daemon=True).start()

    def _vong_lap(self):
        while not self._dung.is_set():
            try:
                kn = ket_noi_toi(CONG_BROKER)
                kn.sock.settimeout(None)
                self._kn = kn
                kn.gui({"lenh": "dang_nhap", "ten": self.ten})
                for topic in self.dang_ky:
                    kn.gui({"lenh": "dang_ky", "topic": topic,
                            "ben_vung": self.dang_ky_ben_vung})
                # Chỉ báo sẵn sàng khi broker đã xử lý xong các lệnh đăng ký ở trên.
                kn.gui({"lenh": "ping", "ma_yc": 0})
                while (tin := kn.nhan()) is not None:
                    self._xu_ly(kn, tin)
            except (OSError, ValueError):
                pass
            self.san_sang.clear()
            if self._kn:
                self._kn.dong()
                self._kn = None
            self._dung.wait(1)

    def _xu_ly(self, kn, tin):
        if tin["loai"] == "ket_qua":
            if tin["ma_yc"] == 0:
                self.san_sang.set()
            elif hop := self._cho.get(tin["ma_yc"]):
                hop.put(tin)
            return
        ma_tin = tin.get("id")
        if ma_tin is None:
            self.khi_nhan(tin)
            return
        if ma_tin in self._dang_giu:
            return
        if ma_tin not in self._da_nhan and self.khi_nhan(tin) is GIU_LAI:
            self._dang_giu.add(ma_tin)
            return
        self._da_nhan.add(ma_tin)
        kn.gui({"lenh": "ack", "id": ma_tin})

    def xac_nhan(self, ma_tin):
        """Báo đã làm xong một tin từng giữ lại."""
        self._da_nhan.add(ma_tin)
        self._dang_giu.discard(ma_tin)
        try:
            if self._kn:
                self._kn.gui({"lenh": "ack", "id": ma_tin})
        except OSError:
            pass  # Kết nối lại thì tin được giao lần nữa và được xác nhận ở _xu_ly

    def goi(self, lenh, **tham_so):
        """Gửi lệnh và chờ broker trả lời."""
        kn = self._kn
        if kn is None or not self.san_sang.is_set():
            raise ConnectionError("Chưa kết nối được tới trung tâm")
        ma_yc = next(self._dem)
        hop = self._cho[ma_yc] = queue.Queue()
        try:
            kn.gui({"lenh": lenh, "ma_yc": ma_yc, **tham_so})
            return hop.get(timeout=3)
        except queue.Empty:
            raise ConnectionError("Trung tâm không trả lời") from None
        finally:
            del self._cho[ma_yc]

    def gui_tam_thoi(self, den, noi_dung):
        return self.goi("gui_tam_thoi", den=den, noi_dung=noi_dung)

    def gui_ben_vung(self, den, noi_dung):
        return self.goi("gui_ben_vung", den=den, noi_dung=noi_dung)

    def xuat_ban(self, topic, noi_dung):
        return self.goi("xuat_ban", topic=topic, noi_dung=noi_dung)

    def dong(self):
        self._dung.set()
        if self._kn:
            self._kn.dong()

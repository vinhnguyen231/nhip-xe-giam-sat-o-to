"""Phần dùng chung: cấu hình cổng, giao thức JSON theo dòng, client của broker."""
import itertools
import json
import os
import queue
import socket
import sys
import threading
import time
from pathlib import Path

HOST = os.environ.get("TT_HOST", "127.0.0.1")
CONG_GOC = int(os.environ.get("TT_CONG", "5000"))
CONG_WEB = CONG_GOC          # Dashboard (HTTP + SSE)
CONG_TCP = CONG_GOC + 1      # Yêu cầu bảo dưỡng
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

NGUONG_NHIET_DO = 110.0   # °C
NGUONG_NHIEN_LIEU = 10.0  # %
NGUONG_AP_SUAT = 1.8      # bar

for _luong_ra in (sys.stdout, sys.stderr):
    if hasattr(_luong_ra, "reconfigure"):
        _luong_ra.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def ghi(noi_dung):
    print(f"[{time.strftime('%H:%M:%S')}] {noi_dung}")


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


def thoat_cung_cha():
    """Tự thoát khi tiến trình cha đóng stdin, để không còn tiến trình ẩn chạy ngầm."""
    def cho():
        sys.stdin.read()
        os._exit(0)
    threading.Thread(target=cho, daemon=True).start()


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


class KhachBroker:
    """Client của broker: tự kết nối lại, tự đăng ký lại topic, tự gửi ACK."""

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
        if ma_tin is None or ma_tin not in self._da_nhan:
            self.khi_nhan(tin)
        if ma_tin is not None:
            self._da_nhan.add(ma_tin)
            kn.gui({"lenh": "ack", "id": ma_tin})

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

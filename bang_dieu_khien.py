"""Bảng điều khiển: chạy mọi tiến trình ở chế độ ẩn và điều khiển trên một trang web.

Chạy:  nhấp đúp chay_demo.bat, hoặc  py nhip_xe.py
Trung tâm, xe và bên nhận vẫn là các tiến trình riêng. Bảng điều khiển chỉ bật, tắt,
gửi lệnh qua stdin và đọc nhật ký qua stdout của chúng.
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import chung

CONG = chung.CONG_GOC + 10
DIA_CHI = f"http://{chung.HOST}:{CONG}"
SO_XE_TOI_DA = 9


class TienTrinh:
    def __init__(self, ten, loai, *lenh):
        self.ten, self.loai, self.lenh = ten, loai, lenh
        self.nhat_ky = deque(maxlen=60)
        self._p = None
        self._khoa = threading.Lock()

    @property
    def dang_chay(self):
        return self._p is not None and self._p.poll() is None

    def bat(self):
        with self._khoa:
            if self.dang_chay:
                return
            self._p = subprocess.Popen(
                chung.lenh_chay(*self.lenh), cwd=chung.THU_MUC_DU_LIEU, encoding="utf-8", errors="replace",
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONUTF8": "1"},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            threading.Thread(target=self._doc, args=(self._p,), daemon=True).start()

    def _doc(self, p):
        for dong in p.stdout:
            if dong.strip():
                self.nhat_ky.append(dong.rstrip())
        self.nhat_ky.append(f"[{time.strftime('%H:%M:%S')}] Tiến trình đã dừng")

    def tat(self):
        with self._khoa:
            if self.dang_chay:
                self._p.kill()
                self._p.wait()

    def gui(self, *dong):
        """Gửi lựa chọn menu và các câu trả lời, mỗi mục một dòng."""
        with self._khoa:
            if not self.dang_chay:
                raise ValueError(f"{self.ten} đang tắt")
            self._p.stdin.write("".join(" ".join(str(d).split()) + "\n" for d in dong))
            self._p.stdin.flush()


def tao_xe(so):
    ma = f"XE{so:02d}"
    mat_goi = ("--mat-goi", "0.2") if so == 2 else ()
    return TienTrinh(ma, "xe", "o_to", "--id", ma, "--an-menu", *mat_goi)


class BangDieuKhien:
    def __init__(self):
        ds = [TienTrinh("trung-tam", "server", "trung_tam", "--theo-cha"),
              TienTrinh("cuu-ho", "nhan", "nguoi_nhan", "--ten", "cuu-ho",
                        "--topic", "canhbao/#", "--theo-cha"),
              TienTrinh("xuong", "nhan", "nguoi_nhan", "--ten", "xuong",
                        "--topic", "canhbao/apsuat", "--ben-vung", "--theo-cha"),
              *(tao_xe(i) for i in (1, 2, 3)),
              TienTrinh("thu-nghiem", "thu", "thu_nghiem")]
        self.tt = {t.ten: t for t in ds}
        self.trang_thai = None
        self.so_trang = 0       # số trang web đang mở
        self.khoa = threading.Lock()
        self.dung = threading.Event()

    def khoi_dong(self):
        for t in list(self.tt.values()):
            if t.loai != "thu":
                t.bat()
                if t.loai == "server":
                    time.sleep(0.8)

    def lay_trang_thai(self):
        """Đọc định kỳ trạng thái từ trung tâm. None nghĩa là trung tâm không trả lời."""
        url = f"http://{chung.HOST}:{chung.CONG_WEB}/api/trang-thai"
        while not self.dung.is_set():
            try:
                with urllib.request.urlopen(url, timeout=2) as r:
                    self.trang_thai = json.load(r)
            except (OSError, ValueError):
                self.trang_thai = None
            time.sleep(0.5)

    def tu_thoat(self):
        """Đóng hết trang web quá 10 giây thì tự dừng, không để tiến trình ẩn chạy ngầm."""
        lan_cuoi = time.monotonic() + 50  # chờ trình duyệt mở lần đầu
        while not self.dung.wait(1):
            if self.so_trang > 0:
                lan_cuoi = time.monotonic()
            elif time.monotonic() - lan_cuoi > 10:
                self.dung.set()

    def anh_chup(self):
        ds = list(self.tt.values())
        return {"tien_trinh": [{"ten": t.ten, "loai": t.loai, "chay": t.dang_chay,
                                "nhat_ky": list(t.nhat_ky)} for t in ds],
                "trung_tam": self.trang_thai}

    def lam(self, yc):
        viec = yc["viec"]
        if viec == "thoat":
            self.dung.set()
        elif viec == "them_xe":
            with self.khoa:
                so = sum(t.loai == "xe" for t in self.tt.values()) + 1
                if so > SO_XE_TOI_DA:
                    raise ValueError(f"Tối đa {SO_XE_TOI_DA} xe")
                xe = self.tt[f"XE{so:02d}"] = tao_xe(so)
            xe.bat()
        elif viec == "bat":
            self.tt[yc["ten"]].bat()
        elif viec == "tat":
            self.tt[yc["ten"]].tat()
        elif viec == "gui":
            self.tt[yc["ten"]].gui(*yc["dong"])
        else:
            raise ValueError("Lệnh không hợp lệ")


class XuLy(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _dung_host(self):
        # Chặn trang web khác trỏ tên miền về 127.0.0.1 để điều khiển chương trình.
        if self.headers.get("Host") in (f"{chung.HOST}:{CONG}", f"localhost:{CONG}"):
            return True
        self.send_error(403)
        return False

    def _tra(self, kieu, noi_dung, ma=200):
        self.send_response(ma)
        self.send_header("Content-Type", f"{kieu}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(noi_dung)

    def do_GET(self):
        bang = self.server.bang
        if not self._dung_host():
            return
        if self.path == "/":
            self._tra("text/html", (chung.THU_MUC_TAI_NGUYEN / "bang_dieu_khien.html").read_bytes())
        elif self.path == "/api/anh-chup":
            self._tra("application/json", json.dumps(bang.anh_chup(), ensure_ascii=False).encode())
        elif self.path == "/su-kien":
            with bang.khoa:
                bang.so_trang += 1
            try:
                self._tra("text/event-stream", b"")
                while not bang.dung.is_set():
                    du_lieu = json.dumps(bang.anh_chup(), ensure_ascii=False).encode()
                    self.wfile.write(b"data: " + du_lieu + b"\n\n")
                    time.sleep(0.5)
            except OSError:
                pass
            finally:
                with bang.khoa:
                    bang.so_trang -= 1
        else:
            self.send_error(404)

    def do_POST(self):
        if not self._dung_host():
            return
        # Bắt buộc JSON: trang web khác không gửi được kiểu này nếu không có CORS.
        if self.path != "/lenh" or self.headers.get("Content-Type") != "application/json":
            self.send_error(400)
            return
        try:
            self.server.bang.lam(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self._tra("application/json", b"{}")
        except (KeyError, TypeError, ValueError, OSError) as loi:
            self._tra("application/json", json.dumps({"loi": str(loi)}).encode(), 400)


class MayChu(ThreadingHTTPServer):
    allow_reuse_address = chung.DUNG_LAI_DIA_CHI


def main():
    try:
        may_chu = MayChu((chung.HOST, CONG), XuLy)
    except OSError:
        webbrowser.open(DIA_CHI)  # đã chạy sẵn: chỉ mở lại trang
        return
    bang = may_chu.bang = BangDieuKhien()
    for viec in (may_chu.serve_forever, bang.khoi_dong, bang.lay_trang_thai, bang.tu_thoat):
        threading.Thread(target=viec, daemon=True).start()
    if "--khong-mo-web" not in sys.argv:
        webbrowser.open(DIA_CHI)
    chung.ghi(f"Bảng điều khiển: {DIA_CHI}. Đóng trang web hoặc nhấn Ctrl+C để dừng tất cả.")
    try:
        while not bang.dung.wait(1):
            pass
    except KeyboardInterrupt:
        bang.dung.set()
    for t in list(bang.tt.values()):
        t.tat()


if __name__ == "__main__":
    main()

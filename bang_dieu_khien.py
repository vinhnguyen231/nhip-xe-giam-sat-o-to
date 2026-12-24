"""Bảng điều khiển: chạy mọi tiến trình ở chế độ ẩn và điều khiển trên một trang web.

Chạy:  nhấp đúp chay_demo.bat, hoặc  py nhip_xe.py
Trung tâm, cứu hộ, xưởng và từng chiếc xe vẫn là các tiến trình riêng, tự liên lạc với nhau qua
mạng. Bảng điều khiển chỉ bật, tắt, gửi lệnh qua stdin và đọc kết quả qua stdout của chúng.
"""
import itertools
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import chung
from chung import DON_VI, LOAI_XE, SU_CO, VIEC

CONG = chung.CONG_GOC + 10
DIA_CHI = f"http://{chung.HOST}:{CONG}"
MA_XE = [f"XE{i:02d}" for i in range(1, 10)]
TEP_DOI_XE = chung.THU_MUC_DU_LIEU / "doi_xe.json"
TRANG = {"/": ("nhip_xe.html", "text/html"), "/nhip_xe.css": ("nhip_xe.css", "text/css"),
         "/nhip_xe.js": ("nhip_xe.js", "text/javascript")}


class LoiThaoTac(ValueError):
    """Lỗi có câu giải thích để hiện cho người dùng."""


class TienTrinh:
    """Một tiến trình con chạy ẩn. tham_so là hàm trả về dòng lệnh, vì xe nổ máy lại cần tham số mới."""

    def __init__(self, ten, loai, tham_so):
        self.ten, self.loai, self.tham_so = ten, loai, tham_so
        self.nhat_ky = deque(maxlen=60)
        self._p = None
        self._khoa = threading.Lock()
        self._dem = itertools.count(1)
        self._cho = {}  # mã lệnh -> Queue chờ kết quả

    @property
    def dang_chay(self):
        return self._p is not None and self._p.poll() is None

    def bat(self):
        with self._khoa:
            if self.dang_chay:
                return
            self._p = subprocess.Popen(
                chung.lenh_chay(*self.tham_so()), cwd=chung.THU_MUC_DU_LIEU, encoding="utf-8", errors="replace",
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            threading.Thread(target=self._doc, args=(self._p,), daemon=True).start()

    def _doc(self, p):
        for dong in p.stdout:
            if dong.startswith("@"):
                kq = json.loads(dong[1:])
                if hop := self._cho.get(kq.pop("yc")):
                    hop.put(kq)
            elif dong.strip():
                self.nhat_ky.append(dong.rstrip())
        self.nhat_ky.append(f"[{time.strftime('%H:%M:%S')}] Tiến trình đã dừng")
        for hop in list(self._cho.values()):
            hop.put({"ok": False, "loi": "Bộ phận này vừa tắt. Hãy thử lại sau khi bật."})

    def tat(self):
        with self._khoa:
            if self.dang_chay:
                self._p.kill()
                self._p.wait()

    def goi(self, **yc):
        """Gửi một lệnh cho tiến trình con và chờ kết quả."""
        ma = next(self._dem)
        hop = self._cho[ma] = queue.Queue()
        try:
            with self._khoa:
                if not self.dang_chay:
                    raise LoiThaoTac("Bộ phận này đang tắt. Hãy bật lên rồi thử lại.")
                self._p.stdin.write(json.dumps({"yc": ma, **yc}) + "\n")
                self._p.stdin.flush()
            kq = hop.get(timeout=8)
        except queue.Empty:
            raise LoiThaoTac("Chờ quá lâu mà không có trả lời. Hãy thử lại.") from None
        except OSError:
            raise LoiThaoTac("Bộ phận này vừa tắt. Hãy thử lại sau khi bật.") from None
        finally:
            del self._cho[ma]
        if not kq.pop("ok"):
            raise LoiThaoTac(kq["loi"])
        return kq


class BangDieuKhien:
    def __init__(self):
        self.goc = time.time()  # lúc mở ứng dụng, là 06:00 của giờ mô phỏng
        # Các tiến trình con dùng mã này để biết đây là một lần mở ứng dụng mới.
        os.environ["NHIPXE_PHIEN"] = str(int(self.goc * 1000))
        self.tt = {"trung-tam": TienTrinh("trung-tam", "server", lambda: ("trung_tam", "--theo-cha")),
                   "thu-nghiem": TienTrinh("thu-nghiem", "thu", lambda: ("thu_nghiem",))}
        for ten in DON_VI:
            self.tt[ten] = TienTrinh(ten, "dich_vu", lambda ten=ten: ("dich_vu", "--ten", ten, "--theo-cha"))
        self.doi_xe = {}                        # mã xe -> {"ten", "bien_so", "loai", "tao_luc"}
        self.doi_cu = self._doc_doi_xe()        # đội xe của lần mở trước, chỉ dùng khi người dùng chọn
        self.xe_cuoi = {}                       # số liệu cuối cùng của từng xe, để nổ máy lại
        self.trang_thai = None
        self.hoat_dong = deque(maxlen=80)
        self._dem = itertools.count(1)
        self._phien_sk, self._sk_cuoi = None, 0
        self.so_trang = 0                       # số trang web đang mở
        self.khoa = threading.RLock()
        self.dang_dung = False
        self.dung = threading.Event()

    # ------------------------------------------------------------ Đội xe
    @staticmethod
    def _doc_doi_xe():
        try:
            doi = json.loads(TEP_DOI_XE.read_text("utf-8"))
            # Đội xe lưu từ bản 1.1.0 chưa có loại xe, khi đó coi là xe con.
            return {ma: {"ten": str(x["ten"]), "bien_so": str(x["bien_so"]), "tao_luc": float(x["tao_luc"]),
                         "loai": x["loai"] if x.get("loai") in LOAI_XE else "con"}
                    for ma, x in doi.items() if ma in MA_XE}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def _luu_doi_xe(self):
        tam = TEP_DOI_XE.with_suffix(".tmp")
        tam.write_text(json.dumps(self.doi_xe, ensure_ascii=False, indent=1), "utf-8")
        tam.replace(TEP_DOI_XE)

    def _tham_so_xe(self, ma):
        ts = ["o_to", "--id", ma, "--ten", self.doi_xe[ma]["ten"], "--loai", self.doi_xe[ma]["loai"],
              "--mat-goi", "0.02", "--theo-cha"]
        if ma in self.xe_cuoi:
            ts += ["--ban-dau", json.dumps(self.xe_cuoi[ma])]
        return ts

    def _them(self, ma, xe):
        self.doi_xe[ma] = xe
        self.xe_cuoi.pop(ma, None)
        self.tt[ma] = TienTrinh(ma, "xe", lambda: self._tham_so_xe(ma))
        self._quen_xe(ma)
        self.tt[ma].bat()

    def _quen_xe(self, ma):
        """Trung tâm bỏ số liệu và tin chờ của mã xe này. Trung tâm đang tắt thì không có gì để bỏ."""
        try:
            self.tt["trung-tam"].goi(lenh="xoa_xe", ma_xe=ma)
        except LoiThaoTac:
            pass

    def _thong_tin(self, yc, ma):
        ten = " ".join(str(yc.get("ten", "")).split())[:30] or f"Xe {int(ma[2:])}"
        bien_so = " ".join(str(yc.get("bien_so", "")).upper().split())[:12]
        if any(x["ten"].casefold() == ten.casefold() for m, x in self.doi_xe.items() if m != ma):
            raise LoiThaoTac(f"Đã có xe tên “{ten}”. Hãy đặt tên khác để dễ phân biệt.")
        return ten, bien_so

    def _phieu_dang_mo(self, ma):
        return next((p for p in (self.trang_thai or {}).get("phieu", ())
                     if p["ma_xe"] == ma and p["trang_thai"] not in ("xong", "da_huy")), None)

    def _can_ranh(self, ma, viec):
        if p := self._phieu_dang_mo(ma):
            raise LoiThaoTac(f"Phiếu {p['ma']} chưa xong nên chưa {viec} được")

    # ------------------------------------------------------------ Việc chạy nền
    def khoi_dong(self):
        self.tt["trung-tam"].bat()
        time.sleep(0.8)
        for ten in DON_VI:
            self.tt[ten].bat()

    def ghi_hoat_dong(self, mo_ta, xe=None, loai="he-thong"):
        self.hoat_dong.append({"id": next(self._dem), "luc": time.time(), "xe": xe, "loai": loai, "mo_ta": mo_ta})

    def lay_trang_thai(self):
        """Đọc định kỳ trạng thái từ trung tâm. None nghĩa là trung tâm không trả lời."""
        url = f"http://{chung.HOST}:{chung.CONG_WEB}/api/trang-thai"
        while not self.dung.is_set():
            try:
                with urllib.request.urlopen(url, timeout=2) as r:
                    self.trang_thai = json.load(r)
                self._theo_doi(self.trang_thai)
            except (OSError, ValueError):
                self.trang_thai = None
            time.sleep(0.4)

    def _theo_doi(self, tt):
        """Chuyển các lần trao đổi mới thành nhật ký hoạt động, và nhớ số liệu cuối của từng xe."""
        sk = tt["su_kien"]
        if sk["phien"] != self._phien_sk:  # trung tâm vừa khởi động, đánh số lại từ đầu
            self._phien_sk, self._sk_cuoi = sk["phien"], 0
        for e in sk["ds"]:
            if e["id"] > self._sk_cuoi:
                self._sk_cuoi = e["id"]
                if e.get("mo_ta"):
                    self.ghi_hoat_dong(e["mo_ta"], e.get("xe"), e["kieu"])
        for x in tt["xe"]:
            if x["ma_xe"] in self.doi_xe:
                self.xe_cuoi[x["ma_xe"]] = {k: x[k] for k in (
                    "quang_duong", "nhien_lieu", "ap_suat", "nhiet_do", "con_bao_duong", "su_co")}

    def tu_thoat(self):
        """Đóng hết trang web quá 10 giây thì tự dừng, không để tiến trình ẩn chạy ngầm."""
        lan_cuoi = time.monotonic() + 50  # chờ trình duyệt mở lần đầu
        while not self.dung.wait(1):
            if self.so_trang > 0:
                lan_cuoi = time.monotonic()
            elif time.monotonic() - lan_cuoi > 10:
                self.dung_tat_ca()

    def dung_tat_ca(self):
        """Dừng lần lượt xe, đơn vị dịch vụ rồi tới trung tâm."""
        if self.dang_dung:
            return
        self.dang_dung = True
        thu_tu = {"xe": 0, "thu": 1, "dich_vu": 2, "server": 3}
        for t in sorted(list(self.tt.values()), key=lambda t: thu_tu[t.loai]):
            if t.dang_chay:
                t.tat()
                time.sleep(0.15)  # để trang web kịp hiện từng phần dừng lại
        time.sleep(1)
        self.dung.set()

    def anh_chup(self):
        ds = list(self.tt.values())
        return {"tien_trinh": {t.ten: {"loai": t.loai, "chay": t.dang_chay, "nhat_ky": list(t.nhat_ky)[-40:]}
                               for t in ds},
                "doi_xe": [{"ma": ma, **x} for ma, x in sorted(self.doi_xe.items())],
                "so_xe_cu": len(self.doi_cu), "hoat_dong": list(self.hoat_dong),
                "trung_tam": self.trang_thai, "dang_dung": self.dang_dung}

    # ------------------------------------------------------------ Lệnh từ trang web
    def lam(self, yc):
        ham = getattr(self, f"lam_{yc['viec']}", None)
        if ham is None:
            raise ValueError("Lệnh không hợp lệ")
        if self.dang_dung:
            raise LoiThaoTac("Ứng dụng đang dừng")
        return ham(yc) or {}

    def lam_them_xe(self, yc):
        with self.khoa:
            trong = [m for m in MA_XE if m not in self.doi_xe]
            if not trong:
                raise LoiThaoTac(f"Đội xe đã đủ {len(MA_XE)} xe")
            ma = yc.get("ma") or trong[0]
            if ma not in trong:
                raise LoiThaoTac(f"Mã {ma} đang được dùng cho xe khác")
            if yc.get("loai", "con") not in LOAI_XE:
                raise ValueError("Loại xe không hợp lệ")
            ten, bien_so = self._thong_tin(yc, ma)
            self._them(ma, {"ten": ten, "bien_so": bien_so, "loai": yc.get("loai", "con"), "tao_luc": time.time()})
            self._luu_doi_xe()
        self.ghi_hoat_dong("Thêm vào đội xe", ma)
        return {"ma": ma}

    def lam_dung_lai_doi_xe(self, yc):
        with self.khoa:
            if self.doi_xe or not self.doi_cu:
                raise LoiThaoTac("Không có đội xe cũ để dùng lại")
            for ma, xe in self.doi_cu.items():
                self._them(ma, xe)
        self.ghi_hoat_dong(f"Dùng lại {len(self.doi_xe)} xe của lần trước")

    def lam_sua_xe(self, yc):
        ma = yc["ma"]
        with self.khoa:
            ten, bien_so = self._thong_tin(yc, ma)
            self.doi_xe[ma].update(ten=ten, bien_so=bien_so)
            self._luu_doi_xe()
        if self.tt[ma].dang_chay:
            self.tt[ma].goi(lenh="doi_ten", ten=ten)

    def lam_xoa_xe(self, yc):
        ma = yc["ma"]
        self._can_ranh(ma, "xóa xe")
        with self.khoa:
            ten = self.doi_xe[ma]["ten"]
            self.tt[ma].tat()
            self._quen_xe(ma)
            del self.tt[ma], self.doi_xe[ma]
            self.xe_cuoi.pop(ma, None)
            self._luu_doi_xe()
        self.ghi_hoat_dong(f"Xóa {ten} ({ma}) khỏi đội xe")

    def lam_bat(self, yc):
        ten = yc["ten"]
        self.tt[ten].bat()
        self._ghi_bat_tat(ten, "Nổ máy", "trực lại", "hoạt động trở lại")

    def lam_tat(self, yc):
        ten = yc["ten"]
        if self.tt[ten].loai == "xe":
            self._can_ranh(ten, "tắt máy")
        self.tt[ten].tat()
        self._ghi_bat_tat(ten, "Tắt máy", "nghỉ", "ngừng hoạt động")

    def _ghi_bat_tat(self, ten, xe, dich_vu, trung_tam):
        if ten in self.doi_xe:
            self.ghi_hoat_dong(xe, ten)
        elif ten in DON_VI:
            self.ghi_hoat_dong(f"{DON_VI[ten]['ten']} {dich_vu}")
        elif ten == "trung-tam":
            self.ghi_hoat_dong(f"Trung tâm {trung_tam}")

    def lam_dich_vu(self, yc):
        return self.tt[yc["ma"]].goi(lenh="dich_vu", don_vi=yc["don_vi"], viec=yc["cac_viec"],
                                     ghi_chu=str(yc.get("ghi_chu", ""))[:200])

    def lam_huy_dich_vu(self, yc):
        return self.tt[yc["ma"]].goi(lenh="huy", ma_phieu=yc["ma_phieu"])

    def lam_tinh_chuyen(self, yc):
        km = float(yc["km"])
        if not 1 <= km <= 3000:
            raise LoiThaoTac("Quãng đường phải từ 1 tới 3000 km")
        return self.tt[yc["ma"]].goi(lenh="tinh_chuyen", km=km)

    def lam_nhan_tin(self, yc):
        noi_dung = " ".join(str(yc["noi_dung"]).split())[:200]
        if not noi_dung:
            raise LoiThaoTac("Hãy nhập nội dung tin nhắn")
        if yc["den"] not in self.doi_xe and yc["den"] not in DON_VI:
            raise LoiThaoTac("Bên nhận này không còn trong danh sách")
        return self.tt["trung-tam"].goi(lenh="nhan_tin", den=yc["den"], noi_dung=noi_dung,
                                        quan_trong=bool(yc["quan_trong"]))

    def lam_gia_lap(self, yc):
        ma, tinh_huong = yc["ma"], yc["tinh_huong"]
        if tinh_huong == "song_yeu":
            self.tt[ma].goi(lenh="song_yeu")
            self.ghi_hoat_dong("Giả lập: đi vào vùng sóng yếu", ma)
        elif tinh_huong == "toi_han":
            self.tt[ma].goi(lenh="toi_han")
            self.ghi_hoat_dong("Giả lập: tới hạn bảo dưỡng", ma)
        else:
            self.tt[ma].goi(lenh="su_co", ten=tinh_huong)
            self.ghi_hoat_dong(f"Giả lập: {SU_CO[tinh_huong].lower()}", ma)

    def lam_tu_kiem_tra(self, yc):
        if not self.tt["thu-nghiem"].dang_chay:
            self.tt["thu-nghiem"].nhat_ky.clear()
            self.tt["thu-nghiem"].bat()

    def lam_dung_tat_ca(self, yc):
        threading.Thread(target=self.dung_tat_ca, daemon=True).start()

    def danh_muc(self):
        """Những thứ không đổi mà trang web cần: danh mục, ngưỡng, mốc giờ mô phỏng."""
        return {"phien_ban": chung.PHIEN_BAN, "goc": self.goc, "he_so": chung.HE_SO_THOI_GIAN,
                "nhanh": chung.NHANH, "cong_web": chung.CONG_WEB, "ma_xe": MA_XE, "don_vi": DON_VI,
                "viec": VIEC, "su_co": SU_CO,
                "loai_xe": LOAI_XE, "nguong_nhien_lieu": chung.NGUONG_NHIEN_LIEU,
                "sap_bao_duong": chung.SAP_BAO_DUONG}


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

    def _tra_json(self, du_lieu, ma=200):
        self._tra("application/json", json.dumps(du_lieu, ensure_ascii=False).encode(), ma)

    def do_GET(self):
        bang = self.server.bang
        if not self._dung_host():
            return
        if self.path in TRANG:
            tep, kieu = TRANG[self.path]
            self._tra(kieu, (chung.THU_MUC_TAI_NGUYEN / "web" / tep).read_bytes())
        elif self.path == "/api/danh-muc":
            self._tra_json(bang.danh_muc())
        elif self.path == "/api/anh-chup":
            self._tra_json(bang.anh_chup())
        elif self.path == "/su-kien":
            with bang.khoa:
                bang.so_trang += 1
            try:
                self._tra("text/event-stream", b"")
                while not bang.dung.is_set():
                    du_lieu = json.dumps(bang.anh_chup(), ensure_ascii=False).encode()
                    self.wfile.write(b"data: " + du_lieu + b"\n\n")
                    time.sleep(0.4)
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
            self._tra_json(self.server.bang.lam(
                json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        except LoiThaoTac as loi:
            self._tra_json({"loi": str(loi)}, 400)
        except (KeyError, TypeError, ValueError):
            self._tra_json({"loi": "Yêu cầu không hợp lệ"}, 400)
        except OSError:
            pass  # trang web đã đóng trước khi nhận trả lời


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
    chung.ghi(f"Nhịp Xe {chung.PHIEN_BAN}: {DIA_CHI}. Đóng trang web hoặc nhấn Ctrl+C để dừng tất cả.")
    try:
        while not bang.dung.wait(1):
            pass
    except KeyboardInterrupt:
        bang.dung_tat_ca()


if __name__ == "__main__":
    main()

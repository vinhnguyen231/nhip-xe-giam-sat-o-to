"""Ô tô (Client). Mỗi xe là một tiến trình riêng.

Chạy:  py o_to.py --id XE01
"""
import argparse
import json
import random
import socket
import threading
import time
import uuid
from typing import Any
from xmlrpc.client import Fault, ServerProxy

import chung
from chung import KhachBroker, ghi, ket_noi_toi

HE_SO_THOI_GIAN = 10  # 1 giây thật = 10 giây mô phỏng, để số liệu đổi nhanh hơn
CHU_KY = 0.5          # giây
SU_CO = {"qua_nhiet": "Động cơ quá nhiệt", "xi_lop": "Xì lốp", "het_xang": "Sắp hết nhiên liệu"}


class XeMoPhong:
    """Sinh dữ liệu có quan hệ với nhau: chạy nhanh thì nóng máy và tốn xăng hơn."""

    def __init__(self, ma_xe):
        self.ma_xe = ma_xe
        self.phien = uuid.uuid4().hex[:8]
        self._khoa = threading.Lock()
        self.toc_do, self.nhiet_do = 0.0, 40.0
        self.nhien_lieu, self.ap_suat = random.uniform(70, 100), 2.3
        self.quang_duong, self.giay = 0.0, 0.0
        self.muc_tieu = random.uniform(40, 80)
        self.su_co = set()

    def buoc(self, dt):
        with self._khoa:
            dt *= HE_SO_THOI_GIAN
            if random.random() < 0.05:
                self.muc_tieu = random.uniform(20, 100)
            muc_tieu = 0 if self.nhien_lieu <= 0 else self.muc_tieu
            self.toc_do = max(0.0, self.toc_do + (muc_tieu - self.toc_do) * 0.15
                              + random.uniform(-1, 1) * (muc_tieu > 0))
            km = self.toc_do * dt / 3600
            lit = km * (6 + 0.0008 * (self.toc_do - 60) ** 2) / 100 + 0.8 * dt / 3600
            nhiet_dich = 125 if "qua_nhiet" in self.su_co else 75 + self.toc_do * 0.2
            self.nhiet_do += (nhiet_dich - self.nhiet_do) * 0.1 + random.uniform(-0.3, 0.3)
            ap_dich = 1.4 if "xi_lop" in self.su_co else 2.3
            self.ap_suat += (ap_dich - self.ap_suat) * 0.15 + random.uniform(-0.005, 0.005)
            self.nhien_lieu = max(0.0, self.nhien_lieu - lit / 50 * 100)
            self.quang_duong += km
            self.giay += dt

    def gay_su_co(self, ten):
        with self._khoa:
            self.su_co.add(ten)
            if ten == "het_xang":
                self.nhien_lieu = min(self.nhien_lieu, 8.0)

    def khoi_phuc(self):
        with self._khoa:
            self.su_co.clear()
            self.nhien_lieu, self.ap_suat = 100.0, 2.3
            self.nhiet_do = min(self.nhiet_do, 90.0)

    def mau(self):
        with self._khoa:
            return {"ma_xe": self.ma_xe, "phien": self.phien,
                    "toc_do": round(self.toc_do, 1), "nhiet_do": round(self.nhiet_do, 1),
                    "nhien_lieu": round(self.nhien_lieu, 4), "ap_suat": round(self.ap_suat, 2),
                    "quang_duong": round(self.quang_duong, 5), "giay": round(self.giay, 2),
                    "gui_luc": time.time()}


def cac_canh_bao(mau):
    """Trả về {topic: nội dung} cho những chỉ số đang vượt ngưỡng."""
    kq = {}
    if mau["nhiet_do"] > chung.NGUONG_NHIET_DO:
        kq["canhbao/nhietdo"] = f"Động cơ quá nhiệt: {mau['nhiet_do']} °C"
    if mau["nhien_lieu"] < chung.NGUONG_NHIEN_LIEU:
        kq["canhbao/nhienlieu"] = f"Sắp hết nhiên liệu: còn {mau['nhien_lieu']:.1f}%"
    if mau["ap_suat"] < chung.NGUONG_AP_SUAT:
        kq["canhbao/apsuat"] = f"Áp suất lốp thấp: {mau['ap_suat']} bar"
    return kq


def gui_yeu_cau_bao_duong(ma_xe, mo_ta):
    """TCP: gửi yêu cầu và chờ thông báo xác nhận."""
    kn = ket_noi_toi(chung.CONG_TCP)
    try:
        kn.gui({"ma_xe": ma_xe, "mo_ta": mo_ta})
        tra_loi = kn.nhan()
        if tra_loi is None:
            raise ConnectionError("Trung tâm đóng kết nối trước khi xác nhận")
        return tra_loi
    finally:
        kn.dong()


def tao_rpc() -> Any:
    return ServerProxy(f"http://{chung.HOST}:{chung.CONG_RPC}/", allow_none=True)


class OTo:
    def __init__(self, ma_xe, ti_le_mat=0.0, an_menu=False):
        self.an_menu = an_menu
        self.xe = XeMoPhong(ma_xe)
        self.ti_le_mat = ti_le_mat
        self.broker = KhachBroker(ma_xe, lambda t: ghi(f"Tin ({t['loai']}) từ {t['tu']}: {t['noi_dung']}"))
        for viec in (self._mo_phong, self._gui_udp, self._gui_luong, self._theo_doi_canh_bao):
            threading.Thread(target=viec, daemon=True).start()

    def _mo_phong(self):
        while True:
            self.xe.buoc(CHU_KY)
            time.sleep(CHU_KY)

    def _gui_udp(self):
        """Gửi rồi quên: không biết gói có tới hay không."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        seq = 0
        while True:
            seq += 1
            if random.random() >= self.ti_le_mat:  # giả lập mất gói trên đường truyền
                try:
                    sock.sendto(json.dumps({**self.xe.mau(), "seq": seq}).encode(),
                                (chung.HOST, chung.CONG_UDP))
                except OSError:
                    pass
            time.sleep(1)

    def _gui_luong(self):
        """Giữ một kết nối TCP và đẩy mẫu liên tục, đứt thì nối lại."""
        da_bao_loi = False
        while True:
            kn = None
            try:
                kn = ket_noi_toi(chung.CONG_LUONG)
                ghi("Đã mở luồng dữ liệu tới trung tâm")
                da_bao_loi = False
                while True:
                    kn.gui(self.xe.mau())
                    time.sleep(CHU_KY)
            except OSError:
                if not da_bao_loi:
                    ghi("Mất kết nối luồng, đang tự kết nối lại...")
                    da_bao_loi = True
            finally:
                if kn:
                    kn.dong()
            time.sleep(1)

    def _theo_doi_canh_bao(self):
        """Publish một lần khi chỉ số bắt đầu vượt ngưỡng, gửi lỗi thì thử lại."""
        da_gui = set()
        while True:
            hien_tai = cac_canh_bao(self.xe.mau())
            da_gui &= hien_tai.keys()
            for topic, noi_dung in hien_tai.items():
                if topic not in da_gui:
                    try:
                        so = self.broker.xuat_ban(topic, noi_dung)["so_ben_nhan"]
                        ghi(f"Đã phát cảnh báo [{topic}] tới {so} bên: {noi_dung}")
                        da_gui.add(topic)
                    except OSError:
                        pass
            time.sleep(CHU_KY)

    # ------------------------------------------------------------ Menu
    def _hoi(self, cau_hoi):
        return input("" if self.an_menu else cau_hoi)

    def bao_duong(self):
        mo_ta = self._hoi("  Nội dung bảo dưỡng: ").strip() or "Bảo dưỡng định kỳ"
        kq = gui_yeu_cau_bao_duong(self.xe.ma_xe, mo_ta)
        print(f"  Trung tâm xác nhận: {kq['trang_thai']}, mã phiếu {kq['ma_phieu']}")

    def goi_rpc(self):
        km = float(self._hoi("  Quãng đường cần đi (km) [50]: ").strip() or 50)
        with tao_rpc() as rpc:
            ma = self.xe.ma_xe
            print(f"  Tốc độ trung bình : {rpc.toc_do_trung_binh(ma)} km/h")
            print(f"  Mức tiêu thụ      : {rpc.muc_tieu_thu(ma)} lít/100 km")
            print(f"  Thời gian dự kiến : {rpc.thoi_gian_du_kien(ma, km)} phút cho {km:g} km")

    def _hoi_tin(self):
        den = self._hoi("  Gửi tới [cuu-ho]: ").strip() or "cuu-ho"
        return den, self._hoi("  Nội dung: ").strip() or "Cần hỗ trợ"

    def tam_thoi(self):
        kq = self.broker.gui_tam_thoi(*self._hoi_tin())
        print("  Đã giao ngay" if kq["da_giao"] else "  Bên nhận offline: tin đã bị bỏ")

    def ben_vung(self):
        self.broker.gui_ben_vung(*self._hoi_tin())
        print("  Đã lưu vào hàng đợi: bên nhận sẽ nhận ngay hoặc khi trực tuyến lại")

    def trang_thai(self):
        m = self.xe.mau()
        print(f"  {m['ma_xe']}: {m['toc_do']} km/h | {m['nhiet_do']} °C | "
              f"xăng {m['nhien_lieu']:.1f}% | lốp {m['ap_suat']} bar | {m['quang_duong']:.1f} km")

    def menu(self):
        chuc_nang = {
            "1": ("Gửi yêu cầu bảo dưỡng (TCP)", self.bao_duong),
            "2": ("Tính toán từ xa (RPC)", self.goi_rpc),
            "3": ("Gửi tin tạm thời", self.tam_thoi),
            "4": ("Gửi tin bền vững", self.ben_vung),
            "5": ("Gây sự cố: quá nhiệt", lambda: self.xe.gay_su_co("qua_nhiet")),
            "6": ("Gây sự cố: xì lốp", lambda: self.xe.gay_su_co("xi_lop")),
            "7": ("Gây sự cố: sắp hết xăng", lambda: self.xe.gay_su_co("het_xang")),
            "8": ("Khôi phục xe", self.xe.khoi_phuc),
            "9": ("Xem trạng thái xe", self.trang_thai),
        }
        while True:
            if not self.an_menu:
                print(f"\n--- {self.xe.ma_xe} ---")
                for phim, (ten, _) in chuc_nang.items():
                    print(f"  {phim}. {ten}")
                print("  0. Thoát")
            chon = self._hoi("Chọn: ").strip()
            if chon == "0":
                return
            if chon not in chuc_nang:
                print("  Lựa chọn không hợp lệ")
                continue
            try:
                chuc_nang[chon][1]()
            except Fault as loi:
                print(f"  Lỗi từ trung tâm: {loi.faultString}")
            except ValueError:
                print("  Quãng đường phải là một số")
            except OSError as loi:
                print(f"  Không liên lạc được với trung tâm: {loi}")


def main():
    ts = argparse.ArgumentParser(description="Ô tô mô phỏng")
    ts.add_argument("--id", default="XE01", help="mã xe")
    ts.add_argument("--mat-goi", type=float, default=0.0, help="tỉ lệ mất gói UDP giả lập, 0 đến 1")
    ts.add_argument("--tu-dong", action="store_true", help="chạy không có menu")
    ts.add_argument("--an-menu", action="store_true", help="nhận lệnh qua stdin, không in menu")
    ts.add_argument("--su-co", choices=SU_CO, help="gây sự cố sau 5 giây")
    ts = ts.parse_args()
    o_to = OTo(ts.id, ts.mat_goi, ts.an_menu)
    if ts.su_co:
        threading.Timer(5, o_to.xe.gay_su_co, [ts.su_co]).start()
    try:
        if ts.tu_dong:
            while True:
                time.sleep(1)
        time.sleep(0.5)
        o_to.menu()
    except (KeyboardInterrupt, EOFError):
        pass


if __name__ == "__main__":
    main()

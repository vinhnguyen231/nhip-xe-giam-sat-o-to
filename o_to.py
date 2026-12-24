"""Ô tô (Client). Mỗi xe là một tiến trình riêng.

Chạy:  py o_to.py --id XE01 --ten "Xe giao hàng"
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
from chung import DON_VI, HE_SO_THOI_GIAN, LOAI_XE, SU_CO, VIEC, KhachBroker, ghi, ket_noi_toi, so

CHU_KY = 0.5                # giây giữa hai bước mô phỏng


class XeMoPhong:
    """Sinh dữ liệu có quan hệ với nhau: chạy nhanh thì nóng máy và tốn xăng hơn, xì lốp thì
    phải dừng, thay lốp thì áp suất tăng dần trở lại. Thông số lấy theo loại xe."""

    GIU_LAI = ("quang_duong", "nhien_lieu", "ap_suat", "nhiet_do", "con_bao_duong")

    def __init__(self, ma_xe, ten="", ban_dau=None, loai="con"):
        self.ma_xe, self.ten = ma_xe, ten or ma_xe
        self.loai, self.ts = loai, LOAI_XE[loai]
        self.phien = uuid.uuid4().hex[:8]
        self._khoa = threading.Lock()
        self.toc_do, self.nhiet_do = 0.0, 40.0
        self.nhien_lieu, self.ap_suat = random.uniform(55, 100), self.ts["lop"]
        self.quang_duong, self.da_dung, self.giay = 0.0, 0.0, 0.0
        self.con_bao_duong = random.uniform(0.07, 0.6) * self.ts["bao_duong"]
        self.muc_tieu = self._chon_toc_do()
        self.su_co = set()
        self.hong = False           # hỏng tới mức không chạy được nữa
        self.do_xang = False        # tài xế đang ghé trạm xăng
        self.xang_dich = None       # mức xăng cần đạt khi được tiếp nhiên liệu
        self.dich_vu = None         # phiếu đang mở: mã, đơn vị, kiểu bước và việc đang làm
        if ban_dau:                 # nổ máy lại thì tiếp tục từ tình trạng lúc tắt máy
            for k in self.GIU_LAI:
                setattr(self, k, float(ban_dau[k]))
            self.su_co = set(ban_dau["su_co"])

    def _chon_toc_do(self):
        if "but_toc" in self.ts and random.random() < 0.2:
            return self.ts["but_toc"]
        return random.uniform(*self.ts["toc_do"])

    @property
    def trang_thai(self):
        if self.dich_vu:
            kieu = self.dich_vu["kieu"]
            if self.dich_vu["don_vi"] == "cuu-ho":
                return "cho_cuu_ho" if kieu in ("cho", "di_chuyen") else "dang_sua"
            if kieu == "di_chuyen":
                return "duoc_keo" if self.hong else "ve_xuong"
            if kieu != "cho":
                return "dang_sua"
        return "dung" if self.hong else "do_xang" if self.do_xang else "chay"

    def buoc(self, dt):
        """Tiến mô phỏng thêm dt giây thật."""
        with self._khoa:
            giay, tt = dt * HE_SO_THOI_GIAN, self.trang_thai
            no_may = tt in ("chay", "ve_xuong")
            dang_lam = self.dich_vu and self.dich_vu["viec"]
            self._doi_toc_do(tt)
            km = self.toc_do * giay / 3600
            lit = (km * (self.ts["tieu_thu"] + self.ts["can_gio"] * (self.toc_do - 60) ** 2) / 100
                   + self.ts["tieu_thu"] / 8 * giay / 3600) if no_may else 0
            self.quang_duong += km
            self.con_bao_duong -= km
            self.da_dung += lit
            self._doi_nhien_lieu(tt, lit, dang_lam)
            self._doi_nhiet_do(no_may, dang_lam)
            self._doi_ap_suat(dang_lam)
            if not self.su_co:
                self.hong = False
            elif (self.ap_suat < 0.65 * self.ts["lop"] or self.nhiet_do > self.ts["nguong_nhiet"] + 10
                  or self.nhien_lieu < 4):
                self.hong = True
            self.giay += giay

    def _doi_toc_do(self, tt):
        if tt == "chay":
            if random.random() < 0.06:
                self.muc_tieu = self._chon_toc_do()
            dich = min(self.muc_tieu, 30) if self.su_co else self.muc_tieu
        else:
            dich = 40 if tt in ("ve_xuong", "duoc_keo") else 0
        self.toc_do += (dich - self.toc_do) * (self.ts["tang_toc"] if dich else 0.35)
        if dich:
            self.toc_do = max(0.0, self.toc_do + random.uniform(-1, 1))
        elif self.toc_do < 1:
            self.toc_do = 0.0

    def _doi_nhien_lieu(self, tt, lit, dang_lam):
        self.nhien_lieu = max(0.0, self.nhien_lieu - lit / self.ts["binh"] * 100)
        if dang_lam == "tiep_xang":
            if self.xang_dich is None:  # xưởng đổ đầy, cứu hộ chỉ mang theo 20 lít, hoặc 15% bình với xe lớn
                them = max(20 / self.ts["binh"] * 100, 15)
                self.xang_dich = 100 if self.dich_vu["don_vi"] == "xuong" else min(100, self.nhien_lieu + them)
            self.nhien_lieu = min(self.xang_dich, self.nhien_lieu + 5)
        elif "het_xang" in self.su_co:
            if self.nhien_lieu > 3:
                self.nhien_lieu = max(3.0, self.nhien_lieu - 6)
        elif tt == "do_xang":
            self.nhien_lieu = min(100.0, self.nhien_lieu + 7)
            self.do_xang = self.nhien_lieu < 100
        elif tt == "chay" and self.nhien_lieu < 15:
            self.do_xang = True

    def _doi_nhiet_do(self, no_may, dang_lam):
        if dang_lam == "lam_mat":
            dich, nhanh = 80, 0.2
        elif "qua_nhiet" in self.su_co:
            dich, nhanh = self.ts["nguong_nhiet"] + (18 if no_may else 4), 0.1
        elif no_may:
            dich, nhanh = self.ts["nhiet"] + 18 * self.toc_do / self.ts["toc_do"][1], 0.12
        else:
            dich, nhanh = 60, 0.03
        self.nhiet_do += (dich - self.nhiet_do) * nhanh + random.uniform(-0.3, 0.3)

    def _doi_ap_suat(self, dang_lam):
        xi = "xi_lop" in self.su_co and dang_lam != "thay_lop"
        chuan = self.ts["lop"]
        self.ap_suat += ((0.35 * chuan if xi else chuan) - self.ap_suat) * 0.2 + chuan * random.uniform(-0.002, 0.002)

    def gay_su_co(self, ten):
        with self._khoa:
            self.su_co.add(ten)

    def toi_han_bao_duong(self):
        with self._khoa:
            self.con_bao_duong = min(self.con_bao_duong, 0.02 * self.ts["bao_duong"])

    # ------------------------------------------------------------ Dịch vụ
    def cho_dich_vu(self, ma, don_vi):
        with self._khoa:
            # Tiến độ có thể tới trước câu trả lời của trung tâm, khi đó giữ nguyên.
            if self.dich_vu is None or self.dich_vu["ma"] != ma:
                self.dich_vu = {"ma": ma, "don_vi": don_vi, "kieu": "cho", "viec": None}

    def theo_tien_do(self, td):
        """Cứu hộ hoặc xưởng báo tiến độ: xe dừng chờ, về xưởng, được sửa hay chạy tiếp cho khớp."""
        with self._khoa:
            for b in td["cac_buoc"][:td["buoc"]]:
                self._sua_xong(b["viec"])
            if td["trang_thai"] == "xong":
                self.dich_vu = None
                return
            b = td["cac_buoc"][td["buoc"]] if td["trang_thai"] == "dang_lam" else {"kieu": "cho", "viec": None}
            self.dich_vu = {"ma": td["ma_phieu"], "don_vi": td["don_vi"], "kieu": b["kieu"], "viec": b["viec"]}

    def _sua_xong(self, viec):
        if viec is None:
            return
        self.su_co.discard(VIEC[viec]["su_co"])
        if viec == "tiep_xang":
            self.xang_dich = None
        elif viec == "bao_duong":
            self.con_bao_duong = float(self.ts["bao_duong"])

    def bo_dich_vu(self):
        with self._khoa:
            self.dich_vu = None

    def mau(self):
        with self._khoa:
            return {"ma_xe": self.ma_xe, "ten": self.ten, "loai": self.loai, "phien": self.phien,
                    "toc_do": round(self.toc_do, 1), "nhiet_do": round(self.nhiet_do, 1),
                    "nhien_lieu": round(self.nhien_lieu, 2), "ap_suat": round(self.ap_suat, 2),
                    "quang_duong": round(self.quang_duong, 5), "da_dung": round(self.da_dung, 5),
                    "con_bao_duong": round(self.con_bao_duong), "giay": round(self.giay, 2),
                    "trang_thai": self.trang_thai, "su_co": sorted(self.su_co), "gui_luc": time.time()}


def cac_canh_bao(mau):
    """Trả về {topic: nội dung} cho những chỉ số đang vượt ngưỡng."""
    kq, ts = {}, LOAI_XE[mau["loai"]]
    if mau["nhiet_do"] > ts["nguong_nhiet"]:
        kq["canhbao/nhietdo"] = f"máy quá nóng, {so(mau['nhiet_do'])} °C"
    if mau["nhien_lieu"] < chung.NGUONG_NHIEN_LIEU:
        kq["canhbao/nhienlieu"] = f"sắp hết {ts['nhien_lieu'].lower()}, còn {so(mau['nhien_lieu'], 0)}%"
    if mau["ap_suat"] < ts["nguong_lop"]:
        kq["canhbao/apsuat"] = f"lốp mất hơi, còn {so(mau['ap_suat'], 2)} bar"
    return kq


def gui_yeu_cau(**yeu_cau):
    """TCP: gửi yêu cầu dịch vụ và chờ thông báo xác nhận."""
    kn = ket_noi_toi(chung.CONG_TCP)
    try:
        kn.gui(yeu_cau)
        tra_loi = kn.nhan()
        if tra_loi is None:
            raise ConnectionError("Trung tâm đóng kết nối trước khi xác nhận")
        return tra_loi
    finally:
        kn.dong()


def tao_rpc() -> Any:
    return ServerProxy(f"http://{chung.HOST}:{chung.CONG_RPC}/", allow_none=True)


class OTo:
    def __init__(self, ma_xe, ten="", ti_le_mat=0.0, ban_dau=None, loai="con"):
        self.xe = XeMoPhong(ma_xe, ten, ban_dau, loai)
        self.ti_le_mat = ti_le_mat
        self.song_yeu_den = 0.0
        self.broker = KhachBroker(ma_xe, self._khi_nhan, [f"tiendo/{ma_xe}"], dang_ky_ben_vung=True)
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
            # Giả lập mất gói trên đường truyền. Vào vùng sóng yếu thì mất gần nửa.
            ti_le = 0.45 if time.time() < self.song_yeu_den else self.ti_le_mat
            if random.random() >= ti_le:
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
                        so_ben = self.broker.xuat_ban(topic, noi_dung)["so_ben_nhan"]
                        ghi(f"Đã phát cảnh báo [{topic}] tới {so_ben} bên: {noi_dung}")
                        da_gui.add(topic)
                    except OSError:
                        pass
            time.sleep(CHU_KY)

    def _khi_nhan(self, tin):
        if tin.get("topic", "").startswith("tiendo/"):
            self.xe.theo_tien_do(tin["noi_dung"])
            return
        ghi(f"Tin ({tin['loai']}) từ {tin['tu']}: {tin['noi_dung']}")
        if tin["tu"] == "trung-tam":
            threading.Timer(1.5, self._tra_loi).start()

    def _tra_loi(self):
        try:
            self.broker.gui_tam_thoi("trung-tam", "Đã nhận")
        except OSError:
            pass

    # ------------------------------------------------------------ Việc theo lệnh
    def goi_dich_vu(self, don_vi, viec, ghi_chu=""):
        kq = gui_yeu_cau(ma_xe=self.xe.ma_xe, don_vi=don_vi, viec=viec, ghi_chu=ghi_chu)
        if kq["trang_thai"] != "DA_NHAN":
            raise ValueError(kq["ly_do"])
        self.xe.cho_dich_vu(kq["ma_phieu"], don_vi)
        return kq["ma_phieu"]

    def huy_dich_vu(self, ma_phieu):
        kq = gui_yeu_cau(loai="huy", ma_phieu=ma_phieu)
        if kq["trang_thai"] != "DA_HUY":
            raise ValueError(kq["ly_do"])
        self.xe.bo_dich_vu()

    def tinh_chuyen(self, km):
        """Gọi ba hàm trên trung tâm (RPC), rồi so lượng nhiên liệu cần với lượng còn trong bình."""
        ma = self.xe.ma_xe
        with tao_rpc() as rpc:
            toc_do, tieu_thu = rpc.toc_do_trung_binh(ma), rpc.muc_tieu_thu(ma)
            phut = rpc.thoi_gian_du_kien(ma, km)
        return {"km": km, "toc_do": toc_do, "tieu_thu": tieu_thu, "phut": phut,
                "can_lit": round(km * tieu_thu / 100, 1),
                "con_lit": round(self.xe.mau()["nhien_lieu"] / 100 * self.xe.ts["binh"], 1)}

    def lam_lenh(self, yc):
        """Lệnh từ bảng điều khiển."""
        lenh = yc["lenh"]
        if lenh == "dich_vu":
            return {"ma_phieu": self.goi_dich_vu(yc["don_vi"], yc["viec"], yc.get("ghi_chu", ""))}
        if lenh == "huy":
            return self.huy_dich_vu(yc["ma_phieu"])
        if lenh == "tinh_chuyen":
            return self.tinh_chuyen(yc["km"])
        if lenh == "doi_ten":
            self.xe.ten = yc["ten"]
        elif lenh == "song_yeu":
            self.song_yeu_den = time.time() + 20
        elif lenh == "toi_han":
            self.xe.toi_han_bao_duong()
        elif lenh == "su_co" and yc["ten"] in SU_CO:
            self.xe.gay_su_co(yc["ten"])
        else:
            raise ValueError("Lệnh không hợp lệ")

    # ------------------------------------------------------------ Menu dòng lệnh
    def _menu_dich_vu(self, don_vi):
        viec = [m for m, v in VIEC.items() if don_vi in v["don_vi"]]
        for i, m in enumerate(viec, 1):
            print(f"    {i}. {VIEC[m]['ten']}")
        chon = input("  Chọn việc [1]: ").strip() or "1"
        ma = self.goi_dich_vu(don_vi, [viec[int(chon) - 1]])
        print(f"  {DON_VI[don_vi]['ten']}: trung tâm đã nhận, mã phiếu {ma}")

    def _menu_chuyen_di(self):
        kq = self.tinh_chuyen(float(input("  Quãng đường cần đi (km) [50]: ").strip() or 50))
        print(f"  Tốc độ trung bình : {so(kq['toc_do'], 2)} km/h")
        print(f"  Mức tiêu thụ      : {so(kq['tieu_thu'], 2)} lít/100 km")
        print(f"  Thời gian dự kiến : {so(kq['phut'])} phút cho {kq['km']:g} km")
        print(f"  Cần / còn         : {so(kq['can_lit'])} / {so(kq['con_lit'])} lít")

    def _menu_nhan(self, ben_vung):
        den = input("  Gửi tới [cuu-ho]: ").strip() or "cuu-ho"
        noi_dung = input("  Nội dung: ").strip() or "Cần hỗ trợ"
        if ben_vung:
            self.broker.gui_ben_vung(den, noi_dung)
            print("  Đã lưu vào hàng đợi: bên nhận sẽ nhận ngay hoặc khi trực tuyến lại")
        else:
            da_giao = self.broker.gui_tam_thoi(den, noi_dung)["da_giao"]
            print("  Đã giao ngay" if da_giao else "  Bên nhận đang tắt: tin đã bị bỏ")

    def _menu_trang_thai(self):
        m = self.xe.mau()
        print(f"  {m['ten']} ({m['ma_xe']}): {so(m['toc_do'])} km/h | {so(m['nhiet_do'])} °C | "
              f"{self.xe.ts['nhien_lieu'].lower()} {so(m['nhien_lieu'], 0)}% | lốp {so(m['ap_suat'], 2)} bar | "
              f"{so(m['quang_duong'])} km | {m['trang_thai']}")

    def menu(self):
        chuc_nang = {
            "1": ("Gọi cứu hộ (TCP)", lambda: self._menu_dich_vu("cuu-ho")),
            "2": ("Xin vào xưởng (TCP)", lambda: self._menu_dich_vu("xuong")),
            "3": ("Tính chuyến đi (RPC)", self._menu_chuyen_di),
            "4": ("Gửi tin tạm thời", lambda: self._menu_nhan(False)),
            "5": ("Gửi tin bền vững", lambda: self._menu_nhan(True)),
            "6": ("Giả lập xì lốp", lambda: self.xe.gay_su_co("xi_lop")),
            "7": ("Giả lập máy quá nóng", lambda: self.xe.gay_su_co("qua_nhiet")),
            "8": ("Giả lập hết xăng", lambda: self.xe.gay_su_co("het_xang")),
            "9": ("Xem trạng thái xe", self._menu_trang_thai),
        }
        while True:
            print(f"\n--- {self.xe.ten} ({self.xe.ma_xe}) ---")
            for phim, (ten, _) in chuc_nang.items():
                print(f"  {phim}. {ten}")
            print("  0. Thoát")
            chon = input("Chọn: ").strip()
            if chon == "0":
                return
            if chon not in chuc_nang:
                print("  Lựa chọn không hợp lệ")
                continue
            try:
                chuc_nang[chon][1]()
            except Fault as loi:
                print(f"  Lỗi từ trung tâm: {loi.faultString}")
            except (IndexError, ValueError) as loi:
                print(f"  Không thực hiện được: {loi}")
            except OSError as loi:
                print(f"  Không liên lạc được với trung tâm: {loi}")


def main():
    ts = argparse.ArgumentParser(description="Ô tô mô phỏng")
    ts.add_argument("--id", default="XE01", help="mã xe")
    ts.add_argument("--ten", default="", help="tên xe")
    ts.add_argument("--loai", default="con", choices=LOAI_XE, help="loại xe, quyết định thông số vận hành")
    ts.add_argument("--mat-goi", type=float, default=0.0, help="tỉ lệ mất gói UDP giả lập, 0 đến 1")
    ts.add_argument("--ban-dau", type=json.loads, help="tình trạng xe lúc tắt máy, dạng JSON")
    ts.add_argument("--tu-dong", action="store_true", help="chạy không có menu")
    ts.add_argument("--theo-cha", action="store_true", help="nhận lệnh qua stdin, thoát khi stdin đóng")
    ts.add_argument("--su-co", choices=SU_CO, help="gây sự cố sau 5 giây")
    ts = ts.parse_args()
    o_to = OTo(ts.id, ts.ten, ts.mat_goi, ts.ban_dau, ts.loai)
    if ts.su_co:
        threading.Timer(5, o_to.xe.gay_su_co, [ts.su_co]).start()
    if ts.theo_cha:
        chung.nghe_lenh(o_to.lam_lenh)
    try:
        if ts.tu_dong or ts.theo_cha:
            while True:
                time.sleep(1)
        time.sleep(0.5)
        o_to.menu()
    except (KeyboardInterrupt, EOFError):
        pass


if __name__ == "__main__":
    main()

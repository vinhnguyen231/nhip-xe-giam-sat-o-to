"""Đơn vị dịch vụ: cứu hộ hoặc xưởng. Nhận phiếu từ hàng đợi bền vững, làm từng bước, báo tiến độ.

Chạy:  py dich_vu.py --ten cuu-ho
       py dich_vu.py --ten xuong

Phiếu chỉ được xác nhận khi đã làm xong. Nếu đơn vị bị tắt giữa chừng, lúc bật lại trung tâm
giao lại phiếu và đơn vị làm tiếp từ bước đang dở.
"""
import argparse
import queue
import random
import threading
import time
from xmlrpc.client import Fault

import chung
from chung import DON_VI, GIU_LAI, HE_SO_THOI_GIAN, LOAI_XE, NHANH, VIEC, KhachBroker, ghi
from o_to import tao_rpc

# Cứu hộ cần biết mọi cảnh báo. Xưởng chỉ theo dõi áp suất lốp để chuẩn bị lốp thay.
CANH_BAO = {"cuu-ho": ["canhbao/#"], "xuong": ["canhbao/apsuat"]}


def lap_cac_buoc(don_vi, viec, su_co, loai):
    """Các bước cần làm. Xe lớn và siêu xe thì sửa lâu hơn.

    Sự cố chưa có trong phiếu thì bổ sung, vì lúc kiểm tra xe sẽ phát hiện.
    """
    them = [m for m, v in VIEC.items() if v["su_co"] in su_co and m not in viec]
    di = random.randint(6, 10)
    dau, kiem, cuoi = (("Xe cứu hộ đang tới", ("Kiểm tra tại chỗ", 3), ("Chạy thử", 2)) if don_vi == "cuu-ho"
                       else ("Đưa xe về xưởng", ("Kiểm tra xe", 4), ("Nghiệm thu, giao xe", 3)))
    buoc = [{"ten": dau, "kieu": "di_chuyen", "phut": di, "km": round(di * 0.7, 1), "viec": None},
            {"ten": kiem[0], "kieu": "kiem_tra", "phut": kiem[1], "viec": None}]
    buoc += [{"ten": VIEC[m]["ten"], "kieu": "lam", "phut": round(VIEC[m]["phut"] * LOAI_XE[loai]["cong"]), "viec": m,
              "phat_hien_them": m in them} for m in [*viec, *them]]
    return [*buoc, {"ten": cuoi[0], "kieu": "nghiem_thu", "phut": cuoi[1], "viec": None}]


class DonViDichVu:
    def __init__(self, ten):
        self.ten = ten
        self.moi = queue.Queue()    # phiếu vừa tới, chưa báo tiếp nhận
        self.hang = queue.Queue()   # phiếu chờ đội rảnh
        self.huy = {}               # mã phiếu -> Event, bật lên khi phiếu bị hủy
        self.khach = KhachBroker(ten, self._khi_nhan, CANH_BAO[ten], dang_ky_ben_vung=True)
        threading.Thread(target=self._tiep_nhan, daemon=True).start()
        for doi in DON_VI[ten]["doi"]:
            threading.Thread(target=self._lam_viec, args=(doi,), daemon=True).start()

    def _khi_nhan(self, tin):
        if "phieu" in tin:
            self.huy[tin["phieu"]["ma"]] = threading.Event()
            self.moi.put(tin)
            return GIU_LAI
        if "huy_phieu" in tin:
            if co := self.huy.get(tin["huy_phieu"]):
                co.set()
        elif tin["tu"] == "trung-tam":
            threading.Timer(1.5, self._tra_loi).start()
        ghi(f"Tin ({tin['loai']}) từ {tin['tu']}: {tin['noi_dung']}")

    def _tra_loi(self):
        try:
            self.khach.gui_tam_thoi("trung-tam", "Đã nhận")
        except OSError:
            pass

    @staticmethod
    def _lien_lac(ham):
        """Trung tâm tắt thì thử lại cho tới khi liên lạc được."""
        while True:
            try:
                return ham()
            except OSError:
                time.sleep(0.5)

    def _tinh_trang(self, ma):
        def hoi():
            with tao_rpc() as rpc:
                return rpc.tinh_trang_phieu(ma)
        try:
            return self._lien_lac(hoi)
        except Fault:
            return {"trang_thai": "da_huy"}

    def _bao(self, phieu, trang_thai, buoc=0, cac_buoc=(), doi=""):
        """Publish tiến độ. Trung tâm và chiếc xe đó đều đăng ký nên cùng nhận được."""
        td = {"ma_phieu": phieu["ma"], "ma_xe": phieu["ma_xe"], "don_vi": self.ten, "trang_thai": trang_thai,
              "buoc": buoc, "cac_buoc": list(cac_buoc), "doi": doi, "luc": time.time()}
        self._lien_lac(lambda: self.khach.xuat_ban(f"tiendo/{phieu['ma_xe']}", td))

    def _tiep_nhan(self):
        while True:
            tin = self.moi.get()
            phieu = tin["phieu"]
            if self._tinh_trang(phieu["ma"])["trang_thai"] == "cho_nhan":
                self._bao(phieu, "cho_luot")
            ghi(f"Nhận phiếu {phieu['ma']} của {phieu['ten_xe']}")
            self.hang.put(tin)

    def _lam_viec(self, doi):
        while True:
            tin = self.hang.get()
            phieu = tin["phieu"]
            tt = self._tinh_trang(phieu["ma"])
            if tt["trang_thai"] not in ("da_huy", "xong"):  # "xong": bị tắt ngay trước khi kịp gửi ACK
                self._lam_phieu(phieu, tt, doi)
            self.khach.xac_nhan(tin["id"])
            del self.huy[phieu["ma"]]

    def _lam_phieu(self, phieu, tt, doi):
        ma, huy, dau = phieu["ma"], self.huy[phieu["ma"]], 0
        cac_buoc = lap_cac_buoc(self.ten, phieu["viec"], phieu["su_co"], phieu["loai"])
        if tt["trang_thai"] == "dang_lam":
            cac_buoc, dau = tt["cac_buoc"], tt["buoc"]
            ghi(f"{doi} làm tiếp phiếu {ma} từ bước {dau + 1}/{len(cac_buoc)}")
        for i in range(dau, len(cac_buoc)):
            self._bao(phieu, "dang_lam", i, cac_buoc, doi)
            ghi(f"{doi}, phiếu {ma}: {cac_buoc[i]['ten']}")
            if huy.wait(cac_buoc[i]["phut"] * 60 / HE_SO_THOI_GIAN / NHANH):
                ghi(f"{doi} dừng phiếu {ma} vì đã hủy")
                return
        self._bao(phieu, "xong", len(cac_buoc), cac_buoc, doi)
        ghi(f"{doi} hoàn tất phiếu {ma}")


def main():
    ts = argparse.ArgumentParser(description="Đơn vị dịch vụ")
    ts.add_argument("--ten", default="cuu-ho", choices=DON_VI)
    ts.add_argument("--theo-cha", action="store_true", help="thoát khi stdin đóng")
    ts = ts.parse_args()
    if ts.theo_cha:
        chung.nghe_lenh()
    don_vi = DonViDichVu(ts.ten)
    ghi(f"{DON_VI[ts.ten]['ten']} đang trực với {len(DON_VI[ts.ten]['doi'])} đội. Nhấn Ctrl+C để dừng.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        don_vi.khach.dong()


if __name__ == "__main__":
    main()

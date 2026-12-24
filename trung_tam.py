"""Trung tâm giám sát (Server). Mỗi dịch vụ chạy trên một luồng riêng.

Chạy:  py trung_tam.py      rồi mở http://127.0.0.1:5000
"""
import argparse
import itertools
import json
import os
import socket
import socketserver
import sqlite3
import threading
import time
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xmlrpc.client import Fault
from xmlrpc.server import SimpleXMLRPCServer

import chung
from chung import DON_VI, LOAI_XE, VIEC, KetNoi, KhachBroker, ghi, nghe_lenh, topic_khop

DANG_MO = ("cho_nhan", "cho_luot", "dang_lam")  # các trạng thái của phiếu chưa xong


# ---------------------------------------------------------------- Lưu trữ
class CoSoDuLieu:
    """SQLite: tin bền vững, đăng ký bền vững và phiếu dịch vụ."""

    def __init__(self, duong_dan):
        self._khoa = threading.Lock()
        self._db = sqlite3.connect(duong_dan, check_same_thread=False)
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS tin_cho (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                den TEXT NOT NULL, noi_dung TEXT NOT NULL,
                da_giao INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS dang_ky (
                ten TEXT, topic TEXT, PRIMARY KEY (ten, topic));
            CREATE TABLE IF NOT EXISTS phieu_dich_vu (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ma_xe TEXT NOT NULL, ten_xe TEXT NOT NULL, don_vi TEXT NOT NULL,
                viec TEXT NOT NULL, ghi_chu TEXT NOT NULL, trang_thai TEXT NOT NULL,
                buoc INTEGER NOT NULL DEFAULT 0, cac_buoc TEXT NOT NULL DEFAULT '[]',
                doi TEXT NOT NULL DEFAULT '',
                tao_luc REAL NOT NULL, buoc_luc REAL, xong_luc REAL);
            CREATE TABLE IF NOT EXISTS cau_hinh (khoa TEXT PRIMARY KEY, gia_tri TEXT);
            DELETE FROM tin_cho WHERE da_giao = 1;
        """)

    def chay(self, sql, *tham_so):
        with self._khoa, self._db:
            con_tro = self._db.execute(sql, tham_so)
            return con_tro.fetchall(), con_tro.lastrowid

    def don_phien_cu(self, phien):
        """Mở ứng dụng lần mới thì chưa có xe nào, nên phiếu và tin của các xe lần trước hết hiệu lực.

        Tin nhắn đang chờ cứu hộ và xưởng vẫn được giữ. Trung tâm khởi động lại trong cùng
        một lần mở ứng dụng thì không dọn gì.
        """
        if not phien or self.chay("SELECT gia_tri FROM cau_hinh WHERE khoa = 'phien'")[0] == [(phien,)]:
            return
        self.chay(f"UPDATE phieu_dich_vu SET trang_thai = 'da_huy', xong_luc = ? "
                  f"WHERE trang_thai IN {DANG_MO}", time.time())
        for ma_tin, den, noi_dung in self.chay("SELECT id, den, noi_dung FROM tin_cho")[0]:
            tin = json.loads(noi_dung)
            la_tin_nhan = tin["loai"] == "ben_vung" and not {"phieu", "huy_phieu"} & tin.keys()
            if den not in DON_VI or not la_tin_nhan:
                self.chay("DELETE FROM tin_cho WHERE id = ?", ma_tin)
        self.chay(f"DELETE FROM dang_ky WHERE ten NOT IN {tuple(DON_VI)}")
        self.chay("INSERT OR REPLACE INTO cau_hinh VALUES ('phien', ?)", phien)


class NhatKySuKien:
    """Các lần trao đổi gần nhất, để giao diện vẽ lại đường đi và diễn giải từng tin."""

    def __init__(self):
        self.phien = str(time.time_ns())
        self._ds = deque(maxlen=300)
        self._dem = itertools.count(1)
        self._khoa = threading.Lock()

    def them(self, kieu, **chi_tiet):
        with self._khoa:
            self._ds.append({"id": next(self._dem), "kieu": kieu, **chi_tiet})

    def anh_chup(self):
        with self._khoa:
            return {"phien": self.phien, "ds": list(self._ds)}


SU_KIEN = NhatKySuKien()


class KhoXe:
    """Dữ liệu vận hành của các xe, dùng chung giữa nhiều luồng nên cần Lock."""

    def __init__(self):
        self._khoa = threading.Lock()
        self._xe = {}

    def _lay(self, mau):
        xe = self._xe.get(mau["ma_xe"])
        if xe is None or xe["phien"] != mau["phien"]:
            # Xe khởi động lại thì số km và seq đếm lại từ đầu: mở phiên mới.
            xe = self._xe[mau["ma_xe"]] = {
                "phien": mau["phien"], "mau": deque(maxlen=5000), "moi_nhat": mau,
                "luong_mo": 0, "udp_nhan": 0, "seq_dau": None, "seq_cuoi": 0,
                "seq_gan_day": deque(maxlen=15),
                "udp_tre": 0.0, "luong_nhan": 0, "luong_tre": 0.0}
        return xe

    def them(self, mau, nguon):
        tre = max(0.0, time.time() - mau["gui_luc"])
        with self._khoa:
            xe = self._lay(mau)
            xe["mau"].append((mau["giay"], mau["quang_duong"], mau["da_dung"]))
            if mau["giay"] >= xe["moi_nhat"]["giay"]:
                xe["moi_nhat"] = mau
            if nguon == "udp":
                seq = mau["seq"]
                if xe["udp_nhan"] and seq > xe["seq_cuoi"] + 1:
                    SU_KIEN.them("udp_mat", tu=mau["ma_xe"], so=seq - xe["seq_cuoi"] - 1)
                SU_KIEN.them("udp", tu=mau["ma_xe"])
                xe["seq_dau"] = seq if xe["seq_dau"] is None else min(seq, xe["seq_dau"])
                xe["seq_cuoi"] = max(seq, xe["seq_cuoi"])
                xe["seq_gan_day"].append(seq)
                xe["udp_nhan"] += 1
                xe["udp_tre"] += tre
            else:
                xe["luong_nhan"] += 1
                xe["luong_tre"] += tre

    def doi_luong(self, mau, thay_doi):
        """Đếm số kết nối luồng đang mở của xe để biết xe online hay offline."""
        with self._khoa:
            xe = self._lay(mau) if thay_doi > 0 else self._xe.get(mau["ma_xe"])
            if xe and xe["phien"] == mau["phien"]:
                xe["luong_mo"] += thay_doi

    def xoa(self, ma_xe):
        with self._khoa:
            self._xe.pop(ma_xe, None)

    def moi_nhat(self, ma_xe):
        with self._khoa:
            return self._xe[ma_xe]["moi_nhat"] if ma_xe in self._xe else {}

    def lich_su(self, ma_xe):
        with self._khoa:
            if ma_xe not in self._xe:
                raise Fault(1, f"Không có dữ liệu của xe {ma_xe}")
            mau = sorted(self._xe[ma_xe]["mau"])
        if len(mau) < 2 or mau[-1][0] == mau[0][0]:
            raise Fault(2, f"Xe {ma_xe} chưa đủ dữ liệu để tính")
        return mau

    def anh_chup(self):
        with self._khoa:
            ket_qua = []
            for ma_xe, xe in sorted(self._xe.items()):
                mong_doi = xe["seq_cuoi"] - xe["seq_dau"] + 1 if xe["udp_nhan"] else 0
                gan_day = xe["seq_gan_day"] or [0]
                ket_qua.append({
                    **xe["moi_nhat"], "ma_xe": ma_xe, "online": xe["luong_mo"] > 0,
                    "udp_nhan": xe["udp_nhan"],
                    "udp_mat": max(0, mong_doi - xe["udp_nhan"]),
                    "song": round(len(gan_day) / (max(gan_day) - min(gan_day) + 1), 2),
                    "udp_tre_ms": round(1000 * xe["udp_tre"] / max(1, xe["udp_nhan"]), 3),
                    "luong_nhan": xe["luong_nhan"],
                    "luong_tre_ms": round(1000 * xe["luong_tre"] / max(1, xe["luong_nhan"]), 3)})
            return ket_qua


# ---------------------------------------------------------------- a. TCP và UDP
class MayChuTCP(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = chung.DUNG_LAI_DIA_CHI
    request_queue_size = 50


class XuLyTCP(socketserver.BaseRequestHandler):
    """Lớp cha: đổi socket thành KetNoi và bỏ qua lỗi do client ngắt đột ngột."""

    def handle(self):
        self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.kn = KetNoi(self.request)
        try:
            self.phuc_vu()
        except (OSError, ValueError, KeyError, TypeError) as loi:
            if not isinstance(loi, OSError):
                ghi(f"Bỏ kết nối gửi dữ liệu sai định dạng: {loi!r}")


class SoPhieu:
    """Sổ phiếu dịch vụ: mở phiếu, chuyển việc cho đơn vị phụ trách, ghi tiến độ, hủy phiếu."""

    COT = ("id", "ma_xe", "ten_xe", "don_vi", "viec", "ghi_chu", "trang_thai", "buoc",
           "cac_buoc", "doi", "tao_luc", "buoc_luc", "xong_luc")

    def __init__(self, db, kho, broker):
        self.db, self.kho, self.broker = db, kho, broker
        self._khoa = threading.Lock()  # kiểm tra rồi ghi phải liền một mạch

    def tim(self, dieu_kien, *tham_so):
        hang, _ = self.db.chay(f"SELECT {', '.join(self.COT)} FROM phieu_dich_vu {dieu_kien}", *tham_so)
        kq = []
        for h in hang:
            p = dict(zip(self.COT, h))
            p["ma"] = f"{DON_VI[p['don_vi']]['ma']}{p.pop('id'):04d}"
            p["viec"], p["cac_buoc"] = json.loads(p["viec"]), json.loads(p["cac_buoc"])
            p["ten_viec"] = ", ".join(VIEC[v]["ten"] for v in p["viec"])
            kq.append(p)
        return kq

    def theo_ma(self, ma):
        return next(iter(self.tim("WHERE id = ?", int(ma[2:]))), None)

    def gan_day(self):
        """60 phiếu gần nhất. Phiếu đóng đã lâu thì bỏ danh sách bước cho gọn."""
        ds = self.tim("WHERE trang_thai != 'chi_ghi' ORDER BY id DESC LIMIT 60")
        for p in ds:
            if p["xong_luc"] and time.time() - p["xong_luc"] > 60:
                p["cac_buoc"] = []
        return ds

    def xu_ly(self, yc):
        """Trả về (câu trả lời cho xe, tin cần chuyển cho đơn vị sau khi đã trả lời)."""
        tra_loi, tin = self._huy(yc["ma_phieu"]) if yc.get("loai") == "huy" else self._mo(yc)
        if tin:
            tin = {"tu": "trung-tam", "loai": "ben_vung", "gui_luc": time.time(), **tin}
        return tra_loi, tin

    @staticmethod
    def _tu_choi(ly_do):
        return {"trang_thai": "TU_CHOI", "ly_do": ly_do}, None

    def _mo(self, yc):
        ma_xe, don_vi, viec = yc["ma_xe"], yc["don_vi"], yc["viec"]
        if don_vi not in DON_VI or not viec or any(don_vi not in VIEC.get(v, {}).get("don_vi", ()) for v in viec):
            return self._tu_choi("Yêu cầu không hợp lệ")
        chi_ghi = yc.get("chi_ghi", False)  # chỉ lưu và xác nhận, dùng khi đo độ trễ
        xe = self.kho.moi_nhat(ma_xe)
        ten_xe = xe.get("ten") or ma_xe
        with self._khoa:
            cu = self.tim(f"WHERE ma_xe = ? AND trang_thai IN {DANG_MO}", ma_xe)
            if cu and not chi_ghi:
                return self._tu_choi(f"Xe đang có phiếu {cu[0]['ma']} chưa xong")
            _, so_phieu = self.db.chay(
                "INSERT INTO phieu_dich_vu (ma_xe, ten_xe, don_vi, viec, ghi_chu, trang_thai, tao_luc) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", ma_xe, ten_xe, don_vi, json.dumps(viec),
                yc.get("ghi_chu", ""), "chi_ghi" if chi_ghi else "cho_nhan", time.time())
        ma = f"{DON_VI[don_vi]['ma']}{so_phieu:04d}"
        ten_viec = ", ".join(VIEC[v]["ten"] for v in viec)
        SU_KIEN.them("tcp", tu=ma_xe, xe=ma_xe, ma=ma, mo_ta=(
            f"{'Gọi cứu hộ' if don_vi == 'cuu-ho' else 'Xin vào xưởng'} ({ten_viec}), nhận phiếu {ma}"))
        tin = None if chi_ghi else {
            "den": don_vi, "noi_dung": f"Phiếu {ma}: {ten_viec} cho {ten_xe}",
            "phieu": {"ma": ma, "ma_xe": ma_xe, "ten_xe": ten_xe, "viec": viec,
                      "su_co": xe.get("su_co", []), "loai": xe.get("loai", "con"),
                      "ghi_chu": yc.get("ghi_chu", "")}}
        return {"trang_thai": "DA_NHAN", "ma_phieu": ma}, tin

    def _huy(self, ma):
        with self._khoa:
            p = self.theo_ma(ma)
            if p is None or p["trang_thai"] not in DANG_MO:
                return self._tu_choi("Phiếu này đã xong hoặc đã hủy")
            if p["trang_thai"] == "dang_lam" and p["cac_buoc"][p["buoc"]]["kieu"] != "di_chuyen":
                return self._tu_choi("Đang xử lý xe, không hủy được nữa")
            self.db.chay("UPDATE phieu_dich_vu SET trang_thai = 'da_huy', xong_luc = ? WHERE id = ?",
                         time.time(), int(ma[2:]))
        SU_KIEN.them("tcp", tu=p["ma_xe"], xe=p["ma_xe"], ma=ma, mo_ta=f"Hủy phiếu {ma}")
        return ({"trang_thai": "DA_HUY", "ma_phieu": ma},
                {"den": p["don_vi"], "noi_dung": f"Hủy phiếu {ma}", "huy_phieu": ma, "ma_xe": p["ma_xe"]})

    def cap_nhat(self, td):
        """Ghi tiến độ do đơn vị báo về. Tin có thể tới hai lần nên phải ghi được nhiều lần."""
        with self._khoa:
            self.db.chay(
                f"UPDATE phieu_dich_vu SET trang_thai = ?, buoc = ?, cac_buoc = ?, doi = ?, buoc_luc = ?, "
                f"xong_luc = ? WHERE id = ? AND trang_thai IN {DANG_MO}",
                td["trang_thai"], td["buoc"], json.dumps(td["cac_buoc"], ensure_ascii=False), td["doi"],
                td["luc"], td["luc"] if td["trang_thai"] == "xong" else None, int(td["ma_phieu"][2:]))


class XuLyYeuCau(XuLyTCP):
    """Xe gửi yêu cầu dịch vụ hoặc hủy yêu cầu, trung tâm xác nhận."""

    def phuc_vu(self):
        while (yc := self.kn.nhan()) is not None:
            tra_loi, tin = self.server.so_phieu.xu_ly(yc)
            try:
                self.kn.gui(tra_loi)  # chỉ xác nhận sau khi phiếu đã được lưu
            finally:
                if tin:
                    self.server.so_phieu.broker.gui_ben_vung(tin)


def chay_udp(kho):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((chung.HOST, chung.CONG_UDP))
    while True:
        try:
            goi, _ = sock.recvfrom(65535)
            kho.them(json.loads(goi), "udp")
        except (OSError, ValueError, KeyError, TypeError) as loi:
            ghi(f"Bỏ gói UDP lỗi: {loi!r}")


# ---------------------------------------------------------------- b. RPC
class MayChuRPC(socketserver.ThreadingMixIn, SimpleXMLRPCServer):
    daemon_threads = True
    allow_reuse_address = chung.DUNG_LAI_DIA_CHI

    def _dispatch(self, method, params):
        ket_qua = super()._dispatch(method, params)
        if method != "tinh_trang_phieu":
            mo_ta = (f"Tính chuyến đi {params[1]:g} km: khoảng {ket_qua:.0f} phút"
                     if method == "thoi_gian_du_kien" else "")
            SU_KIEN.them("rpc", tu=params[0], xe=params[0], ham=method, mo_ta=mo_ta)
        return ket_qua


class ThuTuc:
    """Các hàm client được gọi từ xa."""

    def __init__(self, kho, so_phieu):
        self._kho, self._so_phieu = kho, so_phieu

    def toc_do_trung_binh(self, ma_xe):
        """km/h = quãng đường / thời gian xe lăn bánh. Lúc đỗ, chờ cứu hộ hay nằm xưởng không tính."""
        km = gio = 0.0
        mau = self._kho.lich_su(ma_xe)
        for truoc, sau in zip(mau, mau[1:]):
            d_km, d_gio = sau[1] - truoc[1], (sau[0] - truoc[0]) / 3600
            if d_gio > 0 and d_km / d_gio > 3:
                km, gio = km + d_km, gio + d_gio
        return round(km / gio, 2) if gio else 0.0

    def muc_tieu_thu(self, ma_xe):
        """lít/100 km = số lít động cơ đã đốt / quãng đường × 100. Rò rỉ và đổ thêm không tính."""
        mau = self._kho.lich_su(ma_xe)
        km = mau[-1][1] - mau[0][1]
        if km <= 0:
            raise Fault(3, f"Xe {ma_xe} chưa di chuyển")
        return round((mau[-1][2] - mau[0][2]) / km * 100, 2)

    def thoi_gian_du_kien(self, ma_xe, quang_duong_km):
        """Số phút dự kiến để đi hết quãng đường."""
        if quang_duong_km <= 0:
            raise Fault(4, "Quãng đường phải lớn hơn 0")
        toc_do = self.toc_do_trung_binh(ma_xe)
        if toc_do <= 0:
            raise Fault(3, f"Xe {ma_xe} chưa di chuyển")
        return round(quang_duong_km / toc_do * 60, 1)

    def tinh_trang_phieu(self, ma_phieu):
        """Cứu hộ hoặc xưởng vừa khởi động lại hỏi để làm tiếp từ bước đang dở."""
        p = self._so_phieu.theo_ma(ma_phieu)
        if p is None:
            raise Fault(5, f"Không có phiếu {ma_phieu}")
        return {k: p[k] for k in ("trang_thai", "buoc", "cac_buoc")}


# ---------------------------------------------------------------- c. Hướng thông điệp
def ten_goi(ten):
    if ten == "trung-tam":
        return "Trung tâm"
    return DON_VI[ten]["ten"] if ten in DON_VI else "Tài xế"


def dien_giai(tin, online=True):
    """Một câu dễ hiểu về tin vừa gửi, cho nhật ký hoạt động."""
    ben_nhan = ten_goi(tin.get("den"))
    if tin["loai"] == "pubsub":
        td = tin["noi_dung"]
        if not tin["topic"].startswith("tiendo/"):
            return f"Báo động: {td}"
        ma, don_vi = td["ma_phieu"], ten_goi(td["don_vi"])
        if td["trang_thai"] == "cho_luot":
            return f"{don_vi} đã nhận phiếu {ma}"
        if td["trang_thai"] == "xong":
            return f"{don_vi} hoàn tất phiếu {ma}"
        buoc = td["cac_buoc"][td["buoc"]]["ten"]
        return f"{don_vi}, {td['doi']}: {buoc[0].lower()}{buoc[1:]}"
    if "phieu" in tin or "huy_phieu" in tin:
        viec = f"phiếu {tin['phieu']['ma']}" if "phieu" in tin else f"lệnh hủy phiếu {tin['huy_phieu']}"
        return f"Chuyển {viec} cho {ben_nhan}" if online else f"{ben_nhan} đang nghỉ, {viec} nằm chờ"
    cau = f"{ten_goi(tin['tu'])} nhắn {ben_nhan.lower()}: “{tin['noi_dung']}”"
    if online:
        return cau
    vang = f"{ben_nhan} đang nghỉ" if tin["den"] in DON_VI else "Xe đang tắt máy"
    return f"{cau}. {vang}, " + ("tin được giữ lại" if tin["loai"] == "ben_vung" else "tin bị bỏ")


def xe_lien_quan(tin):
    """Mã xe mà tin nói tới, để giao diện ghi đúng tên xe."""
    if tin.get("topic", "").startswith("tiendo/"):
        return tin["noi_dung"]["ma_xe"]
    for ten in (tin.get("ma_xe"), tin.get("phieu", {}).get("ma_xe"), tin["tu"], tin.get("den")):
        if ten and ten != "trung-tam" and ten not in DON_VI:
            return ten
    return None


class Broker:
    """Chuyển tin tạm thời, lưu và gửi bù tin bền vững, Publish-Subscribe."""

    def __init__(self, db):
        self.db = db
        self._khoa = threading.Lock()
        self._online = {}  # tên -> PhienBroker

    def vao(self, phien):
        with self._khoa:
            cu = self._online.get(phien.ten)
            self._online[phien.ten] = phien
        if cu:
            cu.kn.dong()
        self.giao_tin_cho(phien.ten)

    def ra(self, phien):
        with self._khoa:
            if self._online.get(phien.ten) is phien:
                del self._online[phien.ten]

    def ds_online(self):
        with self._khoa:
            return sorted(self._online)

    def _gui(self, phien, tin):
        try:
            phien.kn.gui(tin)
            return True
        except OSError:
            return False

    def gui_tam_thoi(self, tin):
        """Không lưu: bên nhận offline thì tin bị bỏ."""
        with self._khoa:
            phien = self._online.get(tin["den"])
        da_giao = bool(phien and self._gui(phien, tin))
        SU_KIEN.them("tam_thoi", tu=tin["tu"], den=tin["den"], da_giao=da_giao,
                     xe=xe_lien_quan(tin), mo_ta=dien_giai(tin, da_giao))
        return da_giao

    def gui_ben_vung(self, tin):
        """Lưu xuống đĩa trước rồi mới giao."""
        if tin["loai"] == "ben_vung":
            with self._khoa:
                online = tin["den"] in self._online
            SU_KIEN.them("ben_vung", tu=tin["tu"], den=tin["den"], online=online,
                         xe=xe_lien_quan(tin), mo_ta=dien_giai(tin, online))
        self.db.chay("INSERT INTO tin_cho (den, noi_dung) VALUES (?, ?)",
                     tin["den"], json.dumps(tin, ensure_ascii=False))
        self.giao_tin_cho(tin["den"])

    def giao_tin_cho(self, ten):
        with self._khoa:
            phien = self._online.get(ten)
        if phien is None:
            return
        # Khóa theo phiên giữ đúng thứ tự khi nhiều luồng cùng giao cho một bên nhận.
        with phien.khoa_giao:
            hang, _ = self.db.chay(
                "SELECT id, noi_dung FROM tin_cho WHERE den = ? AND da_giao = 0 AND id > ? "
                "ORDER BY id", ten, phien.id_da_gui)
            for ma_tin, noi_dung in hang:
                if not self._gui(phien, {**json.loads(noi_dung), "id": ma_tin}):
                    return
                phien.id_da_gui = ma_tin
                SU_KIEN.them("giao", den=ten, loai=json.loads(noi_dung)["loai"])

    def xac_nhan(self, ten, ma_tin):
        self.db.chay("UPDATE tin_cho SET da_giao = 1 WHERE id = ? AND den = ?", ma_tin, ten)

    def xuat_ban(self, tin):
        """Gửi cho mọi bên đăng ký topic. Đăng ký bền vững thì offline vẫn được lưu."""
        ben_vung = {ten for ten, mau in self.db.chay("SELECT ten, topic FROM dang_ky")[0]
                    if topic_khop(mau, tin["topic"])}
        with self._khoa:
            tam_thoi = [p for p in self._online.values() if p.ten not in ben_vung
                        and any(topic_khop(m, tin["topic"]) for m in list(p.topic))]
        SU_KIEN.them("pubsub", tu=tin["tu"], topic=tin["topic"], xe=xe_lien_quan(tin), mo_ta=dien_giai(tin))
        for ten in ben_vung:
            self.gui_ben_vung({**tin, "den": ten})
        da_giao = [p.ten for p in tam_thoi if self._gui(p, tin)]
        for ten in da_giao:
            SU_KIEN.them("giao", den=ten, loai="pubsub")
        return len(ben_vung) + len(da_giao)

    def so_tin_cho(self):
        """Số tin chưa tới bên nhận. Tin đã giao mà chưa xác nhận là đang được xử lý, không tính."""
        with self._khoa:
            da_gui = {ten: p.id_da_gui for ten, p in self._online.items()}
        hang, _ = self.db.chay("SELECT den, id FROM tin_cho WHERE da_giao = 0")
        return dict(Counter(den for den, ma_tin in hang if ma_tin > da_gui.get(den, 0)))

    def xoa(self, ten):
        """Xe rời khỏi đội: bỏ đăng ký và các tin còn chờ."""
        self.db.chay("DELETE FROM dang_ky WHERE ten = ?", ten)
        self.db.chay("DELETE FROM tin_cho WHERE den = ?", ten)


class PhienBroker(XuLyTCP):
    """Một kết nối tới broker."""

    def phuc_vu(self):
        broker = self.server.broker
        self.ten = self.kn.nhan()["ten"]
        self.topic = set()
        self.khoa_giao = threading.Lock()
        self.id_da_gui = 0
        broker.vao(self)
        try:
            while (yc := self.kn.nhan()) is not None:
                self.xu_ly(broker, yc)
        finally:
            broker.ra(self)

    def xu_ly(self, broker, yc):
        lenh, ket_qua = yc["lenh"], {}
        if lenh == "ack":
            broker.xac_nhan(self.ten, yc["id"])
            return
        tin = {"tu": self.ten, "noi_dung": yc.get("noi_dung"), "gui_luc": time.time()}
        if lenh == "gui_tam_thoi":
            ket_qua["da_giao"] = broker.gui_tam_thoi({**tin, "loai": "tam_thoi", "den": yc["den"]})
        elif lenh == "gui_ben_vung":
            broker.gui_ben_vung({**tin, "loai": "ben_vung", "den": yc["den"]})
            ket_qua["da_luu"] = True
        elif lenh == "xuat_ban":
            ket_qua["so_ben_nhan"] = broker.xuat_ban({**tin, "loai": "pubsub", "topic": yc["topic"]})
        elif lenh == "dang_ky":
            self.topic.add(yc["topic"])
            if yc.get("ben_vung"):
                broker.db.chay("INSERT OR IGNORE INTO dang_ky VALUES (?, ?)", self.ten, yc["topic"])
            else:
                broker.db.chay("DELETE FROM dang_ky WHERE ten = ? AND topic = ?",
                               self.ten, yc["topic"])
        if "ma_yc" in yc:
            self.kn.gui({"loai": "ket_qua", "ma_yc": yc["ma_yc"], **ket_qua})


# ---------------------------------------------------------------- d. Hướng dòng
class XuLyLuong(XuLyTCP):
    """Mỗi xe giữ một kết nối và đẩy mẫu dữ liệu liên tục qua đó."""

    def phuc_vu(self):
        mau = dau = self.kn.nhan()
        if dau is None:
            return
        self.server.kho.doi_luong(dau, +1)
        ghi(f"{dau['ma_xe']} mở luồng dữ liệu")
        try:
            while mau is not None:
                self.server.kho.them(mau, "luong")
                mau = self.kn.nhan()
        finally:
            self.server.kho.doi_luong(dau, -1)
            ghi(f"{dau['ma_xe']} ngắt luồng dữ liệu")


# ---------------------------------------------------------------- Dashboard
class MayChuWeb(ThreadingHTTPServer):
    allow_reuse_address = chung.DUNG_LAI_DIA_CHI


class XuLyWeb(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        try:
            if self.path == "/":
                self._tra("text/html", (chung.THU_MUC_TAI_NGUYEN / "web" / "dashboard.html").read_bytes())
            elif self.path == "/api/trang-thai":
                self._tra("application/json", self._json())
            elif self.path == "/su-kien":
                self._dau("text/event-stream")
                while True:  # Server-Sent Events: server chủ động đẩy dữ liệu mới
                    self.wfile.write(b"data: " + self._json() + b"\n\n")
                    time.sleep(0.5)
            else:
                self.send_error(404)
        except OSError:
            pass  # Trình duyệt đã đóng trang

    def _json(self):
        return json.dumps(self.server.trang_thai(), ensure_ascii=False).encode("utf-8")

    def _dau(self, kieu):
        self.send_response(200)
        self.send_header("Content-Type", f"{kieu}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _tra(self, kieu, noi_dung):
        self._dau(kieu)
        self.wfile.write(noi_dung)


def main():
    tham_so = argparse.ArgumentParser(description="Trung tâm giám sát ô tô")
    tham_so.add_argument("--db", default=chung.THU_MUC_DU_LIEU / "du_lieu.db", help="tệp SQLite")
    tham_so.add_argument("--theo-cha", action="store_true", help="nhận lệnh qua stdin, thoát khi stdin đóng")
    tham_so = tham_so.parse_args()
    db = CoSoDuLieu(tham_so.db)
    db.don_phien_cu(os.environ.get("NHIPXE_PHIEN"))
    kho, broker, thong_bao = KhoXe(), Broker(db), deque(maxlen=30)
    so_phieu = SoPhieu(db, kho, broker)

    yeu_cau = MayChuTCP((chung.HOST, chung.CONG_TCP), XuLyYeuCau)
    yeu_cau.so_phieu = so_phieu
    rpc = MayChuRPC((chung.HOST, chung.CONG_RPC), logRequests=False, allow_none=True)
    rpc.register_instance(ThuTuc(kho, so_phieu))
    sv_broker = MayChuTCP((chung.HOST, chung.CONG_BROKER), PhienBroker)
    sv_broker.broker = broker
    luong = MayChuTCP((chung.HOST, chung.CONG_LUONG), XuLyLuong)
    luong.kho = kho
    web = MayChuWeb((chung.HOST, chung.CONG_WEB), XuLyWeb)
    web.trang_thai = lambda: {
        "xe": kho.anh_chup(), "thong_bao": list(thong_bao),
        "su_kien": SU_KIEN.anh_chup(), "online": broker.ds_online(), "tin_cho": broker.so_tin_cho(),
        "phieu": so_phieu.gan_day(), "loai_xe": LOAI_XE}

    for may_chu in (yeu_cau, rpc, sv_broker, luong, web):
        threading.Thread(target=may_chu.serve_forever, daemon=True).start()
    threading.Thread(target=chay_udp, args=(kho,), daemon=True).start()

    def khi_nhan(tin):
        if tin.get("topic", "").startswith("tiendo/"):
            so_phieu.cap_nhat(tin["noi_dung"])
        else:
            thong_bao.appendleft({"luc": time.strftime("%H:%M:%S"), "tu": tin["tu"],
                                  "loai": tin["loai"], "noi_dung": tin["noi_dung"]})
        ghi(f"Nhận ({tin['loai']}) từ {tin['tu']}: {dien_giai(tin)}")

    # Trung tâm cũng là một thành phần đăng ký. Đăng ký bền vững để không sót cảnh báo và tiến độ.
    khach = KhachBroker("trung-tam", khi_nhan, ["canhbao/#", "tiendo/#"], dang_ky_ben_vung=True)

    def lam_lenh(yc):
        """Lệnh từ bảng điều khiển."""
        if yc["lenh"] == "nhan_tin":
            if yc["quan_trong"]:
                khach.gui_ben_vung(yc["den"], yc["noi_dung"])
                return {"da_giao": yc["den"] in broker.ds_online()}
            return {"da_giao": khach.gui_tam_thoi(yc["den"], yc["noi_dung"])["da_giao"]}
        if yc["lenh"] == "xoa_xe":
            kho.xoa(yc["ma_xe"])
            broker.xoa(yc["ma_xe"])
            return {}
        raise ValueError("Lệnh không hợp lệ")

    if tham_so.theo_cha:
        nghe_lenh(lam_lenh)
    ghi(f"Trung tâm đã chạy. Dashboard: http://{chung.HOST}:{chung.CONG_WEB}")
    ghi(f"TCP {chung.CONG_TCP} | UDP {chung.CONG_UDP} | RPC {chung.CONG_RPC} | "
        f"Broker {chung.CONG_BROKER} | Luồng {chung.CONG_LUONG}. Nhấn Ctrl+C để dừng.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        ghi("Đã dừng trung tâm")


if __name__ == "__main__":
    main()

"""Trung tâm giám sát (Server). Mỗi dịch vụ chạy trên một luồng riêng.

Chạy:  py trung_tam.py      rồi mở http://127.0.0.1:5000
"""
import argparse
import itertools
import json
import socket
import socketserver
import sqlite3
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xmlrpc.client import Fault
from xmlrpc.server import SimpleXMLRPCServer

import chung
from chung import KetNoi, KhachBroker, ghi, topic_khop

DUNG_TICH_BINH = 50.0  # lít


# ---------------------------------------------------------------- Lưu trữ
class CoSoDuLieu:
    """SQLite: tin bền vững, đăng ký bền vững và phiếu bảo dưỡng."""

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
            CREATE TABLE IF NOT EXISTS phieu (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ma_xe TEXT, mo_ta TEXT, luc TEXT);
        """)

    def chay(self, sql, *tham_so):
        with self._khoa, self._db:
            con_tro = self._db.execute(sql, tham_so)
            return con_tro.fetchall(), con_tro.lastrowid


class NhatKySuKien:
    """Các lần trao đổi gần nhất, để giao diện vẽ lại đường đi của từng tin."""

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
                "udp_tre": 0.0, "luong_nhan": 0, "luong_tre": 0.0}
        return xe

    def them(self, mau, nguon):
        tre = max(0.0, time.time() - mau["gui_luc"])
        with self._khoa:
            xe = self._lay(mau)
            xe["mau"].append((mau["giay"], mau["quang_duong"], mau["nhien_lieu"]))
            if mau["giay"] >= xe["moi_nhat"]["giay"]:
                xe["moi_nhat"] = mau
            if nguon == "udp":
                seq = mau["seq"]
                if xe["udp_nhan"] and seq > xe["seq_cuoi"] + 1:
                    SU_KIEN.them("udp_mat", tu=mau["ma_xe"], so=seq - xe["seq_cuoi"] - 1)
                SU_KIEN.them("udp", tu=mau["ma_xe"])
                xe["seq_dau"] = seq if xe["seq_dau"] is None else min(seq, xe["seq_dau"])
                xe["seq_cuoi"] = max(seq, xe["seq_cuoi"])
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
                ket_qua.append({
                    **xe["moi_nhat"], "ma_xe": ma_xe, "online": xe["luong_mo"] > 0,
                    "udp_nhan": xe["udp_nhan"],
                    "udp_mat": max(0, mong_doi - xe["udp_nhan"]),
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


class XuLyBaoDuong(XuLyTCP):
    def phuc_vu(self):
        while (yc := self.kn.nhan()) is not None:
            _, so = self.server.db.chay(
                "INSERT INTO phieu (ma_xe, mo_ta, luc) VALUES (?, ?, ?)",
                yc["ma_xe"], yc["mo_ta"], time.strftime("%H:%M:%S"))
            SU_KIEN.them("tcp", tu=yc["ma_xe"], ma=f"BD{so:04d}")
            # Chỉ xác nhận sau khi phiếu đã được lưu.
            self.kn.gui({"trang_thai": "DA_NHAN", "ma_phieu": f"BD{so:04d}"})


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
        if params:
            SU_KIEN.them("rpc", tu=str(params[0]), ham=method)
        return super()._dispatch(method, params)


class ThuTuc:
    """Các hàm client được gọi từ xa."""

    def __init__(self, kho):
        self._kho = kho

    def toc_do_trung_binh(self, ma_xe):
        """km/h = quãng đường / thời gian."""
        mau = self._kho.lich_su(ma_xe)
        return round((mau[-1][1] - mau[0][1]) / ((mau[-1][0] - mau[0][0]) / 3600), 2)

    def muc_tieu_thu(self, ma_xe):
        """lít/100 km, tính từ phần nhiên liệu giảm dần giữa các mẫu."""
        mau = self._kho.lich_su(ma_xe)
        km = mau[-1][1] - mau[0][1]
        if km <= 0:
            raise Fault(3, f"Xe {ma_xe} chưa di chuyển")
        giam = [a[2] - b[2] for a, b in zip(mau, mau[1:])]
        # Giảm quá 5% giữa hai mẫu là sự cố (rò rỉ, mô phỏng hết xăng), không phải tiêu thụ.
        phan_tram = sum(g for g in giam if 0 < g <= 5)
        return round(phan_tram / 100 * DUNG_TICH_BINH / km * 100, 2)

    def thoi_gian_du_kien(self, ma_xe, quang_duong_km):
        """Số phút dự kiến để đi hết quãng đường."""
        if quang_duong_km <= 0:
            raise Fault(4, "Quãng đường phải lớn hơn 0")
        toc_do = self.toc_do_trung_binh(ma_xe)
        if toc_do <= 0:
            raise Fault(3, f"Xe {ma_xe} chưa di chuyển")
        return round(quang_duong_km / toc_do * 60, 1)


# ---------------------------------------------------------------- c. Hướng thông điệp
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
        SU_KIEN.them("tam_thoi", tu=tin["tu"], den=tin["den"], da_giao=da_giao)
        return da_giao

    def gui_ben_vung(self, tin):
        """Lưu xuống đĩa trước rồi mới giao."""
        if tin["loai"] == "ben_vung":
            with self._khoa:
                online = tin["den"] in self._online
            SU_KIEN.them("ben_vung", tu=tin["tu"], den=tin["den"], online=online)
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
        SU_KIEN.them("pubsub", tu=tin["tu"], topic=tin["topic"], noi_dung=tin["noi_dung"])
        for ten in ben_vung:
            self.gui_ben_vung({**tin, "den": ten})
        da_giao = [p.ten for p in tam_thoi if self._gui(p, tin)]
        for ten in da_giao:
            SU_KIEN.them("giao", den=ten, loai="pubsub")
        return len(ben_vung) + len(da_giao)

    def so_tin_cho(self):
        return dict(self.db.chay(
            "SELECT den, COUNT(*) FROM tin_cho WHERE da_giao = 0 GROUP BY den")[0])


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
                self._tra("text/html", (chung.THU_MUC_TAI_NGUYEN / "dashboard.html").read_bytes())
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
    tham_so.add_argument("--theo-cha", action="store_true", help="thoát khi stdin đóng")
    tham_so = tham_so.parse_args()
    if tham_so.theo_cha:
        chung.thoat_cung_cha()
    db = CoSoDuLieu(tham_so.db)
    kho, broker, thong_bao = KhoXe(), Broker(db), deque(maxlen=30)

    bao_duong = MayChuTCP((chung.HOST, chung.CONG_TCP), XuLyBaoDuong)
    bao_duong.db = db
    rpc = MayChuRPC((chung.HOST, chung.CONG_RPC), logRequests=False, allow_none=True)
    rpc.register_instance(ThuTuc(kho))
    sv_broker = MayChuTCP((chung.HOST, chung.CONG_BROKER), PhienBroker)
    sv_broker.broker = broker
    luong = MayChuTCP((chung.HOST, chung.CONG_LUONG), XuLyLuong)
    luong.kho = kho
    web = MayChuWeb((chung.HOST, chung.CONG_WEB), XuLyWeb)
    web.trang_thai = lambda: {
        "xe": kho.anh_chup(), "thong_bao": list(thong_bao),
        "su_kien": SU_KIEN.anh_chup(), "online": broker.ds_online(), "tin_cho": broker.so_tin_cho(),
        "phieu": [{"ma": f"BD{i:04d}", "ma_xe": x, "mo_ta": m, "luc": l} for i, x, m, l in
                  db.chay("SELECT id, ma_xe, mo_ta, luc FROM phieu ORDER BY id DESC LIMIT 8")[0]]}

    for may_chu in (bao_duong, rpc, sv_broker, luong, web):
        threading.Thread(target=may_chu.serve_forever, daemon=True).start()
    threading.Thread(target=chay_udp, args=(kho,), daemon=True).start()

    def khi_nhan(tin):
        thong_bao.appendleft({"luc": time.strftime("%H:%M:%S"), "tu": tin["tu"],
                              "loai": tin["loai"], "noi_dung": tin["noi_dung"]})
        ghi(f"Nhận ({tin['loai']}) từ {tin['tu']}: {tin['noi_dung']}")

    # Trung tâm cũng là một thành phần đăng ký nhận cảnh báo.
    KhachBroker("trung-tam", khi_nhan, ["canhbao/#"])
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

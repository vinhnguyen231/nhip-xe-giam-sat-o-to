"""Tự động chạy các kịch bản thử nghiệm với những tiến trình thật.

Chạy:  py thu_nghiem.py      (khoảng 40 giây, kết quả ghi vào ket_qua_thu_nghiem.md)
Dùng cổng 5600 trở đi và cơ sở dữ liệu tạm nên không ảnh hưởng hệ thống đang chạy.
Công việc của cứu hộ và xưởng được chạy nhanh gấp 5 lần để rút ngắn thời gian thử.
"""
import json
import os
import platform
import queue
import random
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

os.environ["TT_CONG"] = "5600"
os.environ["TT_NHANH"] = "5"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ.pop("NHIPXE_PHIEN", None)  # đây không phải phiên của ứng dụng đang mở

import chung  # noqa: E402  (phải đặt cổng trước khi import)
from chung import KhachBroker, lenh_chay, so  # noqa: E402
from o_to import XeMoPhong, gui_yeu_cau, tao_rpc  # noqa: E402

TONG_BUOC = 17
ket_qua, tien_trinh = [], []


def chay(tep, *tham_so):
    p = subprocess.Popen(lenh_chay(tep, *tham_so),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    tien_trinh.append(p)
    return p


def tat(p):
    p.kill()
    p.wait()


def trang_thai():
    with urllib.request.urlopen(f"http://{chung.HOST}:{chung.CONG_WEB}/api/trang-thai", timeout=3) as r:
        return json.load(r)


def cho(dieu_kien, toi_da=20):
    """Chờ tới khi điều kiện đúng, trả về False nếu quá thời gian."""
    han = time.time() + toi_da
    while time.time() < han:
        try:
            if dieu_kien():
                return True
        except OSError:
            pass
        time.sleep(0.1)
    return False


def kiem_tra(kich_ban, noi_dung, dat, chi_tiet=""):
    ket_qua.append((kich_ban, noi_dung, bool(dat), str(chi_tiet)))
    print(f"[{'ĐẠT' if dat else 'KHÔNG ĐẠT'}] {kich_ban}. {noi_dung}" + (f" | {chi_tiet}" if chi_tiet else ""))


def doc_nhat_ky(tep):
    return [json.loads(d) for d in tep.read_text("utf-8").splitlines()] if tep.exists() else []


def noi_dung_tin(tep, loai):
    return [t["noi_dung"] for t in doc_nhat_ky(tep) if t["loai"] == loai]


def xe_online(so_xe):
    return sum(x["online"] for x in trang_thai()["xe"]) == so_xe


def goi_dich_vu(ma_xe, don_vi, *viec, **them):
    return gui_yeu_cau(ma_xe=ma_xe, don_vi=don_vi, viec=list(viec), **them)


def do_tre(ham, lan=200):
    mau = []
    for _ in range(lan):
        dau = time.perf_counter()
        ham()
        mau.append((time.perf_counter() - dau) * 1000)
    return so(statistics.mean(mau), 2)


def do_mat_goi(ti_le, so_goi=500):
    """Gửi nhiều gói UDP, cố ý bỏ một phần, rồi xem trung tâm phát hiện mất bao nhiêu."""
    xe = XeMoPhong(f"DO-{ti_le:.0%}")
    bo = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for seq in range(1, so_goi + 1):
            # Luôn gửi gói đầu và gói cuối để trung tâm biết đủ khoảng seq.
            if 1 < seq < so_goi and random.random() < ti_le:
                bo += 1
                continue
            sock.sendto(json.dumps({**xe.mau(), "seq": seq}).encode(), (chung.HOST, chung.CONG_UDP))
            time.sleep(0.002)
    time.sleep(0.5)
    x = next(x for x in trang_thai()["xe"] if x["ma_xe"] == xe.ma_xe)
    return f"{ti_le:.0%}", so_goi, bo, x["udp_nhan"], x["udp_mat"], f"{so(100 * x['udp_mat'] / so_goi)}%"


def cung_hoat_dong(nk_ch, nk_x, may):
    """Kịch bản 1: mọi thành phần cùng hoạt động."""
    chay("o_to", "--id", "XE01", "--tu-dong", "--su-co", "xi_lop")
    chay("o_to", "--id", "XE02", "--tu-dong", "--mat-goi", "0.2")
    chay("o_to", "--id", "XE03", "--tu-dong")
    kiem_tra(1, "3 xe cùng trực tuyến", cho(lambda: xe_online(3)))
    kq = goi_dich_vu("XE02", "xuong", "thay_dau", chi_ghi=True)
    kiem_tra(1, "TCP: yêu cầu được lưu và xác nhận", kq["trang_thai"] == "DA_NHAN", f"mã phiếu {kq['ma_phieu']}")
    may.gui_tam_thoi("cuu-ho", "T0")
    may.gui_ben_vung("cuu-ho", "B0")
    kiem_tra(1, "Tin tạm thời và bền vững tới bên đang mở máy",
             cho(lambda: noi_dung_tin(nk_ch, "tam_thoi") == ["T0"]
                 and noi_dung_tin(nk_ch, "ben_vung") == ["B0"]))
    kiem_tra(1, "Publish-Subscribe: cả hai bên đăng ký nhận cảnh báo của XE01",
             cho(lambda: noi_dung_tin(nk_ch, "pubsub") and noi_dung_tin(nk_x, "pubsub"), 30),
             "; ".join(noi_dung_tin(nk_ch, "pubsub")[:1]))
    with tao_rpc() as rpc:
        v, t, p = (rpc.toc_do_trung_binh("XE03"), rpc.muc_tieu_thu("XE03"),
                   rpc.thoi_gian_du_kien("XE03", 50))
    kiem_tra(1, "RPC: ba hàm trả kết quả nhất quán", v > 0 and t > 0 and abs(p - 3000 / v) < 1.5,
             f"{so(v)} km/h; {so(t)} lít/100 km; {so(p)} phút cho 50 km")
    truoc = {x["ma_xe"]: x["luong_nhan"] for x in trang_thai()["xe"]}
    time.sleep(3)
    sau = {x["ma_xe"]: x["luong_nhan"] - truoc[x["ma_xe"]] for x in trang_thai()["xe"]}
    kiem_tra(1, "Hướng dòng: dữ liệu mọi xe tăng liên tục", min(sau.values()) >= 4,
             ", ".join(f"{ma} {n} mẫu" for ma, n in sau.items()) + " trong 3 giây")


def ben_nhan_ngung(nk_ch, nk_x, cuu_ho, xuong, p_ch, p_x, may):
    """Kịch bản 2: bên nhận ngừng rồi kết nối lại. Trả về tiến trình cứu hộ mới."""
    tat(p_ch)
    tat(p_x)
    cho(lambda: not {"cuu-ho", "xuong"} & set(trang_thai()["online"]))
    so_cb = len(noi_dung_tin(nk_x, "pubsub")), len(noi_dung_tin(nk_ch, "pubsub"))
    giao = [may.gui_tam_thoi("cuu-ho", f"T{i}")["da_giao"] for i in range(1, 6)]
    for i in range(1, 6):
        may.gui_ben_vung("cuu-ho", f"B{i}")
    may.xuat_ban("canhbao/thu", "CB-offline")
    cho_giao = trang_thai()["tin_cho"].get("cuu-ho")
    kiem_tra(2, "Tin bền vững nằm trong hàng đợi khi bên nhận tắt", cho_giao == 5, f"{cho_giao} tin đang chờ")
    p_ch = chay(*cuu_ho)
    chay(*xuong)
    mong = [f"B{i}" for i in range(6)]
    kiem_tra(2, "Bên nhận trở lại: nhận đủ 5/5 tin bền vững, đúng thứ tự",
             cho(lambda: noi_dung_tin(nk_ch, "ben_vung") == mong))
    cho(lambda: len(noi_dung_tin(nk_x, "pubsub")) > so_cb[0])
    time.sleep(1)
    kiem_tra(2, "5/5 tin tạm thời gửi lúc bên nhận tắt bị mất",
             not any(giao) and noi_dung_tin(nk_ch, "tam_thoi") == ["T0"])
    kiem_tra(2, "Cảnh báo lúc bên nhận tắt: đăng ký bền vững nhận bù, đăng ký thường thì mất",
             len(noi_dung_tin(nk_x, "pubsub")) == so_cb[0] + 1
             and len(noi_dung_tin(nk_ch, "pubsub")) == so_cb[1])
    return p_ch


def trung_tam_ngung(db, nk_ch, cuu_ho, sv, p_ch, may):
    """Kịch bản 3: trung tâm ngừng rồi khởi động lại."""
    tat(p_ch)
    cho(lambda: "cuu-ho" not in trang_thai()["online"])
    may.gui_ben_vung("cuu-ho", "B-truoc-khi-tat")
    tat(sv)
    try:
        goi_dich_vu("XE02", "xuong", "thay_dau")
        loi = None
    except OSError as e:
        loi = type(e).__name__
    kiem_tra(3, "Trung tâm tắt: TCP báo lỗi ngay cho bên gửi", loi, loi)
    time.sleep(3)
    chay("trung_tam", "--db", db)
    dau = time.time()
    kiem_tra(3, "Trung tâm bật lại: 3 xe tự kết nối lại", cho(lambda: xe_online(3)),
             f"sau {so(time.time() - dau)} giây")
    p_ch = chay(*cuu_ho)
    kiem_tra(3, "Tin bền vững còn nguyên sau khi trung tâm khởi động lại",
             cho(lambda: noi_dung_tin(nk_ch, "ben_vung")[-1:] == ["B-truoc-khi-tat"]))
    tat(p_ch)
    cho(lambda: "cuu-ho" not in trang_thai()["online"])


def quy_trinh_dich_vu():
    """Kịch bản 4: phiếu cứu hộ và phiếu vào xưởng, với đơn vị dịch vụ thật."""
    def phieu(ma):
        return next(p for p in trang_thai()["phieu"] if p["ma"] == ma)

    def xe(ma):
        return next(x for x in trang_thai()["xe"] if x["ma_xe"] == ma)

    kq = goi_dich_vu("XE01", "cuu-ho", "thay_lop")
    time.sleep(1)
    p = phieu(kq["ma_phieu"])
    kiem_tra(4, "Cứu hộ đang nghỉ: phiếu được giữ, chưa ai nhận", p["trang_thai"] == "cho_nhan",
             f"phiếu {p['ma']}, xe {'đã' if xe('XE01')['toc_do'] == 0 else 'chưa'} dừng vì xì lốp")
    chay("dich_vu", "--ten", "cuu-ho")
    xong = cho(lambda: phieu(kq["ma_phieu"])["trang_thai"] == "xong")
    x = xe("XE01")
    kiem_tra(4, "Cứu hộ trực lại: làm đủ các bước, xe hết xì lốp",
             xong and cho(lambda: not xe("XE01")["su_co"] and xe("XE01")["ap_suat"] > 1.8),
             ", ".join(b["ten"].lower() for b in phieu(kq["ma_phieu"])["cac_buoc"]))

    kq = goi_dich_vu("XE02", "xuong", "bao_duong")
    p_x = chay("dich_vu", "--ten", "xuong")
    cho(lambda: phieu(kq["ma_phieu"])["buoc"] == 2)
    tat(p_x)
    time.sleep(1)
    dang_do = phieu(kq["ma_phieu"])["buoc"]
    chay("dich_vu", "--ten", "xuong")
    lam_lai = []
    xong = cho(lambda: lam_lai.append(phieu(kq["ma_phieu"])["buoc"]) or phieu(kq["ma_phieu"])["trang_thai"] == "xong")
    x = xe("XE02")
    kiem_tra(4, "Xưởng bị tắt giữa chừng: bật lại thì làm tiếp bước đang dở",
             xong and min(lam_lai) == dang_do == 2 and x["con_bao_duong"] > 4000,
             f"dở ở bước {dang_do + 1}, làm tiếp từ bước {min(lam_lai) + 1}")

    kq = goi_dich_vu("XE03", "xuong", "thay_dau")
    cho(lambda: phieu(kq["ma_phieu"])["trang_thai"] == "dang_lam")
    huy = gui_yeu_cau(loai="huy", ma_phieu=kq["ma_phieu"])
    kiem_tra(4, "Hủy phiếu khi xe còn trên đường tới xưởng",
             huy["trang_thai"] == "DA_HUY" and phieu(kq["ma_phieu"])["trang_thai"] == "da_huy", f"phiếu {kq['ma_phieu']}")


def do_so_lieu(may):
    """Đo độ trễ của từng cơ chế và khả năng phát hiện mất gói UDP."""
    may.san_sang.wait(10)
    hop = queue.Queue()
    ben_nhan = KhachBroker("do-tre", hop.put, ["do/tre"])
    ben_nhan.san_sang.wait(10)
    time.sleep(3)

    def qua_lai(gui):
        def ham():
            gui()
            hop.get(timeout=5)
        return ham

    with tao_rpc() as rpc:
        so_lieu = [
            ("TCP yêu cầu dịch vụ", "gửi và nhận xác nhận",
             do_tre(lambda: goi_dich_vu("XE01", "xuong", "thay_dau", chi_ghi=True))),
            ("RPC", "gọi và nhận kết quả", do_tre(lambda: rpc.toc_do_trung_binh("XE03")))]
    so_lieu += [
        ("Tin tạm thời", "từ gửi tới khi bên nhận có tin", do_tre(qua_lai(lambda: may.gui_tam_thoi("do-tre", "x")))),
        ("Tin bền vững", "từ gửi tới khi bên nhận có tin", do_tre(qua_lai(lambda: may.gui_ben_vung("do-tre", "x")))),
        ("Publish-Subscribe", "từ gửi tới khi bên nhận có tin", do_tre(qua_lai(lambda: may.xuat_ban("do/tre", "x"))))]
    xe = {x["ma_xe"]: x for x in trang_thai()["xe"]}
    so_lieu += [("UDP cảm biến", "một chiều", so(xe["XE03"]["udp_tre_ms"], 2)),
                ("Luồng TCP", "một chiều", so(xe["XE03"]["luong_tre_ms"], 2))]
    return so_lieu, [do_mat_goi(ti_le) for ti_le in (0.0, 0.2)]


def thu(tam):
    db, nk_ch, nk_x = tam / "db.sqlite", tam / "cuu_ho.jsonl", tam / "xuong.jsonl"
    cuu_ho = ("nguoi_nhan", "--ten", "cuu-ho", "--topic", "canhbao/#", "--nhat-ky", nk_ch)
    xuong = ("nguoi_nhan", "--ten", "xuong-du-phong", "--topic", "canhbao/#", "--ben-vung", "--nhat-ky", nk_x)
    print(f"Tổng số bước: {TONG_BUOC}")
    sv = chay("trung_tam", "--db", db)
    if not cho(lambda: trang_thai() is not None):
        raise SystemExit("Trung tâm không khởi động được")
    p_ch, p_x = chay(*cuu_ho), chay(*xuong)
    cho(lambda: {"cuu-ho", "xuong-du-phong"} <= set(trang_thai()["online"]))
    may = KhachBroker("may-thu")
    may.san_sang.wait(10)
    cung_hoat_dong(nk_ch, nk_x, may)
    p_ch = ben_nhan_ngung(nk_ch, nk_x, cuu_ho, xuong, p_ch, p_x, may)
    trung_tam_ngung(db, nk_ch, cuu_ho, sv, p_ch, may)
    quy_trinh_dich_vu()
    return do_so_lieu(may)


def bao_cao(so_lieu, mat):
    d = ["# Kết quả thử nghiệm", "",
         f"Chạy lúc {time.strftime('%d/%m/%Y %H:%M')} trên {platform.system()}, "
         f"Python {platform.python_version()}, tất cả tiến trình cùng một máy.", "",
         "Kịch bản 1: mọi thành phần cùng hoạt động. Kịch bản 2: bên nhận ngừng rồi trở lại. "
         "Kịch bản 3: trung tâm ngừng rồi trở lại. Kịch bản 4: quy trình cứu hộ và vào xưởng "
         "(chạy nhanh gấp 5 lần bình thường).", "",
         "| Kịch bản | Nội dung | Kết quả | Chi tiết |", "|---|---|---|---|"]
    d += [f"| {k} | {n} | {'Đạt' if o else 'KHÔNG ĐẠT'} | {c} |" for k, n, o, c in ket_qua]
    d += ["", "## Độ trễ trung bình", "", "| Cơ chế | Cách đo | Trung bình (ms) |", "|---|---|---|"]
    d += [f"| {a} | {b} | {c} |" for a, b, c in so_lieu]
    d += ["", "## Mất gói UDP", "",
          "| Tỉ lệ giả lập | Số gói | Cố ý bỏ | Trung tâm nhận | Trung tâm phát hiện mất | Tỉ lệ đo được |",
          "|---|---|---|---|---|---|"]
    d += [f"| {' | '.join(map(str, m))} |" for m in mat]
    tep = chung.THU_MUC_DU_LIEU / "ket_qua_thu_nghiem.md"
    tep.write_text("\n".join(d) + "\n", encoding="utf-8")
    print(f"\nĐạt {sum(k[2] for k in ket_qua)}/{len(ket_qua)}. Đã ghi {tep.name}")


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as thu_muc_tam:
        try:
            bao_cao(*thu(Path(thu_muc_tam)))
        finally:
            for tt in tien_trinh:
                if tt.poll() is None:
                    tat(tt)
    sys.exit(0 if len(ket_qua) == TONG_BUOC and all(k[2] for k in ket_qua) else 1)


if __name__ == "__main__":
    main()

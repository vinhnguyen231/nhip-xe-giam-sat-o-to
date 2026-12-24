"""Chạy ứng dụng đã đóng gói, thử các chức năng chính rồi dừng. Lỗi thì trả mã khác 0."""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

GOC = "http://127.0.0.1:5010"


def lenh(viec, **yc):
    r = urllib.request.Request(GOC + "/lenh", json.dumps({"viec": viec, **yc}).encode(),
                               {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=10) as tl:
            return json.load(tl)
    except urllib.error.HTTPError as loi:
        raise SystemExit(f"KHÔNG ĐẠT: lệnh {viec} báo lỗi {loi.read().decode()}") from None


def cho(ten, dieu_kien, toi_da):
    han, s = time.time() + toi_da, None
    while time.time() < han:
        try:
            with urllib.request.urlopen(GOC + "/api/anh-chup", timeout=5) as r:
                s = json.load(r)
            if dieu_kien(s):
                print("ĐẠT", ten)
                return s
        except OSError:
            pass
        time.sleep(0.5)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    raise SystemExit(f"KHÔNG ĐẠT: {ten}")


def xe(s, ma):
    return next((x for x in (s["trung_tam"] or {"xe": []})["xe"] if x["ma_xe"] == ma), {})


p = subprocess.Popen([*sys.argv[1:], "--khong-mo-web"])
try:
    for tep in ("/", "/nhip_xe.css", "/nhip_xe.js"):
        han = time.time() + 45
        while True:
            try:
                urllib.request.urlopen(GOC + tep, timeout=5).close()
                break
            except urllib.error.HTTPError as loi:
                raise SystemExit(f"KHÔNG ĐẠT: thiếu tệp giao diện {tep}: {loi}") from None
            except OSError:
                if time.time() > han:
                    raise SystemExit("KHÔNG ĐẠT: ứng dụng không mở được cổng") from None
                time.sleep(0.5)
    s = cho("mở ứng dụng: chưa có xe, cứu hộ và xưởng đã vào trực",
            lambda s: s["trung_tam"] and {"cuu-ho", "xuong"} <= set(s["trung_tam"]["online"]), 60)
    if s["doi_xe"]:
        raise SystemExit("KHÔNG ĐẠT: vừa mở đã có sẵn xe")
    ma = lenh("them_xe", ten="Xe giao hàng", bien_so="29a-123.45")["ma"]
    cho("thêm xe, tên tiếng Việt còn nguyên dấu",
        lambda s: xe(s, ma).get("online") and xe(s, ma)["ten"] == "Xe giao hàng", 45)
    lenh("sua_xe", ma=ma, ten="Xe đưa đón", bien_so="")
    cho("đổi tên xe", lambda s: xe(s, ma)["ten"] == "Xe đưa đón", 10)
    sieu = lenh("them_xe", ten="Xe trình diễn", loai="sieu")["ma"]
    cho("siêu xe chạy nhanh hơn 110 km/h", lambda s: xe(s, sieu).get("toc_do", 0) > 110, 60)
    lenh("gia_lap", ma=sieu, tinh_huong="toi_han")
    cho("siêu xe tới hạn bảo dưỡng", lambda s: xe(s, sieu)["con_bao_duong"] <= 60, 10)
    lenh("gia_lap", ma=ma, tinh_huong="xi_lop")
    cho("xe báo xì lốp", lambda s: "xi_lop" in xe(s, ma)["su_co"], 10)
    phieu = lenh("dich_vu", ma=ma, don_vi="cuu-ho", cac_viec=["thay_lop"], ghi_chu="gần cầu")["ma_phieu"]
    cho("cứu hộ làm xong phiếu, xe chạy lại",
        lambda s: any(q["ma"] == phieu and q["trang_thai"] == "xong" for q in s["trung_tam"]["phieu"])
        and xe(s, ma)["trang_thai"] == "chay", 60)
    if lenh("tinh_chuyen", ma=ma, km=50)["phut"] <= 0:
        raise SystemExit("KHÔNG ĐẠT: tính chuyến đi")
    print("ĐẠT tính chuyến đi")
    if not lenh("nhan_tin", den=ma, noi_dung="Về bãi", quan_trong=False)["da_giao"]:
        raise SystemExit("KHÔNG ĐẠT: tin không tới xe đang mở máy")
    print("ĐẠT nhắn tin")
    lenh("dung_tat_ca")
    p.wait(20)
    print("ĐẠT dừng tất cả")
finally:
    p.kill()

"""Chạy ứng dụng đã đóng gói, thử các chức năng chính rồi dừng. Lỗi thì trả mã khác 0."""
import json
import subprocess
import sys
import time
import urllib.request

GOC = "http://127.0.0.1:5010"


def lenh(**yc):
    r = urllib.request.Request(GOC + "/lenh", json.dumps(yc).encode(), {"Content-Type": "application/json"})
    urllib.request.urlopen(r, timeout=5).close()


def cho(ten, dieu_kien, toi_da):
    han, s = time.time() + toi_da, None
    while time.time() < han:
        try:
            with urllib.request.urlopen(GOC + "/api/anh-chup", timeout=5) as r:
                s = json.load(r)
            if dieu_kien(s):
                print("ĐẠT", ten)
                return
        except OSError:
            pass
        time.sleep(0.5)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    raise SystemExit(f"KHÔNG ĐẠT: {ten}")


def nhat_ky(s, ten):
    return "\n".join(next(t["nhat_ky"] for t in s["tien_trinh"] if t["ten"] == ten))


p = subprocess.Popen([*sys.argv[1:], "--khong-mo-web"])
try:
    cho("3 xe trực tuyến", lambda s: s["trung_tam"] and sum(x["online"] for x in s["trung_tam"]["xe"]) == 3, 45)
    time.sleep(3)
    lenh(viec="gui", ten="XE01", dong=["1", "Thay dầu"])
    lenh(viec="gui", ten="XE01", dong=["2", "50"])
    cho("TCP và RPC có kết quả trong nhật ký",
        lambda s: "mã phiếu" in nhat_ky(s, "XE01") and "Mức tiêu thụ" in nhat_ky(s, "XE01"), 10)
    lenh(viec="thoat")
    p.wait(15)
    print("ĐẠT dừng tất cả")
finally:
    p.kill()

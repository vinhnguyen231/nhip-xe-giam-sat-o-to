"""Bên nhận thông báo đơn giản: chỉ nhận và in tin, dùng để thử nghiệm và so sánh các cơ chế.

Chạy:  py nguoi_nhan.py --ten cuu-ho --topic canhbao/#
       py nguoi_nhan.py --ten xuong --topic canhbao/apsuat --ben-vung
"""
import argparse
import json
import time

from chung import KhachBroker, ghi, nghe_lenh

TEN_LOAI = {"tam_thoi": "TẠM THỜI", "ben_vung": "BỀN VỮNG", "pubsub": "CẢNH BÁO"}


def main():
    ts = argparse.ArgumentParser(description="Bên nhận thông báo")
    ts.add_argument("--ten", default="cuu-ho")
    ts.add_argument("--topic", action="append", default=[], help="có thể lặp lại nhiều lần")
    ts.add_argument("--ben-vung", action="store_true",
                    help="đăng ký bền vững: cảnh báo phát lúc offline vẫn được lưu")
    ts.add_argument("--nhat-ky", help="ghi tin nhận được ra tệp JSON theo dòng")
    ts.add_argument("--theo-cha", action="store_true", help="thoát khi stdin đóng")
    ts = ts.parse_args()
    if ts.theo_cha:
        nghe_lenh()

    def khi_nhan(tin):
        cho = time.time() - tin["gui_luc"]
        tre = f" (đã chờ {cho:.0f} giây)" if cho > 2 else ""
        ghi(f"{TEN_LOAI[tin['loai']]} từ {tin['tu']}: {tin['noi_dung']}{tre}")
        if ts.nhat_ky:
            with open(ts.nhat_ky, "a", encoding="utf-8") as tep:
                tep.write(json.dumps(tin, ensure_ascii=False) + "\n")

    khach = KhachBroker(ts.ten, khi_nhan, ts.topic, ts.ben_vung)
    ghi(f"'{ts.ten}' đang chờ tin. Topic: {', '.join(ts.topic) or '(không)'}. Nhấn Ctrl+C để dừng.")
    truoc = False
    try:
        while True:
            hien = khach.san_sang.is_set()
            if hien != truoc:
                ghi("Đã kết nối trung tâm" if hien else "Mất kết nối, đang thử lại...")
                truoc = hien
            time.sleep(0.2)
    except KeyboardInterrupt:
        khach.dong()


if __name__ == "__main__":
    main()

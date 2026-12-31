#!/usr/bin/env python3
"""Dựng trang công khai tình hình giải ngân, UBND phường Tân Lập.

Đầu vào:  tonghop.json  (tab 'Tổng hợp' của bảng theo dõi, giữ nguyên các ô)
          nq27.json     (Biểu 02 kèm Nghị quyết số 27/NQ-HĐND)
          history.json  (giải ngân lũy kế theo ngày và nhóm nguồn vốn; tự ghi thêm mỗi lần chạy)
Đầu ra:   index.html, og.png (ảnh xem trước khi chia sẻ link), history.json
Dừng với mã lỗi khác 0 nếu số liệu không khớp (tổng nhóm, tổng cộng), để không đăng số sai.
"""
import json, sys, html, datetime as dt, pathlib, math, os, re, unicodedata

ROOT = pathlib.Path(__file__).resolve().parent
TZ = dt.timezone(dt.timedelta(hours=7))
SITE_URL = "https://lephu1006-coder.github.io/giai-ngan-2026/"
YEAR_START = dt.date(2026, 1, 1)
DUE_2026 = dt.date(2027, 1, 31)
e = html.escape


# ---------- số liệu ----------
def num(s):
    t = str(s or "").replace(".", "").replace(",", ".").strip()
    try:
        return float(t) if t else 0.0
    except ValueError:
        return 0.0


def parse(values):
    groups, rows, total, g = [], [], None, None
    for v in values:
        v = list(v) + [""] * 6
        tt, name = str(v[0]).strip(), str(v[1]).strip()
        if not tt and name.upper().startswith("TỔNG CỘNG"):
            total = (num(v[3]), num(v[4]))
            continue
        if tt and all(c in "IVXLC" for c in tt):
            g = {"nhom": tt, "nguon": name, "kh": num(v[3]), "gn": num(v[4]), "co_von": str(v[3]).strip() != ""}
            groups.append(g)
            continue
        if g and tt.isdigit() and name:
            rows.append({"nhom": g["nhom"], "stt": int(tt), "du_an": name, "kh": num(v[3]), "gn": num(v[4]), "ma_da": str(v[2]).strip()})
    return groups, rows, total


def validate(groups, rows, total):
    errs = []
    for g in groups:
        if not g["co_von"]:
            continue
        rs = [r for r in rows if r["nhom"] == g["nhom"]]
        skh, sgn = sum(r["kh"] for r in rs), sum(r["gn"] for r in rs)
        if abs(skh - g["kh"]) > 1 or abs(sgn - g["gn"]) > 1:
            errs.append(f"Nhóm {g['nhom']}: cộng dự án {skh:,.0f}/{sgn:,.0f} khác dòng nhóm {g['kh']:,.0f}/{g['gn']:,.0f}")
    if total is None:
        errs.append("Không thấy dòng TỔNG CỘNG")
    else:
        gkh = sum(g["kh"] for g in groups if g["co_von"])
        ggn = sum(g["gn"] for g in groups if g["co_von"])
        if abs(gkh - total[0]) > 1 or abs(ggn - total[1]) > 1:
            errs.append(f"Tổng các nhóm {gkh:,.0f}/{ggn:,.0f} khác dòng TỔNG CỘNG {total[0]:,.0f}/{total[1]:,.0f}")
    if not rows:
        errs.append("Không đọc được dự án nào")
    return errs


# khóa, tên đầy đủ, tên ngắn, căn cứ, hạn giải ngân, khối (A: cấp trên giao, B: HĐND phường giao), ngày giao vốn
LABEL = [
    ("kéo dài", "Kế hoạch vốn năm 2025 kéo dài sang năm 2026", "Vốn 2025 kéo dài", "Quyết định số 1199/QĐ-UBND ngày 14/4/2026 của UBND tỉnh; thời hạn giải ngân đến hết ngày 31/12/2026 theo Quyết định số 3598/QĐ-UBND ngày 09/11/2026 của UBND tỉnh", dt.date(2026, 12, 31), "A", dt.date(2026, 4, 14)),
    ("02558", "Kế hoạch vốn năm 2026 giao mới", "KH 2026 giao mới", "Quyết định số 02558/QĐ-UBND ngày 30/12/2025 của UBND tỉnh", DUE_2026, "A", dt.date(2025, 12, 30)),
    ("1133", "Kế hoạch vốn đầu tư công năm 2026, ngân sách phường", "Ngân sách phường", "Quyết định số 1133/QĐ-UBND ngày 17/7/2026, số 1474/QĐ-UBND ngày 26/8/2026, số 1750/QĐ-UBND ngày 13/10/2026 và số 2081/QĐ-UBND ngày 19/11/2026; điều chỉnh tại Quyết định số 2203/QĐ-UBND ngày 03/12/2026 và số 02347/QĐ-UBND ngày 14/12/2026", DUE_2026, "B", dt.date(2026, 7, 17)),
    ("2347", "Kế hoạch vốn chi đầu tư phát triển khác, ngân sách tỉnh bổ sung có mục tiêu", "Ngân sách tỉnh bổ sung", "Quyết định số 2347/QĐ-UBND ngày 24/7/2026 của UBND tỉnh; UBND phường giao đợt 1 tại Quyết định số 1385/QĐ-UBND ngày 18/8/2026, đợt 2 tại Quyết định số 1751/QĐ-UBND ngày 13/10/2026", DUE_2026, "A", dt.date(2026, 8, 18)),
    ("CĐS", "Vốn chuyển đổi số, ngân sách tỉnh bổ sung có mục tiêu", "Chuyển đổi số", "Quyết định số 3164/QĐ-UBND ngày 30/9/2026 và số 3392/QĐ-UBND ngày 22/10/2026 của UBND tỉnh; UBND phường giao chi tiết chuẩn bị đầu tư tại Quyết định số 2021/QĐ-UBND ngày 05/11/2026 và số 2057/QĐ-UBND ngày 11/11/2026, giao chi tiết thực hiện dự án tại Quyết định số 2355/QĐ-UBND và số 2356/QĐ-UBND cùng ngày 15/12/2026", DUE_2026, "A", dt.date(2026, 9, 30)),
    ("MTQG", "Vốn Chương trình mục tiêu quốc gia năm 2026 và vốn đối ứng ngân sách phường", "CT mục tiêu quốc gia", "Quyết định số 3431/QĐ-UBND ngày 26/10/2026 và số 3465/QĐ-UBND ngày 27/10/2026 của UBND tỉnh; Nghị quyết số 31/NQ-HĐND ngày 10/11/2026 của HĐND phường; UBND phường giao chi tiết tại Quyết định số 2122/QĐ-UBND ngày 25/11/2026 và số 2247/QĐ-UBND ngày 10/12/2026", DUE_2026, "A", dt.date(2026, 11, 10)),
    ("27/NQ", "Bổ sung kế hoạch vốn năm 2026 (tiền sử dụng đất)", "Bổ sung NQ 27", "Nghị quyết số 27/NQ-HĐND ngày 06/10/2026 của HĐND phường; UBND phường giao chi tiết đợt 1 (chuẩn bị đầu tư) tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026, đợt 06 tại Quyết định số 2218/QĐ-UBND ngày 04/12/2026, đợt 07 tại Quyết định số 2334/QĐ-UBND ngày 11/12/2026; điều chỉnh tại Quyết định số 02347/QĐ-UBND ngày 14/12/2026", dt.date(2027, 12, 31), "B", dt.date(2026, 10, 6)),
    ("31/NQ", "Phân bổ bổ sung kế hoạch vốn năm 2026, ngân sách phường (tiền sử dụng đất)", "Bổ sung NQ 31", "Nghị quyết số 31/NQ-HĐND ngày 10/11/2026 của HĐND phường", dt.date(2027, 12, 31), "B", dt.date(2026, 11, 10)),
]
KHOI = {"A": ("Vốn cấp trên giao", "Tính vào KPI, phải giải ngân hết kế hoạch năm 2026"),
        "B": ("Vốn HĐND phường giao", "Ngân sách phường do HĐND phường phân bổ")}
URGENT_DAYS = 60  # vốn cấp trên giao chưa đủ 60 ngày: cấp bách, chưa đánh giá chậm
CUT_B = dt.date(2026, 9, 30)  # tách vốn HĐND phường giao trước và bổ sung sau ngày 30/9/2026
SUB_B = {"truoc": "Giao trước ngày 30/9/2026", "sau": "Bổ sung sau ngày 30/9/2026"}


# Văn bản công khai đính kèm trang: nghị quyết HĐND, quyết định giao kế hoạch vốn (anh Phú chốt phạm vi ngày 01/12/2026).
# Tệp đặt trong thư mục van-ban; văn bản chưa có tệp vẫn liệt kê để theo dõi, không có nút xem.
VB_DIR = "van-ban"
VB_LOAI = {"nq": "Nghị quyết HĐND phường", "qdt": "Quyết định của UBND tỉnh", "qdp": "Quyết định của UBND phường"}
VAN_BAN = [
    {"id": "nq-31-2026", "loai": "nq", "so": "31/NQ-HĐND", "ngay": dt.date(2026, 11, 10), "cq": "HĐND phường Tân Lập",
     "ty": "Về việc phân bổ chi tiết kế hoạch đầu tư công năm 2026 vốn Chương trình mục tiêu quốc gia phát triển văn hóa - xã hội, nông thôn, dân tộc và miền núi, vốn đối ứng và vốn ngân sách phường",
     "tep": "nq-31-2026.pdf", "pl": [("Phụ lục", "nq-31-2026-phu-luc.pdf")], "nguon": ["MTQG", "31/NQ", "1133"]},
    {"id": "nq-27-2026", "loai": "nq", "so": "27/NQ-HĐND", "ngay": dt.date(2026, 10, 6), "cq": "HĐND phường Tân Lập",
     "ty": "Về việc bổ sung Kế hoạch vốn đầu tư công năm 2026 nguồn vốn ngân sách địa phương",
     "tep": "nq-27-2026.pdf", "pl": [("Phụ lục", "nq-27-2026-phu-luc.pdf")], "nguon": ["27/NQ"]},
    {"id": "nq-22-2026", "loai": "nq", "so": "22/NQ-HĐND", "ngay": dt.date(2026, 6, 24), "cq": "HĐND phường Tân Lập",
     "ty": "Về kế hoạch đầu tư công năm 2026 nguồn vốn ngân sách địa phương",
     "tep": "nq-22-2026.pdf", "pl": [], "nguon": ["1133"]},
    {"id": "qd-1199-2026", "loai": "qdt", "so": "1199/QĐ-UBND", "ngay": dt.date(2026, 4, 14), "cq": "UBND tỉnh Đắk Lắk",
     "ty": "Về việc kéo dài thời gian thực hiện và giải ngân kế hoạch đầu tư công năm 2025 sang năm 2026 nguồn vốn ngân sách địa phương do tỉnh quản lý",
     "tep": "qd-1199-2026-ubnd-tinh.pdf", "pl": [("Phụ lục (trích phần phường Tân Lập)", "qd-1199-2026-ubnd-tinh-phu-luc-trich.pdf")], "nguon": ["kéo dài"]},
    {"id": "qd-3598-2026", "loai": "qdt", "so": "3598/QĐ-UBND", "ngay": dt.date(2026, 11, 9), "cq": "UBND tỉnh Đắk Lắk",
     "ty": "Về việc đính chính, điều chỉnh kế hoạch đầu tư công năm 2025 kéo dài thời gian thực hiện và giải ngân sang năm 2026 nguồn vốn ngân sách địa phương do tỉnh quản lý; điều chỉnh thời hạn thực hiện và giải ngân từ hết ngày 31/10/2026 đến hết ngày 31/12/2026",
     "tep": "qd-3598-2026-ubnd-tinh.pdf", "pl": [("Phụ lục (trích phần phường Tân Lập)", "qd-3598-2026-ubnd-tinh-phu-luc-trich.pdf")], "nguon": ["kéo dài"]},
    {"id": "qd-02558-2025", "loai": "qdt", "so": "02558/QĐ-UBND", "ngay": dt.date(2025, 12, 30), "cq": "UBND tỉnh Đắk Lắk",
     "ty": "Về việc giao kế hoạch đầu tư công năm 2026 nguồn ngân sách địa phương",
     "tep": "qd-02558-2025-ubnd-tinh.pdf", "pl": [("Phụ lục VI (trích phần phường Tân Lập)", "qd-02558-2025-ubnd-tinh-phu-luc-trich.pdf")], "nguon": ["02558"]},
    {"id": "qd-2347-2026", "loai": "qdt", "so": "2347/QĐ-UBND", "ngay": dt.date(2026, 7, 24), "cq": "UBND tỉnh Đắk Lắk",
     "ty": "Về việc bổ sung dự toán chi ngân sách nhà nước năm 2026 cho các cơ quan, đơn vị cấp tỉnh và bổ sung ngân sách có mục tiêu năm 2026 cho các địa phương từ nguồn tăng thu so với dự toán, dự toán chi còn lại của ngân sách cấp tỉnh năm 2025 để thực hiện nhiệm vụ, dự án cấp thiết trên địa bàn tỉnh",
     "tep": "qd-2347-2026-ubnd-tinh.pdf", "pl": [("Phụ lục II (trích phần phường Tân Lập)", "qd-2347-2026-ubnd-tinh-phu-luc-2-trich.pdf")], "nguon": ["2347"]},
    {"id": "qd-3164-2026", "loai": "qdt", "so": "3164/QĐ-UBND", "ngay": dt.date(2026, 9, 30), "cq": "UBND tỉnh Đắk Lắk",
     "ty": "Về việc giao dự toán chi bổ sung có mục tiêu năm 2026 cho ngân sách các xã, phường từ nguồn tăng thu so với dự toán, dự toán chi còn lại của ngân sách cấp tỉnh năm 2025 để thực hiện các dự án, nhiệm vụ thuộc lĩnh vực khoa học, công nghệ, đổi mới sáng tạo và chuyển đổi số",
     "tep": "qd-3164-2026-ubnd-tinh.pdf", "pl": [("Phụ lục (trích phần phường Tân Lập)", "qd-3164-2026-ubnd-tinh-phu-luc-trich.pdf")], "nguon": ["CĐS"]},
    {"id": "qd-3392-2026", "loai": "qdt", "so": "3392/QĐ-UBND", "ngay": dt.date(2026, 10, 22), "cq": "UBND tỉnh Đắk Lắk",
     "ty": "Về việc điều chỉnh, giao chi tiết và thông báo danh mục, mức vốn kế hoạch đầu tư công năm 2026 nguồn ngân sách địa phương (đợt 3)",
     "tep": "qd-3392-2026-ubnd-tinh.pdf", "pl": [("Phụ lục VII (trích phần phường Tân Lập)", "qd-3392-2026-ubnd-tinh-phu-luc-trich.pdf")], "nguon": ["CĐS"]},
    {"id": "qd-3431-2026", "loai": "qdt", "so": "3431/QĐ-UBND", "ngay": dt.date(2026, 10, 26), "cq": "UBND tỉnh Đắk Lắk",
     "ty": "Về việc giao kế hoạch đầu tư công trung hạn vốn ngân sách trung ương và ngân sách tỉnh giai đoạn 2026-2030 và kế hoạch năm 2026 thực hiện Chương trình mục tiêu quốc gia xây dựng nông thôn mới, giảm nghèo bền vững và phát triển kinh tế - xã hội vùng đồng bào dân tộc thiểu số và miền núi giai đoạn 2026-2035, giai đoạn I từ năm 2026 đến năm 2030 trên địa bàn tỉnh Đắk Lắk",
     "tep": "qd-3431-2026-ubnd-tinh.pdf", "pl": [("Phụ lục 03, 04 (trích phần phường Tân Lập)", "qd-3431-2026-ubnd-tinh-phu-luc-trich.pdf")], "nguon": ["MTQG"]},
    {"id": "qd-3465-2026", "loai": "qdt", "so": "3465/QĐ-UBND", "ngay": dt.date(2026, 10, 27), "cq": "UBND tỉnh Đắk Lắk",
     "ty": "Về việc giao kế hoạch đầu tư công vốn ngân sách trung ương và ngân sách tỉnh năm 2026 thực hiện Chương trình mục tiêu quốc gia về phát triển văn hóa giai đoạn 2025 - 2035, giai đoạn I từ năm 2025 đến năm 2030 trên địa bàn tỉnh Đắk Lắk",
     "tep": "qd-3465-2026-ubnd-tinh.pdf", "pl": [("Phụ lục I (trích phần phường Tân Lập)", "qd-3465-2026-ubnd-tinh-phu-luc-trich.pdf")], "nguon": ["MTQG"]},
    {"id": "qd-1133-2026", "loai": "qdp", "so": "1133/QĐ-UBND", "ngay": dt.date(2026, 7, 17), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công nguồn vốn ngân sách địa phương năm 2026 (đợt 01)",
     "tep": "qd-1133-2026.pdf", "pl": [("Phụ lục", "qd-1133-2026-phu-luc.pdf")], "nguon": ["1133"]},
    {"id": "qd-1474-2026", "loai": "qdp", "so": "1474/QĐ-UBND", "ngay": dt.date(2026, 8, 26), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công nguồn vốn ngân sách địa phương năm 2026 (đợt 02)",
     "tep": "qd-1474-2026.pdf", "pl": [], "nguon": ["1133"]},
    {"id": "qd-1385-2026", "loai": "qdp", "so": "1385/QĐ-UBND", "ngay": dt.date(2026, 8, 18), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công nguồn vốn ngân sách tỉnh bổ sung có mục tiêu năm 2026 từ nguồn tăng thu so với dự toán, dự toán chi còn lại của ngân sách cấp tỉnh năm 2025 (đợt 01)",
     "tep": "qd-1385-2026.pdf", "pl": [], "nguon": ["2347"]},
    {"id": "qd-1750-2026", "loai": "qdp", "so": "1750/QĐ-UBND", "ngay": dt.date(2026, 10, 13), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công nguồn vốn ngân sách địa phương năm 2026 (đợt 03)",
     "tep": "qd-1750-2026.pdf", "pl": [("Phụ lục", "qd-1750-2026-phu-luc.pdf")], "nguon": ["1133"]},
    {"id": "qd-1994-2026", "loai": "qdp", "so": "1994/QĐ-UBND", "ngay": dt.date(2026, 11, 3), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch vốn đầu tư công bổ sung năm 2026 (đợt 1) nguồn vốn ngân sách địa phương",
     "tep": "qd-1994-2026.pdf", "pl": [("Phụ lục", "qd-1994-2026-phu-luc.pdf")], "nguon": ["27/NQ"]},
    {"id": "qd-2021-2026", "loai": "qdp", "so": "2021/QĐ-UBND", "ngay": dt.date(2026, 11, 5), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch vốn chi đầu tư phát triển khác nguồn ngân sách tỉnh bổ sung có mục tiêu năm 2026 từ nguồn tăng thu so với dự toán, dự toán chi còn lại của ngân sách cấp tỉnh năm 2025 thực hiện nhiệm vụ chuẩn bị đầu tư Dự án: Đầu tư trang thiết bị công nghệ thông tin phục vụ hoạt động chuyển đổi số trên địa bàn phường Tân Lập (đợt 01)",
     "tep": "qd-2021-2026.pdf", "pl": [], "nguon": ["CĐS"]},
    {"id": "qd-2057-2026", "loai": "qdp", "so": "2057/QĐ-UBND", "ngay": dt.date(2026, 11, 11), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công năm 2026 nguồn ngân sách địa phương do UBND tỉnh giao bổ sung có mục tiêu để thực hiện nhiệm vụ chuẩn bị đầu tư Dự án: Đầu tư nâng cấp hạ tầng chuyển đổi số tại Trung tâm Phục vụ hành chính công phường Tân Lập, tỉnh Đắk Lắk (đợt 01)",
     "tep": "qd-2057-2026.pdf", "pl": [], "nguon": ["CĐS"]},
    {"id": "qd-1751-2026", "loai": "qdp", "so": "1751/QĐ-UBND", "ngay": dt.date(2026, 10, 13), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch vốn chi đầu tư phát triển khác nguồn ngân sách tỉnh bổ sung có mục tiêu năm 2026 từ nguồn tăng thu so với dự toán, dự toán chi còn lại của ngân sách cấp tỉnh năm 2025 (đợt 02)",
     "tep": "qd-1751-2026.pdf", "pl": [], "nguon": ["2347"]},
    {"id": "qd-2081-2026", "loai": "qdp", "so": "2081/QĐ-UBND", "ngay": dt.date(2026, 11, 19), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công nguồn vốn ngân sách địa phương năm 2026 (đợt 05)",
     "tep": "qd-2081-2026.pdf", "pl": [("Phụ lục", "qd-2081-2026-phu-luc.pdf")], "nguon": ["1133"]},
    {"id": "qd-2122-2026", "loai": "qdp", "so": "2122/QĐ-UBND", "ngay": dt.date(2026, 11, 25), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công năm 2026 vốn các Chương trình mục tiêu quốc gia (đợt 01)",
     "tep": "qd-2122-2026.pdf", "pl": [("Phụ lục", "qd-2122-2026-phu-luc.pdf")], "nguon": ["MTQG"]},
    {"id": "qd-2203-2026", "loai": "qdp", "so": "2203/QĐ-UBND", "ngay": dt.date(2026, 12, 3), "cq": "UBND phường Tân Lập",
     "ty": "Về việc điều chỉnh kế hoạch đầu tư công nguồn vốn ngân sách địa phương năm 2026 giữa các dự án do Trung tâm Cung ứng dịch vụ sự nghiệp công phường làm chủ đầu tư",
     "tep": "qd-2203-2026.pdf", "pl": [], "nguon": ["1133"]},
    {"id": "qd-2218-2026", "loai": "qdp", "so": "2218/QĐ-UBND", "ngay": dt.date(2026, 12, 4), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công nguồn vốn ngân sách địa phương năm 2026 (đợt 06)",
     "tep": "qd-2218-2026.pdf", "pl": [("Phụ lục", "qd-2218-2026-phu-luc.pdf")], "nguon": ["27/NQ"]},
    {"id": "qd-2247-2026", "loai": "qdp", "so": "2247/QĐ-UBND", "ngay": dt.date(2026, 12, 10), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công năm 2026 vốn các Chương trình mục tiêu quốc gia (đợt 02)",
     "tep": "qd-2247-2026.pdf", "pl": [("Phụ lục", "qd-2247-2026-phu-luc.pdf")], "nguon": ["MTQG"]},
    {"id": "qd-2334-2026", "loai": "qdp", "so": "2334/QĐ-UBND", "ngay": dt.date(2026, 12, 11), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch đầu tư công nguồn vốn ngân sách địa phương năm 2026 (đợt 07)",
     "tep": "qd-2334-2026.pdf", "pl": [("Phụ lục", "qd-2334-2026-phu-luc.pdf")], "nguon": ["27/NQ", "31/NQ"]},
    {"id": "qd-02347-2026", "loai": "qdp", "so": "02347/QĐ-UBND", "ngay": dt.date(2026, 12, 14), "cq": "UBND phường Tân Lập",
     "ty": "Về việc điều chỉnh kế hoạch đầu tư công nguồn vốn ngân sách địa phương năm 2026 giữa các dự án do Trung tâm Cung ứng dịch vụ sự nghiệp công phường làm chủ đầu tư (đợt 2)",
     "tep": "qd-02347-2026.pdf", "pl": [], "nguon": ["1133", "27/NQ"]},
    {"id": "qd-2355-2026", "loai": "qdp", "so": "2355/QĐ-UBND", "ngay": dt.date(2026, 12, 15), "cq": "UBND phường Tân Lập",
     "ty": "Về việc điều chỉnh Quyết định số 2057/QĐ-UBND ngày 11/11/2026 và giao chi tiết kế hoạch đầu tư công năm 2026 nguồn ngân sách địa phương do UBND tỉnh giao bổ sung có mục tiêu để thực hiện Dự án: Đầu tư nâng cấp hạ tầng chuyển đổi số tại Trung tâm Phục vụ hành chính công phường Tân Lập, tỉnh Đắk Lắk (đợt 02)",
     "tep": "qd-2355-2026.pdf", "pl": [], "nguon": ["CĐS"]},
    {"id": "qd-2356-2026", "loai": "qdp", "so": "2356/QĐ-UBND", "ngay": dt.date(2026, 12, 15), "cq": "UBND phường Tân Lập",
     "ty": "Về việc giao chi tiết kế hoạch vốn chi đầu tư phát triển khác nguồn ngân sách tỉnh bổ sung có mục tiêu năm 2026 từ nguồn tăng thu so với dự toán, dự toán chi còn lại của ngân sách cấp tỉnh năm 2025 thực hiện Dự án: Đầu tư trang thiết bị công nghệ thông tin phục vụ hoạt động chuyển đổi số trên địa bàn phường Tân Lập (đợt 02)",
     "tep": "qd-2356-2026.pdf", "pl": [], "nguon": ["CĐS"]},
]
VB_SO = {v["so"]: v for v in VAN_BAN}
MODEL_INFO = {}


def vb_co_tep(v):
    return (ROOT / VB_DIR / v["tep"]).exists()


def vb_link(text_html):
    """Gắn liên kết tới mục Văn bản cho số hiệu nghị quyết, quyết định có trong danh mục (văn bản đã có tệp)."""
    def sub(m):
        so = m.group(2)
        v = VB_SO.get(so)
        if not v or not vb_co_tep(v):
            return m.group(0)
        return f'{m.group(1)}<a class="vb-a" href="#vb-{v["id"]}">{so}</a>'
    return re.sub(r"((?:Nghị quyết|Quyết định) số |, số |và số )(\d{2,5}/(?:NQ-HĐND|QĐ-UBND))", sub, text_html)


def label(nguon):
    for key, long, short, basis, due, khoi, giao in LABEL:
        if key in nguon:
            return long, short, basis, due, khoi, giao
    return nguon, nguon[:24], "", DUE_2026, "B", YEAR_START


# Tình hình thực hiện theo văn bản đã ban hành (thư mục Lưu trữ trình duyệt, báo cáo tuần của Phòng KT-HT&ĐT).
# (khóa nguồn vốn, cụm tên dự án, số vốn dư không còn nhu cầu giải ngân, ghi chú)
HD_2347 = 'Đã trao hợp đồng và bàn giao mặt bằng ngày 02/11/2026; theo hợp đồng thi công (sau thương thảo với nhà thầu), hoàn thành toàn bộ khối lượng trước ngày 23/12/2026. '
TIEN_DO = [
    ("kéo dài", "Mầm non Tân Hòa", 81_686_000,
     "Dự án hoàn thành, đã phê duyệt quyết toán tại Quyết định số 1348/QĐ-UBND ngày 07/8/2026 của UBND phường. "
     "Số vốn còn lại 81.686.000 đồng không còn nhu cầu giải ngân, UBND tỉnh đã điều chỉnh giảm tại "
     "Quyết định số 3598/QĐ-UBND ngày 09/11/2026 (vốn kéo dài của dự án còn 218.314.000 đồng, đã giải ngân hết)."),
    ("kéo dài", "Cao Đạt", 0,
     "Đang vận động bàn giao phần mặt bằng còn lại, tháo gỡ vướng mắc đơn thư. Thời hạn giải ngân vốn năm 2025 kéo dài "
     "được điều chỉnh đến hết ngày 31/12/2026 tại Quyết định số 3598/QĐ-UBND ngày 09/11/2026 của UBND tỉnh."
     " Ngày 13/11/2026 UBND phường phê duyệt phương án bồi thường, hỗ trợ đợt 3 (Quyết định số 2060/QĐ-UBND) và điều chỉnh, bổ sung phương án bồi thường, hỗ trợ (Quyết định số 2066/QĐ-UBND)."),
    ("02558", "Cao Đạt", 0, "Đang vận động bàn giao phần mặt bằng còn lại, tháo gỡ vướng mắc đơn thư. Ngày 13/11/2026 UBND phường phê duyệt phương án bồi thường, hỗ trợ đợt 3 (Quyết định số 2060/QĐ-UBND) và điều chỉnh, bổ sung phương án bồi thường, hỗ trợ (Quyết định số 2066/QĐ-UBND)."),
    ("1133", "Nguyễn Du", 0, "Đang thi công; Phòng KT-HT&ĐT đôn đốc, giám sát nhà thầu đẩy nhanh tiến độ."),
    ("1133", "Nguyễn Văn Cừ", 0, "Đang thi công; Phòng KT-HT&ĐT đôn đốc, giám sát nhà thầu đẩy nhanh tiến độ."),
    ("1133", "Trạm Y tế", 0, "Đang thi công; Phòng KT-HT&ĐT đôn đốc, giám sát nhà thầu đẩy nhanh tiến độ."),
    ("1133", "hội trường", 0, "Đang thi công; Phòng KT-HT&ĐT đôn đốc, giám sát nhà thầu đẩy nhanh tiến độ."),
    ("1133", "D8 và N14", 0, "Dự án đã được phê duyệt tại Quyết định số 2037/QĐ-UBND ngày 06/11/2026 của UBND phường; chủ đầu tư triển khai các bước tiếp theo."),
    ("1133", "hạ tầng kỹ thuật trên địa bàn", 0, "Dự án đã được phê duyệt tại Quyết định số 1731/QĐ-UBND ngày 09/10/2026 của UBND phường; chủ đầu tư triển khai các bước tiếp theo."),
    ("27/NQ", "Má Hai", 0, "Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu."),
    ("27/NQ", "Nguyễn Đình Thi", 0, "Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu."),
    ("27/NQ", "Tăng Bạt Hổ", 0, "Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu."),
    ("27/NQ", "Phạm Văn Đồng", 0, "Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu."),
    ("27/NQ", "Hoàng Minh Giám", 0, "Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu."),
    ("27/NQ", "phòng họp không giấy", 0, "Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu."),
    ("27/NQ", "Rạp chiếu bóng", 0, "Ngày 11/11/2026 chủ đầu tư phê duyệt kết quả chỉ định thầu gói thầu thẩm tra thiết kế bản vẽ thi công, dự toán."),
    # 06 dự án ngân sách tỉnh bổ sung (QĐ 2347): sơ đồ tiến độ và báo cáo của chủ đầu tư ngày 15/11/2026
    ("2347", "Kom Leo", 0, HD_2347 + "Theo sơ đồ tiến độ, từ 03/11 đến 28/11/2026 cày xới mặt đường hư hỏng nặng, thay lớp móng và thảm mặt đường; "
     "tiếp đến thảm tăng cường mặt đường bê tông nhựa, gia cố lề, rãnh thoát nước và hệ thống an toàn giao thông. Dự kiến phê duyệt quyết toán ngày 12/01/2027."),
    ("2347", "TDP 10B", 0, HD_2347 + "Theo sơ đồ tiến độ, từ 03/11 đến 28/11/2026 thi công nền, móng đường hư hỏng; "
     "tiếp đến thảm mặt đường bê tông nhựa, gia cố lề, rãnh thoát nước và hệ thống an toàn giao thông. Dự kiến phê duyệt quyết toán ngày 10/01/2027."),
    ("2347", "Đam San", 0, HD_2347 + "Theo sơ đồ tiến độ, đã thảm tăng cường mặt đường bê tông nhựa; từ 09/11 đến 19/11/2026 thay mới bó vỉa, hoàn trả vỉa hè; "
     "tiếp đến sửa chữa hệ thống thoát nước, điện trang trí và an toàn giao thông. Dự kiến phê duyệt quyết toán ngày 31/12/2026."),
    ("2347", "TDP 2B", 0, HD_2347 + "Theo sơ đồ tiến độ, từ 03/11 đến 23/11/2026 cày xới mặt đường hư hỏng nặng, thay lớp móng và thảm mặt đường; "
     "tiếp đến thảm tăng cường mặt đường bê tông nhựa, gia cố lề, rãnh thoát nước và hệ thống an toàn giao thông. Dự kiến phê duyệt quyết toán ngày 12/01/2027."),
    ("2347", "TDP 5B", 0, HD_2347 + "Ngày 14/11/2026 đơn vị thi công thảm bê tông nhựa trục 1, vệ sinh các trục 2, 3, 4, 5 và 7 để thảm. "
     "Theo sơ đồ tiến độ, từ 09/11 đến 24/11/2026 cày xới, thay kết cấu và thảm mặt đường đoạn hư hỏng nặng; tiếp đến gia cố lề, rãnh thoát nước. "
     "Dự kiến phê duyệt quyết toán ngày 05/01/2027."),
    ("2347", "TDP 9B", 0, HD_2347 + "Theo sơ đồ tiến độ, đã thảm tăng cường mặt đường bê tông nhựa; từ 09/11 đến 29/11/2026 cày xới mặt đường hư hỏng nặng, thay lớp móng và thảm mặt đường; "
     "tiếp đến gia cố lề, rãnh thoát nước. Dự kiến phê duyệt quyết toán ngày 10/01/2027."),
]

# Cập nhật từ văn bản trên iOffice (anh Phú đã duyệt ngày 15/11/2026, 23/11/2026 và 30/11/2026): thay ghi chú của bảng số liệu khi bảng chưa kịp cập nhật.
# Cập nhật ngày 07/12/2026 (anh Phú duyệt): văn bản iOffice tuần 29/11 đến 07/12/2026 và báo cáo tiến độ của Trung tâm Cung ứng DVSNC ngày 07/12/2026.
# Cập nhật ngày 14/12/2026 (anh Phú duyệt): văn bản iOffice tuần 06/12 đến 14/12/2026 (Cao Đạt, TDP 5B, D8 và N14, Ama Khê, Hoàng Minh Giám, Trạm Y tế, Nguyễn Văn Cừ, hội nghị truyền hình, phòng họp không giấy, 02 dự án chuyển đổi số, 02 dự án MTQG).
# Cập nhật ngày 21/12/2026 (anh Phú duyệt): văn bản iOffice tuần 13/12 đến 21/12/2026 (phê duyệt dự án, chọn nhà thầu và giao vốn đợt 07 tại Quyết định số 2334/QĐ-UBND của 08 dự án theo Nghị quyết số 27/NQ-HĐND; khởi công Ama Khê, Hoàng Minh Giám; C5-C6-C7; 02 dự án chuyển đổi số; Cao Đạt).
# Cập nhật ngày 24/12/2026 (anh Phú gửi báo cáo và yêu cầu cập nhật): báo cáo tiến độ của Trung tâm Cung ứng DVSNC ngày 24/12/2026; chỉ cập nhật thi công, thủ tục, số giải ngân theo bảng theo dõi.
# Cập nhật ngày 28/12/2026 (anh Phú duyệt): văn bản iOffice tuần 20/12 đến 28/12/2026 (phê duyệt dự án C5-C6-C7; khởi công Má Hai, Nguyễn Đình Thi, Tăng Bạt Hổ, Phạm Văn Đồng, Rạp chiếu bóng 10-3; kết quả lựa chọn nhà thầu hội nghị truyền hình; phòng họp không giấy; Cao Đạt).
CAP_NHAT = [
    ("CĐS", "trang thiết bị công nghệ thông tin", "UBND phường phê duyệt nhiệm vụ và dự toán chuẩn bị đầu tư tại Quyết định số 1993/QĐ-UBND ngày 03/11/2026; ngày 12/11/2026 chủ đầu tư phê duyệt kết quả chỉ định thầu các gói thầu tư vấn lập báo cáo nghiên cứu khả thi, thẩm định giá. Ngày 21/11/2026, chủ đầu tư trình UBND phường thẩm định, phê duyệt Báo cáo nghiên cứu khả thi (Tờ trình số 155); đã có chứng thư thẩm định giá. Ngày 02/12/2026, chủ đầu tư trình thẩm định dự án (Tờ trình số 168). Ngày 07/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2227/QĐ-UBND, tổng mức đầu tư 1.528.000.000 đồng. Ngày 08/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 0106); ngày 10/12/2026, chỉ định thầu gói mua sắm, lắp đặt thiết bị công nghệ thông tin và phần mềm bản quyền, nhà thầu là Tập đoàn Công nghiệp - Viễn thông Quân đội, giá trị 1.377.540.000 đồng, thời gian thực hiện 20 ngày (Quyết định số 0108); ngày 11/12/2026, chỉ định thầu tư vấn giám sát (Quyết định số 0114). Theo số liệu của chủ đầu tư ngày 27/12/2026, đã gửi Kho bạc Nhà nước hồ sơ thanh toán 1.224.000.000 đồng."),
    ("CĐS", "hạ tầng chuyển đổi số", "UBND phường phê duyệt nhiệm vụ và dự toán chuẩn bị đầu tư tại Quyết định số 2048/QĐ-UBND ngày 11/11/2026; chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu tư vấn chuẩn bị đầu tư tại Quyết định số 088 ngày 16/11/2026. Đã hoàn thành hồ sơ Báo cáo kinh tế - kỹ thuật; ngày 18/11/2026, UBND phường xin ý kiến Sở Khoa học và Công nghệ, Công an tỉnh (Công văn số 1944/UBND-VHXH) trước khi trình thẩm định, phê duyệt. Đã có ý kiến của Sở Khoa học và Công nghệ (Công văn số 6361/SKHCN-CĐS ngày 21/11/2026) và Công an tỉnh (Công văn số 7019/CAT-PA05 ngày 21/11/2026); ngày 26/11/2026, chủ đầu tư trình thẩm định, phê duyệt dự án (Tờ trình số 156). Ngày 01/12/2026, chủ đầu tư trình thẩm định dự án và thiết kế chi tiết (Tờ trình số 166). Ngày 07/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2226/QĐ-UBND, tổng mức đầu tư 2.758.000.000 đồng; cùng ngày, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 0105). Ngày 10/12/2026, chủ đầu tư phê duyệt kết quả lựa chọn nhà thầu gói mua sắm, lắp đặt trang thiết bị và bản quyền phần mềm (Quyết định số 0107), nhà thầu là Tập đoàn Bưu chính Viễn thông Việt Nam, giá trúng thầu 2.445.732.200 đồng, thời gian thực hiện hợp đồng 15 ngày. Ngày 11/12/2026, chủ đầu tư đề nghị UBND phường giao chi tiết kế hoạch vốn đợt 02 để thực hiện dự án (Tờ trình số 176). Theo số liệu của chủ đầu tư ngày 26/12/2026, đã giải ngân 504.330.000 đồng."),
    ("MTQG", "Kõ Mliâo", 'UBND phường phê duyệt chủ trương đầu tư tại Quyết định số 1999/QĐ-UBND ngày 04/11/2026 và phê duyệt dự án tại Quyết định số 2142/QĐ-UBND ngày 30/11/2026, tổng mức đầu tư 3.200.000.000 đồng. Khởi công ngày 03/12/2026 (Thông báo số 28 của Phòng Văn hóa - Xã hội); nhà thầu thi công là Công ty TNHH xây dựng Hoàng Tân Ban Mê. Ngày 10/12/2026, UBND phường giao chi tiết phần kế hoạch vốn còn lại (chưa giao tại Quyết định số 2122/QĐ-UBND ngày 25/11/2026) để thực hiện dự án tại Quyết định số 2247/QĐ-UBND, 971.000.000 đồng (ngân sách trung ương 783 triệu đồng, ngân sách tỉnh 188 triệu đồng). Theo số liệu của chủ đầu tư ngày 16/12/2026, đã tạm ứng hợp đồng thi công xây dựng và thanh toán chi phí tư vấn, bảo hiểm công trình, giải ngân hết kế hoạch vốn năm 2026 của dự án.'),
    ("MTQG", "Cuôr Kap", 'UBND phường phê duyệt chủ trương đầu tư tại Quyết định số 2000/QĐ-UBND ngày 04/11/2026 và phê duyệt dự án tại Quyết định số 2143/QĐ-UBND ngày 30/11/2026, tổng mức đầu tư 1.730.000.000 đồng. Khởi công ngày 03/12/2026, thời gian thi công 90 ngày, dự kiến hoàn thành ngày 02/3/2027 (Thông báo số 27 của Phòng Văn hóa - Xã hội). Ngày 10/12/2026, UBND phường giao chi tiết phần kế hoạch vốn còn lại (chưa giao tại Quyết định số 2122/QĐ-UBND ngày 25/11/2026) để thực hiện dự án tại Quyết định số 2247/QĐ-UBND, 572.000.000 đồng (ngân sách tỉnh 511 triệu đồng, ngân sách phường đối ứng 61 triệu đồng). Theo số liệu của chủ đầu tư ngày 16/12/2026, đã tạm ứng hợp đồng thi công xây dựng và thanh toán chi phí tư vấn, bảo hiểm công trình, giải ngân hết kế hoạch vốn năm 2026 của dự án.'),
    # Báo cáo tiến độ của Trung tâm Cung ứng DVSNC ngày 23/11/2026 và báo cáo tại nhóm Zalo Đầu tư công cùng ngày, anh Phú duyệt ngày 23/11/2026; chỉ cập nhật trình tự, thủ tục và thi công thực tế, số giải ngân theo bảng theo dõi chính thức.
    ("kéo dài", "Cao Đạt", "Thời hạn giải ngân vốn năm 2025 kéo dài được điều chỉnh đến hết ngày 31/12/2026 tại Quyết định số 3598/QĐ-UBND ngày 09/11/2026 của UBND tỉnh. Ngày 06/8/2026 và 29/9/2026 UBND phường phê duyệt phương án bồi thường, hỗ trợ đợt 1, đợt 2; ngày 13/11/2026 UBND phường phê duyệt phương án bồi thường, hỗ trợ đợt 3 (Quyết định số 2060/QĐ-UBND) và điều chỉnh, bổ sung phương án bồi thường, hỗ trợ (Quyết định số 2066/QĐ-UBND). Theo báo cáo của chủ đầu tư ngày 23/11/2026, đã chi trả bồi thường, hỗ trợ đợt 1 (phê duyệt ngày 06/8/2026) và đợt 2 (phê duyệt ngày 29/9/2026); hộ còn lại đã nhận tiền và bàn giao mặt bằng. Ngày 08/12/2026, chủ đầu tư báo cáo khó khăn, vướng mắc (Báo cáo số 108/BC-CUDVSN): đoạn khoảng 100 m đầu tuyến đường Y Som Niê thi công theo mặt bằng hiện hữu, phía bên phải tuyến còn 16 hộ chưa bàn giao mặt bằng vỉa hè (chưa bảo đảm kinh phí bồi thường theo chỉ giới, đang vận động tự nguyện tháo dỡ); chủ đầu tư đề nghị cho thi công theo mặt bằng hiện có, cắt giảm khối lượng tại phạm vi chưa giải phóng mặt bằng (ước khoảng 800 triệu đồng), điều chỉnh giảm vốn tương ứng và đầu tư phần cắt giảm ở giai đoạn sau. Ngày 10/12/2026, UBND phường chấp thuận vị trí di dời tạm trụ điện hạ thế trên đường Y Som Niê (Công văn số 2120/UBND-KTHT). Sau nghiệm thu khối lượng lần 3 ngày 07/12/2026, số dư tạm ứng quá hạn của hợp đồng thi công còn 670.097.000 đồng; ngày 11/12/2026, chủ đầu tư đôn đốc nhà thầu thanh toán, hoàn trả (Công văn số 79/CV-CUDVSN). Chủ đầu tư mời Điện lực Bắc Buôn Ma Thuột nghiệm thu công tác di dời trụ điện hạ áp số 505 trên đường Y Som Niê vào ngày 18/12/2026 (Giấy mời số 16/GM-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, trên phần mặt bằng đã bàn giao, đơn vị thi công đang thi công nền đường, lắp đặt hệ thống thoát nước và tiếp tục triển khai các hạng mục còn lại. Ngày 22/12/2026, chủ đầu tư tổ chức nghiệm thu thử áp lực tuyến ống cấp nước sinh hoạt (Giấy mời số 17/GM-CUDVSN); ngày 23/12/2026, đề nghị Công ty Cổ phần Cấp nước Đắk Lắk cho đấu nối vào hệ thống cấp nước hiện hữu (Công văn số 84/CV-CUDVSN). Ngày 22/12/2026, Ban Quản lý dự án đầu tư xây dựng Buôn Ma Thuột đề nghị UBND phường ban hành quyết định thu hồi đất đối với 01 hộ (Công văn số 2697/DABMT-CV). Ngày 26/12/2026, chủ đầu tư lập hồ sơ thanh toán khối lượng thi công lần 4."),
    ("02558", "Cao Đạt", "Ngày 06/8/2026 và 29/9/2026 UBND phường phê duyệt phương án bồi thường, hỗ trợ đợt 1, đợt 2; ngày 13/11/2026 UBND phường phê duyệt phương án bồi thường, hỗ trợ đợt 3 (Quyết định số 2060/QĐ-UBND) và điều chỉnh, bổ sung phương án bồi thường, hỗ trợ (Quyết định số 2066/QĐ-UBND). Theo báo cáo của chủ đầu tư ngày 23/11/2026, đã chi trả bồi thường, hỗ trợ đợt 1 (phê duyệt ngày 06/8/2026) và đợt 2 (phê duyệt ngày 29/9/2026); hộ còn lại đã nhận tiền và bàn giao mặt bằng. Ngày 08/12/2026, chủ đầu tư báo cáo khó khăn, vướng mắc (Báo cáo số 108/BC-CUDVSN): đoạn khoảng 100 m đầu tuyến đường Y Som Niê thi công theo mặt bằng hiện hữu, phía bên phải tuyến còn 16 hộ chưa bàn giao mặt bằng vỉa hè (chưa bảo đảm kinh phí bồi thường theo chỉ giới, đang vận động tự nguyện tháo dỡ); chủ đầu tư đề nghị cho thi công theo mặt bằng hiện có, cắt giảm khối lượng tại phạm vi chưa giải phóng mặt bằng (ước khoảng 800 triệu đồng), điều chỉnh giảm vốn tương ứng và đầu tư phần cắt giảm ở giai đoạn sau. Ngày 10/12/2026, UBND phường chấp thuận vị trí di dời tạm trụ điện hạ thế trên đường Y Som Niê (Công văn số 2120/UBND-KTHT). Sau nghiệm thu khối lượng lần 3 ngày 07/12/2026, số dư tạm ứng quá hạn của hợp đồng thi công còn 670.097.000 đồng; ngày 11/12/2026, chủ đầu tư đôn đốc nhà thầu thanh toán, hoàn trả (Công văn số 79/CV-CUDVSN). Chủ đầu tư mời Điện lực Bắc Buôn Ma Thuột nghiệm thu công tác di dời trụ điện hạ áp số 505 trên đường Y Som Niê vào ngày 18/12/2026 (Giấy mời số 16/GM-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, trên phần mặt bằng đã bàn giao, đơn vị thi công đang thi công nền đường, lắp đặt hệ thống thoát nước và tiếp tục triển khai các hạng mục còn lại. Ngày 22/12/2026, chủ đầu tư tổ chức nghiệm thu thử áp lực tuyến ống cấp nước sinh hoạt (Giấy mời số 17/GM-CUDVSN); ngày 23/12/2026, đề nghị Công ty Cổ phần Cấp nước Đắk Lắk cho đấu nối vào hệ thống cấp nước hiện hữu (Công văn số 84/CV-CUDVSN). Ngày 22/12/2026, Ban Quản lý dự án đầu tư xây dựng Buôn Ma Thuột đề nghị UBND phường ban hành quyết định thu hồi đất đối với 01 hộ (Công văn số 2697/DABMT-CV). Ngày 26/12/2026, chủ đầu tư lập hồ sơ thanh toán khối lượng thi công lần 4. Ngày 22/12/2026, UBND phường đăng ký với Sở Tài chính giải ngân kế hoạch vốn năm 2026 của dự án là 7.600.000.000 đồng, tương ứng đề nghị điều chỉnh giảm 800.000.000 đồng tại Báo cáo số 868/BC-UBND ngày 11/12/2026 (Công văn số 2270/UBND-KTHT)."),
    ("1133", "Nguyễn Du", 'Trao hợp đồng xây lắp ngày 30/9/2026, khởi công ngày 05/10/2026. Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang thi công cột tầng 3, xây tường tầng 1, đạt khoảng 40% khối lượng.'),
    ("1133", "Nguyễn Văn Cừ", "Trao hợp đồng xây lắp ngày 30/9/2026, khởi công ngày 05/10/2026. Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang thi công cột tầng 2, đạt khoảng 32% khối lượng."),
    ("1133", "Trạm Y tế", 'Khởi công ngày 09/9/2026. Theo báo cáo của chủ đầu tư ngày 07/12/2026, đã hoàn thành công trình. Ngày 09/12/2026, chủ đầu tư phê duyệt thiết kế, dự toán điều chỉnh, phát sinh (Quyết định số 255/QĐ-CUDVSN), giá trị phát sinh 38.096.000 đồng, tổng dự toán sau điều chỉnh vẫn là 2.300.000.000 đồng; đồng thời phê duyệt phương án xử lý vật tư, vật liệu thu hồi (Quyết định số 254/QĐ-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang lập hồ sơ quyết toán.'),
    ("1133", "hội trường", "Khởi công ngày 09/9/2026. Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã hoàn thành công trình, đang lập hồ sơ quyết toán."),
    ("1133", "D8 và N14", 'Dự án đã được phê duyệt tại Quyết định số 2037/QĐ-UBND ngày 06/11/2026 của UBND phường. Ngày 06/12/2026, chủ đầu tư chỉ định thầu tư vấn quản lý dự án, giám sát thi công và bảo hiểm công trình (Quyết định số 250/QĐ-CUDVSN, 248/QĐ-CUDVSN, 247/QĐ-CUDVSN). Khởi công ngày 07/12/2026 (Thông báo số 17/TB-CUDVSN); nhà thầu thi công là Công ty TNHH Xây dựng Phú Quân, thời gian thực hiện hợp đồng 600 ngày, dự kiến hoàn thành ngày 29/7/2028. Ngày 03/12/2026, UBND phường điều chuyển 10.000.000.000 đồng kế hoạch vốn năm 2026 từ Dự án Cải tạo, nâng cấp hệ thống hạ tầng kỹ thuật trên địa bàn phường Tân Lập sang dự án (Quyết định số 2203/QĐ-UBND, theo Tờ trình số 118/TTr-CUDVSN của chủ đầu tư); ngày 14/12/2026, điều chỉnh giảm 775.000.000 đồng (Quyết định số 02347/QĐ-UBND), kế hoạch vốn năm 2026 của dự án còn 15.800.000.000 đồng. Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang dọn dẹp mặt bằng để thi công.'),
    ("1133", "hạ tầng kỹ thuật trên địa bàn", "Dự án đã được phê duyệt tại Quyết định số 1731/QĐ-UBND ngày 09/10/2026 của UBND phường. Theo báo cáo của chủ đầu tư ngày 23/11/2026, dự án đang tạm dừng. Ngày 29/11/2026, chủ đầu tư trình đề nghị điều chuyển 10.000 triệu đồng kế hoạch vốn năm 2026 sang Dự án Đầu tư xây dựng đường D8 và N14 (Tờ trình số 118/TTr-CUDVSN) do phải rà soát hồ sơ theo quy hoạch chung đô thị Buôn Ma Thuột mới được phê duyệt. Ngày 03/12/2026, UBND phường đã điều chuyển toàn bộ số vốn này sang Dự án Đầu tư xây dựng đường D8 và N14 (Quyết định số 2203/QĐ-UBND). Theo báo cáo của chủ đầu tư ngày 24/12/2026, dự án vẫn đang tạm dừng."),
    ("1994", "", "UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Theo báo cáo của chủ đầu tư ngày 23/11/2026, đang lập Báo cáo nghiên cứu khả thi, Báo cáo kinh tế - kỹ thuật."),
    ("1994", "Nguyễn Văn Cừ", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Ngày 29/11/2026, chủ đầu tư chỉ định thầu thẩm tra Báo cáo nghiên cứu khả thi (Quyết định số 231/QĐ-CUDVSN). Ngày 08/12/2026, hoàn thành thẩm tra Báo cáo nghiên cứu khả thi; ngày 10/12/2026, chủ đầu tư trình thẩm định Báo cáo nghiên cứu khả thi (Tờ trình số 151/TTr-CUDVSN), kết quả thẩm định tổng mức đầu tư giữ nguyên 55.955.000.000 đồng (Báo cáo số 113/BC-CUDVSN). Ngày 10/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2253/QĐ-UBND, tổng mức đầu tư 55.955.000.000 đồng, thời gian thực hiện từ năm 2026 đến năm 2028.'),
    ("1994", "Má Hai", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu. Ngày 06/12/2026, chủ đầu tư trình thẩm định, phê duyệt dự án (Tờ trình số 144/TTr-CUDVSN); kết quả thẩm định (Công văn số 77/CV-CUDVSN). Ngày 10/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2250/QĐ-UBND, tổng mức đầu tư 3.268.492.000 đồng, bằng tổng mức đầu tư theo chủ trương; ngày 16/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 265/QĐ-CUDVSN). Ngày 20/12/2026, chủ đầu tư phê duyệt kết quả chỉ định thầu thi công xây dựng (Quyết định số 273/QĐ-CUDVSN), nhà thầu là Công ty TNHH 679, giá trị 2.852.678.000 đồng, thời gian thực hiện 120 ngày; chỉ định thầu giám sát thi công là Công ty TNHH Tư vấn xây dựng P-T, giá trị 91.371.000 đồng (Quyết định số 281/QĐ-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã bàn giao mặt bằng ngày 23/12/2026. Khởi công ngày 23/12/2026, dự kiến hoàn thành ngày 22/4/2027 (Thông báo số 24/TB-CUDVSN); ngày 25/12/2026, chủ đầu tư chỉ định thầu bảo hiểm công trình (Quyết định số 287/QĐ-CUDVSN).'),
    ("1994", "Nguyễn Đình Thi", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu. Ngày 04/12/2026, chủ đầu tư trình thẩm định, phê duyệt dự án (Tờ trình số 126/TTr-CUDVSN); kết quả thẩm định tổng mức đầu tư 4.884.692.000 đồng (Công văn số 74/CV-CUDVSN). Ngày 10/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2249/QĐ-UBND, tổng mức đầu tư 4.884.692.000 đồng; ngày 17/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 268/QĐ-CUDVSN). Ngày 20/12/2026, chủ đầu tư phê duyệt kết quả chỉ định thầu thi công xây dựng (Quyết định số 276/QĐ-CUDVSN), nhà thầu là Công ty TNHH Xây dựng Thương mại Thái Kiến Nam, giá trị 4.246.710.000 đồng, thời gian thực hiện 120 ngày; chỉ định thầu giám sát thi công là Công ty TNHH Tư vấn Xây dựng TCON, giá trị 136.022.000 đồng (Quyết định số 277/QĐ-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã bàn giao mặt bằng ngày 23/12/2026. Khởi công ngày 23/12/2026, dự kiến hoàn thành ngày 22/4/2027 (Thông báo số 27/TB-CUDVSN); ngày 25/12/2026, chủ đầu tư chỉ định thầu bảo hiểm công trình (Quyết định số 286/QĐ-CUDVSN).'),
    ("1994", "Tăng Bạt Hổ", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu. Ngày 04/12/2026, chủ đầu tư trình thẩm định, phê duyệt dự án (Tờ trình số 125/TTr-CUDVSN); kết quả thẩm định tổng mức đầu tư 5.117.649.000 đồng (Công văn số 73/CV-CUDVSN). Ngày 10/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2248/QĐ-UBND, tổng mức đầu tư 5.117.649.000 đồng; ngày 16/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 263/QĐ-CUDVSN). Ngày 20/12/2026, chủ đầu tư phê duyệt kết quả chỉ định thầu thi công xây dựng (Quyết định số 280/QĐ-CUDVSN), nhà thầu là Công ty TNHH MTV Hoàng Hiếu, giá trị 4.471.995.000 đồng, thời gian thực hiện 120 ngày; chỉ định thầu giám sát thi công là Công ty TNHH tư vấn và đầu tư xây dựng 76, giá trị 140.155.000 đồng (Quyết định số 275/QĐ-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã bàn giao mặt bằng ngày 23/12/2026. Khởi công ngày 23/12/2026, dự kiến hoàn thành ngày 22/4/2027 (Thông báo số 25/TB-CUDVSN); ngày 25/12/2026, chủ đầu tư chỉ định thầu bảo hiểm công trình (Quyết định số 289/QĐ-CUDVSN). Ngày 25/12/2026, chủ đầu tư đề nghị Kho bạc Nhà nước trả lại hồ sơ thanh toán đã gửi để rà soát, hoàn thiện một số thông tin, số liệu chi tiết theo quyết định phê duyệt dự án (Công văn số 85/CV-CUDVSN).'),
    ("1994", "Phạm Văn Đồng", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu. Ngày 06/12/2026, chủ đầu tư trình thẩm định, phê duyệt dự án (Tờ trình số 143/TTr-CUDVSN); kết quả thẩm định tổng mức đầu tư 5.555.000.000 đồng (Công văn số 76/CV-CUDVSN). Ngày 10/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2251/QĐ-UBND, tổng mức đầu tư 5.555.000.000 đồng; ngày 17/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 267/QĐ-CUDVSN). Ngày 20/12/2026, chủ đầu tư phê duyệt kết quả chỉ định thầu thi công xây dựng (Quyết định số 279/QĐ-CUDVSN), nhà thầu là Công ty TNHH TMDV Nam Cát Tiên, giá trị 4.981.026.000 đồng, thời gian thực hiện 120 ngày; chỉ định thầu giám sát thi công là Công ty TNHH VN Hữu Tình, giá trị 156.108.000 đồng (Quyết định số 278/QĐ-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã bàn giao mặt bằng ngày 23/12/2026. Khởi công ngày 23/12/2026, dự kiến hoàn thành ngày 22/4/2027 (Thông báo số 26/TB-CUDVSN); ngày 25/12/2026, chủ đầu tư chỉ định thầu bảo hiểm công trình (Quyết định số 285/QĐ-CUDVSN).'),
    ("1994", "Hoàng Minh Giám", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Dự án đã được phê duyệt tại Quyết định số 2206/QĐ-UBND ngày 03/12/2026 của UBND phường, tổng mức đầu tư 1.800.000.000 đồng; ngày 06/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 246/QĐ-CUDVSN). Ngày 08/12/2026, chủ đầu tư phê duyệt kết quả chỉ định thầu thi công xây dựng (Quyết định số 253/QĐ-CUDVSN), nhà thầu là Công ty TNHH Đầu tư xây dựng Quốc Tân, giá trị 1.576.151.000 đồng, thời gian thực hiện hợp đồng 120 ngày; ngày 13/12/2026, chỉ định thầu giám sát thi công và bảo hiểm công trình (Quyết định số 258/QĐ-CUDVSN, 259/QĐ-CUDVSN). Khởi công ngày 16/12/2026, dự kiến hoàn thành ngày 15/4/2027 (Thông báo số 18/TB-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang thi công nền đường, rãnh thoát nước, đạt khoảng 5% khối lượng.'),
    ("1994", "Ama Khê", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Dự án đã được phê duyệt tại Quyết định số 2198/QĐ-UBND ngày 03/12/2026 của UBND phường, tổng mức đầu tư 5.600.000.000 đồng; ngày 06/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 245/QĐ-CUDVSN). Ngày 08/12/2026, chủ đầu tư phê duyệt kết quả chỉ định thầu thi công xây dựng (Quyết định số 252/QĐ-CUDVSN), nhà thầu là Công ty TNHH Đầu tư xây dựng Quốc Tân, giá trị 4.987.309.000 đồng, thời gian thực hiện hợp đồng 120 ngày; ngày 13/12/2026, chỉ định thầu giám sát thi công và bảo hiểm công trình (Quyết định số 256/QĐ-CUDVSN, 257/QĐ-CUDVSN). Khởi công ngày 16/12/2026, dự kiến hoàn thành ngày 15/4/2027 (Thông báo số 19/TB-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang thi công nền đường, rãnh thoát nước, đạt khoảng 5% khối lượng.'),
    ("1994", "hội nghị truyền hình", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Ngày 02/12/2026, Sở Khoa học và Công nghệ có ý kiến về dự án (Công văn số 6606/SKHCN-CĐS); ngày 06/12/2026, chủ đầu tư trình Hội đồng thẩm định dự án đầu tư chuyển đổi số phường thẩm định dự án (Tờ trình số 142/TTr-CUDVSN), tổng mức đầu tư 8.152.000.000 đồng. Ngày 10/12/2026, chủ đầu tư đề nghị điều chỉnh Quyết định số 1654/QĐ-UBND, giao lập Báo cáo nghiên cứu khả thi dự án mua sắm chuyển đổi số (Tờ trình số 153/TTr-CUDVSN). Ngày 10/12/2026, UBND phường điều chỉnh chủ trương đầu tư, xác định dự án là dự án mua sắm chuyển đổi số không có cấu phần xây dựng (Quyết định số 02246/UBND-KTHT), và phê duyệt dự án tại Quyết định số 2252/QĐ-UBND, tổng mức đầu tư 8.152.000.000 đồng. Ngày 16/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 260/QĐ-CUDVSN), chỉ định thầu tư vấn lập hồ sơ mời thầu, đánh giá hồ sơ dự thầu (Quyết định số 264/QĐ-CUDVSN) và thành lập tổ thẩm định (Quyết định số 266/QĐ-CUDVSN); ngày 17/12/2026, phê duyệt hồ sơ mời thầu gói thầu mua sắm, lắp đặt thiết bị (Quyết định số 270/QĐ-CUDVSN), giá gói thầu 7.298.728.000 đồng, hình thức đấu thầu rộng rãi qua mạng. Ngày 27/12/2026, chủ đầu tư phê duyệt kết quả lựa chọn nhà thầu gói thầu mua sắm, lắp đặt thiết bị (Quyết định số 290/QĐ-CUDVSN), nhà thầu trúng thầu là Công ty Cổ phần Tích hợp hệ thống Nam Trường Sơn, giá trúng thầu 7.043.160.300 đồng, thời gian thực hiện hợp đồng 120 ngày.'),
    ("1994", "phòng họp không giấy", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Ngày 26/10/2026 chủ đầu tư phê duyệt dự toán và kế hoạch lựa chọn nhà thầu; ngày 01/12/2026 phê duyệt điều chỉnh dự toán và kế hoạch lựa chọn nhà thầu các gói thầu tư vấn chuẩn bị dự án (Quyết định số 232/QĐ-CUDVSN), giá trị 84.130.000 đồng. Ngày 10/12/2026, chủ đầu tư trình thẩm định, phê duyệt dự án (Tờ trình số 152/TTr-CUDVSN). Ngày 10/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2254/QĐ-UBND, tổng mức đầu tư 1.720.000.000 đồng; ngày 16/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 261/QĐ-CUDVSN). Ngày 20/12/2026, chủ đầu tư phê duyệt kết quả chỉ định thầu gói cung cấp, lắp đặt thiết bị (Quyết định số 282/QĐ-CUDVSN), nhà thầu là Tập đoàn Bưu chính Viễn thông Việt Nam (đơn vị giao dịch là Viễn thông Đắk Lắk), giá trị 1.616.042.000 đồng, thời gian thực hiện 150 ngày; chỉ định thầu tư vấn giám sát là Công ty TNHH DV Công nghệ số DTS, giá trị 12.960.000 đồng (Quyết định số 271/QĐ-CUDVSN). Từ ngày 21/12/2026, nhà thầu triển khai cung cấp, lắp đặt thiết bị tại phòng họp Đảng ủy phường và phòng họp UBND phường (Thông báo số 28/TB-CUDVSN ngày 27/12/2026). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang thi công lắp đặt, mốc dự kiến ngày 26/12/2026.'),
    ("1994", "Rạp chiếu bóng", 'UBND phường giao chi tiết kế hoạch vốn chuẩn bị đầu tư tại Quyết định số 1994/QĐ-UBND ngày 03/11/2026. Ngày 11/11/2026 chủ đầu tư phê duyệt kết quả chỉ định thầu gói thầu thẩm tra thiết kế bản vẽ thi công, dự toán; ngày 23/11/2026 trình thẩm định, phê duyệt Báo cáo kinh tế - kỹ thuật (Tờ trình số 117/TTr-CUDVSN). Ngày 04/12/2026, Phòng Kinh tế, Hạ tầng và Đô thị thông báo kết quả thẩm định Báo cáo kinh tế - kỹ thuật (Công văn số 268/CV-KTHT&ĐT), tổng mức đầu tư 1.000.000.000 đồng. Ngày 04/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2217/QĐ-UBND, tổng mức đầu tư 1.000.000.000 đồng; ngày 16/12/2026, chủ đầu tư phê duyệt kế hoạch lựa chọn nhà thầu (Quyết định số 262/QĐ-CUDVSN). Ngày 20/12/2026, chủ đầu tư phê duyệt kết quả chỉ định thầu thi công xây dựng (Quyết định số 272/QĐ-CUDVSN), nhà thầu là Công ty TNHH Đầu tư XD TM DV Hiệp Lực, giá trị 865.905.000 đồng, thời gian thực hiện 90 ngày; chỉ định thầu giám sát thi công là Công ty TNHH VN Hữu Tình, giá trị 28.135.000 đồng (Quyết định số 274/QĐ-CUDVSN). Khởi công ngày 21/12/2026, dự kiến hoàn thành ngày 20/3/2027 (Thông báo số 23/TB-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang triển khai thi công, đạt khoảng 10% khối lượng.'),
    ("2347", "Kom Leo", HD_2347 + 'Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã hoàn thiện thảm bê tông nhựa, đang hoàn thiện lề đường, đạt khoảng 99% khối lượng. Dự kiến phê duyệt quyết toán ngày 12/01/2027.'),
    ("2347", "TDP 10B", HD_2347 + 'Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã hoàn thiện thảm bê tông nhựa, đang hoàn thiện lề đường, đạt khoảng 99% khối lượng. Dự kiến phê duyệt quyết toán ngày 10/01/2027.'),
    ("2347", "Đam San", HD_2347 + 'Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã hoàn thành thảm bê tông nhựa, đang hoàn thiện bó vỉa, đạt khoảng 99% khối lượng. Dự kiến phê duyệt quyết toán ngày 31/12/2026.'),
    ("2347", "TDP 2B", HD_2347 + 'Ngày 03/12/2026, chủ đầu tư họp kiểm điểm nguyên nhân chậm tiến độ của nhà thầu thi công và trách nhiệm các đơn vị tư vấn (Giấy mời số 15/GM-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đang thảm bê tông nhựa, đạt khoảng 75% khối lượng. Dự kiến phê duyệt quyết toán ngày 12/01/2027.'),
    ("2347", "TDP 5B", HD_2347 + 'Ngày 04/12/2026 thanh toán khối lượng hoàn thành lần 1 của hợp đồng thi công; ngày 09/12/2026, chủ đầu tư đề nghị nhà thầu nộp trả 1.000.000.000 đồng chi phí xây lắp đã thanh toán trước ngày 15/12/2026 để bảo đảm thu hồi hết tạm ứng theo quy định (Công văn số 78/CV-CUDVSN). Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã hoàn thiện thảm bê tông nhựa, đang hoàn thiện mương thoát nước và lề đường, đạt khoảng 95% khối lượng. Dự kiến phê duyệt quyết toán ngày 05/01/2027.'),
    ("2347", "TDP 9B", HD_2347 + 'Theo báo cáo của chủ đầu tư ngày 24/12/2026, đã hoàn thiện thảm bê tông nhựa, đang hoàn thiện lề đường, đạt khoảng 99% khối lượng. Dự kiến phê duyệt quyết toán ngày 10/01/2027.'),
    ("", "C5-C6-C7", 'Ngày 02/12/2026, UBND phường giao Trung tâm Cung ứng dịch vụ sự nghiệp công phường Tân Lập làm chủ đầu tư dự án (Quyết định số 2172/QĐ-UBND). Ngày 15/12/2026, chủ đầu tư trình thẩm định điều chỉnh chủ trương đầu tư (Tờ trình số 160/TTr-CUDVSN, Báo cáo số 120/BC-CUDVSN): giữ nguyên tổng mức đầu tư 63.357.000.000 đồng; giảm chi phí bồi thường, hỗ trợ và tái định cư từ 18.000.000.000 đồng xuống 13.000.000.000 đồng để bù phần chi phí xây dựng, thiết bị, tư vấn, chi phí khác và dự phòng tăng thêm; điều chỉnh thời gian thực hiện thành từ năm 2026 đến năm 2028. Ngày 17/12/2026, chủ đầu tư chỉ định thầu thẩm tra Báo cáo nghiên cứu khả thi (Quyết định số 269/QĐ-CUDVSN); ngày 18/12/2026, trình thẩm định Báo cáo nghiên cứu khả thi (Tờ trình số 165/TTr-CUDVSN), kết quả thẩm định tổng mức đầu tư 63.357.000.000 đồng (Công văn số 81/CV-CUDVSN). Ngày 24/12/2026, UBND phường phê duyệt dự án tại Quyết định số 2376/QĐ-UBND, tổng mức đầu tư 63.357.000.000 đồng (chi phí bồi thường, hỗ trợ và tái định cư 18.000.000.000 đồng; xây dựng 36.261.983.000 đồng; thiết bị 307.479.000 đồng; quản lý dự án 780.592.000 đồng; tư vấn đầu tư xây dựng 2.843.418.000 đồng; chi phí khác 979.849.000 đồng; dự phòng 4.183.679.000 đồng), thời gian thực hiện từ năm 2026 đến năm 2028.'),
]

# Kế hoạch giải ngân do chủ đầu tư báo cáo, theo nguồn: (mốc, tỷ lệ) và ghi chú
KH_GN = {
    "2347": ([(dt.date(2026, 11, 30), 0.60), (dt.date(2026, 12, 20), 0.98)],
             "Kế hoạch giải ngân của chủ đầu tư (vạch chấm trên thanh): đạt ít nhất 60% đến ngày 30/11/2026 và 98% trước ngày 20/12/2026; "
             "phần còn lại chủ yếu là chi phí dự phòng chưa phát sinh khối lượng. Theo hợp đồng thi công, 06 dự án hoàn thành toàn bộ khối lượng trước ngày 23/12/2026; "
             "theo báo cáo của chủ đầu tư ngày 24/12/2026, 05 dự án đạt khoảng 95% đến 99% khối lượng, riêng dự án Cải tạo, sửa chữa Đường TDP 2B đạt khoảng 75%."),
}
DONE = "Đã quyết toán"
MOVED = "Đã điều chuyển vốn"  # kế hoạch vốn năm 2026 đã điều chuyển hết sang dự án khác: không đánh giá tiến độ
NEW = "Mới giao chi tiết"

# Quyết định của UBND phường giao chi tiết kế hoạch vốn (một phần) cho dự án.
# (khóa nguồn vốn, cụm tên dự án, số vốn giao chi tiết, căn cứ, ngày giao, tên dự án theo quyết định)
QD02347 = "Quyết định số 02347/QĐ-UBND ngày 14/12/2026 của UBND phường"
QD1994 = ("Quyết định số 1994/QĐ-UBND ngày 03/11/2026 của UBND phường (đợt 1, chuẩn bị đầu tư)", dt.date(2026, 11, 3))
GIAO_CT = [
    ("27/NQ", "Nguyễn Văn Cừ", 4_000e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2334/QĐ-UBND ngày 11/12/2026 (đợt 07, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Trường TH - THCS Nguyễn Văn Cừ"),
    ("27/NQ", "Hoàng Minh Giám", 600e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2218/QĐ-UBND ngày 04/12/2026 (đợt 06, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Đầu tư xây dựng đường Hoàng Minh Giám (đoạn khu dân cư TDP 4 đến đường Trương Quang Tuân)"),
    ("27/NQ", "Hùng Vương", 1_000e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2218/QĐ-UBND ngày 04/12/2026 (đợt 06, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Cải tạo các đường hẻm Hùng Vương – Ama Khê"),
    ("31/NQ", "Hùng Vương", 1_500e6, "Quyết định số 2218/QĐ-UBND ngày 04/12/2026 của UBND phường (đợt 06, phần vốn bổ sung theo Nghị quyết số 31/NQ-HĐND)", dt.date(2026, 12, 4), "Cải tạo các đường hẻm Hùng Vương – Ama Khê"),
    ("27/NQ", "Phạm Văn Đồng", 2_500e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2334/QĐ-UBND ngày 11/12/2026 (đợt 07, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Cải tạo 02 trục đường hẻm Phạm Văn Đồng"),
    ("27/NQ", "Má Hai", 1_300e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2334/QĐ-UBND ngày 11/12/2026 (đợt 07, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Cải tạo đường Má Hai"),
    ("27/NQ", "Nguyễn Đình Thi", 2_000e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2334/QĐ-UBND ngày 11/12/2026 (đợt 07, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Cải tạo đường Nguyễn Đình Thi"),
    ("27/NQ", "Tăng Bạt Hổ", 2_100e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2334/QĐ-UBND ngày 11/12/2026 (đợt 07, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Cải tạo đường Tăng Bạt Hổ"),
    ("27/NQ", "phòng họp không giấy", 1_500e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2334/QĐ-UBND ngày 11/12/2026 (đợt 07, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Đầu tư nâng cấp phòng họp không giấy tại phường Tân Lập"),
    ("27/NQ", "hội nghị truyền hình", 2_500e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2334/QĐ-UBND ngày 11/12/2026 (đợt 07, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Hệ thống hội nghị truyền hình trực tuyến và các hoạt động chuyển đổi số trên địa bàn phường Tân Lập"),
    ("27/NQ", "Rạp chiếu bóng", 900e6, "Quyết định số 1994/QĐ-UBND ngày 03/11/2026 (đợt 1, chuẩn bị đầu tư) và số 2334/QĐ-UBND ngày 11/12/2026 (đợt 07, thực hiện dự án) của UBND phường", dt.date(2026, 11, 3), "Phá dỡ, hoàn trả mặt bằng Rạp chiếu bóng 10-3"),
    ("31/NQ", "C5-C6-C7", 618e6, "Quyết định số 2334/QĐ-UBND ngày 11/12/2026 của UBND phường (đợt 07, chuẩn bị đầu tư)", dt.date(2026, 12, 11), None),
    ("CĐS", "trang thiết bị công nghệ thông tin", 1_528e6, "Quyết định số 2021/QĐ-UBND ngày 05/11/2026 (đợt 01, chuẩn bị đầu tư) và số 2356/QĐ-UBND ngày 15/12/2026 (đợt 02, thực hiện dự án, 1.475.000.000 đồng) của UBND phường", dt.date(2026, 11, 5), None),
    ("CĐS", "Trung tâm Phục vụ hành chính công", 2_758e6, "Quyết định số 2057/QĐ-UBND ngày 11/11/2026 (đợt 01, chuẩn bị đầu tư, điều chỉnh thành 115.273.000 đồng) và số 2355/QĐ-UBND ngày 15/12/2026 (đợt 02, thực hiện dự án, 2.642.727.000 đồng) của UBND phường", dt.date(2026, 11, 11), None),
]

# Sơ đồ tuyến (từ bản vẽ vị trí các tuyến của chủ đầu tư, đơn vị mét) và trạng thái thi công từng trục
SO_DO_TUYEN = {
    "TDP 5B": {"vb": "680 0 810 1030", "paths": {
        "1": "M1340 339 1328 341 1320 306M1050 86 1059 83M1148 311 1128 317M1014 94 1092 72M1051 218 1090 207M1055 85 1101 242M1132 349 1143 384 1328 341M1108 251 1118 248M1071 142 1073 142M1233 364 1233 363M1320 341 1321 345M1108 270 1078 278",
        "2": "M1257 88 1116 125 1131 176 1273 142M1285 140 1273 142 1247 54M1116 125 1108 95M1249 89 1249 90M1265 143 1266 144",
        "3": "M1320 306 1309 257M1312 270 1148 311M1128 317 1123 318M1116 294 1132 349M1126 334 1128 334M1123 312 1121 313M1195 297 1196 299",
        "4": "M866 138 856 140M860 139 918 322 948 441M940 472 956 470M903 326 949 314M848 141 895 128M882 264 932 251M878 197 879 196M925 349 926 349M946 469 961 468M985 466 925 473",
        "5": "M927 121 1014 431M949 314 1014 296M895 128 965 108M932 251 1002 232M930 125 928 125M1009 459 1015 458M1020 457 1026 456M1048 456 990 465",
        "6": "M1014 431 1020 458M948 441 956 470M1014 296 1043 288M747 975 755 1011M840 660 778 673M1101 242 1116 294M1103 252 1108 251M764 1009 741 1014M952 460 953 460M1015 458 1020 457M1078 278 1043 288 1075 410 1077 453 1048 456M990 465 985 466M925 473 774 489 802 634M807 661 809 672M814 698 871 989 570 1045 551 1066 525 1124 453 1235 299 1310 223 1343 90 1389 18 1405",
        "7": "M686 677 697 731M1463 533 840 660M778 673 689 691M1461 522 1465 542M802 634 807 661M809 672 814 698"
    }, "lab": {"1": (1065, 34), "2": (1280, 34), "3": (1232, 248), "4": (828, 110), "5": (945, 40), "6": (905, 850), "7": (1440, 492)}},
}
SO_DO_TUYEN["TDP 10B"] = {"vb": "0 0 3205 2512", "r": 95, "fs": 105, "paths": {
        "1": "M172 2340 330 2232 291 2183 542 2013 583 2055 1091 1702 1092 1332 1311 1265 1584 1068 1556 984 1561 925 1537 822 1538 732 1521 507 1545 497 1549 488 1562 420 1703 409 1746 373 1778 361 1920 339 2212 281 3033 172",
        "2": "M430 1795 351 1651 414 1621 393 1556 677 1443 839 1362 1088 1327",
        "3": "M684 1440 688 1618"
    }, "lab": {"1": (1450, 690), "2": (250, 1440), "3": (845, 1560)}}
# Đường giao thông buôn Kom Leo (15 trục) và TDP 9B (02 trục): theo tệp KMZ vị trí các trục của chủ đầu tư
SO_DO_TUYEN["Kom Leo"] = {"vb": "0 0 1061 1457", "r": 30, "fs": 34, "ten_nhom": "15 trục", "paths": {
        "all": "M956 390 744 389M952 689 738 683M959 247 956 390M956 390 954 538M954 538 952 689M952 689 949 845M949 845 948 955M948 955 947 1019M728 1163 729 1062M729 1062 734 835M734 835 738 683M738 683 741 535M510 1169 512 1005M512 1005 515 829M515 829 518 676M185 816 199 920M199 920 207 993M281 1176 312 1175M312 1175 510 1169M510 1169 728 1163M212 1053 212 1053 213 1060 213 1066 214 1072 215 1078 216 1084 216 1084 216 1084M207 993 212 1053M233 1171 233 1171 234 1174 235 1175 237 1177 239 1178 241 1178 241 1178 241 1178M216 1084 233 1171M241 1178 281 1176M734 835 612 832M612 832 515 829M515 829 371 823M371 823 310 821M310 821 185 816M166 815 166 815 163 815 160 815 157 815 154 815 151 815 151 815 151 815M185 816 166 815M151 815 141 816M310 821 311 669M311 669 314 526M314 526 196 520M196 520 67 520M67 520 81 663M175 769 175 769 175 765 173 761 171 757 169 754 167 750 167 750 167 750M182 816 175 769M154 736 154 736 154 736 152 733 150 731 149 728 148 725 147 722 147 722M167 750 154 736M147 722 141 664M593 98 750 101 877 103M325 1341 509 1342 693 1346 723 1346M510 1169 512 1005 515 829 518 676M309 821 311 669 314 526M534 243 614 245 747 246 830 246 959 247M738 683 713 681M954 538 950 538 949 538 933 538 914 537 899 537 878 537 859 537 854 536 843 536 823 536 802 536 789 536 770 535 754 535 754 535 746 535 741 535M67 520 67 523 68 537 70 554 72 575 74 592 76 610 77 619 78 630 80 648 81 658 81 661 81 663M734 835 729 834 715 834 697 834 680 833 662 833 644 832 634 832 627 832 612 832 608 832 589 831 568 830 546 830 534 829 528 829 515 829 499 828 478 827 456 826 434 825 430 825 412 824 407 824 388 823 371 823 366 823 344 822 334 822 330 821 309 821 293 820 273 819 250 819 234 818 226 818 206 817 194 816 185 816 172 815 166 815 159 815 156 815 151 815 141 816M185 816 185 818 185 819 185 820 188 838 190 856 192 872 195 888 197 904 198 915 199 920 201 938 202 945 205 972 207 991 207 993 208 1008 209 1014 210 1026 211 1040 212 1047 212 1053 214 1068 214 1069 216 1082 216 1084 219 1097 222 1112 222 1113 225 1132 229 1152 233 1171 236 1176 241 1178 253 1177 270 1176 273 1176 281 1176 293 1175 312 1175 329 1174 347 1174 366 1173 370 1173 387 1173 409 1172 429 1172 448 1171 467 1171 470 1170 487 1170 510 1169 527 1169 548 1168 566 1168 570 1168 586 1167 608 1167 627 1166 645 1166 662 1165 670 1165 680 1165 698 1164 718 1164 728 1163"
    }, "lab": {"6": (750, 40), "11": (445, 1417), "5": (817, 214), "7": (892, 355), "8": (876, 505), "4": (1021, 455), "9": (886, 657), "1": (641, 1124), "3": (459, 783), "2": (794, 910), "10": (590, 924), "12": (376, 688), "13": (224, 486), "15": (91, 696), "14": (40, 546)}}
SO_DO_TUYEN["TDP 9B"] = {"vb": "0 0 1823 807", "r": 52, "fs": 58, "paths": {
        "1": "M60 747 95 738M95 738 97 738 98 738 99 737 100 737 102 737 103 736 104 736 106 736 107 735 108 735 109 735 111 734 112 734 113 733 115 733 116 733 117 732 118 732 120 732 121 731 122 731 123 731 125 730 126 730 127 729 128 729 130 729 131 728 132 728 134 727 135 727 136 727 137 726 139 726 140 725 141 725 142 725 144 724 145 724 146 723 147 723 149 723 150 722 151 722 152 721 154 721 155 720 156 720M156 720 208 702M208 702 284 671M284 671 285 671 286 671 287 671 287 670 288 670 289 670 290 669 290 669 291 669 292 668 293 668 293 668 294 667 295 667 296 667 296 666 297 666 298 666 299 665 299 665 300 665 301 664 302 664 302 663 303 663 304 663 305 662 305 662 306 662 307 661 307 661 308 660 309 660 310 660 310 659 311 659 312 658 313 658 313 658 314 657 315 657 315 656 316 656 317 656 318 655 318 655 319 654 320 654M320 654 396 608M396 608 513 531M513 531 577 493M616 472 615 473 614 473 613 474 613 474 612 474 611 475 610 475 609 476 609 476 608 476 607 477 606 477 605 478 604 478 604 478 603 479 602 479 601 480 600 480 600 480 599 481 598 481 597 482 596 482 596 483 595 483 594 483 593 484 592 484 592 485 591 485 590 486 589 486 588 486 588 487 587 487 586 488 585 488 584 489 584 489 583 490 582 490 581 490 580 491 580 491 579 492 578 492 577 493M616 472 635 464M635 464 724 420M770 400 769 401 768 401 767 401 766 402 765 402 764 403 763 403 762 403 761 404 760 404 759 404 759 405 758 405 757 406 756 406 755 406 754 407 753 407 752 408 751 408 750 408 749 409 748 409 747 410 746 410 745 411 744 411 743 411 742 412 741 412 740 413 739 413 739 414 738 414 737 414 736 415 735 415 734 416 733 416 732 417 731 417 730 417 729 418 728 418 727 419 726 419 725 420 724 420M770 400 830 377M830 377 1154 256M1154 256 1270 216M1270 216 1540 125M1540 125 1763 60",
        "2": "M166 433 129 345 129 345 129 345 129 345 129 344 129 344 129 344 129 344 129 344 129 344 129 344 129 343 129 343 129 343 129 343 129 343 129 343 129 343 129 342 129 342 129 342 129 342 129 342 129 342 129 341 129 341 129 341 129 341 129 341 129 341 129 341 129 341 129 340 129 340 130 340 130 340 130 340 130 340 130 340 130 340 130 339 130 339 130 339 131 339 131 339 131 339 131 339 131 339 131 339 131 339 216 292 244 277 330 230 378 204 420 183 427 180 427 179"
    }, "lab": {"1": (60, 747), "2": (166, 433)}}
# Đường Đam San là một tuyến gần thẳng: thể hiện dạng dải theo lý trình (km0+000 đến km1+054 theo bản vẽ)
SO_DO_TUYEN["Đam San"] = {"kind": "strip", "dai": 1054, "ten": "Tuyến đường Đam San"}
TT_TRUC = {"tham": "Đã triển khai thảm bê tông nhựa", "cb": "Đang vệ sinh mặt đường, chuẩn bị thảm", "chua": "Chưa có báo cáo",
           "pv": "Phạm vi thi công; chưa có báo cáo tiến độ chi tiết"}
TRUC_TT = {
    "TDP 5B": ({k: "tham" for k in "1234567"},
               "Theo báo cáo của chủ đầu tư ngày 24/12/2026. Sơ đồ thể hiện một phần trục 6, đoạn còn lại tiếp tục về hướng Tây Nam."),
    "TDP 10B": ({"1": "tham", "2": "tham", "3": "tham"}, "Theo báo cáo ngày 24/12/2026 và bản vẽ vị trí các trục của chủ đầu tư."),
    "Đam San": ({"tuyen": "tham"}, "Theo báo cáo ngày 24/12/2026 và bản vẽ vị trí tuyến của chủ đầu tư; lý trình từ Km0+000 đến Km1+054."),
    "Kom Leo": ({"all": "tham"}, "Theo báo cáo ngày 24/12/2026 và bản vẽ tổng thể 15 trục của chủ đầu tư."),
    "TDP 9B": ({"1": "tham", "2": "tham"}, "Theo báo cáo ngày 24/12/2026 và bản vẽ vị trí trục 1, trục 2 của chủ đầu tư."),
}
RANK = {"chua": 0, "pv": 1, "cb": 2, "tham": 3}



def slug(name):
    """Đường dẫn ổn định cho thẻ dự án (không dấu, nối bằng gạch), để gửi link riêng từng dự án."""
    s = unicodedata.normalize("NFD", pkey(name).replace("đ", "d"))
    s = re.sub(r"[^a-z0-9]+", "-", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip("-")
    return s if len(s) <= 64 else s[:64].rsplit("-", 1)[0]


def pkey(name):
    n = unicodedata.normalize("NFC", name).lower().replace("–", "-").replace("—", "-")
    return re.sub(r"^dự án:?\s+", "", " ".join(n.split()))


# Tổng mức đầu tư, chủ đầu tư: tra cứu quyết định phê duyệt dự án (pd), chủ trương đầu tư (ct)
# hoặc phê duyệt quyết toán (qt) trên hệ thống iOffice; khóa là cụm từ trong tên dự án (chữ thường).
CDT_TT = "Trung tâm Cung ứng dịch vụ sự nghiệp công phường Tân Lập"
CDT_VH = "Phòng Văn hóa - Xã hội phường Tân Lập"
CDT_NGAN = {CDT_TT: "Trung tâm CƯDVSNC", CDT_VH: "Phòng VH-XH"}
CDT_MA = {CDT_TT: "tt", CDT_VH: "vh"}
THONG_TIN_DA = [
    ("cao đạt", 28_849_181_000, CDT_TT, "pd", "Quyết định số 1648/QĐ-UBND ngày 29/9/2026 của UBND phường phê duyệt điều chỉnh tổng mức đầu tư; Trung tâm là đại diện chủ đầu tư"),
    ("mầm non tân hòa", 3_417_352_000, CDT_TT, "qt", "Giá trị quyết toán theo Quyết định số 1348/QĐ-UBND ngày 07/8/2026 của UBND phường"),
    ("kom leo", 20_000_000_000, CDT_TT, "pd", "Quyết định số 1729/QĐ-UBND ngày 09/10/2026 của UBND phường phê duyệt dự án"),
    ("tdp 10b", 16_000_000_000, CDT_TT, "pd", "Quyết định số 1727/QĐ-UBND ngày 09/10/2026 của UBND phường phê duyệt dự án"),
    ("đam san", 16_000_000_000, CDT_TT, "pd", "Quyết định số 1730/QĐ-UBND ngày 09/10/2026 của UBND phường phê duyệt dự án"),
    ("tdp 2b", 13_500_000_000, CDT_TT, "pd", "Quyết định số 1728/QĐ-UBND ngày 09/10/2026 của UBND phường phê duyệt dự án"),
    ("tdp 5b", 12_000_000_000, CDT_TT, "pd", "Quyết định số 1726/QĐ-UBND ngày 09/10/2026 của UBND phường phê duyệt dự án"),
    ("tdp 9b", 7_500_000_000, CDT_TT, "pd", "Quyết định số 1725/QĐ-UBND ngày 09/10/2026 của UBND phường phê duyệt dự án"),
    ("trang thiết bị công nghệ thông tin", 1_528_000_000, CDT_VH, "pd", "Quyết định số 2227/QĐ-UBND ngày 07/12/2026 của UBND phường phê duyệt dự án"),
    ("hạ tầng chuyển đổi số tại trung tâm phục vụ", 2_758_000_000, CDT_VH, "pd", "Quyết định số 2226/QĐ-UBND ngày 07/12/2026 của UBND phường phê duyệt dự án"),
    ("kõ mliâo", 3_200_000_000, CDT_VH, "pd", "Quyết định số 2142/QĐ-UBND ngày 30/11/2026 của UBND phường phê duyệt dự án"),
    ("cuôr kap", 1_730_000_000, CDT_VH, "pd", "Quyết định số 2143/QĐ-UBND ngày 30/11/2026 của UBND phường phê duyệt dự án"),
    ("th - thcs nguyễn văn cừ", 55_955_000_000, CDT_TT, "pd", "Quyết định số 2253/QĐ-UBND ngày 10/12/2026 của UBND phường phê duyệt dự án"),
    ("tiểu học nguyễn du", 17_400_000_000, CDT_TT, "pd", "Quyết định số 1449/QĐ-UBND ngày 26/8/2026 của UBND phường phê duyệt dự án"),
    ("thcs nguyễn văn cừ", 20_000_000_000, CDT_TT, "pd", "Quyết định số 1450/QĐ-UBND ngày 26/8/2026 của UBND phường phê duyệt dự án"),
    ("d8 và n14", 48_213_000_000, CDT_TT, "pd", "Quyết định số 2037/QĐ-UBND ngày 06/11/2026 của UBND phường phê duyệt dự án"),
    ("trạm y tế", 2_300_000_000, CDT_TT, "pd", "Quyết định số 1448/QĐ-UBND ngày 26/8/2026 của UBND phường phê duyệt dự án"),
    ("hội trường, nhà làm việc đảng ủy", 2_300_000_000, CDT_TT, "pd", "Quyết định số 1445/QĐ-UBND ngày 25/8/2026 của UBND phường phê duyệt dự án"),
    ("hạ tầng kỹ thuật trên địa bàn", 19_911_000_000, CDT_TT, "pd", "Quyết định số 1731/QĐ-UBND ngày 09/10/2026 của UBND phường phê duyệt dự án"),
    ("ama khê", 5_600_000_000, CDT_TT, "pd", "Quyết định số 2198/QĐ-UBND ngày 03/12/2026 của UBND phường phê duyệt dự án"),
    ("nguyễn đình thi", 4_884_692_000, CDT_TT, "pd", "Quyết định số 2249/QĐ-UBND ngày 10/12/2026 của UBND phường phê duyệt dự án"),
    ("má hai", 3_268_492_000, CDT_TT, "pd", "Quyết định số 2250/QĐ-UBND ngày 10/12/2026 của UBND phường phê duyệt dự án"),
    ("tăng bạt hổ", 5_117_649_000, CDT_TT, "pd", "Quyết định số 2248/QĐ-UBND ngày 10/12/2026 của UBND phường phê duyệt dự án"),
    ("phạm văn đồng", 5_555_000_000, CDT_TT, "pd", "Quyết định số 2251/QĐ-UBND ngày 10/12/2026 của UBND phường phê duyệt dự án"),
    ("hoàng minh giám", 1_800_000_000, CDT_TT, "pd", "Quyết định số 2206/QĐ-UBND ngày 03/12/2026 của UBND phường phê duyệt dự án"),
    ("hội nghị truyền hình", 8_152_000_000, CDT_TT, "pd", "Quyết định số 2252/QĐ-UBND ngày 10/12/2026 của UBND phường phê duyệt dự án"),
    ("phòng họp không giấy", 1_720_000_000, CDT_TT, "pd", "Quyết định số 2254/QĐ-UBND ngày 10/12/2026 của UBND phường phê duyệt dự án"),
    ("rạp chiếu bóng", 1_000_000_000, CDT_TT, "pd", "Quyết định số 2217/QĐ-UBND ngày 04/12/2026 của UBND phường phê duyệt dự án"),
    ("c5-c6-c7", 63_357_000_000, CDT_TT, "pd", "Quyết định số 2376/QĐ-UBND ngày 24/12/2026 của UBND phường phê duyệt dự án"),
]
LOAI_TM = {"pd": "Tổng mức đầu tư", "ct": "Tổng mức đầu tư (theo chủ trương)", "qt": "Giá trị quyết toán"}
DAU_TM = {"pd": "", "ct": "*", "qt": "**"}


def thong_tin(du_an):
    k = pkey(du_an).replace(" – ", " - ")
    for key, tm, cdt, loai, cc in THONG_TIN_DA:
        if key in k:
            return {"tm": tm, "cdt": cdt, "loai": loai, "cc": cc}
    return None


def gom_the(projects, gmap, today):
    """Gom các dự án vốn HĐND phường giao (khối B) trùng tên ở nhiều nghị quyết, quyết định vào 01 thẻ."""
    cards, byk = [], {}
    for p in projects:
        if p["khoi"] == "B" and pkey(p["du_an"]) in byk:
            byk[pkey(p["du_an"])]["parts"].append(p)
            continue
        c = dict(p, parts=[p])
        if p["khoi"] == "B":
            byk[pkey(p["du_an"])] = c
        cards.append(c)
    for c in cards:
        ps = c["parts"]
        c["nhoms"] = [q["nhom"] for q in ps]
        if len(ps) == 1:
            continue
        for k in ("kh", "gn", "du", "chua", "kh_gct"):
            c[k] = sum(q.get(k, 0.0) for q in ps)
        c["tl"] = c["gn"] / c["kh"] if c["kh"] else 0
        c["chua_giao"] = all(q["chua_giao"] for q in ps)
        notes = []
        for q in ps:
            if q.get("note") and q["note"] not in notes:
                notes.append(q["note"])
        c["note"] = " ".join(notes)
        if any(not q["chua_giao"] for q in ps[1:]) and not c.get("done"):
            base = c["kh"] - c["chua"] - c["du"]
            c["xl"] = status(c["gn"] / base if base > 0 else 1, "B", c["giao"], c["due"], today, c["chua_giao"])
    return cards


def so_do_strip(sd, st):
    dai, x0, w = sd["dai"], 60, 980
    sx = lambda m: x0 + w * m / dai
    ticks = "".join(f'<line x1="{sx(m):.0f}" y1="58" x2="{sx(m):.0f}" y2="92" class="m-tick"/><text x="{sx(m):.0f}" y="116" class="m-km">H{m // 100}</text>'
                    for m in range(100, dai, 100))
    return (f'<svg class="tmap tstrip" viewBox="0 0 1100 150" role="img" aria-label="Sơ đồ lý trình {e(sd["ten"])}">'
            f'<line x1="{x0}" y1="56" x2="{x0 + w}" y2="56" class="m-vs"/><line x1="{x0}" y1="94" x2="{x0 + w}" y2="94" class="m-vs"/>'
            f'<path class="m-{st}" d="M{x0} 75H{x0 + w}"/>{ticks}'
            f'<text x="{x0}" y="36" class="m-end" text-anchor="start">Km0+000</text><text x="{x0 + w}" y="36" class="m-end" text-anchor="end">Km1+054</text></svg>')


def so_do(du_an):
    for key, sd in SO_DO_TUYEN.items():
        if key.lower() not in du_an.lower():
            continue
        tt, nguon = TRUC_TT.get(key, ({}, ""))
        if sd.get("kind") == "strip":
            st = tt.get("tuyen", "chua")
            svg = so_do_strip(sd, st)
            lg = f'<li><i class="m-{st}"></i>{e(sd["ten"])}: {TT_TRUC[st]}</li>'
        else:
            r, fs = sd.get("r", 34), sd.get("fs", 38)
            order = sorted(sd["paths"], key=lambda k: RANK.get(tt.get(k, "chua"), 0))
            g = "".join(f'<path class="m-{tt.get(k, "chua")}" d="{sd["paths"][k]}"/>' for k in order)
            g += "".join(f'<g class="m-lab"><circle cx="{x}" cy="{y}" r="{r}" style="stroke-width:{r / 8:.0f}"/><text x="{x}" y="{y + fs * 0.36:.0f}" style="font-size:{fs}px">{k}</text></g>'
                         for k, (x, y) in sd["lab"].items())
            svg = f'<svg class="tmap" viewBox="{sd["vb"]}" role="img" aria-label="Sơ đồ các trục của dự án">{g}</svg>'
            groups = {}
            for k in sorted(sd["paths"]):
                groups.setdefault(tt.get(k, "chua"), []).append(k)
            lg = "".join(f'<li><i class="m-{st}"></i>Trục {", ".join(ks)}: {TT_TRUC[st]}</li>' for st in ("tham", "cb", "pv", "chua") if (ks := groups.get(st)))
            if sd.get("ten_nhom"):
                st = tt.get("all", "chua")
                lg = f'<li><i class="m-{st}"></i>{e(sd["ten_nhom"])}: {TT_TRUC[st]}</li>'
        return (f'<div class="wide"><dt>Sơ đồ tuyến</dt><dd>{svg}'
                f'<ul class="map-lg">{lg}</ul><small class="map-src">{e(nguon)}</small></dd></div>')
    return ""


def date_in(text):
    m = re.search(r"ngày\s+(\d{1,2})/(\d{1,2})/(\d{4})", text or "")
    return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def own_progress(today, giao, due):
    """Tiến độ thời gian riêng của một nguồn: từ ngày giao vốn đến hạn giải ngân."""
    if due <= giao:
        return 1.0
    return max(0.0, min(1.0, (today - giao).days / (due - giao).days))


def can_dat(gs, d):
    """Số vốn cần đạt đến ngày d nếu mỗi nguồn giải ngân đều từ ngày giao vốn đến hạn giải ngân
    (không tính phần chờ UBND giao chi tiết và vốn dư đề nghị giảm)."""
    return sum(max(g["kh"] - (g.get("chua") or 0) - (g.get("du") or 0), 0) * own_progress(d, g["giao"], g["due"])
               for g in gs)


def status(tl, khoi, giao, due, today, chua_giao, done=False):
    if done:
        return DONE
    if chua_giao:
        return "Chờ UBND giao chi tiết"
    if tl >= 0.9995:
        return "Đạt tiến độ"
    if (today - giao).days < URGENT_DAYS:
        return "Cấp bách" if khoi == "A" else NEW
    return "Đạt tiến độ" if tl >= own_progress(today, giao, due) else "Chậm tiến độ"


# Kế hoạch vốn năm 2026 của 02 dự án nhà văn hóa cộng đồng theo Biểu 02 kèm theo Nghị quyết số 31/NQ-HĐND
# ngày 10/11/2026 của HĐND phường (bảng theo dõi ghi tổng mức đầu tư ở cột số vốn giao). Tên dự án theo Nghị quyết.
NQ31_MTQG = [
    (("mliâo", "mlâo"), "Cải tạo, sửa chữa Nhà văn hóa cộng đồng buôn Kõ Mliâo", 1_127e6,
     "Quyết định số 1999/QĐ-UBND ngày 04/11/2026"),
    (("cuôr",), "Cải tạo, sửa chữa Nhà văn hóa cộng đồng buôn Cuôr Kap", 672e6,
     "Quyết định số 2000/QĐ-UBND ngày 04/11/2026"),
]


# Biểu 02 kèm theo Nghị quyết số 31/NQ-HĐND: phần vốn ngân sách phường (tiền sử dụng đất), UBND phường giao chi tiết
# khi bảo đảm điều kiện. 61 triệu đồng vốn đối ứng của dự án nhà văn hóa buôn Cuôr Kap đã tính trong nhóm MTQG.
NQ31_NSP = [
    ("Xây dựng cơ sở hạ tầng khu dân cư C5-C6-C7 thuộc Quy hoạch Km7, phường Tân Lập, tỉnh Đắk Lắk", 1_000e6),
    ("Trường tiểu học Nguyễn Du; Hạng mục: Nhà lớp học kết hợp nhà bộ môn và Hạ tầng kỹ thuật khác", 2_800e6),
    ("Trường THCS Nguyễn Văn Cừ; Hạng mục: Nhà lớp học 18 phòng và Hạ tầng kỹ thuật khác", 2_900e6),
    ("Cải tạo Trạm Y tế phường Tân Lập", 200e6),
    ("Cải tạo nhà hội trường, nhà làm việc Đảng ủy phường Tân Lập", 180e6),
    ("Cải tạo các đường hẻm Hùng Vương – Ama Khê", 1_500e6),
]
# Kế hoạch vốn theo Quyết định số 1133/QĐ-UBND và số 1474/QĐ-UBND của 04 dự án chuyển tiếp có vốn bổ sung theo
# Nghị quyết số 31/NQ-HĐND. Khi bảng theo dõi ghi kế hoạch vốn của dự án bằng số này cộng phần bổ sung, tức là
# UBND phường đã giao chi tiết phần bổ sung và bảng đã gộp vào nguồn ngân sách phường: không tính lại ở nhóm chờ giao chi tiết.
NQ31_GOC_1133 = {
    "nguyễn du": 6_400e6,
    "nguyễn văn cừ": 7_165e6,
    "trạm y tế": 2_100e6,
    "nhà hội trường": 2_100e6,
}


def nq31_da_giao(ten, k, rows_1133):
    """Phần vốn bổ sung theo Nghị quyết số 31/NQ-HĐND của dự án đã được gộp vào nguồn ngân sách phường trên bảng theo dõi."""
    t = ten.lower()
    for key, goc in NQ31_GOC_1133.items():
        if key in t:
            hit = [r for r in rows_1133 if pkey(r["du_an"]) == pkey(ten)]
            return len(hit) == 1 and hit[0]["kh"] >= goc + k - 1e3
    return False


# Số đã giải ngân theo tab chi tiết từng dự án trong bảng số liệu của Phòng Văn hóa - Xã hội (chủ đầu tư), cập nhật
# ngày 16/12/2026 (tạm ứng hợp đồng thi công xây dựng, thanh toán chi phí tư vấn, bảo hiểm công trình), khi tab TỔNG QUAN
# chưa ghi. Trang lấy số lớn hơn giữa tab TỔNG QUAN và số này.
MTQG_GN_CHITIET = {"mliâo": 1_127_000_000, "cuôr": 672_000_000}
# Số đã giải ngân của 02 dự án chuyển đổi số theo biểu của Phòng Văn hóa - Xã hội (chủ đầu tư) ngày 26/12/2026 và anh Phú
# xác nhận ngày 27/12/2026 (gồm hồ sơ đã gửi Kho bạc Nhà nước), khi tab TỔNG QUAN chưa ghi. Trang lấy số lớn hơn giữa tab và số này.
CDS_GN_CHITIET = {"trang thiết bị công nghệ thông tin": 1_224_000_000, "hạ tầng chuyển đổi số": 504_330_000}


def apply_nq31(rs):
    errs = []
    for r in rs:
        key = unicodedata.normalize("NFC", r["du_an"]).lower()
        hit = [x for x in NQ31_MTQG if any(unicodedata.normalize("NFC", k) in key for k in x[0])]
        if len(hit) != 1:
            errs.append(f"{r['du_an']}: không đối chiếu được với Nghị quyết số 31/NQ-HĐND")
            continue
        keys, ten, kh, qd = hit[0]
        r["gn"] = max(r["gn"], MTQG_GN_CHITIET.get(keys[0], 0))
        if r["gn"] > kh + 1e3:
            errs.append(f"{ten}: số đã giải ngân lớn hơn kế hoạch vốn năm 2026")
        r.update(du_an=ten, kh=kh, basis=qd)
    return errs


def parse_cds(values):
    """Bảng số liệu vốn chuyển đổi số và các dự án (đơn vị triệu đồng): lấy các dự án đầu tư
    vốn chuyển đổi số và chương trình mục tiêu quốc gia; bỏ chi thường xuyên và nhiệm vụ khác."""
    out, errs = {"cds": [], "mtqg": []}, []
    for v in values:
        v = list(v) + [""] * 8
        tt, name = str(v[0]).strip(), " ".join(str(v[1]).split())
        if not name.lower().startswith("dự án") or (tt and not all(c in "IVXLC" for c in tt)):
            continue
        name = name.replace("Dự án: ", "Dự án ").strip()
        kind = "cds" if "chuyển đổi số" in name.lower() else "mtqg" if "nhà văn hóa cộng đồng" in name.lower() else None
        if not kind:
            continue
        kh, gn, cl = num(v[3]) * 1e6, num(v[4]) * 1e6, num(v[6]) * 1e6
        # cột "Số vốn còn lại" hiển thị làm tròn đến triệu đồng (vd 2.758 - 1.107,2 ghi 1.651): cho phép lệch do làm tròn, tối đa 0,5 triệu đồng
        if str(v[6]).strip() and abs(kh - gn - cl) > 0.5e6 + 1e3:
            errs.append(f"{name}: vốn giao trừ đã giải ngân khác số còn lại")
        if kind == "cds":
            key = unicodedata.normalize("NFC", name).lower()
            gn = max([gn] + [x for k, x in CDS_GN_CHITIET.items() if unicodedata.normalize("NFC", k) in key])
            if gn > kh + 1e3:
                errs.append(f"{name}: số đã giải ngân lớn hơn kế hoạch vốn")
        out[kind].append({"du_an": name, "kh": kh, "gn": gn, "basis": " ".join(str(v[2]).split()), "note": " ".join(str(v[7]).split())})
    errs += apply_nq31(out["mtqg"])
    return out, errs


def model(th, nq, cds=None, today=None):
    today = today or dt.datetime.now(TZ).date()
    groups, rows, total = parse(th["values"])
    errs = validate(groups, rows, total)
    if errs:
        print("SỐ LIỆU KHÔNG KHỚP, KHÔNG DỰNG TRANG:\n- " + "\n- ".join(errs), file=sys.stderr)
        sys.exit(2)
    empty = [g for g in groups if not g["co_von"]]
    keep = [dict(g, chua_giao=False) for g in groups if g["co_von"]]
    projects = [dict(r, chua_giao=False) for r in rows if any(g["nhom"] == r["nhom"] for g in keep)]
    sheet_has_nq = any(("27/NQ" in g["nguon"] or "10 dự án mới" in g["nguon"]) and g["co_von"] for g in groups)
    if not sheet_has_nq:
        nq_nhom = empty[0]["nhom"] if empty else "V"
        keep.append({"nhom": nq_nhom, "nguon": "27/NQ-HĐND", "kh": sum(float(x["ke_hoach"]) for x in nq),
                     "gn": sum(float(x["da_giai_ngan"]) for x in nq), "co_von": True, "chua_giao": True})
        for x in nq:
            projects.append({"nhom": nq_nhom, "stt": int(x["stt"]), "du_an": x["du_an"], "kh": float(x["ke_hoach"]),
                             "gn": float(x["da_giai_ngan"]), "chua_giao": True})
    else:
        # Bảng theo dõi ghi nhóm 10 dự án theo Nghị quyết số 27/NQ-HĐND bằng số vốn UBND phường đã giao chi tiết
        # (chuẩn bị đầu tư). Trang giữ kế hoạch vốn theo Nghị quyết; phần chưa giao chi tiết tính là chờ giao.
        keys27 = [x[1].lower() for x in GIAO_CT if x[0] == "27/NQ"]
        for g in keep:
            if not ("27/NQ" in g["nguon"] or "10 dự án mới" in g["nguon"]):
                continue
            # bỏ cụm "QĐ số 02347/QĐ-UBND" (quyết định điều chỉnh của phường) để không nhầm với Quyết định số 2347/QĐ-UBND của UBND tỉnh
            g["nguon"] = "27/NQ-HĐND; " + re.sub(r",?\s*QĐ số 0*2347/QĐ-UBND[^,;(]*", "", g["nguon"])
            ps = [p for p in projects if p["nhom"] == g["nhom"]]
            # Từ đợt 07 (Quyết định số 2334/QĐ-UBND) và điều chỉnh (Quyết định số 02347/QĐ-UBND), UBND phường đã giao chi tiết
            # đủ vốn bổ sung; bảng theo dõi ghi kế hoạch đã giao, gồm cả phần vốn Nghị quyết số 31/NQ-HĐND của dự án đường
            # hẻm Hùng Vương – Ama Khê và dự án C5-C6-C7. Khi đó trang lấy kế hoạch theo bảng theo dõi.
            nq_tong = sum(float(x["ke_hoach"]) for x in nq)
            ten31 = {pkey(t) for t, _ in NQ31_NSP}
            def khop27(p):
                k = [c for c in keys27 if c in p["du_an"].lower()]
                hit = [x for x in nq if k and k[0] in x["du_an"].lower()]
                return hit[0] if len(k) == 1 and len(hit) == 1 else None
            if g["kh"] >= nq_tong - 1e3 and all(khop27(p) or pkey(p["du_an"]) in ten31 for p in ps):
                g["du_giao"] = True
                for p in ps:
                    h = khop27(p)
                    p["kh_nq"] = float(h["ke_hoach"]) if h else 0.0
                    if not h or pkey(p["du_an"]) in ten31:
                        g["nq31"] = True
                MODEL_INFO["nq27_du"] = (nq_tong, g["kh"], len(ps))
                continue
            for p in ps:
                k = [c for c in keys27 if c in p["du_an"].lower()]
                hit = [x for x in nq if k and k[0] in x["du_an"].lower()]
                if len(k) != 1 or len(hit) != 1:
                    print(f"KHÔNG ĐỐI CHIẾU ĐƯỢC VỚI NGHỊ QUYẾT SỐ 27/NQ-HĐND: {p['du_an']}", file=sys.stderr)
                    sys.exit(2)
                p["kh_sheet"], p["kh"], p["chua_giao"] = p["kh"], float(hit[0]["ke_hoach"]), True
            g["kh"] = sum(p["kh"] for p in ps)
            MODEL_INFO["nq27"] = (g["kh"], sum(float(x["ke_hoach"]) for x in nq), sum(p["kh_sheet"] for p in ps), len(ps))
    if cds:
        extra, errs2 = parse_cds(cds["values"])
        if errs2:
            print("SỐ LIỆU VỐN CHUYỂN ĐỔI SỐ, MTQG KHÔNG KHỚP:\n- " + "\n- ".join(errs2), file=sys.stderr)
            sys.exit(2)
        used = {g["nhom"] for g in keep}
        romans = [r for r in "I II III IV V VI VII VIII IX X XI XII".split() if r not in used]
        for kind, nguon in (("cds", "CĐS"), ("mtqg", "MTQG")):
            rs = extra[kind]
            if not rs:
                continue
            nh = romans.pop(0)
            keep.append({"nhom": nh, "nguon": nguon, "kh": sum(r["kh"] for r in rs), "gn": sum(r["gn"] for r in rs),
                         "co_von": True, "chua_giao": False})
            for i, r in enumerate(rs, 1):
                projects.append({"nhom": nh, "stt": i, "du_an": r["du_an"], "kh": r["kh"], "gn": r["gn"], "chua_giao": False,
                                 "note": r["note"], "basis_p": r["basis"],
                                 "giao_p": date_in(r["basis"]) if kind == "cds" else None})
    if not any("31/NQ" in g["nguon"] and g["co_von"] for g in groups):
        used = {g["nhom"] for g in keep}
        nh = [r for r in "I II III IV V VI VII VIII IX X XI XII".split() if r not in used][0]
        g1133 = [g["nhom"] for g in keep if "1133" in g["nguon"]]
        gmap0 = {g["nhom"]: g for g in keep}
        rows_1133 = [p for p in projects if p["nhom"] in g1133]
        rows_du = [p for p in projects if gmap0.get(p["nhom"], {}).get("du_giao")]
        con = []
        for ten, k in NQ31_NSP:
            if nq31_da_giao(ten, k, rows_1133):
                continue
            hit = [p for p in rows_du if pkey(p["du_an"]) == pkey(ten)]
            if hit:  # đã giao chi tiết trong nhóm vốn bổ sung; phần còn lại (nếu có) chờ giao chi tiết
                con_lai = k + hit[0].get("kh_nq", 0.0) - hit[0]["kh"]
                if con_lai > 1e3:
                    con.append((ten, con_lai))
                continue
            con.append((ten, k))
        MODEL_INFO["nq31_gop"] = len(NQ31_NSP) - len(con)
        MODEL_INFO["nq31_con"] = len(con)
        if len(con) < len(NQ31_NSP):
            for g in keep:
                if g["nhom"] in g1133:
                    g["nq31"] = True
        if con:
            keep.append({"nhom": nh, "nguon": "31/NQ-HĐND", "kh": sum(k for _, k in con), "gn": 0.0, "co_von": True, "chua_giao": True})
            for i, (ten, k) in enumerate(con, 1):
                projects.append({"nhom": nh, "stt": i, "du_an": ten, "kh": k, "gn": 0.0, "chua_giao": True,
                                 "nq31_con": any(pkey(p["du_an"]) == pkey(ten) for p in rows_du)})
    giao = [p for p in projects if not p["chua_giao"]]
    kh_g, gn_g = sum(p["kh"] for p in giao), sum(p["gn"] for p in giao)
    for g in keep:
        g["tl"] = g["gn"] / g["kh"] if g["kh"] else 0
        g["long"], g["short"], g["basis"], g["due"], g["khoi"], g["giao"] = label(g["nguon"])
        if g.get("nq31"):
            g["basis"] += "; vốn bổ sung theo Nghị quyết số 31/NQ-HĐND ngày 10/11/2026 của HĐND phường đã được UBND phường giao chi tiết"
    order = {"A": 0, "B": 1}
    keep.sort(key=lambda g: (order[g["khoi"]], g["chua_giao"]))
    seq = {"A": 0, "B": 0}
    for g in keep:
        seq[g["khoi"]] += 1
        g["ma"] = f'{g["khoi"]}{seq[g["khoi"]]}'
    gmap = {g["nhom"]: g for g in keep}
    for p in projects:
        g = gmap[p["nhom"]]
        p["khoi"], p["due"] = g["khoi"], g["due"]
        p["giao"] = p.get("giao_p") or g["giao"]
        p["tl"] = p["gn"] / p["kh"] if p["kh"] else 0
        p["du"], done = 0.0, False
        for key, ten, du, note in TIEN_DO:
            if key in g["nguon"] and ten.lower() in p["du_an"].lower():
                p["du"] = min(float(du), max(p["kh"] - p["gn"], 0))
                done = du > 0 and p["kh"] - p["gn"] - p["du"] <= 1e3
                if not p.get("note"):
                    p["note"] = note
        for key, ten, note in CAP_NHAT:
            if key in g["nguon"] and ten.lower() in p["du_an"].lower():
                p["note"] = note
        p["done"] = done
        if p.get("nq31_con"):  # phần còn chờ giao của dự án đã có thẻ ở nhóm vốn bổ sung: ghi chú để ở phần đã giao
            p["note"] = ""
        p["kh_gct"] = 0.0
        hits = [x for x in GIAO_CT if x[0] in ("27/NQ", "31/NQ") and x[1].lower() in p["du_an"].lower()] if g.get("du_giao") else []
        if hits:
            p["kh_gct"] = p["kh"]
            bases = []
            for x in hits:
                if x[3] not in bases:
                    bases.append(x[3])
            p["gct_basis"] = "; ".join(bases)
            ten_qd = next((x[5] for x in hits if x[5]), None)
            if ten_qd:
                p["du_an"] = ten_qd
            dc = abs(sum(x[2] for x in hits) - p["kh"]) > 1e3
            gct = (f"UBND phường đã giao chi tiết {vi(p['kh'])} đồng (lũy kế) tại {p['gct_basis']}"
                   + (f"; điều chỉnh tại {QD02347}" if dc else "") + ".")
            p["note"] = (p["note"] + " " + gct) if p.get("note") else gct
            p["giao"] = min(x[4] for x in hits)
        for key, ten, amt, basis, ngay, ten_qd in ([] if hits or p.get("nq31_con") else GIAO_CT):
            if key in g["nguon"] and ten.lower() in p["du_an"].lower():
                p["kh_gct"], p["gct_basis"] = float(amt), basis
                if ten_qd:
                    p["du_an"] = ten_qd
                if "2218/QĐ-UBND" in basis or "thực hiện dự án" in basis:  # đã giao vốn để thực hiện dự án
                    gct = f"UBND phường đã giao chi tiết {vi(amt)} đồng{' (lũy kế)' if ' và số ' in basis else ''} tại {basis}."
                else:
                    gct = (f"UBND phường đã giao chi tiết {vi(amt)} đồng để thực hiện chuẩn bị đầu tư tại {basis}; "
                           f"phần còn lại giao khi dự án được phê duyệt.")
                p["note"] = (p["note"] + " " + gct) if p.get("note") else gct
                if p["chua_giao"]:
                    p["chua_giao"], p["giao"] = False, ngay
        # bảng theo dõi ghi số đã giao chi tiết lớn hơn; không áp dụng khi quyết định giao chi tiết đã giao đủ kế hoạch vốn
        # theo Nghị quyết (tránh thẻ ghi số đã giao chi tiết lớn hơn kế hoạch vốn, mâu thuẫn với căn cứ giao vốn)
        if p.get("kh_sheet", 0) > p["kh_gct"] + 1e3 and p["kh_gct"] < p["kh"] - 1e3:
            p["kh_gct"] = p["kh_sheet"]
        p["chua"] = p["kh"] if p["chua_giao"] else (max(p["kh"] - p["kh_gct"], 0) if g["khoi"] == "B" and p["kh_gct"] else 0.0)
        base = p["kh_gct"] if (g["khoi"] == "B" and p["kh_gct"]) else p["kh"] - p["du"]
        tl_eff = p["gn"] / base if base > 0 else 1
        p["xl"] = status(tl_eff, p["khoi"], p["giao"], p["due"], today, p["chua_giao"], done)
        if p["kh"] < 1 and p["gn"] < 1 and not done and not p["chua_giao"]:
            p["xl"] = MOVED
    for g in keep:
        ps = [p for p in projects if p["nhom"] == g["nhom"]]
        g["chua_giao"] = bool(ps) and all(p["chua_giao"] for p in ps)
        ps_g = [p for p in ps if not p["chua_giao"]]
        g["giao"] = min(p["giao"] for p in ps_g) if ps_g else g["giao"]
        g["du"] = sum(p["du"] for p in ps)
        g["chua"] = sum(p["chua"] for p in ps)
        g["kh_gct"] = sum(p["kh_gct"] for p in ps)
        base = g["kh"] - g["chua"] - g["du"]
        tl_eff = g["gn"] / base if base > 0 else 1
        g["xl"] = status(tl_eff, g["khoi"], g["giao"], g["due"], today, g["chua_giao"])
    projects.sort(key=lambda p: (order[p["khoi"]], [g["nhom"] for g in keep].index(p["nhom"]), p["stt"]))
    t = {"kh": sum(p["kh"] for p in projects), "gn": sum(p["gn"] for p in projects), "kh_g": kh_g, "gn_g": gn_g,
         "kh_chua": sum(p["chua"] for p in projects), "n_chua": sum(1 for p in projects if p["chua_giao"])}
    return keep, projects, t


# ---------- lịch sử giải ngân ----------
def pid(p):
    """Khóa theo dõi một dự án trong một nguồn vốn: nhóm nguồn | mã dự án (không có mã thì dùng tên)."""
    return p["nhom"] + "|" + (p.get("ma_da") or pkey(p["du_an"]))


def update_history(hist, groups, today, projects=()):
    daily = hist.setdefault("daily", {})
    cur = {g["nhom"]: round(g["gn"]) for g in groups if not g["chua_giao"] and g["gn"]}
    last = daily[max(daily)] if daily else {}
    if cur != last:
        daily[today.isoformat()] = cur
    # lũy kế theo dự án, ghi cùng ngày với lũy kế theo nhóm để số theo kỳ của dự án khớp với biểu đồ
    da = hist.setdefault("du_an", {})
    cur_p = {pid(p): round(p["gn"]) for p in projects if p["gn"]}
    last_p = da[max(da)] if da else {}
    if cur_p and cur_p != last_p:
        da[today.isoformat()] = cur_p
    # Chủ đầu tư đính chính giảm số đã giải ngân (khoản đã ghi nhưng chưa hoàn thành thanh toán):
    # lũy kế các ngày trước không được cao hơn số hiện tại, để số theo kỳ không âm.
    keys_now = {pid(p) for p in projects}
    tk = today.isoformat()
    if cur_p:
        for d in sorted(da):
            if d >= tk:
                continue
            row, sua = da[d], False
            for k in list(row):
                if k in keys_now and row[k] > cur_p.get(k, 0):
                    sua = True
                    if cur_p.get(k, 0):
                        row[k] = cur_p[k]
                    else:
                        del row[k]
            if sua and d in daily:
                sums = {}
                for k, v in row.items():
                    sums[k.split("|")[0]] = sums.get(k.split("|")[0], 0) + v
                daily[d] = {n: v for n, v in sums.items() if v and (n in daily[d] or n in cur)}
    for d in sorted(daily):
        if d < tk:
            for n in list(daily[d]):
                if n in cur and daily[d][n] > cur[n]:
                    daily[d][n] = cur[n]
    ten = hist.setdefault("ten_du_an", {})
    for p in projects:
        ten[pid(p)] = p["du_an"]
    return hist


def row_on(series, d):
    keys = [k for k in series if k <= d.isoformat()]
    return series[max(keys)] if keys else {}


def period_projects(hist, p):
    """Số giải ngân trong kỳ của từng dự án (đồng), theo lũy kế dự án đầu kỳ và cuối kỳ."""
    da = hist.get("du_an", {})
    a = row_on(da, p["start"] - dt.timedelta(days=1))
    b = row_on(da, p["end"])
    return {k: b.get(k, 0) - a.get(k, 0) for k in set(a) | set(b) if b.get(k, 0) > a.get(k, 0)}


def cum_on(daily, d, nhoms=None):
    keys = [k for k in daily if k <= d.isoformat()]
    if not keys:
        return 0.0
    row = daily[max(keys)]
    return float(sum(v for k, v in row.items() if nhoms is None or k in nhoms))


def periods(daily, today, kh_ref):
    def mk(label, start, end):
        end = min(end, today)
        a = cum_on(daily, start - dt.timedelta(days=1))
        b = cum_on(daily, end)
        return {"label": label, "start": start, "end": end, "in": max(b - a, 0), "cum": b, "pct": b / kh_ref if kh_ref else 0}

    weeks, d = [], today - dt.timedelta(days=today.weekday())
    for _ in range(12):
        iso = d.isocalendar()
        weeks.append(mk(f"Tuần {iso[1]} ({d:%d/%m}–{(d + dt.timedelta(days=6)):%d/%m})", d, d + dt.timedelta(days=6)))
        d -= dt.timedelta(days=7)
    weeks.reverse()
    # tính liên tục từ tháng 01/2026: kế hoạch vốn năm 2026 giải ngân đến 31/01/2027 (và 31/12/2027), sang năm 2027 vẫn giữ các kỳ năm 2026
    nam = lambda y: "" if y == YEAR_START.year else f"/{y}"
    months, s = [], YEAR_START
    while s <= today:
        nxt = dt.date(s.year + (s.month == 12), s.month % 12 + 1, 1)
        months.append(mk(f"Tháng {s.month}{nam(s.year)}", s, nxt - dt.timedelta(days=1)))
        s = nxt
    while len(months) > 1 and months[0]["cum"] == 0 and months[0]["in"] == 0:
        months.pop(0)
    quarters, s = [], YEAR_START
    while s <= today:
        em = s.month + 2
        nxt = dt.date(s.year + (em == 12), em % 12 + 1, 1)
        quarters.append(mk("Quý " + "I II III IV".split()[em // 3 - 1] + nam(s.year), s, nxt - dt.timedelta(days=1)))
        s = nxt
    return weeks, months, quarters


def workdays(a, b):
    """Số ngày làm việc (thứ Hai đến thứ Sáu) từ a đến hết b, không trừ ngày lễ."""
    if b < a:
        return 0
    n, d = 0, a
    while d <= b:
        n += d.weekday() < 5
        d += dt.timedelta(days=1)
    return n


# ---------- định dạng ----------
def vi(x, d=0):
    s = f"{x:,.{d}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def ty(x, unit=True):
    s = vi(x / 1e9, 1 if abs(x) >= 1e11 else 2)
    return s + (" tỷ đồng" if unit else "")


def pct(x):
    return vi(x * 100, 1) + "%"


def progress(today, due):
    return max(0.0, min(1.0, (today - YEAR_START).days / (due - YEAR_START).days))


BADGE = {"Đạt tiến độ": "ok", "Chậm tiến độ": "warn", "Cấp bách": "late", "Mới giao chi tiết": "new", "Chờ UBND giao chi tiết": "neutral", "Đã quyết toán": "done", MOVED: "neutral"}
FILL = {"new": "fill-new", "ok": "fill-ok", "warn": "fill-warn", "late": "fill-late", "neutral": "fill-neutral", "done": "fill-done"}


# ---------- hình vẽ ----------
def ring(frac, cls, label, value, sub, mark=None, small=False):
    r, c = 52, 2 * math.pi * 52
    tick = ""
    if mark is not None:
        ang = math.radians(-90 + 360 * min(max(mark, 0), 1))
        x1, y1 = 64 + (r - 8) * math.cos(ang), 64 + (r - 8) * math.sin(ang)
        x2, y2 = 64 + (r + 10) * math.cos(ang), 64 + (r + 10) * math.sin(ang)
        tick = f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" class="ring-tick"><title>Phải đạt đến nay {pct(mark)}</title></line>'
    return f'''<figure class="ring{' ring-sm' if small else ''}">
  <svg viewBox="0 0 128 128" role="img" aria-label="{e(label)}: {e(value)}">
    <circle cx="64" cy="64" r="{r}" class="ring-track"/>
    <circle cx="64" cy="64" r="{r}" class="ring-val {cls}" stroke-dasharray="{c*min(frac,1):.1f} {c:.1f}" transform="rotate(-90 64 64)"/>
    {tick}
    <text x="64" y="71" text-anchor="middle" class="ring-num">{e(value)}</text>
  </svg>
  <figcaption><b>{e(label)}</b><span>{e(sub)}</span></figcaption>
</figure>'''


def trend_svg(daily, today, kh_ref, gs):
    nhoms = {g["nhom"] for g in gs}
    W, H, L, R, T, B = 960, 320, 64, 24, 34, 36
    x0, x1 = YEAR_START, DUE_2026
    span = (x1 - x0).days
    step = 20e9 if kh_ref > 80e9 else 10e9
    ymax = max(step, math.ceil(kh_ref * 1.04 / step) * step)
    X = lambda d: L + (W - L - R) * (d - x0).days / span
    Y = lambda v: T + (H - T - B) * (1 - v / ymax)
    out = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="Giải ngân lũy kế so với tiến độ thời gian">']
    v = 0.0
    while v <= ymax + 1:
        out.append(f'<line x1="{L}" x2="{W-R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/>'
                   f'<text x="{L-8}" y="{Y(v)+4:.1f}" text-anchor="end" class="tick">{vi(v/1e9,0)}</text>')
        v += step
    for m in range(1, 14):
        d = dt.date(2026 + (m > 12), (m - 1) % 12 + 1, 1)
        if d > x1:
            break
        dn = min(dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1), x1)
        out.append(f'<text x="{(X(d)+X(dn))/2:.1f}" y="{H-14}" text-anchor="middle" class="tick">{"T" + str((m-1)%12+1) if m <= 12 else "T1/27"}</text>'
                   f'<line x1="{X(d):.1f}" x2="{X(d):.1f}" y1="{H-B}" y2="{H-B+5}" class="axis"/>')
    out.append(f'<text x="{L-8}" y="14" text-anchor="end" class="tick">tỷ đồng</text>')
    # tiến độ thời gian
    # mức cần đạt: mỗi nguồn giải ngân đều từ ngày giao vốn đến hạn, cộng các nguồn (gãy khúc tại ngày giao, ngày hạn)
    mocs = sorted({x0, x1, today} | {min(max(g["giao"], x0), x1) for g in gs} | {min(max(g["due"], x0), x1) for g in gs})
    cv = " ".join(f"{X(d):.1f},{Y(can_dat(gs, d)):.1f}" for d in mocs)
    out.append(f'<polyline points="{cv}" class="line-time"/>')
    for g in sorted(gs, key=lambda g: g["giao"]):
        if x0 < g["giao"] <= today and g["kh"] - g["chua"] - g["du"] > 0:
            yy = Y(can_dat(gs, g["giao"]))
            out.append(f'<circle cx="{X(g["giao"]):.1f}" cy="{yy:.1f}" r="3.5" class="dot-giao"><title>Ngày {g["giao"]:%d/%m/%Y}: giao vốn nguồn {e(g["ma"])}, {e(ty(g["kh"] - g["chua"] - g["du"]))}</title></circle>')
    out.append(f'<line x1="{L}" x2="{W-R}" y1="{Y(kh_ref):.1f}" y2="{Y(kh_ref):.1f}" class="line-plan"/>'
               f'<text x="{L+6}" y="{Y(kh_ref)-6:.1f}" class="tick" style="paint-order:stroke;stroke:var(--surface);stroke-width:6px;stroke-linejoin:round">Kế hoạch vốn có hạn đến 31/01/2027: {ty(kh_ref)}</text>')
    # giải ngân lũy kế (bậc thang)
    pts, v = [(X(x0), Y(0))], 0.0
    for k in sorted(daily):
        d = dt.date.fromisoformat(k)
        if d > today:
            break
        nv = float(sum(val for n, val in daily[k].items() if n in nhoms))
        pts.append((X(d), Y(v)))
        pts.append((X(d), Y(nv)))
        v = nv
    pts.append((X(today), Y(v)))
    path = " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)
    area = f"{X(x0):.1f},{Y(0):.1f} " + path + f" {X(today):.1f},{Y(0):.1f}"
    out.append(f'<polygon points="{area}" class="area-gn"/><polyline points="{path}" class="line-gn"/>')
    # đường cần đạt từ hôm nay đến hạn
    out.append(f'<line x1="{X(today):.1f}" y1="{Y(v):.1f}" x2="{X(x1):.1f}" y2="{Y(kh_ref):.1f}" class="line-need"/>')
    tp = can_dat(gs, today)
    out.append(f'<line x1="{X(today):.1f}" x2="{X(today):.1f}" y1="{Y(0):.1f}" y2="{Y(tp):.1f}" class="grid"/>')
    # chấm vàng vẽ trước, chấm xanh vẽ sau; số đặt ở góc trái phía trên (vùng trống đầu năm) để không che đoạn cuối của đường
    out.append(f'<circle cx="{X(today):.1f}" cy="{Y(tp):.1f}" r="4" class="dot-time"/>'
               f'<circle cx="{X(today):.1f}" cy="{Y(v):.1f}" r="5" class="dot-gn"/>')
    yl = Y(kh_ref) + 26
    out.append(f'<circle cx="{L+12}" cy="{yl-4:.1f}" r="5" class="dot-gn"/>'
               f'<text x="{L+24}" y="{yl:.1f}" class="val" style="paint-order:stroke;stroke:var(--surface);stroke-width:6px;stroke-linejoin:round">Đã giải ngân đến ngày {today:%d/%m/%Y}: {ty(v)}</text>'
               f'<circle cx="{L+12}" cy="{yl+16:.1f}" r="4" class="dot-time"/>'
               f'<text x="{L+24}" y="{yl+20:.1f}" class="val val-time" style="paint-order:stroke;stroke:var(--surface);stroke-width:6px;stroke-linejoin:round">Phải đạt đến nay: {ty(tp)}</text>')
    out.append("</svg>")
    return "".join(out)


def trend_m(daily, today, kh_ref, gs):
    """Biểu đồ lũy kế cho điện thoại: các tháng gần đây, chữ cỡ thật, chạm để xem số của từng ngày."""
    nhoms = {g["nhom"] for g in gs}
    W, H, L, R, T, B = 360, 250, 34, 12, 26, 28
    m0 = today.year * 12 + today.month - 1 - 3
    x0, x1 = max(YEAR_START, dt.date(m0 // 12, m0 % 12 + 1, 1)), DUE_2026
    span = (x1 - x0).days
    step = 50e9 if kh_ref > 120e9 else 20e9
    ymax = kh_ref * 1.04
    X = lambda d: L + (W - L - R) * (d - x0).days / span
    Y = lambda v: T + (H - T - B) * (1 - v / ymax)
    luy, v = {}, 0.0
    days = {dt.date.fromisoformat(k): sum(val for n, val in dd.items() if n in nhoms) for k, dd in daily.items()}
    dau = max([d for d in days if d <= x0], default=None)
    v = float(days[dau]) if dau else 0.0
    ds = []
    for i in range((today - x0).days + 1):
        d = x0 + dt.timedelta(days=i)
        v = float(days.get(d, v))
        ds.append((d, v, can_dat(gs, d)))
    out = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="Giải ngân lũy kế các tháng gần đây so với mức phải đạt">']
    g_ = 0.0
    while g_ < ymax:
        out.append(f'<line x1="{L}" x2="{W-R}" y1="{Y(g_):.1f}" y2="{Y(g_):.1f}" class="grid"/>'
                   f'<text x="{L-6}" y="{Y(g_)+4:.1f}" text-anchor="end" class="tick">{vi(g_/1e9,0)}</text>')
        g_ += step
    m = x0
    while m <= x1:
        nx = dt.date(m.year + (m.month == 12), m.month % 12 + 1, 1)
        xm = (X(m) + X(min(nx, x1))) / 2
        out.append(f'<text x="{xm:.1f}" y="{H-8}" text-anchor="middle" class="tick">{"T" + str(m.month) if m.year == 2026 else "T1/27"}</text>'
                   f'<line x1="{X(m):.1f}" x2="{X(m):.1f}" y1="{H-B}" y2="{H-B+5}" class="axis"/>')
        m = nx
    out.append(f'<line x1="{L}" x2="{W-R}" y1="{Y(kh_ref):.1f}" y2="{Y(kh_ref):.1f}" class="line-plan"/>'
               f'<text x="{L}" y="{Y(kh_ref)-7:.1f}" class="tick">Kế hoạch vốn hạn 31/01/2027: {ty(kh_ref)}</text>')
    mocs = sorted({x0, x1, today} | {min(max(g["giao"], x0), x1) for g in gs} | {min(max(g["due"], x0), x1) for g in gs})
    out.append(f'<polyline points="{" ".join(f"{X(d):.1f},{Y(can_dat(gs, d)):.1f}" for d in mocs)}" class="line-time"/>')
    pts, pv = [], None
    for d, a, _ in ds:
        if pv is not None and a != pv:
            pts.append((X(d), Y(pv)))
        if pv is None or a != pv or d == today:
            pts.append((X(d), Y(a)))
        pv = a
    path = " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)
    out.append(f'<polygon points="{X(x0):.1f},{Y(0):.1f} {path} {X(today):.1f},{Y(0):.1f}" class="area-gn"/><polyline points="{path}" class="line-gn"/>')
    out.append(f'<line x1="{X(today):.1f}" y1="{Y(v):.1f}" x2="{X(x1):.1f}" y2="{Y(kh_ref):.1f}" class="line-need"/>')
    tp = ds[-1][2]
    out.append(f'<line class="tm-x" x1="{X(today):.1f}" x2="{X(today):.1f}" y1="{Y(kh_ref):.1f}" y2="{H-B}"/>'
               f'<circle class="dot-time tm-b" cx="{X(today):.1f}" cy="{Y(tp):.1f}" r="4.5"/><circle class="dot-gn tm-a" cx="{X(today):.1f}" cy="{Y(v):.1f}" r="5.5"/></svg>')
    data = json.dumps({"x0": x0.isoformat(), "L": L, "k": round((W - L - R) / span, 5), "T": T, "h": H - T - B, "ym": round(ymax / 1e9, 4),
                       "a": [round(a / 1e9, 3) for _, a, _ in ds], "b": [round(b / 1e9, 3) for _, _, b in ds]}, separators=(",", ":"))
    return (f'<div class="tm" data-noswipe data-tm=\'{data}\'><p class="tm-r" aria-live="polite"><span class="tm-d">Đến ngày {today:%d/%m/%Y}</span>'
            f'<span><i class="lg-gn"></i>Đã giải ngân <b class="tm-va">{vi(v/1e9,2)}</b></span><span><i class="lg-time"></i>Phải đạt <b class="tm-vb">{vi(tp/1e9,2)}</b></span></p>'
            f'{"".join(out)}<p class="tm-n">Đơn vị: tỷ đồng. Chạm hoặc kéo trên biểu đồ để xem số từng ngày.</p></div>')


def bars_m(items, aria):
    """Biểu đồ cột cho điện thoại: tối đa 6 kỳ gần nhất, chữ cỡ thật; giữ số thứ tự kỳ để bấm xem dự án."""
    W, H, T, B = 340, 190, 26, 26
    it = list(enumerate(items))[-6:]
    vmax = max([p["in"] for _, p in it] + [1])
    bw = W / max(len(it), 4)
    out = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="{e(aria)}">'
           f'<line x1="0" x2="{W}" y1="{H-B}" y2="{H-B}" class="axis"/>']
    for j, (i, p) in enumerate(it):
        h = max((H - T - B) * max(p["in"], 0) / vmax, 0)
        x = j * bw + bw * 0.16
        short = p["label"].split(" (")[0].replace("Tháng ", "T").replace("Tuần ", "Tuần\u00a0")
        cls = "col col-now col-sel" if i == len(items) - 1 else "col"
        out.append(f'<g class="bar" data-i="{i}" tabindex="0" role="button" aria-label="{e(p["label"])}: {e(ty(p["in"]))}"><rect x="{j*bw:.1f}" y="0" width="{bw:.1f}" height="{H}" class="hit"/>'
                   f'<rect x="{x:.1f}" y="{H-B-h:.1f}" width="{bw*0.68:.1f}" height="{h:.1f}" rx="4" class="{cls}"/></g>'
                   f'<text x="{x+bw*0.34:.1f}" y="{H-B-h-7:.1f}" text-anchor="middle" class="val">{vi(p["in"]/1e9,1)}</text>'
                   f'<text x="{x+bw*0.34:.1f}" y="{H-7}" text-anchor="middle" class="tick">{e(short)}</text>')
    return "".join(out) + "</svg>"


def bars_svg(items, aria):
    W, H, L, R, T, B = 960, 220, 64, 12, 24, 44
    vmax = max([p["in"] for p in items] + [1])
    n = len(items)
    bw = (W - L - R) / n
    out = [f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="{e(aria)}">']
    for i in range(0, 5):
        v = vmax * i / 4
        y = T + (H - T - B) * (1 - v / vmax)
        out.append(f'<line x1="{L}" x2="{W-R}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>'
                   f'<text x="{L-8}" y="{y+4:.1f}" text-anchor="end" class="tick">{vi(v/1e9,1)}</text>')
    for i, p in enumerate(items):
        h = (H - T - B) * max(p["in"], 0) / vmax
        x = L + i * bw + bw * 0.18
        y = H - B - h
        short = p["label"].split(" (")[0].replace("Tháng ", "T").replace("Tuần ", "Tuần\u00a0")
        cls = "col col-now col-sel" if i == n - 1 else "col"
        out.append(f'<g class="bar" data-i="{i}" tabindex="0" role="button" aria-label="{e(p["label"])}: {e(ty(p["in"]))}"><rect x="{L + i * bw:.1f}" y="{T}" width="{bw:.1f}" height="{H-T}" class="hit"/>'
                   f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw*0.64:.1f}" height="{max(h,0):.1f}" rx="4" class="{cls}"><title>{e(p["label"])}: {e(ty(p["in"]))}</title></rect></g>')
        if p["in"] > 0:
            out.append(f'<text x="{x+bw*0.32:.1f}" y="{y-6:.1f}" text-anchor="middle" class="val">{vi(p["in"]/1e9,1)}</text>')
        out.append(f'<text x="{x+bw*0.32:.1f}" y="{H-B+18}" text-anchor="middle" class="tick">{e(short)}</text>')
    out.append(f'<text x="{L-8}" y="12" text-anchor="end" class="tick">tỷ đồng</text></svg>')
    return "".join(out)


def bars_dm(items, aria):
    return f'<div class="o-d">{bars_svg(items, aria)}</div><div class="o-m" data-noswipe>{bars_m(items, aria)}<p class="tm-n">Đơn vị: tỷ đồng. Chạm vào cột để xem dự án của kỳ đó.</p></div>'


def proj_panels(items, hist, gmap, kind):
    """Bảng dự án giải ngân trong từng kỳ; mặc định hiện kỳ hiện tại, bấm cột biểu đồ để đổi kỳ."""
    ten = hist.get("ten_du_an", {})
    n = len(items)
    out = []
    for i, p in enumerate(items):
        by = {}
        for k, v in period_projects(hist, p).items():
            nhom = k.split("|")[0]
            name = ten.get(k, k)
            r = by.setdefault(pkey(name), {"ten": name, "v": 0.0, "ma": []})
            r["v"] += v
            ma = gmap[nhom]["ma"] if nhom in gmap else nhom
            if ma not in r["ma"]:
                r["ma"].append(ma)
            r["ma"].sort()
        rs = sorted((r for r in by.values() if abs(r["v"]) >= 1), key=lambda r: -r["v"])
        if abs(sum(r["v"] for r in rs) - p["in"]) >= 1:  # phần lịch sử chưa có số theo dự án
            rs.append({"ten": "Chưa tách được theo dự án", "v": p["in"] - sum(r["v"] for r in rs), "ma": []})
        tot = sum(r["v"] for r in rs)
        lbl = p["label"].replace("–", " đến ")
        lbl = lbl[:1].lower() + lbl[1:]
        if rs:
            tag = lambda r: "".join('<span class="mtag">' + e(m) + '</span>' for m in r["ma"])
            body = "".join(f'<tr><td>{tag(r)}{e(r["ten"])}</td>'
                           f'<td class="num">{vi(r["v"] / 1e6)}</td><td class="num">{pct(r["v"] / tot) if tot else ""}</td></tr>' for r in rs)
            tbl = (f'<div class="table-wrap"><table class="ptable pda-t"><thead><tr><th>Dự án</th><th class="num">Giải ngân<br>(triệu đồng)</th><th class="num">Tỷ<br>trọng</th></tr></thead>'
                   f'<tbody>{body}</tbody><tfoot><tr><td>Cộng</td><td class="num">{vi(tot / 1e6)}</td><td class="num">100%</td></tr></tfoot></table></div>')
        else:
            tbl = '<p class="pda-0">Không có dự án giải ngân trong kỳ này.</p>'
        out.append(f'<div class="pda-p" data-i="{i}"{"" if i == n - 1 else " hidden"}><p class="pda-h">Dự án giải ngân trong <b>{e(lbl)}</b>: {e(ty(p["in"]))}</p>{tbl}</div>')
    return f'<div class="pda" data-k="{kind}">{"".join(out)}<p class="pda-hint">Bấm vào cột trên biểu đồ để xem dự án của kỳ khác.</p></div>'


def period_table(items):
    rows = "".join(f'<tr><td>{e(p["label"])}</td><td class="num">{ty(p["in"], False)}</td><td class="num">{ty(p["cum"], False)}</td><td class="num">{pct(p["pct"])}</td></tr>'
                   for p in reversed(items))
    return (f'<div class="table-wrap"><table class="ptable"><thead><tr><th>Kỳ</th><th class="num">Giải ngân trong kỳ<br>(tỷ đồng)</th>'
            f'<th class="num">Lũy kế đến cuối kỳ<br>(tỷ đồng)</th><th class="num">Lũy kế / kế hoạch<br>đã giao</th></tr></thead><tbody>{rows}</tbody></table></div>')


HEADER_PATTERN = '''<svg class="hero-pattern" viewBox="0 0 1200 460" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
<defs><filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<linearGradient id="neon" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#2bb3c8"/><stop offset="1" stop-color="#5DB75E"/></linearGradient></defs>
<g class="pt-rong" fill="none" stroke-width="1.6">
<polyline points="20,460 230,250 440,460"/><polyline points="70,460 230,300 390,460"/><polyline points="120,460 230,350 340,460"/>
<line x1="205" y1="225" x2="255" y2="275"/><line x1="255" y1="225" x2="205" y2="275"/>
<rect x="130" y="400" width="200" height="60"/><line x1="170" y1="400" x2="170" y2="460"/><line x1="210" y1="400" x2="210" y2="460"/><line x1="250" y1="400" x2="250" y2="460"/><line x1="290" y1="400" x2="290" y2="460"/>
</g>
<g class="pt-neon" fill="none" stroke="url(#neon)" stroke-width="2" filter="url(#glow)">
<path d="M700 460 C700 370 760 340 820 300 S 900 220 900 150"/><circle cx="900" cy="140" r="9"/>
<path d="M770 460 C770 390 830 360 890 320 S 990 250 1020 190"/><circle cx="1026" cy="180" r="9"/>
<path d="M850 460 C860 410 920 380 980 350 S 1100 300 1130 250"/><circle cx="1138" cy="240" r="9"/>
<path d="M620 0 C640 60 700 80 760 90"/><circle cx="770" cy="92" r="7"/>
<path d="M1030 0 C1030 40 1070 70 1130 80"/><circle cx="1140" cy="82" r="7"/>
</g></svg>'''


# Bản nháp xem trong khung artifact: trình xem không mở thẳng tệp PDF, nên hiện ảnh từng trang ngay trên trang
# (ảnh dựng sẵn trong thư mục van-ban-xem, chỉ dùng cho bản nháp); nút Tải về dùng capability downloads.
VB_XEM = "van-ban-xem"


def nhap_ai():
    """Trợ lý hỏi đáp dùng AI (năng lực sample của artifact claude.ai). Tạm chưa dùng theo ý người dùng ngày 02/12/2026."""
    return '<style>\n.ask-ai{margin:10px 18px 4px;padding:12px 14px;border:1px dashed var(--line);border-radius:12px;background:color-mix(in srgb,var(--rule-gold-deep) 5%,transparent)}\n.ask-ai button{font:inherit;font-size:14px;font-weight:700;padding:7px 14px;border-radius:999px;border:1px solid var(--rule-gold-deep);background:var(--surface,#fff);color:var(--ink);cursor:pointer}\n.ask-ai button[disabled]{opacity:.55;cursor:default}\n.ask-ai .ai-out{margin:10px 0 0;font-size:14.5px;line-height:23px;white-space:pre-wrap;color:var(--ink)}\n.ask-ai .ai-n{margin:8px 0 0;font-size:12px;color:var(--ink-muted)}\n</style>\n<script>\n(function(){var go=function(){\n  if(!window.claude||!window.claude.use)return;\n  var box=document.getElementById("ask");if(!box)return;\n  var D;try{D=JSON.parse(document.getElementById("hoi-data").textContent);}catch(e){return;}\n  function ty(v){return (Math.round(v/1e7)/100).toFixed(2).replace(".",",")+" tỷ đồng";}\n  function pc(a,b){return b?(a/b*100).toFixed(1).replace(".",",")+"%":"";}\n  function dataText(){\n    var L=["SỐ LIỆU TRANG GIẢI NGÂN VỐN ĐẦU TƯ NĂM 2026, UBND PHƯỜNG TÂN LẬP (cập nhật "+D.upd+")",\n      "Tổng: kế hoạch "+ty(D.kh)+", đã giải ngân "+ty(D.gn)+" ("+pc(D.gn,D.kh)+"); đến nay phải đạt "+D.tg+" (khối A "+D.tgA+", khối B "+D.tgB+"); còn "+D.con_ngay+" ngày đến 31/01/2027.",\n      "Tuần này ("+D.tuan+"): cần giải ngân "+ty(D.can_tuan)+", đã giải ngân "+ty(D.tuan_gn)+".",\n      "Khối A là vốn cấp trên (Tỉnh) giao; khối B là vốn HĐND phường giao.",\n      "NGUỒN VỐN:"];\n    D.groups.forEach(function(g){L.push("- "+g.ma+" "+g.long+": kế hoạch "+ty(g.kh)+", đã giải ngân "+ty(g.gn)+" ("+pc(g.gn,g.kh)+"), hạn "+g.due+", đánh giá: "+g.xl+".");});\n    L.push("DỰ ÁN:");\n    D.cards.forEach(function(c){\n      L.push("- "+c.ten+" | nguồn "+c.grp+" | chủ đầu tư: "+(c.cdtn||"chưa rõ")+" | kế hoạch "+ty(c.kh)+", đã giải ngân "+ty(c.gn)+" ("+c.tl+")"+(c.od?", đến nay phải đạt "+c.od:"")+", ngày giao "+c.giao+", hạn "+c.due+" | đánh giá: "+c.xl+(c.chua?" | chưa giao cho dự án "+ty(c.chua):"")+(c.note?" | tình hình: "+c.note.slice(0,400):"")+(c.kn?" | kiến nghị: "+c.kn:""));\n    });\n    return L.join("\\n");\n  }\n  var HD="Bạn là trợ lý trả lời câu hỏi của cán bộ và người dân về tình hình giải ngân vốn đầu tư công năm 2026 của UBND phường Tân Lập. "+\n    "Chỉ dùng SỐ LIỆU bên dưới; không suy đoán, không thêm thông tin ngoài. Nếu số liệu không có câu trả lời, nói rõ: trang chưa có thông tin này. "+\n    "Viết tiếng Việt dễ hiểu cho người không làm chuyên môn: câu ngắn, đi thẳng vào câu hỏi, tối đa khoảng 120 chữ trừ khi được hỏi chi tiết. "+\n    "Số tiền ghi bằng tỷ đồng, dấu phẩy thập phân (ví dụ 2,40 tỷ đồng). Ghi tên dự án đầy đủ như trong số liệu. Nhiều dự án cùng tên ở nhiều nguồn thì cộng lại và nói rõ từng nguồn. "+\n    "\\"Phải đạt\\" là mức giải ngân cần có đến nay khi chia đều số vốn theo thời gian, từ ngày giao vốn đến hạn giải ngân. "+\n    "Không dùng gạch ngang để chêm ý, không dùng định dạng markdown, không dùng từ cường điệu; được xuống dòng giữa các ý. Không nêu tên nhà thầu, số hợp đồng.";\n  claude.use("sample").then(function(sample){\n    if(!sample)return;\n    var r=box.querySelector(".ask-r"),q=document.getElementById("ask-q"),ft=box.querySelector(".ask-ft");\n    var w=document.createElement("div");w.className="ask-ai";\n    var b=document.createElement("button");b.type="button";b.textContent="Hỏi trợ lý AI (thử nghiệm)";\n    var o=document.createElement("p");o.className="ai-out";\n    var n=document.createElement("p");n.className="ai-n";n.textContent="Bản nháp: trợ lý chỉ đọc số liệu trên trang, trả lời bằng lời thường. Kết quả cần đối chiếu trước khi dùng.";\n    w.appendChild(b);w.appendChild(o);w.appendChild(n);r.parentNode.insertBefore(w,r.nextSibling);\n    if(ft)ft.textContent="Phần trên: trả lời tự động theo quy tắc, không dùng AI. Phần trợ lý AI (thử nghiệm) chỉ có ở bản nháp.";\n    var ctl=null;\n    b.addEventListener("click",function(){\n      var t=(q.value||"").trim();if(!t){o.textContent="Anh, chị gõ câu hỏi vào ô phía trên rồi bấm lại.";return;}\n      if(ctl)ctl.abort();ctl=new AbortController();b.disabled=true;o.textContent="Đang trả lời...";\n      sample(HD+"\\n\\n"+dataText()+"\\n\\nCÂU HỎI: "+t,{signal:ctl.signal,cache:false,modelTier:"default",onText:function(x){o.textContent=x.text;}})\n        .then(function(res){o.textContent=res.text||o.textContent;})\n        .catch(function(e){o.textContent=e&&e.code==="rate_limited"?"Trợ lý đang bận, thử lại sau ít phút.":e&&e.code==="not_granted"?"Chưa được cấp quyền dùng trợ lý.":"Không trả lời được lúc này.";if(e&&e.code==="not_granted")w.hidden=true;})\n        .finally(function(){b.disabled=false;});\n    });\n    q.addEventListener("keydown",function(e){if(e.key==="Enter"&&e.ctrlKey){e.preventDefault();b.click();}});\n  });\n};if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",go);else go();})();\n</script>\n'


def nhap_js():
    pages = {}
    d = ROOT / VB_XEM
    if d.exists():
        for sub in sorted(d.iterdir()):
            if sub.is_dir():
                fs = sorted((f.name for f in sub.glob("*.jpg")), key=lambda n: int(re.sub(r"\D", "", n) or 0))
                if fs:
                    pages[sub.name] = fs
    data = json.dumps(pages, ensure_ascii=False).replace("<", "\\u003c")
    return """<style>
.vx{position:fixed;inset:0;z-index:90;display:flex;flex-direction:column;background:rgba(20,14,10,.82)}
.vx[hidden]{display:none}
.vx-h{display:flex;align-items:center;gap:10px;padding:10px 16px;background:#fff;box-shadow:0 2px 10px rgba(0,0,0,.2)}
.vx-t{flex:1;min-width:0;margin:0;font-size:14px;font-weight:800;color:#3b2a20;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.vx-h button{padding:6px 14px;border:1px solid #A62422;border-radius:9999px;background:#fff;color:#A62422;font:inherit;font-size:13px;font-weight:700;cursor:pointer}
.vx-h .vx-c{border:0;font-size:24px;line-height:1;color:#6b5648;padding:2px 8px}
.vx-b{flex:1;overflow:auto;padding:16px;display:flex;flex-direction:column;align-items:center;gap:14px}
.vx-b img{display:block;width:min(980px,100%);height:auto;background:#fff;box-shadow:0 4px 18px rgba(0,0,0,.35)}
.vx-n{margin:0;color:#eee;font-size:12px}
body.vx-on{overflow:hidden}
</style>
<div class="vx" id="vx" hidden role="dialog" aria-modal="true" aria-labelledby="vx-t"><div class="vx-h"><p class="vx-t" id="vx-t"></p><button type="button" class="vx-d">Tải về</button><button type="button" class="vx-c" aria-label="Đóng">&#215;</button></div><div class="vx-b"></div></div>
<script>
(function(){var P=""" + data + """,dl=null,cur=null,vx=document.getElementById("vx"),body=vx.querySelector(".vx-b"),tt=vx.querySelector(".vx-t"),bd=vx.querySelector(".vx-d");
try{if(window.claude&&claude.use){claude.use("downloads").then(function(d){dl=d;}).catch(function(){});}}catch(e){}
function close(){vx.hidden=true;document.body.classList.remove("vx-on");body.innerHTML="";}
vx.querySelector(".vx-c").addEventListener("click",close);
document.addEventListener("keydown",function(e){if(!vx.hidden&&e.key==="Escape")close();});
bd.addEventListener("click",function(){if(!cur||!dl){bd.textContent="Không tải được ở đây";return;}
 fetch(cur).then(function(r){if(!r.ok)throw {code:"fetch"};return r.blob();}).then(function(b){return dl.save({filename:cur.split("/").pop(),data:b});}).catch(function(){});});
document.addEventListener("click",function(ev){
 var a=ev.target&&ev.target.closest?ev.target.closest('a[href$=".pdf"]'):null;if(!a)return;
 var h=a.getAttribute("href"),stem=h.split("/").pop().replace(/\\.pdf$/,""),ps=P[stem];if(!ps)return;ev.preventDefault();
 var li=a.closest(".vb-i"),so=li?li.querySelector("b"):null;cur=h;bd.textContent="Tải về";
 var lb=a.textContent.trim();tt.textContent=(so?so.textContent:"")+(lb&&lb!=="Xem văn bản"?" · "+lb:"");
 body.innerHTML=ps.map(function(f,i){return '<img loading="lazy" alt="Trang '+(i+1)+'" src=\"""" + VB_XEM + """/'+stem+'/'+f+'"><p class="vx-n">Trang '+(i+1)+'/'+ps.length+'</p>';}).join("");
 vx.hidden=false;document.body.classList.add("vx-on");body.scrollTop=0;
},true);})();
</script>"""

def render(groups, projects, t, hist, fetched):
    today = fetched.astimezone(TZ).date()
    upd = today.strftime("%d/%m/%Y")
    daily = hist["daily"]
    nhoms = {g["nhom"] for g in groups}
    kh_all = sum(g["kh"] for g in groups)
    gn_now = sum(g["gn"] for g in groups)
    kh_chua = sum(g["chua"] for g in groups)
    g_due26 = [g for g in groups if g["due"] <= DUE_2026]
    kh_ref = sum(g["kh"] for g in g_due26)  # kế hoạch có hạn giải ngân đến 31/01/2027, dùng cho biểu đồ diễn biến
    tg = progress(today, DUE_2026)
    rate = gn_now / kh_all if kh_all else 0
    for g in groups:
        g["sub"] = ("truoc" if g["giao"] <= CUT_B else "sau") if g["khoi"] == "B" else ""
    cards = gom_the(projects, {g["nhom"]: g for g in groups}, today)
    cnt = {k: sum(1 for p in cards if p["xl"] == k) for k in BADGE}

    # kiến nghị, đôn đốc theo từng dự án: so với mức cần đạt tính từ ngày giao vốn của từng nguồn
    def so_kn(xs):
        ps = [q for q in xs if not q["chua_giao"]]
        base = sum(max(q["kh"] - (q.get("chua") or 0) - (q.get("du") or 0), 0) for q in ps)
        gn = sum(q["gn"] for q in ps)
        cd = can_dat(ps, today)
        per = 0.0
        for q in ps:
            lq = max(q["kh"] - (q.get("chua") or 0) - (q.get("du") or 0) - q["gn"], 0)
            per += lq / max(workdays(today, q["due"]) / 5, 1)
        due = max((q["due"] for q in ps), default=None)
        return {"base": base, "gn": gn, "cd": cd, "gap": max(cd - gn, 0), "left": max(base - gn, 0), "per": per, "due": due}

    def kn_da(p):
        if p.get("done"):
            return ""
        x = so_kn(p["parts"])
        chua = p.get("chua") or 0
        out = []
        if x["base"] > 0 and x["left"] >= 1e6:
            con = (x["due"] - today).days
            han = f'{x["due"]:%d/%m/%Y}' + (f' (còn {con} ngày)' if 0 <= con <= 45 else "")
            bq = f' Mỗi tuần cần giải ngân khoảng {ty(x["per"])}.' if x["per"] >= 5e7 else ""
            if p["xl"] == "Chậm tiến độ" and x["gap"] >= 1e6:
                out.append(f'Đến nay phải giải ngân được {pct(x["cd"] / x["base"])} số vốn, còn thiếu {ty(x["gap"])}. '
                           f'Còn {ty(x["left"])} phải giải ngân trước ngày {han}.{bq} '
                           'Đề nghị chủ đầu tư đẩy nhanh thực hiện, nghiệm thu và làm hồ sơ thanh toán ngay khi có khối lượng.')
            elif p["xl"] in ("Cấp bách", "Mới giao chi tiết") and chua >= 1e6:
                out.append(f'Đã giao trước {ty(x["base"])} để chuẩn bị đầu tư (khảo sát, lập hồ sơ thiết kế, dự toán). '
                           f'Đề nghị chủ đầu tư khẩn trương ký hợp đồng tư vấn, thanh toán phần việc này trước ngày {han}.')
            elif p["xl"] in ("Cấp bách", "Mới giao chi tiết"):
                lam = ("khẩn trương chọn nhà thầu, ký hợp đồng và tạm ứng để sớm có giải ngân" if x["gn"] < 1e6
                       else "khẩn trương thực hiện, nghiệm thu và thanh toán khối lượng hoàn thành")
                out.append(f'Vốn mới giao. Đề nghị chủ đầu tư {lam}. Còn {ty(x["left"])} phải giải ngân trước ngày {han}.{bq}')
            else:
                out.append(f'Đang đạt tiến độ. Còn {ty(x["left"])} phải giải ngân trước ngày {han}.{bq}')
        if p["chua_giao"]:
            out.append("Vốn chưa được giao cho dự án. Đề nghị chủ đầu tư hoàn thiện hồ sơ để UBND phường giao vốn sớm.")
        elif chua >= 1e6:
            out.append(f"Còn {ty(chua)} chưa được giao cho dự án; đề nghị hoàn thiện hồ sơ để UBND phường giao sớm.")
        return " ".join(out)
    for p in cards:
        p["kn"] = kn_da(p)
        p["so"] = so_kn(p["parts"])
    weeks, months, quarters = periods(daily, today, kh_all)
    gmap_all = {g["nhom"]: g for g in groups}
    wk, mo, qu = weeks[-1], months[-1], quarters[-1]
    prev_wk = weeks[-2] if len(weeks) > 1 else None
    tomorrow = today + dt.timedelta(days=1)

    # nhu cầu giải ngân theo tuần (thứ Hai đến Chủ nhật): mức cần của tuần tính cố định từ đầu tuần
    # = vốn còn lại cuối Chủ nhật tuần trước chia cho số tuần còn đến hạn (quy đổi theo ngày làm việc, 5 ngày một tuần)
    monday = today - dt.timedelta(days=today.weekday())
    def wneed(g, mon):
        gn0 = min(cum_on(daily, mon - dt.timedelta(days=1), {g["nhom"]}), g["gn"])
        left0 = max(g["kh"] - gn0 - g["du"], 0)
        nw = workdays(mon, g["due"]) / 5
        return gn0, left0, nw, left0 / max(nw, 1)
    for g in groups:
        gn0, left0, nw, per = wneed(g, monday)
        g["w_left0"], g["w_n"], g["w_need"], g["w_in"] = left0, nw, per, max(g["gn"] - gn0, 0)
        pm = monday - dt.timedelta(days=7)
        if g["giao"] <= pm + dt.timedelta(days=6):
            p0, pl, pn, pp = wneed(g, pm)
            g["p_need"], g["p_in"] = pp, max(gn0 - p0, 0)
        else:
            g["p_need"], g["p_in"] = 0.0, 0.0

    def need(gs):
        left = sum(max(g["kh"] - g["gn"] - g["du"], 0) for g in gs)
        per = sum(g["w_need"] for g in gs)
        return left, per

    # hai khối nguồn vốn
    blk = {}
    for k in ("A", "B"):
        gs = [g for g in groups if g["khoi"] == k]
        kh, gn = sum(g["kh"] for g in gs), sum(g["gn"] for g in gs)
        left, per = need(gs)
        blk[k] = {"gs": gs, "kh": kh, "gn": gn, "tl": gn / kh if kh else 0, "left": left, "per": per,
                  "chua": sum(g["chua"] for g in gs),
                  "n_cb": sum(1 for p in projects if p["khoi"] == k and p["xl"] == "Cấp bách"),
                  "n_ch": sum(1 for p in projects if p["khoi"] == k and p["xl"] == "Chậm tiến độ")}
    subs = {}
    for sk in ("truoc", "sau"):
        gs = [g for g in groups if g["sub"] == sk]
        kh, gn = sum(g["kh"] for g in gs), sum(g["gn"] for g in gs)
        subs[sk] = {"gs": gs, "kh": kh, "gn": gn, "tl": gn / kh if kh else 0, "chua": sum(g["chua"] for g in gs)}
    tot_left, per_day = need(groups)
    w_in_all = sum(g["w_in"] for g in groups)
    p_need_all, p_in_all = sum(g["p_need"] for g in groups), sum(g["p_in"] for g in groups)
    # mức cần đạt theo thời gian, tính từ ngày giao vốn của từng nguồn đến hạn giải ngân của nguồn đó
    cd_all = can_dat(groups, today)
    m_all = cd_all / kh_all if kh_all else 0
    for k in ("A", "B"):
        blk[k]["cd"] = can_dat(blk[k]["gs"], today)
        blk[k]["m"] = blk[k]["cd"] / blk[k]["kh"] if blk[k]["kh"] else 0

    # nhận định: các câu ngắn, mỗi ý một dòng, dễ hiểu với người không làm chuyên môn
    nd = [f'Đến ngày {upd}, phường đã giải ngân <b>{ty(gn_now)}</b> trên tổng kế hoạch {ty(kh_all)}, đạt <b>{pct(rate)}</b>.']
    if kh_all:
        a100 = round(blk["A"]["kh"] / kh_all * 100)
        c100 = round(gn_now / kh_all * 100)
        ca100 = min(round(blk["A"]["gn"] / kh_all * 100), a100, c100)
        nd.append(f'Cứ <b>100 đồng</b> kế hoạch vốn năm 2026 của phường thì có <b>{a100} đồng</b> vốn cấp trên giao (tính vào KPI, phải giải ngân hết trong năm 2026) '
                  f'và <b>{100 - a100} đồng</b> vốn HĐND phường giao. Đến nay đã giải ngân được <b>{c100} đồng</b>, '
                  f'trong đó {ca100} đồng vốn cấp trên giao và {c100 - ca100} đồng vốn HĐND phường giao.')
    if cd_all - gn_now >= 1e6:
        nd.append(f'Theo thời gian đã qua (mỗi nguồn tính từ ngày được giao vốn đến hạn giải ngân), đến nay phải đạt khoảng <b>{pct(m_all)}</b> '
                  f'({ty(cd_all)}). Như vậy phường còn chậm khoảng <b>{ty(cd_all - gn_now)}</b>.')
    else:
        nd.append(f'Theo thời gian đã qua (mỗi nguồn tính từ ngày được giao vốn đến hạn giải ngân), đến nay phải đạt khoảng {pct(m_all)}; phường đang đạt tiến độ.')
    nd.append(f'Vốn cấp trên giao: đạt {pct(blk["A"]["tl"])}, phải đạt {pct(blk["A"]["m"])}. '
              f'Vốn HĐND phường giao: đạt {pct(blk["B"]["tl"])}, phải đạt {pct(blk["B"]["m"])}.')
    nd.append(f'Tuần này ({monday:%d/%m} đến {monday + dt.timedelta(days=6):%d/%m}) cần giải ngân khoảng <b>{ty(per_day)}</b> để kịp hạn; '
              f'đến nay {"mới " if w_in_all < per_day else ""}giải ngân được {ty(w_in_all)}.')
    if blk["A"]["n_cb"]:
        nd.append(f'{blk["A"]["n_cb"]} dự án vốn cấp trên mới giao (chưa đủ {URGENT_DAYS} ngày) cần tập trung giải ngân ngay.')
    if kh_chua:
        nd.append(f'{ty(kh_chua)} vốn HĐND phường bổ sung sau ngày 30/9/2026 đang chờ UBND phường giao cho từng dự án.')
    n_done = [p for p in projects if p["done"]]
    if n_done:
        nd.append(f'{len(n_done)} dự án đã hoàn thành, quyết toán; {vi(sum(p["du"] for p in n_done))} đồng còn dư đã được UBND tỉnh điều chỉnh giảm tại Quyết định số 3598/QĐ-UBND ngày 09/11/2026, không tính vào số phải giải ngân.')
    take = "".join(f"<li>{x}</li>" for x in nd)

    delta = f'Tuần trước {ty(prev_wk["in"])}' if prev_wk is not None else ""

    # thẻ hai khối
    def kcard(cls, label, value, sub, note):
        return (f'<div class="kpi {cls}"><p class="kpi-label">{e(label)}</p><p class="kpi-value">{e(value)}</p>'
                f'<p class="kpi-sub">{e(sub)}</p><p class="kpi-note">{e(note)}</p></div>')
    def split_line(sk):
        x = subs[sk]
        extra = f" · chờ UBND giao chi tiết {ty(x['chua'])}" if x["chua"] else ""
        return (f'<li><span>{e(SUB_B[sk])}</span><b>{pct(x["tl"])}</b>'
                f'<small>{ty(x["gn"])} / {ty(x["kh"])}{e(extra)}</small></li>')
    khoi_cards = "".join([
        kcard("k-red", "Tổng cộng toàn phường", pct(rate), f"{ty(gn_now)} / {ty(kh_all)}",
              f"Còn {ty(tot_left)}" + (f"; trong đó {ty(kh_chua)} chờ UBND giao chi tiết" if kh_chua else "")),
        kcard("k-gold", "A. " + KHOI["A"][0], pct(blk["A"]["tl"]), f"{ty(blk['A']['gn'])} / {ty(blk['A']['kh'])}",
              f"{KHOI['A'][1]}. Còn {ty(blk['A']['left'])}, tuần này cần {ty(blk['A']['per'])}"),
        f'<div class="kpi k-brown"><p class="kpi-label">B. {e(KHOI["B"][0])}</p><p class="kpi-value">{pct(blk["B"]["tl"])}</p>'
        f'<p class="kpi-sub">{ty(blk["B"]["gn"])} / {ty(blk["B"]["kh"])}</p><ul class="kpi-split">{split_line("truoc")}{split_line("sau")}</ul></div>',
    ])

    # nhu cầu mỗi tuần, theo khối
    def wpct(x, n):
        return pct(x / n) if n > 0 else ""
    need_rows = []
    for k in ("A", "B"):
        gg = blk[k]["gs"]
        if not gg:
            continue
        need_rows.append(f'<tr class="grp"><td colspan="7">{k}. {e(KHOI[k][0])}</td></tr>')
        for g in gg:
            need_rows.append(f'<tr><td><b>{e(g["ma"])}.</b> {e(g["short"])}</td><td class="num">{ty(g["w_left0"], False)}</td><td class="num">{g["due"]:%d/%m/%Y}</td>'
                             f'<td class="num">{vi(g["w_n"], 1)}</td><td class="num strong">{ty(g["w_need"], False)}</td><td class="num">{ty(g["w_in"], False)}</td><td class="num">{wpct(g["w_in"], g["w_need"])}</td></tr>')
        wl = sum(g["w_left0"] for g in gg); wi = sum(g["w_in"] for g in gg)
        need_rows.append(f'<tr class="sub"><td>Cộng khối {k}</td><td class="num">{ty(wl, False)}</td><td></td><td></td><td class="num">{ty(blk[k]["per"], False)}</td><td class="num">{ty(wi, False)}</td><td class="num">{wpct(wi, blk[k]["per"])}</td></tr>')
    w_bar = min(100, w_in_all / per_day * 100) if per_day else 0
    w_cmp = (f"Tuần trước ({monday - dt.timedelta(days=7):%d/%m} đến {monday - dt.timedelta(days=1):%d/%m}) cần {ty(p_need_all)}, "
             f"đã giải ngân {ty(p_in_all)}, đạt {wpct(p_in_all, p_need_all)}.") if p_need_all else ""

    # kiến nghị theo nguồn vốn
    def kn_nguon(g):
        base = g["kh"] - g["chua"] - g["du"]
        left = max(base - g["gn"], 0)
        if g["chua_giao"] or base <= 0 or left < 1e6:
            return ""
        od = own_progress(today, g["giao"], g["due"])
        gap = base * od - g["gn"]
        con = (g["due"] - today).days
        out = []
        if g["xl"] == "Chậm tiến độ" and gap >= 1e6:
            out.append(f"Đến nay phải đạt {pct(od)}, còn thiếu {ty(gap)}.")
        elif g["xl"] in ("Cấp bách", "Mới giao chi tiết") and g["chua"]:
            out.append("Phần vốn đã giao để chuẩn bị đầu tư cần ký hợp đồng tư vấn, thanh toán ngay; phần chưa giao cần hoàn thiện hồ sơ để UBND phường giao sớm.")
        elif g["xl"] in ("Cấp bách", "Mới giao chi tiết"):
            out.append("Vốn mới giao, cần khẩn trương chọn nhà thầu, ký hợp đồng, tạm ứng." if g["gn"] < 1e6 else "Vốn mới giao, cần khẩn trương thanh toán khối lượng hoàn thành.")
        if 0 <= con <= 45:
            out.append(f"Hạn giải ngân {g['due']:%d/%m/%Y} (còn {con} ngày), còn {ty(left)} chưa giải ngân, cần thanh toán dứt điểm.")
        if out and g["w_need"] >= 5e7:
            out.append(f"Tuần này cần giải ngân khoảng {ty(g['w_need'])}.")
        return " ".join(out)

    # nguồn vốn, theo khối
    src = []
    for k in ("A", "B"):
        src.append(f'<h3 class="khoi-h"><span class="khoi-tag">{k}</span>{e(KHOI[k][0])}<small>{e(KHOI[k][1])}</small></h3>')
        last_sub = None
        for g in blk[k]["gs"]:
            if g["sub"] and g["sub"] != last_sub:
                x = subs[g["sub"]]
                src.append(f'<p class="sub-h">{e(SUB_B[g["sub"]])}<span>{pct(x["tl"])} · {ty(x["gn"])} / {ty(x["kh"])}</span></p>')
                last_sub = g["sub"]
            n = sum(1 for p in projects if p["nhom"] == g["nhom"])
            b = BADGE[g["xl"]]
            if g["chua_giao"]:
                val, mark = f"{ty(g['gn'])} / {ty(g['kh'])} · HĐND phường phân bổ ngày {g['giao']:%d/%m/%Y}, UBND phường chưa giao chi tiết", ""
            else:
                od = own_progress(today, g["giao"], g["due"])
                val = f"{ty(g['gn'])} / {ty(g['kh'])} · giao từ ngày {g['giao']:%d/%m/%Y}, hạn {g['due']:%d/%m/%Y}"
                if g["chua"]:
                    val += f"; UBND phường đã giao chi tiết {ty(g['kh_gct'])} để chuẩn bị đầu tư, còn {ty(g['chua'])} chờ giao chi tiết"
                if g["du"]:
                    val += f"; {vi(g['du'])} đồng vốn dư sau quyết toán đã được UBND tỉnh điều chỉnh giảm, không tính vào số còn phải giải ngân"
                mark = f'<em style="left:calc({od*100:.2f}% - 1px)" title="Phải đạt đến nay (tính từ ngày giao vốn) {pct(od)}"></em>'
            plan = ""
            for key, (mocs, txt) in KH_GN.items():
                if key in g["nguon"]:
                    mark += "".join(f'<b class="tgt" style="left:calc({r*100:.2f}% - 1px)" title="Mục tiêu {pct(r)} đến {d:%d/%m/%Y}"></b>' for d, r in mocs)
                    plan = f'\n  <p class="src-plan">{e(txt)}</p>'
            src_kn = kn_nguon(g)
            if src_kn:
                plan += f'\n  <p class="src-kn"><b>Kiến nghị:</b> {e(src_kn)}</p>'
            src.append(f'''<div class="src">
  <div class="src-top"><span class="src-name"><span class="src-no">{e(g["ma"])}</span>{e(g["long"])}</span><span class="src-right"><span class="badge badge-{b}">{e(g["xl"])}</span><span class="src-pct">{pct(g["tl"])}</span></span></div>
  <div class="bar" role="img" aria-label="{e(g['long'])}: {pct(g['tl'])}"><i class="{FILL[b]}" style="width:{min(100, g['tl']*100):.2f}%"></i>{mark}</div>
  <p class="src-meta">{e(val)} · {n} dự án<span class="src-cc"> · {vb_link(e(g["basis"]))}</span></p>{plan}
</div>''')

    # thẻ dự án
    tiles = []
    gmap = {g["nhom"]: g for g in groups}

    tid, seen = {}, set()
    for p in cards:
        k = "da-" + slug(p["du_an"])
        if k in seen:
            k += "-" + gmap[p["nhom"]]["ma"].lower()
        seen.add(k)
        tid[id(p)] = k
    same = {}
    for p in cards:
        same.setdefault(pkey(p["du_an"]), []).append(p)

    def xref(p):
        others = [q for q in same[pkey(p["du_an"])] if q is not p]
        if not others:
            return "", ""
        tong = p["kh"] + sum(q["kh"] for q in others)
        links = "; ".join(f'<a href="#{tid[id(q)]}" class="xref-a">{e(gmap[q["nhom"]]["ma"])} · {e(gmap[q["nhom"]]["short"])}</a> {vi(q["kh"])} đồng' for q in others)
        dd = (f'<div class="wide"><dt>Dự án được bố trí vốn từ {len(others) + 1} nguồn</dt><dd>Ngoài {vi(p["kh"])} đồng tại nguồn này, dự án còn được bố trí: {links}. '
              f'Tổng vốn bố trí cho dự án từ các nguồn trên: {vi(tong)} đồng.</dd></div>')
        return f'<span class="tile-multi">Vốn từ {len(others) + 1} nguồn · tổng {ty(tong)}</span>', dd

    def gop(p):
        ps = p["parts"]
        if len(ps) < 2:
            return "", "", ""
        li = []
        for q in ps:
            gq = gmap[q["nhom"]]
            can = gq["basis"].split(";")[0]
            if q["chua_giao"]:
                tt = "chờ UBND phường giao chi tiết"
            elif q.get("chua"):
                tt = f"UBND phường đã giao chi tiết {vi(q['kh_gct'])} đồng, còn {vi(q['chua'])} đồng chờ giao chi tiết"
            else:
                tt = f"đã giao chi tiết, đã giải ngân {vi(q['gn'])} đồng"
            li.append(f'<li><b>{e(gq["ma"])} · {e(gq["short"])}</b> ({e(can)}): {vi(q["kh"])} đồng, {tt}; hạn giải ngân {q["due"]:%d/%m/%Y}.</li>')
        dd = f'<div class="wide"><dt>Vốn theo từng nghị quyết, quyết định</dt><dd><ul class="parts">{"".join(li)}</ul></dd></div>'
        grp = " + ".join(gmap[q["nhom"]]["ma"] for q in ps) + " · " + KHOI["B"][0]
        tag = f'{len(ps)} nguồn vốn' + (f' · chờ giao chi tiết {ty(p["chua"])}' if p.get("chua") else "")
        return grp, f'<span class="tile-multi">{e(tag)}</span>', dd
    da_hist = hist.get("du_an", {})
    da_days = sorted(da_hist)
    d7 = today - dt.timedelta(days=7)

    def gn_on(p, d):
        row = row_on(da_hist, d)
        return float(sum(row.get(pid(q), 0) for q in p["parts"]))

    def tang7(p):
        """Số giải ngân tăng trong 7 ngày qua của thẻ dự án (đồng, không âm) và mức tăng tỷ lệ (theo kế hoạch vốn hiện nay)."""
        if p["chua_giao"] or not p["kh"]:
            return 0.0, 0.0
        dg = max(p["gn"] - gn_on(p, d7), 0.0)
        return dg, dg / p["kh"]

    def d_chip(dg, dp, cls="tile-d"):
        if dg >= 1e6:
            return f'<span class="{cls} up" title="So với ngày {d7:%d/%m/%Y}">▲ {vi(dp * 100, 1)} điểm % · 7 ngày qua</span>'
        return f'<span class="{cls} flat" title="So với ngày {d7:%d/%m/%Y}">Không đổi trong 7 ngày qua</span>'

    def ho_so(p):
        keys = [pid(q) for q in p["parts"]]
        pts, last = [], None
        for d in da_days:
            v = sum(da_hist[d].get(k, 0) for k in keys)
            if v != last:
                pts.append((dt.date.fromisoformat(d), v))
                last = v
        out = ""
        if len(pts) >= 2 and pts[-1][1] > 0:
            d0, d1 = dt.date(2026, 1, 1), max(today, pts[-1][0])
            span = max(1, (d1 - d0).days)
            top = max(p["kh"], pts[-1][1]) or 1
            W, H = 300, 64
            X = lambda d: (d - d0).days / span * W
            Y = lambda v: H - 4 - v / top * (H - 10)
            path = f"M0,{Y(0):.1f}"
            prev = 0
            for d, v in pts:
                path += f" H{X(d):.1f} V{Y(v):.1f}"
                prev = v
            path += f" H{X(d1):.1f}"
            ticks = "".join(f'<line x1="{X(dt.date(2026, m, 1)):.1f}" x2="{X(dt.date(2026, m, 1)):.1f}" y1="{H - 4}" y2="{H}" class="sp-t"/>' for m in (4, 7, 10))
            first = next((d for d, v in pts if v > 0), pts[-1][0])
            out += (f'<div class="wide hs"><dt>Diễn biến giải ngân lũy kế</dt><dd>'
                    f'<svg class="spark" viewBox="0 0 {W} {H}" preserveAspectRatio="none" role="img" aria-label="Lũy kế giải ngân của dự án theo ngày">'
                    f'<line x1="0" x2="{W}" y1="{Y(p["kh"]):.1f}" y2="{Y(p["kh"]):.1f}" class="sp-kh"/>{ticks}'
                    f'<path d="{path} V{Y(0):.1f} H0 Z" class="sp-a"/><path d="{path}" class="sp-l"/></svg>'
                    f'<span class="sp-n">Giải ngân lần đầu ngày {first:%d/%m/%Y}, gần nhất ngày {pts[-1][0]:%d/%m/%Y}; đường chấm là kế hoạch vốn {ty(p["kh"])}.</span></dd></div>')
        vbs = [v for v in VAN_BAN if any(k in gmap[n]["nguon"] for n in p["nhoms"] for k in v["nguon"])
               and (vb_co_tep(v) or os.environ.get("BAN_NHAP", "") == "1")]
        if vbs:
            vbs.sort(key=lambda v: v["ngay"])
            li = "".join(f'<a class="vb-ln{"" if vb_co_tep(v) else " vb-ln0"}" href="#vb-{v["id"]}">Số {e(v["so"])}</a>' for v in vbs)
            out += f'<div class="wide hs"><dt>Văn bản căn cứ của nguồn vốn</dt><dd class="vb-lns">{li}</dd></div>'
        return out

    hoi_cards = []
    for p in cards:
        g = gmap[p["nhom"]]
        grp, multi, xdd = gop(p)
        base_g = p["kh"] - p.get("chua", 0) - p["du"]
        sub = (f'<span class="tile-sub">Đạt {pct(p["gn"] / base_g)} phần đã giao chi tiết</span>'
               if len(p["parts"]) > 1 and p.get("chua") and base_g > 0 and p["gn"] > 0 else "")
        if not grp:
            grp = f'{g["ma"]} · {g["short"]}'
            multi, xdd = xref(p)
        b = BADGE[p["xl"]]
        od = own_progress(today, p["giao"], p["due"])
        od_bar = od * base_g / p["kh"] if (len(p["parts"]) > 1 and p.get("chua") and p["kh"]) else od
        mark = "" if p["chua_giao"] or p["done"] or p["xl"] == MOVED else f'<em style="left:calc({od_bar*100:.2f}% - 1px)"></em>'
        big = pct(p["tl"])
        p["d7g"], p["d7p"] = tang7(p)
        dchip = "" if p["chua_giao"] or p["xl"] == MOVED else d_chip(p["d7g"], p["d7p"])
        th = " tile-th th-cds" if "CĐS" in g["nguon"] else (" tile-th th-mtqg" if "MTQG" in g["nguon"] else "")
        ti = thong_tin(p["du_an"])
        tt_dd = (f'<div class="wide"><dt>Chủ đầu tư</dt><dd>{e(ti["cdt"])}</dd></div><div class="wide"><dt>{LOAI_TM[ti["loai"]]}</dt><dd>{vi(ti["tm"])} đ<span class="cc">{e(ti["cc"])}.</span></dd></div>') if ti else ""
        hoi_cards.append({"id": tid[id(p)], "ten": p["du_an"], "khoi": p["khoi"], "grp": grp, "xl": p["xl"], "b": b,
                          "cdt": CDT_MA.get((ti or {}).get("cdt"), ""), "cdtn": (ti or {}).get("cdt", ""),
                          "kh": round(p["kh"]), "gn": round(p["gn"]), "tl": pct(p["tl"]), "chua": round(p.get("chua", 0) or 0), "du": round(p.get("du", 0) or 0),
                          "giao": f'{p["giao"]:%d/%m/%Y}', "due": f'{p["due"]:%d/%m/%Y}', "od": "" if p["chua_giao"] or p["xl"] == MOVED else pct(od), "pb": p["chua_giao"],
                          "note": p.get("note") or "", "kn": p["kn"],
                          "gap": round(p["so"]["gap"]) if p["xl"] == "Chậm tiến độ" and p["so"]["gap"] >= 1e6 else 0,
                          "moi": p["xl"] in ("Cấp bách", "Mới giao chi tiết") and p["so"]["gn"] < 1e6 and p["so"]["left"] >= 1e6 and (p.get("chua") or 0) < 1e6,
                          "cho": bool(p["chua_giao"] or (p.get("chua") or 0) >= 1e6),
                          "parts": [{"ma": gmap[q["nhom"]]["ma"], "kh": round(q["kh"]), "gn": round(q["gn"]), "due": f'{q["due"]:%d/%m/%Y}'} for q in p["parts"]]})
        cl_ = max(p["kh"] - p["gn"] - p["du"], 0)
        conlai = f'<span class="tile-con">{"không còn kế hoạch vốn" if p["kh"] < 1 else "đã quyết toán" if p["done"] else "còn " + ty(cl_) if cl_ >= 1e6 else "đã giải ngân hết"}</span>'
        tiles.append(f'''<details class="tile tile-{b}{th}" id="{tid[id(p)]}" data-khoi="{p["khoi"]}" data-nhom="{e(" ".join(p["nhoms"]))}" data-xl="{e(p["xl"])}" data-cdt="{CDT_MA.get((thong_tin(p["du_an"]) or {}).get("cdt"), "")}">
  <summary>
    <span class="tile-top"><span class="tile-grp">{e(grp)}</span><span class="badge badge-{b}">{e(p["xl"])}</span></span>
    <span class="tile-name">{e(p["du_an"])}</span>{multi}
    <span class="tile-big">{e(big)}</span>{dchip}{sub}{conlai}
    <span class="bar bar-sm"><i class="{FILL[b]}" style="width:{min(100,p['tl']*100):.2f}%"></i>{mark}</span>
  </summary>
  <dl class="tile-dl">{tt_dd}<div><dt>Kế hoạch vốn</dt><dd>{vi(p["kh"])} đ</dd></div><div><dt>Đã giải ngân</dt><dd>{vi(p["gn"])} đ</dd></div><div><dt>{"Vốn dư đã điều chỉnh giảm" if p["du"] else "Còn lại"}</dt><dd>{vi(p["kh"]-p["gn"])} đ</dd></div>{('<div><dt>Chờ UBND giao chi tiết</dt><dd>' + vi(p["chua"]) + ' đ</dd></div>') if len(p["parts"]) > 1 and p.get("chua") else ''}{('<div><dt>Đã giao chi tiết</dt><dd>' + vi(p["kh_gct"]) + ' đ</dd></div>') if p["kh_gct"] else ''}<div><dt>{"Ngày phân bổ" if p["chua_giao"] else "Ngày giao vốn"}</dt><dd>{p["giao"]:%d/%m/%Y}</dd></div><div><dt>Hạn giải ngân</dt><dd>{p["due"]:%d/%m/%Y}</dd></div>{"" if p["xl"] == MOVED else "<div><dt>Phải đạt đến nay</dt><dd>" + ("" if p["chua_giao"] else pct(od)) + "</dd></div>"}{xdd}{so_do(p["du_an"])}{('<div class="wide"><dt>Tình hình thực hiện</dt><dd>' + e(p["note"]) + '</dd></div>') if p.get("note") else ''}{('<div class="wide kn-da"><dt>Kiến nghị, đôn đốc</dt><dd>' + e(p["kn"]) + '</dd></div>') if p["kn"] else ''}{ho_so(p)}<div class="wide cp-w"><dd><button type="button" class="cp-ln" data-id="{tid[id(p)]}">Sao chép liên kết dự án</button></dd></div></dl>
</details>''')

    # toàn cảnh dự án: lũy kế từng thẻ theo ngày để xem lại số liệu đến một ngày đã qua (biểu đồ chấm)
    tc_cards = []
    for p in cards:
        if not p["kh"]:
            continue
        pts, last = [], None
        for d in da_days:
            v = round(sum(da_hist[d].get(pid(q), 0) for q in p["parts"]))
            if v != last:
                pts.append([d, v])
                last = v
        if not pts or pts[-1][1] != round(p["gn"]):
            pts.append([today.isoformat(), round(p["gn"])])
        pp = [[round(max(q["kh"] - (q.get("chua") or 0) - (q.get("du") or 0), 0)), q["giao"].isoformat(), q["due"].isoformat()]
              for q in p["parts"] if not q["chua_giao"]]
        nguon = (" (nguồn " + gmap[p["nhom"]]["ma"] + ")") if len(same[pkey(p["du_an"])]) > 1 else ""
        tc_cards.append({"id": tid[id(p)], "ten": p["du_an"] + nguon, "khoi": p["khoi"], "kh": round(p["kh"]), "pp": pp,
                         "base": round(max(p["kh"] - (p.get("chua") or 0) - (p.get("du") or 0), 0)),
                         "giao": p["giao"].isoformat(), "due": p["due"].isoformat(), "cg": bool(p["chua_giao"]), "done": bool(p.get("done")), "s": pts})
    tc_dates, d = [], today - dt.timedelta(days=today.weekday() + 1)
    while d >= dt.date(2026, 10, 1) and len(tc_dates) < 12:
        tc_dates.append(d.isoformat())
        d -= dt.timedelta(days=7)
    tc_g = [[round(max(g["kh"] - (g.get("chua") or 0) - (g.get("du") or 0), 0)), g["giao"].isoformat(), g["due"].isoformat()] for g in groups]
    toan_canh = json.dumps({"today": today.isoformat(), "dates": [today.isoformat()] + tc_dates, "urg": URGENT_DAYS, "cards": tc_cards,
                            "gg": tc_g, "kh": round(kh_all)},
                           ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    chips_khoi = "".join(f'<button type="button" class="chip" data-f="khoi" data-v="{k}">{k}. {e(KHOI[k][0])}</button>' for k in ("A", "B"))
    chips_nhom = "".join(f'<button type="button" class="chip" data-f="nhom" data-v="{e(g["nhom"])}">{e(g["ma"])}. {e(g["short"])}</button>' for g in groups)
    # tổng hợp theo chủ đầu tư
    cdts = {}
    for p in projects:
        ti = thong_tin(p["du_an"])
        c = ti["cdt"] if ti else "Chưa xác định chủ đầu tư"
        d = cdts.setdefault(c, {"kh": 0.0, "gn": 0.0, "A": [0.0, 0.0], "B": [0.0, 0.0], "da": set(), "xl": {}})
        d["kh"] += p["kh"]; d["gn"] += p["gn"]; d[p["khoi"]][0] += p["kh"]; d[p["khoi"]][1] += p["gn"]
        d["da"].add(pkey(p["du_an"]))
    for c in cards:
        ti = thong_tin(c["du_an"])
        k = ti["cdt"] if ti else "Chưa xác định chủ đầu tư"
        cdts[k]["xl"][c["xl"]] = cdts[k]["xl"].get(c["xl"], 0) + 1
    for c in cards:
        ti = thong_tin(c["du_an"])
        d = cdts[ti["cdt"] if ti else "Chưa xác định chủ đầu tư"]
        if c["xl"] == "Chậm tiến độ" and c["so"]["gap"] >= 1e6:
            d["gap"] = d.get("gap", 0) + c["so"]["gap"]; d["n_ch"] = d.get("n_ch", 0) + 1
        if c["xl"] in ("Cấp bách", "Mới giao chi tiết") and c["so"]["gn"] < 1e6 and (c.get("chua") or 0) < 1e6:
            d["n_moi"] = d.get("n_moi", 0) + 1
        if c["chua_giao"] or (c.get("chua") or 0) >= 1e6:
            d["n_cho"] = d.get("n_cho", 0) + 1
    def kn_cdt(d):
        out = []
        if d.get("n_ch"):
            out.append(f'{d["n_ch"]} dự án chậm, cần giải ngân thêm {ty(d["gap"])} cho kịp mức phải đạt đến nay')
        if d.get("n_moi"):
            out.append(f'{d["n_moi"]} dự án mới giao vốn chưa giải ngân, cần khẩn trương ký hợp đồng, tạm ứng')
        if d.get("n_cho"):
            out.append(f'{d["n_cho"]} dự án còn vốn chưa được giao, cần hoàn thiện hồ sơ để UBND phường giao sớm')
        t_ = "; ".join(out)
        return t_ + "." if t_ else ""
    cdt_list = sorted(cdts.items(), key=lambda kv: -kv[1]["kh"])
    cdt_cards, cdt_rows = [], []
    for i, (c, d) in enumerate(cdt_list, 1):
        tl = d["gn"] / d["kh"] if d["kh"] else 0
        xl = "đánh giá theo nguồn vốn: " + ", ".join(f"{d['xl'][k]} {k[0].lower() + k[1:]}" for k in BADGE if d["xl"].get(k))
        ab = "; ".join(f"{KHOI[k][0]} {pct(d[k][1] / d[k][0] if d[k][0] else 0)} ({ty(d[k][1])} / {ty(d[k][0])})" for k in ("A", "B") if d[k][0])
        cdt_cards.append(f'''<div class="src cdt-card" data-cdt="{CDT_MA.get(c, "")}">
  <div class="src-top"><span class="src-name"><span class="src-no">{i}</span>{e(c)}</span><span class="src-right"><span class="src-pct">{pct(tl)}</span></span></div>
  <div class="bar" role="img" aria-label="{e(c)}: {pct(tl)}"><i class="fill-cdt" style="width:{min(100, tl*100):.2f}%"></i></div>
  <p class="src-meta">Đã giải ngân {ty(d["gn"])} / {ty(d["kh"])} kế hoạch vốn, còn lại {ty(d["kh"] - d["gn"])} · {len(d["da"])} dự án ({e(xl)})</p>
  <p class="src-meta">{e(ab)}</p>{('<p class="src-kn"><b>Đôn đốc:</b> ' + e(kn_cdt(d)) + '</p>') if kn_cdt(d) else ''}
</div>''')
        cdt_rows.append(f'<tr data-cdt="{e(c)}" data-n="{len(d["da"])}"><td class="center">{i}</td><td>{e(c)}</td><td class="center">{len(d["da"])}</td>'
                        f'<td class="num">{vi(d["kh"] / 1e6)}</td><td class="num">{vi(d["gn"] / 1e6)}</td><td class="num">{pct(tl)}</td><td class="num">{vi((d["kh"] - d["gn"]) / 1e6)}</td>'
                        f'<td class="num">{vi(d["A"][0] / 1e6)}</td><td class="num">{vi(d["A"][1] / 1e6)}</td><td class="num">{vi(d["B"][0] / 1e6)}</td><td class="num">{vi(d["B"][1] / 1e6)}</td></tr>')
    n_da = len({pkey(p["du_an"]) for p in projects})
    cdt_rows.append(f'<tr class="sub"><td></td><td>Tổng cộng</td><td class="center">{n_da}</td><td class="num">{vi(t["kh"] / 1e6)}</td><td class="num">{vi(t["gn"] / 1e6)}</td><td class="num">{pct(t["gn"] / t["kh"] if t["kh"] else 0)}</td><td class="num">{vi((t["kh"] - t["gn"]) / 1e6)}</td>'
                    f'<td class="num">{vi(blk["A"]["kh"] / 1e6)}</td><td class="num">{vi(blk["A"]["gn"] / 1e6)}</td><td class="num">{vi(blk["B"]["kh"] / 1e6)}</td><td class="num">{vi(blk["B"]["gn"] / 1e6)}</td></tr>')
    CDT_MT = {CDT_TT: "Trung tâm Cung ứng dịch vụ sự nghiệp công", CDT_VH: "Phòng Văn hóa - Xã hội"}
    mx_cols = [c for c, _ in cdt_list]
    mx = {}
    for p in projects:
        ti = thong_tin(p["du_an"])
        c = ti["cdt"] if ti else "Chưa xác định chủ đầu tư"
        d = mx.setdefault((p["nhom"], c), {"kh": 0.0, "gn": 0.0, "n": 0, "chua": True, "done": True})
        d["kh"] += p["kh"]; d["gn"] += p["gn"]; d["n"] += 1
        d["chua"] = d["chua"] and p["chua_giao"]; d["done"] = d["done"] and bool(p.get("done"))

    def mx_cell(d, g, extra=""):
        if not d or not d["kh"]:
            return '<td class="mx mx-0" aria-label="Không có vốn"></td>'
        tl = d["gn"] / d["kh"]
        if g is None:
            b = "tot"
        else:
            xl = status(tl, g["khoi"], g["giao"], g["due"], today, d["chua"], d["done"])
            b = BADGE[xl]
        return (f'<td class="mx badge-{b}"{extra} title="{d["n"]} dự án · đã giải ngân {vi(d["gn"])} / {vi(d["kh"])} đồng">'
                f'<b>{pct(tl)}</b><small>{ty(d["gn"], False)} / {ty(d["kh"], False)}</small></td>')
    mx_rows = []
    for k in ("A", "B"):
        gs = [g for g in groups if g["khoi"] == k and g["kh"]]
        if not gs:
            continue
        sums = {c: {"kh": 0.0, "gn": 0.0, "n": 0} for c in mx_cols}
        for g in gs:
            for c in mx_cols:
                d = mx.get((g["nhom"], c))
                if d:
                    sums[c]["kh"] += d["kh"]; sums[c]["gn"] += d["gn"]; sums[c]["n"] += d["n"]
        kt = {"kh": sum(v["kh"] for v in sums.values()), "gn": sum(v["gn"] for v in sums.values()), "n": sum(v["n"] for v in sums.values())}
        mx_rows.append(f'<tr class="mx-k"><th scope="row">{k}. {e(KHOI[k][0])}</th>' + "".join(mx_cell(sums[c], None) for c in mx_cols) + mx_cell(kt, None) + '</tr>')
        for g in gs:
            row_t = {"kh": 0.0, "gn": 0.0, "n": 0, "chua": True, "done": True}
            cells = ""
            for c in mx_cols:
                d = mx.get((g["nhom"], c))
                if d:
                    row_t["kh"] += d["kh"]; row_t["gn"] += d["gn"]; row_t["n"] += d["n"]
                    row_t["chua"] = row_t["chua"] and d["chua"]; row_t["done"] = row_t["done"] and d["done"]
                cells += mx_cell(d, g, f' data-nhom="{e(g["nhom"])}" data-cdt="{CDT_MA.get(c, "")}"' if d and d["kh"] else "")
            dn = ' data-nhom="' + e(g["nhom"]) + '"'
            mx_rows.append(f'<tr><th scope="row"><span class="src-no">{e(g["ma"])}</span>{e(g["short"])}</th>{cells}{mx_cell(row_t, g, dn)}</tr>')
    tot_mx = {c: {"kh": sum(v["kh"] for (n, cc), v in mx.items() if cc == c), "gn": sum(v["gn"] for (n, cc), v in mx.items() if cc == c), "n": sum(v["n"] for (n, cc), v in mx.items() if cc == c)} for c in mx_cols}
    mx_rows.append('<tr class="mx-t"><th scope="row">Tổng cộng</th>' + "".join(mx_cell(tot_mx[c], None, f' data-cdt="{CDT_MA.get(c, "")}"') for c in mx_cols)
                   + mx_cell({"kh": t["kh"], "gn": t["gn"], "n": len(projects)}, None) + '</tr>')
    ma_tran = ('<div class="table-wrap"><table class="mxt"><thead><tr><th>Nguồn vốn</th>' + "".join(f'<th><span class="o-d">{e(CDT_MT.get(c, c))}</span><span class="o-m">{e({"tt": "Trung tâm CƯDVSNC", "vh": "Phòng VH-XH"}.get(CDT_MA.get(c), c))}</span></th>' for c in mx_cols)
               + '<th>Cộng</th></tr></thead><tbody>' + "".join(mx_rows) + '</tbody></table></div>')
    chips_cdt = "".join(f'<button type="button" class="chip" data-f="cdt" data-v="{CDT_MA[c]}">{e(c)}</button>' for c, _ in cdt_list if c in CDT_MA)

    chips_xl = "".join(f'<button type="button" class="chip" data-f="xl" data-v="{k}">{k} · {cnt[k]}</button>' for k in BADGE if cnt[k])

    def tr(x):  # bảng chi tiết: đơn vị triệu đồng, làm tròn
        return vi(x / 1e6)

    def tm_cells(du_an):
        ti = thong_tin(du_an)
        if not ti:
            return '<td class="cdt"></td><td class="num"></td>'
        cdt = CDT_NGAN.get(ti["cdt"], ti["cdt"])
        return (f'<td class="cdt" title="{e(ti["cdt"])}">{e(cdt)}</td>'
                f'<td class="num" title="{e(ti["cc"])}" data-v="{ti["tm"]:.0f}">{tr(ti["tm"])}{DAU_TM[ti["loai"]]}</td>')

    def sub_row(label, x):
        return f'<tr class="sub"><td></td><td>{e(label)}</td><td></td><td></td><td class="num" data-v="{x["kh"]:.0f}">{tr(x["kh"])}</td><td class="num" data-v="{x["gn"]:.0f}">{tr(x["gn"])}</td><td class="num" data-v="{x["tl"]:.6f}">{pct(x["tl"])}</td><td></td><td class="pr"></td></tr>'

    # bản in: thêm tình hình thực hiện, chủ đầu tư và quyết định làm căn cứ dưới tên dự án
    nmap = {pkey(c["du_an"]): c.get("note") or "" for c in cards}

    def pr_sub(du_an):
        ti = thong_tin(du_an)
        if not ti:
            return ""
        return f'<span class="pr-sub">Chủ đầu tư: {e(CDT_NGAN.get(ti["cdt"], ti["cdt"]))}. {e(ti["cc"])}.</span>'

    def pr_note(p):
        return f'<td class="pr pr-note">{e(p.get("note") or nmap.get(pkey(p["du_an"]), ""))}</td>'

    def hd_cells(x, xl=None):
        """Số cộng trên dòng tiêu đề khối, nhóm, nguồn vốn: kế hoạch vốn, đã giải ngân, tỷ lệ, đánh giá."""
        tl = x["gn"] / x["kh"] if x["kh"] else 0
        bd = f'<span class="badge badge-{BADGE[xl]}">{e(xl)}</span>' if xl else ""
        return (f'<td class="cdt"></td><td></td><td class="num" data-v="{x["kh"]:.0f}">{tr(x["kh"])}</td><td class="num" data-v="{x["gn"]:.0f}">{tr(x["gn"])}</td>'
                f'<td class="num" data-v="{tl:.6f}">{pct(tl)}</td><td>{bd}</td><td class="pr"></td>')

    body_rows = []
    for k in ("A", "B"):
        body_rows.append(f'<tr class="khoi"><td colspan="2" class="gl">{k}. {e(KHOI[k][0]).upper()}</td>{hd_cells(blk[k])}</tr>')
        last_sub = None
        for g in blk[k]["gs"]:
            if g["sub"] and g["sub"] != last_sub:
                if last_sub:
                    body_rows.append(sub_row("Cộng " + SUB_B[last_sub].lower(), subs[last_sub]))
                body_rows.append(f'<tr class="grp2"><td colspan="2" class="gl">{e(SUB_B[g["sub"]])}</td>{hd_cells(subs[g["sub"]])}</tr>')
                last_sub = g["sub"]
            body_rows.append(f'<tr class="grp"><td colspan="2" class="gl">{e(g["ma"])}. {e(g["long"])}<span class="pr"> (hạn giải ngân {g["due"]:%d/%m/%Y})</span></td>{hd_cells(g, g["xl"])}</tr>')
            for p in [p for p in projects if p["nhom"] == g["nhom"]]:
                body_rows.append(f'<tr><td class="center">{p["stt"]}</td><td>{e(p["du_an"])}{pr_sub(p["du_an"])}</td>{tm_cells(p["du_an"])}<td class="num" data-v="{p["kh"]:.0f}">{tr(p["kh"])}</td><td class="num" data-v="{p["gn"]:.0f}">{tr(p["gn"])}</td><td class="num" data-v="{p["tl"]:.6f}">{pct(p["tl"])}</td><td><span class="badge badge-{BADGE[p["xl"]]}">{e(p["xl"])}</span></td>{pr_note(p)}</tr>')
        if last_sub:
            body_rows.append(sub_row("Cộng " + SUB_B[last_sub].lower(), subs[last_sub]))
        body_rows.append(sub_row(f"Cộng khối {k}", blk[k]))

    # ---------- bản tin điều hành: dải đầu trang và chuỗi vốn ----------
    du_all = sum(g["du"] for g in groups)
    chua_all = sum(g["chua"] for g in groups)
    gct_all = kh_all - chua_all
    con_lai = max(kh_all - gn_now - du_all, 0)

    def seg_bar(parts):
        tot = sum(v for _, v in parts) or 1
        return '<span class="cbar">' + "".join(f'<i class="{c}" style="width:{v / tot * 100:.2f}%"></i>' for c, v in parts if v > 0) + "</span>"

    def kv(k):
        gs = [g for g in groups if g["khoi"] == k]
        return {"kh": sum(g["kh"] for g in gs), "gn": sum(g["gn"] for g in gs), "chua": sum(g["chua"] for g in gs),
                "du": sum(g["du"] for g in gs)}
    ka, kb = kv("A"), kv("B")
    chain = [
        ("VỐN", "Kế hoạch vốn", ty(kh_all, False), "tỷ đồng", seg_bar([("ca", ka["kh"]), ("cb", kb["kh"])]),
         f'A {ty(ka["kh"], False)} · B {ty(kb["kh"], False)}'),
        ("VỐN", "Đã giao chi tiết", ty(gct_all, False), "tỷ đồng", seg_bar([("ca", ka["kh"] - ka["chua"]), ("cb", kb["kh"] - kb["chua"]), ("cn", chua_all)]),
         f'Chờ UBND giao chi tiết {ty(chua_all, False)}'),
        ("GIẢI NGÂN", "Đã giải ngân", ty(gn_now, False), "tỷ đồng", seg_bar([("ca", ka["gn"]), ("cb", kb["gn"]), ("cn", kh_all - gn_now)]),
         f'Đạt {pct(rate)} · phải đạt {pct(m_all)}'),
        ("GIẢI NGÂN", "Còn phải giải ngân", ty(con_lai, False), "tỷ đồng", seg_bar([("ca", max(ka["kh"] - ka["gn"] - ka["du"], 0)), ("cb", max(kb["kh"] - kb["gn"] - kb["du"], 0))]),
         f'A {ty(max(ka["kh"] - ka["gn"] - ka["du"], 0), False)} · B {ty(max(kb["kh"] - kb["gn"] - kb["du"], 0), False)}'),
        ("TUẦN NÀY", "Cần giải ngân", ty(per_day, False), "tỷ đồng", f'<span class="cbar"><i class="cg" style="width:{min(100, w_in_all / per_day * 100) if per_day else 0:.1f}%"></i></span>',
         f'Đã giải ngân {ty(w_in_all, False)} ({wpct(w_in_all, per_day)})'),
    ]
    heads = []
    for grp in ("VỐN", "GIẢI NGÂN", "TUẦN NÀY"):
        n = sum(1 for c in chain if c[0] == grp)
        heads.append(f'<p class="ch-h ch-{len(heads)}" style="grid-column:span {n * 2 - (1 if grp == "TUẦN NÀY" else 0)}">{grp}</p>')
    cells = []
    for i, (grp, lab, val, unit, bar, note) in enumerate(chain):
        if i:
            cells.append('<span class="ch-ar" aria-hidden="true">→</span>')
        tag, attr = ("a", ' href="#moi-ngay" title="Xem mức cần giải ngân theo từng nguồn"') if grp == "TUẦN NÀY" else ("div", "")
        cells.append(f'<{tag} class="ch-c{" ch-go" if tag == "a" else ""}"{attr}><p class="ch-l">{e(lab)}</p><p class="ch-v">{val}<small>{unit}</small></p>{bar}<p class="ch-n">{e(note)}</p></{tag}>')
    def d_khoi(gs, kh):
        """Mức tăng 7 ngày qua của một khối (hoặc toàn bộ), tính trên kế hoạch vốn hiện nay."""
        ns = {g["nhom"] for g in gs}
        dg = max(sum(g["gn"] for g in gs) - cum_on(daily, d7, ns), 0.0)
        if dg < 1e6:
            return f'<span class="mt-d flat">Không đổi so với ngày {d7:%d/%m}</span>'
        return f'<span class="mt-d up">▲ {vi(dg / kh * 100 if kh else 0, 1)} điểm % so với ngày {d7:%d/%m} · tăng {ty(dg)}</span>'

    def meter(cls, lab, frac, sub, go, mk, dl=""):
        return (f'<a class="bt-mt {cls}" href="{go}"><span class="mt-l">{e(lab)}</span><span class="mt-v">{pct(frac)}</span>'
                f'<span class="bt-bar"><i style="width:{min(frac, 1) * 100:.1f}%"></i><em style="left:{min(mk, 1) * 100:.1f}%" title="Phải đạt đến nay (tính từ ngày giao vốn) {pct(mk)}"></em></span>'
                f'<span class="mt-s">{sub} · phải đạt {pct(mk)}</span>{dl}</a>')

    # nhân tố đáng lên: dự án tăng tỷ lệ nhanh nhất, tăng số vốn nhiều nhất trong 7 ngày qua
    lens = [c for c in cards if not c["chua_giao"] and c["kh"] and c.get("d7g", 0) >= 1e6]
    dang_len = ""
    if lens:
        by_p = sorted(lens, key=lambda c: -c["d7p"])
        by_g = sorted(lens, key=lambda c: -c["d7g"])
        c1 = by_p[0]
        c2 = by_g[0] if by_g[0] is not c1 or len(by_g) < 2 else by_g[1]
        lab2 = "Tăng số vốn nhiều nhất" if c2 is by_g[0] else "Tăng số vốn nhiều thứ hai"
        def dl_cell(k, c, big, sm):
            return (f'<a class="dl-c" href="#{tid[id(c)]}"><span class="dl-k">{k}</span><span class="dl-n">{e(c["du_an"])}</span>'
                    f'<span class="dl-v">{big}</span><span class="dl-s">{sm}</span></a>')
        cells_dl = dl_cell("Tăng tỷ lệ nhanh nhất", c1, f'▲ {vi(c1["d7p"] * 100, 1)} điểm %', f'{pct((c1["gn"] - c1["d7g"]) / c1["kh"])} → {pct(c1["tl"])}')
        cells_dl += dl_cell(lab2, c2, f'▲ {ty(c2["d7g"])}', f'{ty(c2["gn"] - c2["d7g"], False)} → {ty(c2["gn"])}')
        tong7 = sum(c["d7g"] for c in lens)
        cells_dl += (f'<a class="dl-c dl-sum" href="#du-an"><span class="dl-k">Có giải ngân mới</span><span class="dl-v">{len(lens)} dự án</span>'
                     f'<span class="dl-s">cộng {ty(tong7)} trong 7 ngày qua</span></a>')
        dang_len = (f'<div class="dl"><p class="dl-h"><span class="dl-tag">★ NHÂN TỐ ĐÁNG LÊN</span>7 ngày qua ({d7:%d/%m} đến {today:%d/%m/%Y}), so với kế hoạch vốn hiện nay</p>'
                    f'<div class="dl-r">{cells_dl}</div></div>')
    ban_tin = (f'<div class="bt-band"><div class="bt-head"><p class="bt-k">BẢN TIN ĐIỀU HÀNH</p>'
               f'<p class="bt-time"><i></i>Đến nay phải đạt <b>{pct(m_all)}</b> (tính từ ngày giao vốn) · còn {max(0, (DUE_2026 - today).days)} ngày đến 31/01/2027</p></div>'
               f'<div class="bt-mts">'
               + meter("mt-all", "Tổng cộng đã giải ngân", rate, f"{ty(gn_now, False)} / {ty(kh_all, False)} tỷ đồng", "#cap-giao", m_all, d_khoi(groups, kh_all))
               + meter("mt-a", "A. Vốn cấp trên giao", blk["A"]["tl"], f'{ty(blk["A"]["gn"], False)} / {ty(blk["A"]["kh"], False)} tỷ đồng', "#du-an?khoi=A", blk["A"]["m"], d_khoi(blk["A"]["gs"], blk["A"]["kh"]))
               + meter("mt-b", "B. Vốn HĐND phường giao", blk["B"]["tl"], f'{ty(blk["B"]["gn"], False)} / {ty(blk["B"]["kh"], False)} tỷ đồng', "#du-an?khoi=B", blk["B"]["m"], d_khoi(blk["B"]["gs"], blk["B"]["kh"]))
               + '</div></div>' + dang_len +
               f'<div class="chain"><div class="ch-heads">{"".join(heads)}</div><div class="ch-row">{"".join(cells)}</div>'
               f'<p class="ch-leg"><span><i class="ca"></i>Khối A, vốn cấp trên giao</span><span><i class="cb"></i>Khối B, vốn HĐND phường giao</span><span><i class="cn"></i>Chưa giao chi tiết hoặc chưa giải ngân</span></p></div>')

    # ---------- kiến nghị, đôn đốc (Tổng quan): viết ngắn, dễ hiểu với người không làm chuyên môn ----------
    from urllib.parse import quote
    kn = []
    cham = []
    for g in groups:
        base = g["kh"] - g["chua"] - g["du"]
        if g["chua_giao"] or base <= 0 or g["xl"] != "Chậm tiến độ":
            continue
        od = own_progress(today, g["giao"], g["due"])
        gap = base * od - g["gn"]
        if gap >= 1e6:
            cham.append((gap, g, od))
    cham.sort(key=lambda x: -x[0])
    n_cham = cnt.get("Chậm tiến độ", 0)
    if cham:
        ds = "".join(f'<li><a href="#du-an?nhom={quote(g["nhom"])}">{e(g["ma"])} {e(g["short"])}</a>: {("đã đạt " + pct(g["tl"])) if g["gn"] >= 1e6 else "chưa giải ngân"}, '
                     f'phải đạt {pct(od)}, còn thiếu <b>{ty(gap)}</b>.</li>' for gap, g, od in cham)
        kn.append(f'<li><b>Các nguồn vốn đang chậm.</b><ul class="kn-ul">{ds}</ul>'
                  f'Đề nghị chủ đầu tư <a href="#du-an?xl={quote("Chậm tiến độ")}">{n_cham} dự án chậm</a> đẩy nhanh thực hiện, '
                  f'nghiệm thu và làm hồ sơ thanh toán ngay khi có khối lượng, không để dồn đến cuối năm.</li>')
    het = []
    for g in sorted(groups, key=lambda g: g["due"]):
        left = max(g["kh"] - g["chua"] - g["du"] - g["gn"], 0)
        con = (g["due"] - today).days
        if not g["chua_giao"] and 0 <= con <= 45 and left >= 1e6:
            het.append((g, left, con))
    if het:
        hr = "".join(f'<tr><td><a href="#du-an?nhom={quote(g["nhom"])}">{e(g["ma"])} {e(g["short"])}</a></td>'
                     f'<td>{g["due"]:%d/%m/%Y}<small>còn {con} ngày</small></td><td class="num"><b>{vi(left / 1e9, 2)}</b></td></tr>' for g, left, con in het)
        kn.append(f'<li><b>Sắp hết hạn.</b> {len(het)} nguồn vốn sau phải giải ngân xong trong thời hạn. Quá hạn thì số vốn còn lại bị hủy, '
                  f'đề nghị ưu tiên thanh toán dứt điểm.<table class="kn-t"><thead><tr><th>Nguồn vốn</th><th>Hạn giải ngân</th>'
                  f'<th class="num">Chưa giải ngân<br>(tỷ đồng)</th></tr></thead><tbody>{hr}</tbody></table></li>')
    moi = [c for c in cards if c["xl"] in ("Cấp bách", "Mới giao chi tiết") and c["so"]["left"] >= 1e6 and (c.get("chua") or 0) < 1e6]
    if moi:
        chua_gn = sum(1 for c in moi if c["so"]["gn"] < 1e6)
        xs = sorted({c["xl"] for c in moi}, key=list(BADGE).index)
        lk = " và ".join(f'<a href="#du-an?xl={quote(k)}">{sum(1 for c in moi if c["xl"] == k)} dự án {k[0].lower() + k[1:]}</a>' for k in xs)
        kn.append(f'<li><b>Vốn mới giao.</b> {lk} (vốn cấp trên giao chưa đủ {URGENT_DAYS} ngày) còn <b>{ty(sum(c["so"]["left"] for c in moi))}</b>'
                  + (f', {"chưa" if chua_gn == len(moi) else str(chua_gn) + " dự án chưa"} giải ngân' if chua_gn else "")
                  + '. Đề nghị khẩn trương chọn nhà thầu, ký hợp đồng và tạm ứng.</li>')
    if kh_chua >= 1e6:
        han_c = max(g["due"] for g in groups if g["chua"])
        n_cb = sum(1 for c in cards if (c.get("chua") or 0) >= 1e6 and not c["chua_giao"])
        kn.append(f'<li><b>Vốn chưa giao cho dự án.</b> HĐND phường đã bổ sung <b>{ty(kh_chua)}</b> nhưng UBND phường chưa giao cho từng dự án, '
                  f'vì dự án chưa đủ điều kiện (hồ sơ, thủ tục). Đề nghị chủ đầu tư hoàn thiện hồ sơ để được giao sớm (hạn giải ngân {han_c:%d/%m/%Y}).'
                  + (f' Riêng {n_cb} dự án đã được giao trước một phần vốn để khảo sát, lập hồ sơ thiết kế: cần ký hợp đồng tư vấn, thanh toán ngay.' if n_cb else "")
                  + '</li>')
    if per_day >= 1e6 and w_in_all < per_day:
        kn.append(f'<li><b>Tuần này ({monday:%d/%m} đến {monday + dt.timedelta(days=6):%d/%m}).</b> Cần giải ngân khoảng <b>{ty(per_day)}</b> để kịp hạn, '
                  f'đến nay mới được {ty(w_in_all)}. Đề nghị chủ đầu tư làm hồ sơ thanh toán ngay cho khối lượng đã làm xong. '
                  f'<a href="#moi-ngay">Xem theo từng nguồn</a></li>')
    vd = max((g for g in groups if not g["chua_giao"] and g["giao"] > YEAR_START), key=lambda g: g["kh"], default=None)
    vd_txt = (f' Ví dụ nguồn {e(vd["ma"])} giao ngày {vd["giao"]:%d/%m/%Y}, hạn {vd["due"]:%d/%m/%Y}; đến ngày {upd} đã qua '
              f'{pct(own_progress(today, vd["giao"], vd["due"]))} thời gian nên phải giải ngân được {pct(own_progress(today, vd["giao"], vd["due"]))} số vốn.') if vd else ""
    kien_nghi = (f'<div class="kn"><p class="nd-k">Kiến nghị, đôn đốc</p><ol>{"".join(kn)}</ol>'
                 f'<p class="kn-s"><b>Cách tính "phải đạt":</b> mỗi nguồn vốn được chia đều theo thời gian, từ ngày Tỉnh hoặc HĐND phường giao vốn '
                 f'đến hạn giải ngân, với yêu cầu giải ngân hết 100% số vốn được giao.{vd_txt}</p></div>') if kn else ""

    # ---------- kiểm tra số liệu ----------
    checks = []
    n_sheet = len([g for g in groups if g["nhom"] in {"I", "II", "III", "IV", "V"}])
    checks.append((True, "Cộng dự án khớp dòng nhóm nguồn", "Khớp", "Từng nhóm nguồn trên bảng theo dõi: cộng kế hoạch và giải ngân của các dự án bằng dòng nhóm. Lệch thì trang dừng cập nhật."))
    checks.append((True, "Cộng các nhóm khớp dòng Tổng cộng", "Khớp", "Tổng kế hoạch và giải ngân của các nhóm nguồn bằng dòng Tổng cộng của bảng theo dõi. Lệch thì trang dừng cập nhật, giữ số liệu lần trước."))
    last_daily = daily[max(daily)] if daily else {}
    cur_g = {g["nhom"]: round(g["gn"]) for g in groups if g["gn"]}
    ok_h = all(abs(last_daily.get(k, 0) - v) < 1 for k, v in cur_g.items())
    checks.append((ok_h, "Lịch sử giải ngân khớp số hiện tại", "Khớp" if ok_h else "Lệch", f"Lũy kế ngày {dt.date.fromisoformat(max(daily)):%d/%m/%Y} của lịch sử bằng số giải ngân trên bảng theo dõi." if daily else ""))
    da = hist.get("du_an", {})
    n_d, n_ok = 0, 0
    for k in daily:
        if k in da:
            n_d += 1
            sums = {}
            for pk, v in da[k].items():
                sums[pk.split("|")[0]] = sums.get(pk.split("|")[0], 0) + v
            n_ok += all(abs(sums.get(g, 0) - v) < 1 for g, v in daily[k].items())
    checks.append((n_ok == n_d, "Lịch sử theo dự án khớp theo nguồn", f"{n_ok}/{n_d} ngày", "Cộng lũy kế các dự án bằng lũy kế nhóm nguồn tại mọi ngày có số liệu."))
    if MODEL_INFO.get("nq31_gop") is not None:
        checks.append((True, "Không tính trùng vốn bổ sung Nghị quyết 31", f'{MODEL_INFO["nq31_gop"]} dự án',
                       f'Phần vốn bổ sung của {MODEL_INFO["nq31_gop"]} dự án đã giao chi tiết, đã gộp vào nguồn ngân sách phường; {MODEL_INFO["nq31_con"]} dự án còn chờ giao chi tiết.'))
    if MODEL_INFO.get("nq27_du"):
        a, b, n27 = MODEL_INFO["nq27_du"]
        checks.append((True, "Vốn bổ sung Nghị quyết 27 đã giao chi tiết", "Đã giao đủ",
                       f"{vi(a / 1e6)} triệu đồng theo Nghị quyết; bảng theo dõi ghi {vi(b / 1e6)} triệu đồng đã giao chi tiết cho {n27} dự án (gồm phần vốn Nghị quyết 31 và số đã điều chỉnh)."))
    if MODEL_INFO.get("nq27"):
        a, b, c, n27 = MODEL_INFO["nq27"]
        ok27 = abs(a - b) < 1
        checks.append((ok27, "Kế hoạch 10 dự án khớp Nghị quyết 27", "Khớp" if ok27 else "Lệch",
                       f"{vi(a / 1e6)} triệu đồng theo Nghị quyết; bảng theo dõi ghi {vi(c / 1e6)} triệu đồng đã giao chi tiết."))
    sheet_p = [p for p in projects if p["nhom"] in {"I", "II", "III", "IV", "V"}]
    n_ma = sum(1 for p in sheet_p if p.get("ma_da"))
    checks.append((n_ma == len(sheet_p), "Dự án có mã dự án", f"{n_ma}/{len(sheet_p)}", "Mã dự án dùng để ghép số liệu giữa các lần cập nhật."))
    over = [p for p in projects if p["gn"] > p["kh"] + 1e3]
    checks.append((not over, "Không dự án nào giải ngân vượt kế hoạch", "Đạt" if not over else f"{len(over)} dự án", ""))
    age_h = (dt.datetime.now(dt.timezone.utc) - fetched).total_seconds() / 3600
    checks.append((age_h < 30, "Số liệu mới", f'{fetched.astimezone(TZ):%H:%M %d/%m}', "Lấy từ bảng theo dõi thanh toán của Trung tâm Cung ứng dịch vụ sự nghiệp công."))
    n_vb_ok = sum(1 for v in VAN_BAN if vb_co_tep(v))
    checks.append((n_vb_ok == len(VAN_BAN), "Văn bản căn cứ đã có bản ký", f"{n_vb_ok}/{len(VAN_BAN)}", "Nghị quyết, quyết định giao kế hoạch vốn đính tại mục Văn bản."))
    n_pass = sum(1 for c in checks if c[0])
    if os.environ.get("BAN_NHAP", "") != "1":
        for c in checks:
            if not c[0]:
                print("Kiểm tra chưa đạt (không đăng):", c[1], c[2], file=sys.stderr)
        checks = [c for c in checks if c[0]]
    kiem_tra = "".join(f'<div class="kt-c{" kt-bad" if not ok else ""}"><p class="kt-l">{e(lab)}</p><p class="kt-v">{e(val)}</p><p class="kt-n">{e(note)}</p></div>'
                       for ok, lab, val, note in checks)
    kt_sum = f"{n_pass}/{len(checks)}" if os.environ.get("BAN_NHAP", "") == "1" else str(n_pass)

    # ---------- văn bản ----------
    vb_rows = []
    nmap_k = {}
    for g in groups:
        for v in VAN_BAN:
            if any(k in g["nguon"] for k in v["nguon"]):
                nmap_k.setdefault(v["id"], []).append(g["ma"])
    nhap = os.environ.get("BAN_NHAP", "") == "1"
    vb_nh = None
    for v in sorted(VAN_BAN, key=lambda v: (["nq", "qdt", "qdp"].index(v["loai"]), -v["ngay"].toordinal())):
        co = vb_co_tep(v)
        if not co and not nhap:
            continue
        if v["loai"] != vb_nh:
            vb_nh = v["loai"]
            n_nh = sum(1 for x in VAN_BAN if x["loai"] == vb_nh and (vb_co_tep(x) or nhap))
            vb_rows.append(f'<li class="vb-g" data-g="{vb_nh}"><button type="button" aria-expanded="false">{e(VB_LOAI[vb_nh])}<span>{n_nh} văn bản</span></button></li>')
        btn = (f'<a class="vb-b" href="{VB_DIR}/{v["tep"]}" target="_blank" rel="noopener">Xem văn bản</a>'
               + "".join(f'<a class="vb-b vb-b2" href="{VB_DIR}/{f}" target="_blank" rel="noopener">{e(lb)}</a>' for lb, f in v["pl"] if (ROOT / VB_DIR / f).exists())) if co else '<span class="vb-x">Chưa đính bản ký</span>'
        tags = "".join(f'<span class="mtag">{e(m)}</span>' for m in sorted(set(nmap_k.get(v["id"], []))))
        vb_rows.append(f'<li class="vb-i{"" if co else " vb-0"}" id="vb-{v["id"]}" data-loai="{v["loai"]}" data-q="{e((v["so"] + " " + v["ty"] + " " + v["cq"]).lower())}">'
                       f'<div class="vb-m"><span class="vb-t vb-{v["loai"]}">{e(VB_LOAI[v["loai"]])}</span><b>Số {e(v["so"])}</b> ngày {v["ngay"]:%d/%m/%Y}{tags}</div>'
                       + (f'<p class="vb-y">{e(v["ty"])}</p>' if v["ty"] else '<p class="vb-y vb-yx">Trích yếu cập nhật khi đính bản ký.</p>')+f'<div class="vb-f">{btn}</div></li>')
    n_vb, n_vb_tep = len(VAN_BAN), sum(1 for v in VAN_BAN if vb_co_tep(v))
    an = [] if nhap else ['.toc a[data-t="kiem-tra"]', 'section[data-tab="kiem-tra"]', '.kt-chip']
    if not (n_vb_tep or nhap):
        an += ['.toc a[data-t="van-ban"]', 'section[data-tab="van-ban"]']
    vb_an = ('<style>' + ",".join(an) + '{display:none!important}</style>') if an else ""
    vb_dem = f"{n_vb_tep}/{n_vb} văn bản đã có bản ký" if nhap else f"{n_vb_tep} văn bản"
    ban_nhap = os.environ.get("BAN_NHAP", "") == "1"

    hoi = {"upd": upd, "tg": pct(m_all), "tgA": pct(blk["A"]["m"]), "tgB": pct(blk["B"]["m"]), "con_ngay": max(0, (DUE_2026 - today).days),
           "kh": round(t["kh"]), "gn": round(t["gn"]), "can_tuan": round(per_day), "tuan_gn": round(w_in_all),
           "tuan": f"{monday:%d/%m} đến {monday + dt.timedelta(days=6):%d/%m}",
           "groups": [{"ma": g["ma"], "nhom": g["nhom"], "khoi": g["khoi"], "short": g["short"], "long": g["long"], "kh": round(g["kh"]), "gn": round(g["gn"]),
                       "xl": g["xl"], "due": f'{g["due"]:%d/%m/%Y}'} for g in groups if g["kh"]],
           "cards": hoi_cards}
    hoi_json = json.dumps(hoi, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    vals = dict(
        hoi_json=hoi_json, toan_canh=toan_canh,
        vb_an=vb_an, vb_dem=vb_dem,
        ban_tin=ban_tin, ma_tran=ma_tran, kiem_tra=kiem_tra, kt_sum=kt_sum, vb_rows="\n".join(vb_rows), n_vb=n_vb, n_vb_tep=n_vb_tep,
        nhap_bar=('<div class="nhap">BẢN NHÁP · chỉ để xem trước, chưa đưa lên trang chính thức</div>' + nhap_js()) if ban_nhap else "",
        upd=upd, take=take, kien_nghi=kien_nghi, site=SITE_URL, ogv=today.strftime("%Y%m%d"),
        og_desc=e(f"Đến {upd}: đã giải ngân {ty(gn_now)}, đạt {pct(rate)} kế hoạch vốn năm 2026; vốn cấp trên giao đạt {pct(blk['A']['tl'])}; đến nay phải đạt {pct(m_all)}."),
        pattern=HEADER_PATTERN,
        ring1=ring(rate, "ring-gn", "Tổng cộng đã giải ngân", pct(rate), f"{ty(gn_now)} / {ty(kh_all)}", m_all),
        ring_a=ring(blk["A"]["tl"], "ring-a", "A. Vốn cấp trên giao", pct(blk["A"]["tl"]), f"{ty(blk['A']['gn'])} / {ty(blk['A']['kh'])}", blk["A"]["m"]),
        ring_b=ring(blk["B"]["tl"], "ring-b", "B. Vốn HĐND phường giao", pct(blk["B"]["tl"]), f"{ty(blk['B']['gn'])} / {ty(blk['B']['kh'])}", blk["B"]["m"]),
        ring2=ring(tg, "ring-time", "Tiến độ thời gian", pct(tg), f"Còn {max(0,(DUE_2026-today).days)} ngày đến 31/01/2027", small=True),
        kh_ref=ty(kh_ref), tg_pct=pct(tg), k_kh=ty(kh_all), k_chua=ty(kh_chua), k_n=len(projects), k_ng=len(projects) - t["n_chua"],
        k_gn=ty(gn_now), k_left=ty(tot_left), khoi_cards=khoi_cards, urgent_days=URGENT_DAYS,
        w_lbl=e(wk["label"]), w_in=ty(wk["in"]), w_delta=e(delta),
        m_lbl=e(mo["label"]), m_in=ty(mo["in"]), m_prev=e(f'Tháng trước {ty(months[-2]["in"])}' if len(months) > 1 else ""),
        q_lbl=e(qu["label"]), q_in=ty(qu["in"]), q_prev=e(f'Quý trước {ty(quarters[-2]["in"])}' if len(quarters) > 1 else ""),
        y_in=ty(gn_now), y_pct=pct(rate),
        cnt_dat=cnt["Đạt tiến độ"], cnt_cham=cnt["Chậm tiến độ"], cnt_cb=cnt["Cấp bách"], cnt_chua=cnt["Chờ UBND giao chi tiết"], cnt_qt=cnt["Đã quyết toán"], cnt_dc=f", {cnt[MOVED]} đã điều chuyển vốn sang dự án khác" if cnt[MOVED] else "", cnt_new=cnt["Mới giao chi tiết"], b_cut="30/9/2026",
        trend='<div class="o-d">' + trend_svg(daily, today, kh_ref, g_due26) + '</div><div class="o-m">' + trend_m(daily, today, kh_ref, g_due26) + '</div>',
        bars_w=bars_dm(weeks, "Giải ngân theo tuần"), bars_m=bars_dm(months, "Giải ngân theo tháng"), bars_q=bars_dm(quarters, "Giải ngân theo quý"),
        tab_w=period_table(weeks), tab_m=period_table(months), tab_q=period_table(quarters),
        pda_w=proj_panels(weeks, hist, gmap_all, "w"), pda_m=proj_panels(months, hist, gmap_all, "m"), pda_q=proj_panels(quarters, hist, gmap_all, "q"),
        need_rows="\n".join(need_rows), need_left=ty(sum(g["w_left0"] for g in groups), False), need_per=ty(per_day, False), per_day_num=ty(per_day, False), need_in=ty(w_in_all, False), need_pct=wpct(w_in_all, per_day), w_this=f"{monday:%d/%m} đến {monday + dt.timedelta(days=6):%d/%m}", w_in_txt=ty(w_in_all), w_bar=f"{w_bar:.1f}", w_cmp=e(w_cmp),
        sources="\n".join(src), tiles="\n".join(tiles), chips_khoi=chips_khoi, chips_nhom=chips_nhom, chips_xl=chips_xl,
        rows="\n".join(body_rows), cdt_cards="\n".join(cdt_cards), cdt_rows="\n".join(cdt_rows), chips_cdt=chips_cdt, **{"opt_" + k: re.sub(r'<button type="button" class="chip" data-f="\w+" data-v="([^"]*)">(.*?)</button>', r'<option value="\1">\2</option>', v) for k, v in (("khoi", chips_khoi), ("nhom", chips_nhom), ("cdt", chips_cdt), ("xl", chips_xl))}, n_cdt=len(cdt_list), f_kh=vi(t["kh"] / 1e6), f_gn=vi(t["gn"] / 1e6), f_tl=pct(t["gn"] / t["kh"] if t["kh"] else 0), v_kh="%.0f" % t["kh"], v_gn="%.0f" % t["gn"], v_tl="%.6f" % (t["gn"] / t["kh"] if t["kh"] else 0),
    )
    out = (ROOT / "template.html").read_text(encoding="utf-8")
    for k, v in vals.items():
        out = out.replace("%%" + k + "%%", str(v))
    if "%%" in out:
        print("Mẫu trang còn chỗ chưa điền", file=sys.stderr)
        sys.exit(3)
    return out, {"upd": upd, "rate": rate, "tg": m_all, "gn": gn_now, "kh": kh_all, "wk": wk["in"], "per_day": per_day}


# ---------- ảnh xem trước khi chia sẻ ----------
def font(size, bold=True):
    from PIL import ImageFont
    cands = [os.environ.get("OG_FONT", ""), str(ROOT / "fonts/Montserrat.ttf"),
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
    for c in cands:
        if c and pathlib.Path(c).exists():
            f = ImageFont.truetype(c, size)
            try:
                f.set_variation_by_name("Bold" if bold else "Medium")
            except Exception:
                pass
            return f
    return ImageFont.load_default()


def make_og(s):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("Không có Pillow, bỏ qua ảnh xem trước")
        return
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), (246, 250, 252))
    d = ImageDraw.Draw(im)
    for yy in range(H):  # nền sáng chuyển sắc nhẹ
        t = yy / H
        d.line([(0, yy), (W, yy)], fill=tuple(int(a + (b - a) * t) for a, b in zip((251, 253, 254), (236, 245, 240))))
    for i, off in enumerate((0, 60, 120)):
        d.line([(20 + off, H), (230, 360 + off), (440 - off, H)], fill=(226, 200, 184), width=3)
    for k in range(3):
        d.arc([760 + k * 90, 140 + k * 60, 1300 + k * 90, 800 + k * 60], 180, 270, fill=(170, 222, 228), width=4)
    ink, muted, teal = (59, 42, 32), (107, 86, 72), (31, 142, 160)
    ep = ROOT / "emblem.webp"
    if ep.exists():
        em = Image.open(ep).convert("RGBA")
        em.thumbnail((230, 240))
        im.paste(em, (70, 50), em)
        x0 = 340
    else:
        logo = Image.open(ROOT / "logo.png").convert("RGBA")
        logo.thumbnail((270, 180))
        im.paste(logo, (60, 60), logo)
        x0 = 380
    d.text((x0, 70), "UBND PHƯỜNG TÂN LẬP", font=font(30), fill=(46, 158, 71))
    d.text((x0, 114), "Tình hình giải ngân", font=font(54), fill=ink)
    d.text((x0, 180), "vốn đầu tư năm 2026", font=font(54), fill=ink)
    d.text((60, 320), pct(s["rate"]), font=font(150), fill=ink)
    d.text((64, 490), f"đã giải ngân {ty(s['gn'])} / {ty(s['kh'])}", font=font(30, False), fill=muted)
    d.text((760, 350), "Phải đạt đến nay", font=font(30, False), fill=muted)
    d.text((760, 390), pct(s["tg"]), font=font(84), fill=(210, 65, 45))
    d.text((64, 540), f"Cập nhật ngày {s['upd']}", font=font(26, False), fill=teal)
    y = H - 14
    for x in range(W):
        if x < W // 2:
            c = tuple(int(a + (b - a) * x / (W / 2)) for a, b in zip((165, 121, 30), (250, 198, 8)))
        else:
            c = tuple(int(a + (b - a) * (x - W / 2) / (W / 2)) for a, b in zip((33, 110, 52), (59, 184, 68)))
        d.line([(x, y), (x, H)], fill=c)
    im.save(ROOT / "og.png", optimize=True)


def main():
    th = json.loads((ROOT / "tonghop.json").read_text(encoding="utf-8"))
    nq = json.loads((ROOT / "nq27.json").read_text(encoding="utf-8"))
    hp = ROOT / "history.json"
    hist = json.loads(hp.read_text(encoding="utf-8")) if hp.exists() else {"daily": {}}
    fetched = dt.datetime.fromisoformat(th["fetched_at"].replace("Z", "+00:00"))
    cp = ROOT / "cds_mtqg.json"
    cds = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else None
    groups, projects, t = model(th, nq, cds, fetched.astimezone(TZ).date())
    hist = update_history(hist, groups, fetched.astimezone(TZ).date(), projects)
    hp.write_text(json.dumps(hist, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    out, summary = render(groups, projects, t, hist, fetched)
    (ROOT / "index.html").write_text(out, encoding="utf-8")
    make_og(summary)
    print(f"OK: {len(projects)} dự án, kế hoạch {t['kh']:,.0f}, giải ngân {t['gn']:,.0f}, cập nhật {summary['upd']}")


if __name__ == "__main__":
    main()

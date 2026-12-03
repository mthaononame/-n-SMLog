import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def find_col(rows, names):
    if not rows:
        return None
    keys = {key.strip().lower(): key for key in rows[0]}
    return next((keys[name.lower()] for name in names if name.lower() in keys), None)


def number(value):
    try:
        return float(str(value).strip().replace(",", "."))
    except (ValueError, TypeError):
        return None


def to_minutes(value):
    try:
        hour, minute = str(value).strip().split(":")[:2]
        return int(hour) * 60 + int(minute)
    except (ValueError, TypeError, AttributeError):
        return None


def required_column(rows, names, filename):
    result = find_col(rows, names)
    if result is None:
        raise ValueError(f"{filename}: thieu cot {names[0]}")
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Kiem tra ket qua phan xe va tuyen duong TV2"
    )
    parser.add_argument("--routes", required=True, help="File tuyen_ortools.csv")
    parser.add_argument("--orders", required=True, help="File orders.csv")
    parser.add_argument("--vehicles", required=True, help="File vehicles.csv")
    parser.add_argument(
        "--unassigned",
        help="File don_khong_phuc_vu_ortools.csv; bo qua neu kich ban khong co don bi tu choi",
    )
    args = parser.parse_args()

    for file_path in (args.routes, args.orders, args.vehicles):
        if not Path(file_path).is_file():
            print(f"[LOI] Khong tim thay file: {file_path}")
            return 1
    if args.unassigned and not Path(args.unassigned).is_file():
        print(f"[LOI] Da khai bao nhung khong tim thay file: {args.unassigned}")
        return 1

    try:
        routes = read_csv(args.routes)
        orders = read_csv(args.orders)
        vehicles = read_csv(args.vehicles)
        unassigned = read_csv(args.unassigned) if args.unassigned else []
    except (OSError, csv.Error, UnicodeError) as exc:
        print(f"[LOI] Khong doc duoc CSV: {exc}")
        return 1

    if not routes:
        print("[LOI] File routes rong")
        return 1
    if not orders:
        print("[LOI] File orders rong")
        return 1
    if not vehicles:
        print("[LOI] File vehicles rong")
        return 1

    errors = 0
    warnings = 0

    try:
        route_cols = {
            "vehicle": required_column(routes, ["ma_xe"], "routes"),
            "route_depot": required_column(routes, ["kho_xuat_phat"], "routes"),
            "sequence": required_column(routes, ["thu_tu_diem"], "routes"),
            "point": required_column(routes, ["ma_diem"], "routes"),
            "type": required_column(routes, ["loai_diem"], "routes"),
            "start": required_column(routes, ["bat_dau_do"], "routes"),
            "finish": required_column(routes, ["do_xong"], "routes"),
            "deadline": required_column(routes, ["han_giao"], "routes"),
            "weight": required_column(routes, ["khoi_luong_kg"], "routes"),
            "volume": required_column(routes, ["the_tich_m3"], "routes"),
        }
        order_id = required_column(orders, ["ma_don", "ma_don_hang", "order_id", "ma_diem"], "orders")
        order_depot = find_col(orders, ["kho_phuc_vu", "ma_kho", "kho_xuat_phat", "depot_id"])
        vehicle_id = required_column(vehicles, ["ma_xe", "vehicle_id"], "vehicles")
        vehicle_depot = required_column(vehicles, ["ma_kho_quan_ly"], "vehicles")
        capacity_kg = required_column(vehicles, ["tai_trong_kg", "capacity_kg", "suc_chua_kg"], "vehicles")
        capacity_m3 = required_column(vehicles, ["the_tich_m3", "capacity_m3", "dung_tich_m3"], "vehicles")
        shift_end = required_column(vehicles, ["gio_ket_thuc_ca"], "vehicles")
    except ValueError as exc:
        print(f"[LOI] {exc}")
        return 1

    delivery_label = "Điểm giao"
    start_label = "Kho xuất phát"
    end_label = "Kho kết thúc"
    deliveries = [r for r in routes if r[route_cols["type"]].strip() == delivery_label]
    counts = Counter(r[route_cols["point"]].strip() for r in deliveries)
    duplicates = sorted(key for key, count in counts.items() if count > 1)
    if duplicates:
        errors += len(duplicates)
        print("[KHONG DAT] Don bi giao lap:", ", ".join(duplicates))
    else:
        print("[DAT] Khong co don bi giao lap")

    order_lookup = {
        row[order_id].strip(): row
        for row in orders
        if row.get(order_id, "").strip()
    }
    expected = set(order_lookup)
    delivered = set(counts)

    # Don khong phuc vu duoc ghi rieng trong file unassigned do TV2 xuat ra.
    unassigned_id_col = find_col(unassigned, ["ma_don", "ma_don_hang", "order_id"])
    reason_col = find_col(unassigned, ["ly_do", "reason"])
    unassigned_ids = set()
    if unassigned:
        if not unassigned_id_col:
            errors += 1
            print("[KHONG DAT] File unassigned thieu cot ma_don")
        else:
            for row in unassigned:
                oid = row.get(unassigned_id_col, "").strip()
                if not oid:
                    errors += 1
                    print("[KHONG DAT] Co dong unassigned khong co ma_don")
                    continue
                if oid in unassigned_ids:
                    errors += 1
                    print(f"[KHONG DAT] Don {oid} lap trong file unassigned")
                unassigned_ids.add(oid)
                reason = row.get(reason_col, "").strip() if reason_col else ""
                if oid not in expected:
                    errors += 1
                    print(f"[KHONG DAT] Unassigned co ma don khong ton tai: {oid}")
                elif oid in delivered:
                    errors += 1
                    print(f"[KHONG DAT] Don {oid} vua duoc giao vua nam trong unassigned")
                elif reason:
                    print(f"[KHONG PHUC VU - CO LY DO] {oid}: {reason}")
                else:
                    warnings += 1
                    print(f"[CAN KIEM TRA] Don {oid} bi tu choi nhung khong co ly do")

    missing = expected - delivered - unassigned_ids
    extra = delivered - expected
    if missing:
        errors += len(missing)
        print("[KHONG DAT] Don bi bo sot, khong co trong routes va unassigned:", ", ".join(sorted(missing)))
    else:
        print("[DAT] Khong bo sot don (da doi chieu routes va unassigned)")
    if extra:
        errors += len(extra)
        print("[KHONG DAT] Ma don khong co trong orders.csv:", ", ".join(sorted(extra)))

    vehicle_lookup = {row[vehicle_id].strip(): row for row in vehicles}
    groups = defaultdict(list)
    for row in routes:
        groups[row[route_cols["vehicle"]].strip()].append(row)

    for vehicle, rows in sorted(groups.items()):
        rows.sort(key=lambda row: number(row[route_cols["sequence"]]) or 999999)
        starts = [r for r in rows if r[route_cols["type"]].strip() == start_label]
        ends = [r for r in rows if r[route_cols["type"]].strip() == end_label]

        if len(starts) != 1 or len(ends) != 1:
            errors += 1
            print(f"[KHONG DAT] {vehicle}: phai co dung 1 kho xuat phat va 1 kho ket thuc")
        else:
            start_depot = starts[0][route_cols["point"]].strip()
            end_depot = ends[0][route_cols["point"]].strip()
            if start_depot != end_depot:
                errors += 1
                print(f"[KHONG DAT] {vehicle}: khong quay ve dung kho ({start_depot} -> {end_depot})")
            else:
                print(f"[DAT] {vehicle}: quay ve dung kho {start_depot}")

        vehicle_info = vehicle_lookup.get(vehicle)
        if vehicle_info is None:
            errors += 1
            print(f"[KHONG DAT] Xe {vehicle} khong ton tai trong vehicles.csv")
            continue

        managed_depot = vehicle_info[vehicle_depot].strip()
        if starts:
            actual_start_depot = starts[0][route_cols["point"]].strip()
            if actual_start_depot != managed_depot:
                errors += 1
                print(
                    f"[KHONG DAT] {vehicle}: xuat phat sai kho quan ly; "
                    f"xe thuoc {managed_depot}, thuc te {actual_start_depot}"
                )
            else:
                print(f"[DAT] {vehicle}: xuat phat dung kho quan ly {managed_depot}")

        vehicle_deliveries = [r for r in rows if r[route_cols["type"]].strip() == delivery_label]
        total_kg = sum(number(r[route_cols["weight"]]) or 0 for r in vehicle_deliveries)
        total_m3 = sum(number(r[route_cols["volume"]]) or 0 for r in vehicle_deliveries)
        max_kg = number(vehicle_info[capacity_kg])
        max_m3 = number(vehicle_info[capacity_m3])
        print(f"[INFO] {vehicle}: {total_kg:.2f} kg; {total_m3:.2f} m3")
        if max_kg is None or max_m3 is None:
            warnings += 1
            print(f"[CAN KIEM TRA] Khong doc duoc suc chua cua xe {vehicle}")
        else:
            if total_kg > max_kg:
                errors += 1
                print(f"[KHONG DAT] {vehicle}: vuot tai trong {total_kg}/{max_kg} kg")
            if total_m3 > max_m3:
                errors += 1
                print(f"[KHONG DAT] {vehicle}: vuot the tich {total_m3}/{max_m3} m3")

        if ends:
            return_time = to_minutes(ends[0][route_cols["finish"]])
            end_shift = to_minutes(vehicle_info[shift_end])
            if return_time is None or end_shift is None:
                warnings += 1
                print(f"[CAN KIEM TRA] {vehicle}: khong doc duoc gio ve kho hoac gio ket thuc ca")
            elif return_time > end_shift:
                errors += 1
                print(f"[KHONG DAT] {vehicle}: ve kho luc {ends[0][route_cols['finish']]} sau gio ket thuc ca {vehicle_info[shift_end]}")
            else:
                print(f"[DAT] {vehicle}: ve kho truoc gio ket thuc ca")

        for row in rows:
            begin = to_minutes(row[route_cols["start"]])
            finish = to_minutes(row[route_cols["finish"]])
            point = row[route_cols["point"]]
            if begin is None or finish is None:
                warnings += 1
                print(f"[CAN KIEM TRA] Gio khong hop le: {vehicle}/{point}")
            elif finish < begin:
                errors += 1
                print(f"[KHONG DAT] Gio ket thuc truoc gio bat dau: {vehicle}/{point}")
            if row[route_cols["type"]].strip() == delivery_label:
                deadline_text = row[route_cols["deadline"]]
                if "-" in deadline_text:
                    deadline = to_minutes(deadline_text.split("-")[-1])
                    if finish is not None and deadline is not None and finish > deadline:
                        errors += 1
                        print(f"[KHONG DAT] Giao tre: {vehicle}/{point}")

    if order_depot:
        for row in deliveries:
            oid = row[route_cols["point"]].strip()
            source = order_lookup.get(oid)
            if source:
                allowed = {x.strip() for x in source[order_depot].split(";") if x.strip()}
                actual = row[route_cols["route_depot"]].strip()
                if allowed and actual not in allowed:
                    errors += 1
                    print(f"[KHONG DAT] {oid}: kho {actual} khong nam trong kho duoc phep {source[order_depot]}")
    else:
        warnings += 1
        print("[CAN KIEM TRA] orders.csv khong co cot kho_phuc_vu de doi chieu kho cho phep")

    print("\n===== TONG KET =====")
    print(f"So xe: {len(groups)} | So luot giao: {len(deliveries)} | Don khong phuc vu: {len(unassigned_ids)}")
    print(f"So loi: {errors} | Can kiem tra them: {warnings}")
    print("KET LUAN:", "KHONG DAT" if errors else ("CAN KIEM TRA THEM" if warnings else "DAT"))
    return 1 if errors else (0 if warnings == 0 else 1)


if __name__ == "__main__":
    sys.exit(main())

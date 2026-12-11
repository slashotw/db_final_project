"""併發訂票測試：同時送出很多筆訂票，驗證不會超賣。

用法（系統已用 docker compose 啟動，在 backend/ 資料夾執行）：
    uv run python tools/concurrency_test.py --train 0603 --date 2026-12-07 --from TPE --to ZUY

做法：
  1. 先查這個區間還剩幾席（GET /seats）
  2. 同時送出「剩餘席數 + 10」筆單張訂票（用 Barrier 讓所有執行緒同時起跑）
  3. 檢查：成功筆數 = 原本剩餘席數、失敗的都是 409 NO_SEAT、沒有任何座位被賣兩次

只使用 Python 標準函式庫，不需要另外安裝套件。
"""

import argparse
import json
import threading
import urllib.error
import urllib.request
from urllib.parse import urlencode


def call(base_url: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    """送出 HTTP 請求，回傳 (狀態碼, JSON)。"""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        base_url + path, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def main() -> None:
    parser = argparse.ArgumentParser(description="併發訂票測試")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--train", required=True)
    parser.add_argument("--date", required=True)
    parser.add_argument("--from", dest="from_station", required=True)
    parser.add_argument("--to", dest="to_station", required=True)
    parser.add_argument("--user", default="U001")
    args = parser.parse_args()

    # 1. 目前剩幾席
    query = urlencode(
        {
            "train_no": args.train,
            "date": args.date,
            "from_station_id": args.from_station,
            "to_station_id": args.to_station,
        }
    )
    status, seats = call(args.base_url, "GET", f"/seats?{query}")
    if status != 200:
        print("查詢座位失敗：", status, seats)
        return
    remaining = seats["available_seat_count"]
    request_count = remaining + 10
    print(f"區間剩餘 {remaining} 席，同時送出 {request_count} 筆訂票…")

    # 2. 同時送出訂票
    booking_body = {
        "user_id": args.user,
        "train_no": args.train,
        "date": args.date,
        "from_station_id": args.from_station,
        "to_station_id": args.to_station,
        "seat_count": 1,
    }
    results: list[tuple[int, dict]] = []
    results_lock = threading.Lock()
    start_line = threading.Barrier(request_count)  # 所有執行緒到齊後才一起送出

    def book() -> None:
        start_line.wait()
        result = call(args.base_url, "POST", "/bookings", booking_body)
        with results_lock:
            results.append(result)

    threads = [threading.Thread(target=book) for _ in range(request_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    # 3. 檢查結果
    successes = [body for status, body in results if status == 200]
    failures = [(status, body) for status, body in results if status != 200]
    sold_seats = [seat["seat_id"] for body in successes for seat in body["seats"]]
    failure_codes = {f"{status} {body['error']['code']}" for status, body in failures}

    print(f"成功 {len(successes)} 筆，失敗 {len(failures)} 筆，失敗原因：{failure_codes or '無'}")
    print("成功筆數等於剩餘席數：", len(successes) == remaining)
    print("沒有座位被重複賣出：  ", len(sold_seats) == len(set(sold_seats)))


if __name__ == "__main__":
    main()

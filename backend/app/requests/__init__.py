"""請求參數的解析與檢查。

API 層收到的原始參數（query string 或 JSON body）先交給這裡，
檢查格式、必填、組合是否合法（不合法回 422），整理成 dataclass 再交給 services。
需要查資料庫才能判斷的規則（例如使用者是否存在）則在 services 裡檢查。
"""

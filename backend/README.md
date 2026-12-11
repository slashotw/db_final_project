# Mini THSR Backend

FastAPI + PyMySQL 實作的後端。啟動方式見專案根目錄的 [README.md](../README.md)；
每個檔案的用途、API 流程與修改指南見 [docs/DEV_GUIDE.md](../docs/DEV_GUIDE.md)。

## 套件

| 項目 | 使用 |
|---|---|
| 語言 | Python 3.12 |
| 框架 | FastAPI（由 Uvicorn 執行） |
| 資料庫驅動 | PyMySQL（`pymysql[rsa]`，MySQL 8 的登入驗證需要 cryptography） |
| 套件管理 | uv（`pyproject.toml`、`uv.lock`） |
| 格式化 | Ruff |

## 分層

```text
app/
├── api/            路由：定義網址與參數，呼叫 requests 檢查、services 處理，回傳 JSON
├── requests/       請求參數檢查（必填、格式、組合），不合法 raise InvalidParameter（422）
├── services/       商業邏輯：交易、鎖定、配位、組合回應
├── repositories/   SQL（全部參數化），一個類別負責一組資料表
├── responses/      回應格式（dataclass）
└── core/           config（設定）、database（連線與交易）、errors（錯誤格式）、validation（共用檢查）
```

## 常用指令（在 backend/ 執行）

```bash
uv sync                         # 安裝套件到 .venv
uv run python run.py            # 本機啟動後端（需先 docker compose up -d db db-init）
uv run ruff check --fix .       # 檢查程式碼
uv run ruff format .            # 格式化
uv add <套件>                    # 新增套件（會更新 pyproject.toml 與 uv.lock）
```

`.venv/` 是本機的虛擬環境，**不要放進繳交的 zip**。

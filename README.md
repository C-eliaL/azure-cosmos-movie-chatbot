## Cosmic Movie Assistant（Azure Cosmos DB + Azure OpenAI）

這是一個使用 **Azure Cosmos DB for NoSQL** 搭配 **Azure OpenAI** 的電影問答 Chatbot 範例。  
前端介面使用 **Gradio**，可以用自然語言詢問電影相關問題，系統會從向量化的電影資料中搜尋相似內容並生成回覆。

---

### 功能特色

- **電影向量搜尋**：使用 Azure OpenAI Embeddings 將電影描述轉成向量，儲存在 Cosmos DB 向量索引中。
- **語意聊天回覆**：使用 Azure OpenAI Chat Completions 根據搜尋結果生成自然語言回答。
- **聊天快取**：將使用者提問與回答存回 Cosmos DB，後續相似問題可直接命中快取。
- **Gradio Web UI**：提供簡單易用的 Web 介面，可在本機快速體驗。

---

### 系統架構概觀

- **Python / Gradio**：啟動一個簡易的 Web 介面（`app.py`）。
- **Azure Cosmos DB for NoSQL**：
  - `vectorstorecontainer`：存放電影向量資料。
  - `vectorcachecontainer`：存放聊天快取（使用者提問與回答）。
- **Azure OpenAI**：
  - Embeddings：用於將文字轉成向量。
  - Chat Completions：用於產生最終回答。

---

### 環境需求

- Python 3.10+（建議）
- 已建立：
  - Azure Cosmos DB for NoSQL 帳號與資料庫 / 容器
  - Azure OpenAI Resource（並已建立 Embeddings + Chat 模型部署）
- 作業系統：Windows / macOS / Linux 皆可（本範例在 Windows 測試）

---

### 安裝與執行

1. **Clone 專案**

   ```bash
   git clone <your-repo-url>.git
   cd movie_CosmosDB_chat
   ```

2. **建立虛擬環境與安裝套件**

   ```bash
   # 建議使用 venv
   python -m venv .venv
   .venv\Scripts\activate  # Windows
   # 或 source .venv/bin/activate  # Linux / macOS

   pip install -r requirements.txt
   ```

3. **設定環境變數**

   - 複製一份 `.env.example` 為 `.env`：

     ```bash
     cp .env.example .env       # Linux / macOS
     # Windows 可直接在檔案總管內複製改名
     ```

   - 編輯 `.env`，將以下欄位改成你自己的設定：
     - `cosmos_uri`
     - `cosmos_key`
     - `cosmos_database_name`
     - `cosmos_container_name`
     - `cosmos_cache_database_name`
     - `cosmos_cache_container_name`
     - `openai_endpoint`
     - `openai_key`
     - `openai_api_version`
     - `openai_embeddings_deployment`
     - `openai_embeddings_dimensions`
     - `openai_completions_deployment`

4. **（選擇性）匯入電影資料**

   - 專案中會將 `MovieLens-4489-256D.json` 裡的資料載入 Cosmos DB 對應容器。  
   - 若你尚未建立資料，可依 `app.py` 中的 `insert_data()` 流程調整並執行。

5. **啟動服務**

   ```bash
   python app.py
   ```

   啟動後終端機會顯示一個本機網址（例如 `http://127.0.0.1:7860`），  
   用瀏覽器開啟即可開始與 Cosmic Movie Assistant 對話。

---

### 環境變數說明

| 變數名稱                      | 說明 |
|-------------------------------|------|
| `cosmos_uri`                  | Azure Cosmos DB 帳號 URI（含 `https://` 與 `:443/`） |
| `cosmos_key`                  | Cosmos DB Primary Key |
| `cosmos_database_name`        | 儲存電影與快取資料的 Database 名稱（預設 `ragdatabase`） |
| `cosmos_container_name`       | 儲存電影向量資料的 Container 名稱（預設 `vectorstorecontainer`） |
| `cosmos_vector_property_name` | 文件中存放向量欄位的 JSON path（預設 `vector`） |
| `cosmos_cache_database_name`  | 聊天快取使用的 Database 名稱（可與 `cosmos_database_name` 相同） |
| `cosmos_cache_container_name` | 聊天快取使用的 Container 名稱（預設 `vectorcachecontainer`） |
| `cosmos_cache_vector_property_name` | 聊天快取文件向量欄位名稱（預設 `vector`） |
| `openai_endpoint`             | Azure OpenAI Resource Endpoint |
| `openai_key`                  | Azure OpenAI API Key |
| `openai_api_version`          | 呼叫 Azure OpenAI 的 API 版本（例如 `2024-12-01-preview`） |
| `openai_embeddings_deployment`| Embeddings 部署名稱 |
| `openai_embeddings_dimensions`| Embeddings 維度（如 `1536`） |
| `openai_completions_deployment` | Chat Completions 部署名稱 |

---

### GitHub 上傳與 Secrets 命名建議

- **避免外洩機敏資訊**
  - 確認 `.env` 已加入 `.gitignore`，不要 commit 到 GitHub。
  - 上傳時只需包含：
    - `app.py`
    - `requirements.txt`
    - `.env.example`
    - `README.md`
    - 其他非機敏程式 / 資料。

- **若使用 GitHub Secrets（例如搭配 GitHub Actions 部署）建議命名：**

  - Cosmos DB 相關：
    - `AZURE_COSMOS_URI`
    - `AZURE_COSMOS_KEY`
    - `AZURE_COSMOS_DATABASE_NAME`
    - `AZURE_COSMOS_CONTAINER_NAME`
    - `AZURE_COSMOS_CACHE_DATABASE_NAME`
    - `AZURE_COSMOS_CACHE_CONTAINER_NAME`

  - Azure OpenAI 相關：
    - `AZURE_OPENAI_ENDPOINT`
    - `AZURE_OPENAI_API_KEY`
    - `AZURE_OPENAI_API_VERSION`
    - `AZURE_OPENAI_EMBEDDINGS_DEPLOYMENT`
    - `AZURE_OPENAI_EMBEDDINGS_DIMENSIONS`
    - `AZURE_OPENAI_CHAT_DEPLOYMENT`

部署腳本中可以將 Secrets 映射回 `.env` 所需的 key，例如（Bash 範例）：

```bash
echo "cosmos_uri=$AZURE_COSMOS_URI" >> .env
echo "cosmos_key=$AZURE_COSMOS_KEY" >> .env
echo "cosmos_database_name=$AZURE_COSMOS_DATABASE_NAME" >> .env
echo "cosmos_container_name=$AZURE_COSMOS_CONTAINER_NAME" >> .env
echo "cosmos_cache_database_name=$AZURE_COSMOS_CACHE_DATABASE_NAME" >> .env
echo "cosmos_cache_container_name=$AZURE_COSMOS_CACHE_CONTAINER_NAME" >> .env

echo "openai_endpoint=$AZURE_OPENAI_ENDPOINT" >> .env
echo "openai_key=$AZURE_OPENAI_API_KEY" >> .env
echo "openai_api_version=$AZURE_OPENAI_API_VERSION" >> .env
echo "openai_embeddings_deployment=$AZURE_OPENAI_EMBEDDINGS_DEPLOYMENT" >> .env
echo "openai_embeddings_dimensions=$AZURE_OPENAI_EMBEDDINGS_DIMENSIONS" >> .env
echo "openai_completions_deployment=$AZURE_OPENAI_CHAT_DEPLOYMENT" >> .env
```

---

### 後續可考慮的改進

- 增加更多查詢條件（例如年份、導演、演員）。
- 將 UI 美化或整合到既有網站。
- 加入簡單的 logging / monitoring 了解使用情況。


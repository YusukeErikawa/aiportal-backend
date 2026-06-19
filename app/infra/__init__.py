"""外部サービス接続レイヤ（共通基盤の infra/ と同じ責務分割）

LLM・画像生成などの外部 API クライアントを配置する。
Phase C で table_storage.py / blob_storage.py / repositories/ がここに加わる。

- openai_client.py: Azure OpenAI / Gemini のロール別 LLM クライアント
  （旧 services/llm_client.py。基盤の infra/openai_client.py に対応）
- gemini_service.py: Google Gemini 画像生成
"""

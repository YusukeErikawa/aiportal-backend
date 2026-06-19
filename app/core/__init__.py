"""共通基盤整合レイヤ（設定・ログ）

共通基盤リポジトリ（aichat-backend）の core/ と同じ書きっぷりに揃える。
- settings.py: モジュールレベル定数＋環境変数取得ヘルパー
- logging.py: slog（タグ付き print ログ。App Service ログストリーム前提）
"""

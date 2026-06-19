"""HTTP API ルーター

★職種エージェントの追加ではこのパッケージは一切触らない★
（全職種が chat.py の汎用エンドポイントを通り、成果物は capability フラグ＋
artifacts 機構＋artifacts.py の共通ダウンロード API で完結する）

ルーターを追加するのは「チャットUIに収まらない専用画面＋専用APIを持つ
新機能」（ImageEditPage 相当）を作るときのみ。
"""
from . import agents, artifacts, chat, chatrooms, image, presentation, proposal, research

ALL_ROUTERS = [
    agents.router,
    chat.router,
    chatrooms.router,
    artifacts.router,
    presentation.router,
    proposal.router,
    image.router,
    research.router,
]

"""職種エージェント定義パッケージ

★職種エージェントの追加はここに1パッケージ置くだけで完結する★

    definitions/<職種>/
    ├── __init__.py       … AgentDef（職種メタ＋functions 自動収集）
    ├── system.py         … SYSTEM_PROMPT（職種共通）
    └── functions/        … ★機能追加＝ここに .py＋.md を置くだけ★
        ├── __init__.py   … functions/*.py を自動収集（function_loader・編集不要）
        ├── <機能>.py      … FunctionDef（メタ＋capability＋SORT_ORDER＋プロンプト読込）
        └── <機能>.md      … プロンプト本文（コードを触らず微修正可・load_prompt が読む）

各パッケージは ``DEFINITION: AgentDef`` を公開する。職種の発見・登録は
PythonModuleSource（definition_source.py）が、職種内の機能の発見・整列は
function_loader が自動で行うため、import 追記・enum 追記・レジストリ登録などの
手動更新は一切不要。

機能（プレゼン作成など）が複数社の共同開発の単位になるため、1機能=1ファイルで
自己完結させ、共有ファイルでのマージ衝突を避ける設計にしている。

将来 Agent設定/Prompt が DB 外部化された後も、このパッケージは
シード/フォールバック/開発用の定義ソースとして残せる。
"""

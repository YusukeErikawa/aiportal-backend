"""全37機能のAPIテストスクリプト

全エージェント機能に対してHTTPリクエストを送信し、
レスポンスの正当性を検証する。

使用方法:
    python test_all_functions.py
    python test_all_functions.py --base-url http://localhost:8002
    python test_all_functions.py --timeout 60
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import requests

# ---------------------------------------------------------------------------
# 設定
# ---------------------------------------------------------------------------

BASE_URL = "http://localhost:8002"
CHAT_ENDPOINT = "/api/chat"
CHAT_WITH_FILE_ENDPOINT = "/api/chat/with-file"
DEFAULT_TIMEOUT = 30  # 秒
DELAY_BETWEEN_TESTS = 1  # 秒

# テストデータのディレクトリ
TEST_DATA_DIR = Path(__file__).resolve().parent / "test_data"

# ---------------------------------------------------------------------------
# テストケース定義
# ---------------------------------------------------------------------------

TEST_CASES: list[dict] = [
    # ===== 共通エージェント (common) =====
    {
        "name": "打ち合わせ図解",
        "agent_type": "common",
        "function_type": "common_meeting_diagram",
        "message": (
            "以下の議事録を図解してください。\n\n"
            "日時: 2024年9月10日 10:00-11:30\n"
            "参加者: 鈴木部長、佐藤課長、田中主任、山田\n"
            "議題: 新製品Finora NEXTの量産移行判定\n\n"
            "1. 試作評価結果の報告（田中主任）\n"
            "   - 耐久試験: JIS S 1032準拠、全項目合格\n"
            "   - ユーザー評価: 5段階中4.2（目標4.0以上をクリア）\n"
            "   - コスト: 目標原価に対し+3%（材料費の見直しで対応可能）\n"
            "2. 量産ラインの準備状況（佐藤課長）\n"
            "   - 組立ラインの改造は10月末完了予定\n"
            "   - 塗装工程の新色対応は11月上旬に完了\n"
            "3. 判定結果\n"
            "   - 量産移行: 承認（条件付き）\n"
            "   - 条件: 材料費+3%の改善計画を10月15日までに提出\n"
            "4. 次回: 10月20日（量産試作品の確認）"
        ),
        "file": None,
    },

    # ===== 営業エージェント (sales) =====
    {
        "name": "文章要約",
        "agent_type": "sales",
        "function_type": "sales_summarize",
        "message": (
            "以下の議事録を要約してください。決定事項とToDoリストを整理してください。\n\n"
            "日時: 2024年9月15日 14:00-15:30\n"
            "場所: 本社5F会議室A\n"
            "参加者: 田中部長、佐藤課長、鈴木主任、高橋、山田\n"
            "議題: 新製品「Finora NEXT」の販促計画\n\n"
            "1. Q3の販促予算について\n"
            "   - 総額800万円で承認。内訳はデジタル広告400万円、展示会200万円、"
            "カタログ制作100万円、その他100万円。\n"
            "   - 前年比120%の予算配分。デジタルシフトを加速する方針。\n"
            "2. 展示会出展について\n"
            "   - 11月のオフィス環境EXPO（東京ビッグサイト）への出展を決定。\n"
            "   - ブースサイズは6コマ（18m x 6m）、昨年から2コマ増。\n"
            "   - ブースデザインは広報部と連携し10月1日までに確定。\n"
            "3. デジタルマーケティング施策\n"
            "   - LP制作は外注（10月15日公開目標）。佐藤課長がベンダー選定を担当。\n"
            "   - リスティング広告とSNS広告を並行運用。月次レポートを共有。\n"
            "4. カタログ更新\n"
            "   - 新製品を含むカタログ改訂版を10月末に入稿。\n"
            "   - 印刷部数: 5,000部（前回3,000部から増刷）。\n"
            "5. 次回会議\n"
            "   - 10月1日（火）14:00 同会議室にて"
        ),
        "file": None,
    },
    {
        "name": "メール添削",
        "agent_type": "sales",
        "function_type": "sales_email_review",
        "message": (
            "以下のメールを添削してください。相手は大手IT企業の総務部長です。\n\n"
            "件名: オフィス家具のご提案について\n\n"
            "〇〇株式会社\n"
            "総務部 部長 木村様\n\n"
            "お世話になっております。オカムラの山田です。\n\n"
            "先日はお忙しい中、弊社ショールームにお越しいただきありがとうございました。\n"
            "ご覧いただいたFinora NEXTについて、御社のオフィスリニューアル計画に\n"
            "合わせたご提案資料を作成しましたので送付します。\n\n"
            "ご提案のポイントは以下です。\n"
            "・300席分のタスクチェアを Finora NEXT に統一\n"
            "・既存デスクとの色調マッチングを考慮した張地セレクト\n"
            "・3年間のメンテナンスパック付き\n"
            "・見積金額: 約5,940万円（税込）\n\n"
            "ご不明点等ございましたら、お気軽にご連絡ください。\n"
            "来週中にお打ち合わせのお時間をいただけますと幸いです。\n\n"
            "以上、よろしくお願いします。\n\n"
            "山田太郎"
        ),
        "file": None,
    },
    {
        "name": "プレゼンストーリー検討",
        "agent_type": "sales",
        "function_type": "sales_presentation_story",
        "message": (
            "製造業のお客様（従業員500名）向けにオフィスリニューアルを提案します。\n"
            "課題は以下の3点です:\n"
            "1. 築20年のオフィスで家具が老朽化、社員の腰痛訴えが増加\n"
            "2. コロナ後にフリーアドレスを導入したが定着せず、固定席に戻りつつある\n"
            "3. 採用競争力の強化のため、オフィス環境の改善が経営課題に\n\n"
            "プレゼン相手は管理本部長（役員）と総務部長。持ち時間は30分。\n"
            "次のステップとして現地調査の承認を得たいです。"
        ),
        "file": None,
    },
    {
        "name": "プレゼン資料作成",
        "agent_type": "sales",
        "function_type": "sales_presentation_draft",
        "message": (
            "新製品Finora NEXTの社内勉強会用のプレゼン資料を作成してください。\n"
            "対象: 営業部門の全スタッフ（約50名）\n"
            "時間: 20分\n"
            "目的: 新製品の特徴・競合との差別化ポイント・想定顧客への訴求ポイントを共有\n"
            "スライド枚数: 10〜12枚程度\n\n"
            "含めてほしい内容:\n"
            "・製品コンセプトと開発背景\n"
            "・主要スペック（アダプティブ・ポスチャーシステム、サステナブル素材）\n"
            "・競合製品（ハーマンミラー Aeron、スチールケース Leap）との比較\n"
            "・ターゲット顧客像と商談シナリオ\n"
            "・価格戦略と値引きガイドライン"
        ),
        "file": None,
    },
    {
        "name": "商品コメント校閲",
        "agent_type": "sales",
        "function_type": "sales_product_comment",
        "message": (
            "以下のオフィスチェアの商品説明文をWeb掲載用にブラッシュアップしてください。\n"
            "ターゲットは従業員300名規模のIT企業の総務担当者です。\n\n"
            "「Finora NEXT（フィノラ ネクスト）は、先進のアダプティブ・ポスチャー"
            "システムを搭載したエグゼクティブタスクチェアです。3Dセンサーが着座姿勢を"
            "リアルタイムで解析し、ランバーサポートの位置・圧力、座面の傾斜角度を自動調整。"
            "長時間のデスクワークでも疲労を軽減します。フレームには再生アルミニウム85%を"
            "使用し、張地はリサイクルPET素材100%。環境負荷を低減しながら、深澤直人氏との"
            "コラボレーションによるミニマルデザインを実現しました。"
            "価格: 198,000円〜298,000円（税込）」"
        ),
        "file": None,
    },
    {
        "name": "商談ロールプレイング",
        "agent_type": "sales",
        "function_type": "sales_roleplay",
        "message": (
            "以下の設定で商談ロールプレイングをお願いします。あなたが顧客役です。\n\n"
            "【顧客情報】\n"
            "企業: 大手SIer（従業員2,000名）\n"
            "担当: 総務部 施設管理課 課長 斎藤様\n"
            "案件: 本社オフィスの5フロア分のチェア入替（約800脚）\n"
            "背景: 現在のチェアは導入から8年経過、故障が増加中\n"
            "予算: 1億2,000万円（チェア+デスク一部含む）\n"
            "競合: ハーマンミラー、イトーキが提案済み\n"
            "相手の関心: コスト、アフターサポート、導入スケジュール\n\n"
            "私から提案を始めます。\n"
            "「斎藤課長、本日はお時間をいただきありがとうございます。"
            "御社のオフィスチェア入替について、当社からのご提案をさせていただきます。」"
        ),
        "file": None,
    },

    # ===== 研究開発エージェント (rnd) =====
    {
        "name": "新製品コンセプト洗い出し",
        "agent_type": "rnd",
        "function_type": "rnd_concept",
        "message": (
            "在宅勤務とオフィス勤務を併用するハイブリッドワーカー向けの\n"
            "新コンセプトチェアを企画したいです。\n\n"
            "背景:\n"
            "- 在宅勤務は週2-3日が主流、自宅にはダイニングチェアを使う人が多い\n"
            "- オフィスでは固定席がなくなりフリーアドレス化が進行\n"
            "- 持ち運びやすさ、コンパクトさ、自宅インテリアとの調和が求められる\n\n"
            "ターゲット: 25〜40歳のIT系ワーカー、年収600〜1000万円\n"
            "価格帯: 5〜10万円（個人購入を想定）\n"
            "差別化: 既存の高機能チェアは大きくて重い。軽量・コンパクトで\n"
            "デザイン性が高く、かつ8時間着座に耐えるチェアは市場に少ない。"
        ),
        "file": None,
    },
    {
        "name": "試作品テスト計画作成",
        "agent_type": "rnd",
        "function_type": "rnd_test_plan",
        "message": (
            "電動昇降デスク「Swift NEXT」の量産試作が完了しました。\n"
            "以下の仕様でテスト計画を作成してください。\n\n"
            "製品仕様:\n"
            "- 天板サイズ: 1400×700mm\n"
            "- 昇降範囲: 650〜1280mm（電動2モーター駆動）\n"
            "- 耐荷重: 100kg\n"
            "- 昇降速度: 38mm/秒\n"
            "- メモリー機能: 4ポジション記憶\n"
            "- 衝突検知機能搭載\n\n"
            "準拠規格: JIS S 1032:2018、BIFMA X5.5-2014\n"
            "開発段階: 量産試作（DVT: Design Verification Test）\n"
            "テスト期間: 4週間\n"
            "重点評価項目: 昇降耐久性、衝突検知の感度、騒音レベル"
        ),
        "file": None,
    },
    {
        "name": "技術資料翻訳",
        "agent_type": "rnd",
        "function_type": "rnd_translation",
        "message": "添付の英文技術仕様書を日本語に翻訳してください。オフィスチェアの人間工学仕様書です。専門用語は正確に訳してください。",
        "file": "technical_doc_en.txt",
    },
    {
        "name": "特許出願書類作成支援",
        "agent_type": "rnd",
        "function_type": "rnd_patent",
        "message": (
            "添付の先行特許文献調査結果を踏まえて、当社の新しいリクライニング機構"
            "（トーションバー＋流体ダンパー方式）の特許出願に向けた技術要件を整理してください。\n"
            "先行文献との差別化ポイントと、請求項に含めるべき構成要素を提案してください。"
        ),
        "file": "patent_prior_art.txt",
    },
    {
        "name": "製品ライフサイクル評価",
        "agent_type": "rnd",
        "function_type": "rnd_lifecycle",
        "message": (
            "リサイクルPET素材を使用した新しいタスクチェアを企画中です。\n\n"
            "製品概要:\n"
            "- カテゴリ: ミドルクラス タスクチェア\n"
            "- 年間販売目標: 10,000脚\n"
            "- 主要素材: リサイクルPET（張地・背メッシュ）、再生アルミ（ベース）、\n"
            "  リサイクルPP（樹脂カバー類）\n"
            "- 想定製品寿命: 10年\n"
            "- 特記事項: 環境配慮を訴求ポイントとする製品のため、\n"
            "  ライフサイクル全体でのCO2排出量削減を目標\n\n"
            "企画段階から廃棄までのライフサイクル全体のチェックリストを作成してください。"
        ),
        "file": None,
    },

    # ===== 品質保証エージェント (qa) =====
    {
        "name": "品質向上施策提案",
        "agent_type": "qa",
        "function_type": "qa_improvement",
        "message": (
            "オフィスチェアの座面ウレタンのへたりクレームが増加しています。\n"
            "直近3ヶ月で前年比150%のクレームが発生。\n\n"
            "データ:\n"
            "- 対象製品: バロン CP87シリーズ\n"
            "- クレーム件数: 4月12件、5月18件、6月25件（前年同期: 4月8件、5月10件、6月14件）\n"
            "- 主な症状: 使用6ヶ月で座面中央のへたりが顕著、底突き感あり\n"
            "- 使用環境: オフィス（1日8時間使用）が85%、在宅が15%\n\n"
            "原因分析と改善施策を提案してください。"
        ),
        "file": None,
    },
    {
        "name": "製品検査基準作成",
        "agent_type": "qa",
        "function_type": "qa_inspection",
        "message": (
            "新製品のエグゼクティブチェア「Finora NEXT」の最終検査基準を作成してください。\n\n"
            "製品仕様:\n"
            "- ハイバック＋可動ヘッドレスト\n"
            "- ガスシリンダー昇降式（420-520mm）\n"
            "- シンクロリクライニング（5段階ロック）\n"
            "- 4Dアジャストアーム\n"
            "- 3Dセンサー内蔵（アダプティブポスチャーシステム）\n"
            "- 電子制御部品あり\n\n"
            "準拠規格: JIS S 1032:2018、BIFMA X5.1-2017\n"
            "電子部品を含むため、通常のチェアに加えて電気的な検査項目も含めてください。"
        ),
        "file": None,
    },
    {
        "name": "品質トレーニング資料",
        "agent_type": "qa",
        "function_type": "qa_training",
        "message": (
            "新入社員向けに品質管理の基礎研修資料を作成してください。\n"
            "対象: 製造部門に配属される新入社員10名\n"
            "所要時間: 2時間\n"
            "テーマ: QC7つ道具の基礎と実践的な活用方法\n\n"
            "添付の品質管理ガイドラインを参考にしてください。"
        ),
        "file": "quality_training_base.txt",
    },
    {
        "name": "過去事例検索",
        "agent_type": "qa",
        "function_type": "qa_case_search",
        "message": (
            "オフィスチェアのガスシリンダーが使用1年で沈み込むという報告が新たに5件ありました。\n"
            "製品はシルフィー C68シリーズです。\n"
            "添付の過去事例集から類似事例を検索し、対応方針を提案してください。"
        ),
        "file": "quality_case_history.txt",
    },
    {
        "name": "改善・再発防止策",
        "agent_type": "qa",
        "function_type": "qa_prevention",
        "message": (
            "出荷後にオフィスチェアの肘掛けが脱落する不具合が8件発生しました。\n\n"
            "不具合詳細:\n"
            "- 対象製品: Finora NEXT（初期生産ロット、2025年1月製造）\n"
            "- 症状: 使用開始から2週間程度で右肘掛けが座面から外れる\n"
            "- 発生率: 出荷500脚中8件（1.6%）\n"
            "- 原因推定: 組立工程でのネジ締付トルク不足\n"
            "  調査の結果、規定トルク4.0N・mに対し、実測値が2.5〜3.2N・mの範囲\n"
            "- トルクレンチの設定ミス（作業者交代時に設定値がリセットされた可能性）\n\n"
            "なぜなぜ分析を実施し、暫定対策と恒久対策を立案してください。"
        ),
        "file": None,
    },
    {
        "name": "監査計画書作成",
        "agent_type": "qa",
        "function_type": "qa_audit_plan",
        "message": (
            "ISO 9001内部監査の年間計画を作成してください。\n"
            "対象: 本社工場の製造部門（プレス、溶接、塗装、組立、検査の5工程）\n"
            "監査期間: 2025年度（4月〜3月）\n\n"
            "添付の前回監査指摘事項を踏まえ、フォローアップ項目を重点的に計画してください。"
        ),
        "file": "audit_previous_findings.txt",
    },
    {
        "name": "リスク評価",
        "agent_type": "qa",
        "function_type": "qa_risk",
        "message": (
            "新製品Finora NEXTの設計FMEAを実施してください。\n\n"
            "本製品の特徴:\n"
            "- 3Dセンサー内蔵（電子制御系あり）\n"
            "- アダプティブ・ポスチャーシステム（電動調整機構）\n"
            "- リサイクルPET張地（新素材）\n"
            "- 再生アルミフレーム\n"
            "- Bluetooth接続（専用アプリ連携）\n\n"
            "特に電子部品・新素材に起因する故障モードを重点的に評価してください。\n"
            "RPN（リスク優先数）の高い項目から対策を提案してください。"
        ),
        "file": None,
    },
    {
        "name": "監査手続支援",
        "agent_type": "qa",
        "function_type": "qa_audit_support",
        "message": (
            "ISO 9001 第8.4章（外部から提供されるプロセス、製品及びサービスの管理）の\n"
            "監査チェックリストを作成してください。\n"
            "対象部門: 購買部門\n\n"
            "添付の前回監査指摘事項も踏まえて、特に文書管理とサプライヤー管理に\n"
            "重点を置いたチェックリストをお願いします。"
        ),
        "file": "audit_previous_findings.txt",
    },

    # ===== 財務・経理エージェント (finance) =====
    {
        "name": "社内問い合わせ対応",
        "agent_type": "finance",
        "function_type": "finance_inquiry",
        "message": (
            "展示会（オフィス環境EXPO）で使用したサンプル家具（チェア3脚、デスク2台、"
            "合計50万円相当）を、展示会終了後にブースの設営を手伝ってくれた"
            "協力会社に無償提供しました。\n\n"
            "この場合の仕訳と勘定科目を教えてください。\n"
            "また、消費税の取り扱いと、寄附金との区分についても説明をお願いします。\n\n"
            "添付の社内経理ルールも参照してください。"
        ),
        "file": "finance_rules.txt",
    },
    {
        "name": "英語文書翻訳・サマリ",
        "agent_type": "finance",
        "function_type": "finance_translation",
        "message": (
            "以下の海外子会社からの四半期決算レポート（英文）を翻訳・要約してください。\n\n"
            "Q3 FY2024 Financial Summary - Okamura International Inc.\n\n"
            "Revenue: $12.5M (YoY +8.2%), driven by strong demand in ergonomic seating.\n"
            "Gross Margin: 42.3% (prev. 40.1%), improved by favorable product mix.\n"
            "Operating Income: $1.8M (YoY +15.4%), benefiting from cost optimization.\n"
            "SG&A: $3.5M (28.0% of revenue), including $0.3M one-time restructuring.\n"
            "Net Income: $1.2M (YoY +12.1%), EPS $0.45.\n"
            "Cash Position: $5.8M, Operating Cash Flow: $2.1M.\n"
            "Inventory: $4.2M (DOI: 45 days, target 40 days).\n"
            "Key Risks: Raw material cost inflation (steel +12% YoY), "
            "USD/JPY fluctuation impact on COGS.\n\n"
            "主要な業績指標と前年比の増減を重点的に翻訳・解説してください。"
        ),
        "file": None,
    },
    {
        "name": "Excelから報告書作成",
        "agent_type": "finance",
        "function_type": "finance_report",
        "message": (
            "添付の月次売上データ（2024年4月〜2025年3月）から年間の業績報告書を作成してください。\n"
            "以下の分析を含めてください:\n"
            "1. 年間売上の推移と季節性の分析\n"
            "2. 製品カテゴリ別の売上構成比と成長率\n"
            "3. 粗利率の変動要因分析\n"
            "4. 前年比の傾向と異常値の指摘\n"
            "5. 来期の業績見通しへの示唆"
        ),
        "file": "sales_report_data.txt",
    },

    # ===== 生産・製造エージェント (manufacturing) =====
    {
        "name": "製造コスト分析",
        "agent_type": "manufacturing",
        "function_type": "mfg_cost",
        "message": (
            "オフィスチェア「Finora NEXT」スタンダードモデルの製造原価を分析してください。\n\n"
            "現在の原価構成（推定）:\n"
            "- 材料費: 68,000円（構成比58%）\n"
            "  内訳: アルミフレーム 22,000円、メッシュ張地 12,000円、\n"
            "  ウレタンクッション 8,000円、ガスシリンダー 6,000円、\n"
            "  3Dセンサーモジュール 10,000円、その他部品 10,000円\n"
            "- 労務費: 25,000円（構成比21%）\n"
            "- 製造経費: 15,000円（構成比13%）\n"
            "- 物流費: 10,000円（構成比8%）\n"
            "- 合計: 118,000円\n\n"
            "目標原価は110,000円です。8,000円の削減余地を検討してください。"
        ),
        "file": None,
    },
    {
        "name": "効率化余地検討",
        "agent_type": "manufacturing",
        "function_type": "mfg_efficiency",
        "message": (
            "オフィスチェアの組立ラインのタクトタイムが目標を超過しています。\n\n"
            "現状:\n"
            "- 目標タクトタイム: 8分/脚\n"
            "- 実績タクトタイム: 10.5分/脚\n"
            "- ライン構成: 6ステーション（ベース組立→座面組立→背フレーム取付→\n"
            "  アーム取付→調整機構組付→最終検査）\n"
            "- ボトルネック: 調整機構組付ステーション（12分）\n"
            "  → 3Dセンサーのキャリブレーション作業に時間がかかる\n"
            "- 1日の稼働: 8時間（480分）、休憩含む実稼働420分\n"
            "- 目標生産台数: 52脚/日、現状: 40脚/日\n\n"
            "ボトルネック解消と全体最適化の観点で効率化策を提案してください。"
        ),
        "file": None,
    },
    {
        "name": "作業標準書作成",
        "agent_type": "manufacturing",
        "function_type": "mfg_standard",
        "message": (
            "オフィスチェアの座面組立工程の作業標準書を作成してください。\n\n"
            "工程概要:\n"
            "1. モールドウレタンクッションを座面フレームにセット\n"
            "2. 張地（リサイクルPETメッシュ）をクッションに被せる\n"
            "3. タッカー（ステープルガン）で張地を固定（12箇所）\n"
            "4. 張りテンションの確認（テンションゲージで測定）\n"
            "5. 座面裏カバーの取付（スナップフィット4箇所）\n"
            "6. 外観検査（シワ、タルミ、縫い目の確認）\n\n"
            "使用工具: タッカー、テンションゲージ、検査用照明\n"
            "サイクルタイム目標: 4分\n"
            "品質基準: 張りテンション 15±2N、シワ・タルミなし"
        ),
        "file": None,
    },
    {
        "name": "改善提案",
        "agent_type": "manufacturing",
        "function_type": "mfg_kaizen",
        "message": (
            "組立工程で部品の取り出しに時間がかかっています。\n\n"
            "現状の問題:\n"
            "- 部品棚が作業台から3m離れた位置にある\n"
            "- 1サイクルあたり平均4回の部品取り出し動作\n"
            "- 1回の往復で約30秒（歩行+探索+取り出し）\n"
            "- 部品棚は品番順に配置されており、組立順序とは異なる\n"
            "- 類似部品の取り間違いが月に5〜8件発生\n"
            "- 作業スペースの制約あり（通路幅1.2m）\n\n"
            "5S活動とレイアウト改善を軸に改善提案をお願いします。"
        ),
        "file": None,
    },
    {
        "name": "評価レポート",
        "agent_type": "manufacturing",
        "function_type": "mfg_report",
        "message": (
            "添付の製造ライン品質評価データから、3月度の製造品質評価レポートを作成してください。\n"
            "前月比の変動要因分析と、不良率の高い項目への改善提案を含めてください。"
        ),
        "file": "manufacturing_eval_data.txt",
    },

    # ===== サステナビリティ推進エージェント (sustainability) =====
    {
        "name": "環境法規制対応",
        "agent_type": "sustainability",
        "function_type": "sus_regulation",
        "message": (
            "EU市場向けにオフィスチェア「Finora NEXT」を輸出する計画があります。\n\n"
            "製品の特徴:\n"
            "- リサイクルPET張地、再生アルミフレーム\n"
            "- 3Dセンサーモジュール（電子部品含む）\n"
            "- Bluetooth通信モジュール内蔵\n"
            "- リチウムイオン電池搭載（センサー駆動用）\n\n"
            "EU市場で対応すべき環境法規制を網羅的にリストアップしてください。\n"
            "特に電子部品・バッテリーを含む家具として注意すべき規制を重点的にお願いします。"
        ),
        "file": None,
    },
    {
        "name": "社会貢献活動の企画",
        "agent_type": "sustainability",
        "function_type": "sus_csr_plan",
        "message": (
            "工場の端材（木材、金属、布地）を活用した地域貢献活動を企画したいです。\n\n"
            "背景:\n"
            "- 当社工場は地方都市（人口8万人）に立地\n"
            "- 毎月発生する端材: 木材片 約200kg、アルミ端材 約100kg、布地端材 約50kg\n"
            "- 現状は全て産業廃棄物として処理（年間処理コスト約150万円）\n"
            "- 地域の小中学校との連携実績はあるが、CSR活動としての体系化はされていない\n"
            "- SDGsゴール12（つくる責任つかう責任）に貢献する活動にしたい\n\n"
            "年間予算50万円程度で実施可能な企画を3案提案してください。"
        ),
        "file": None,
    },
    {
        "name": "サステナビリティ戦略立案",
        "agent_type": "sustainability",
        "function_type": "sus_strategy",
        "message": (
            "2030年に向けたサステナビリティ中期計画を策定したいです。\n\n"
            "現在の取り組み状況:\n"
            "- GHG排出量: Scope1+2で年間25,000t-CO2（2020年基準で10%削減済み）\n"
            "- Scope3は未算定\n"
            "- リサイクル率: 製造廃棄物の82%をリサイクル\n"
            "- 再エネ導入率: 全電力の15%（本社ビルの太陽光のみ）\n"
            "- CDP評価: B（目標A-以上）\n"
            "- TCFD提言に沿った気候関連情報開示は未実施\n\n"
            "SBT認定取得を目指す場合のロードマップと、\n"
            "マテリアリティの特定方法について提案してください。"
        ),
        "file": None,
    },
    {
        "name": "省エネプロジェクト支援",
        "agent_type": "sustainability",
        "function_type": "sus_energy",
        "message": (
            "本社工場の塗装工程の省エネ施策を検討しています。\n\n"
            "現状:\n"
            "- 塗装工程の年間電力使用量: 約120万kWh（工場全体の30%）\n"
            "- 主な設備: 前処理槽（築20年）、電着塗装槽、粉体塗装ブース、\n"
            "  乾燥炉3基（築15年、ガス式）\n"
            "- 乾燥炉のエネルギー効率が低下（設計効率85%→推定70%）\n"
            "- 電力単価: 18円/kWh、ガス単価: 85円/m3\n\n"
            "乾燥炉の更新を含む省エネ施策と投資回収試算をお願いします。\n"
            "投資予算は最大5,000万円です。"
        ),
        "file": None,
    },

    # ===== 法務エージェント (legal) =====
    {
        "name": "専門用語に沿った文書作成",
        "agent_type": "legal",
        "function_type": "legal_draft",
        "message": (
            "添付の業務委託契約書ドラフトを法的観点からレビューしてください。\n"
            "特に以下の点を重点的に確認してほしいです:\n"
            "1. 損害賠償条項（第8条）の上限設定は適切か\n"
            "2. 知的財産権の帰属（第5条）に問題はないか\n"
            "3. 解除条項（第9条）で当社に不利な点はないか\n"
            "4. 秘密保持条項（第6条）の例外事項は十分か"
        ),
        "file": "legal_draft_sample.txt",
    },
    {
        "name": "法務FAQ作成",
        "agent_type": "legal",
        "function_type": "legal_faq",
        "message": (
            "営業部門向けにNDA（秘密保持契約）締結の手続きに関するFAQを作成してください。\n"
            "対象: 営業部門のスタッフ（法務知識は基礎レベル）\n\n"
            "添付の法務部社内ルールを参考にしてください。\n"
            "特に以下のよくある質問をカバーしてほしいです:\n"
            "- NDAはいつ締結すべきか\n"
            "- 相手方のNDAテンプレートを使ってもよいか\n"
            "- 有効期間はどう設定するか\n"
            "- 締結の承認フローと所要日数\n"
            "- NDAなしで情報交換してしまった場合の対応"
        ),
        "file": "legal_internal_rules.txt",
    },

    # ===== 広報エージェント (pr) =====
    {
        "name": "プレスリリースのアイデア出し",
        "agent_type": "pr",
        "function_type": "pr_press_release",
        "message": (
            "新製品「Finora NEXT」の発売についてプレスリリースを作成したいです。\n\n"
            "製品特徴:\n"
            "- 3Dセンサーによるアダプティブ・ポスチャーシステム搭載\n"
            "- 深澤直人氏とのコラボレーションデザイン\n"
            "- リサイクル素材の積極活用（再生アルミ85%、リサイクルPET100%）\n"
            "- 専用アプリ連携によるコネクテッド機能\n"
            "- 発売日: 2025年1月15日\n"
            "- 価格: 198,000円〜298,000円\n\n"
            "配信先: 日経新聞、業界専門誌（月刊オフィス、近代家具）、Webメディア\n"
            "訴求角度の提案と構成案をお願いします。"
        ),
        "file": None,
    },
    {
        "name": "ソーシャルメディアの投稿編集",
        "agent_type": "pr",
        "function_type": "pr_sns_post",
        "message": (
            "新製品Finora NEXTの発売告知をSNSに投稿したいです。\n\n"
            "ターゲット:\n"
            "- 第一: 経営層・総務担当者（LinkedIn、X）\n"
            "- 第二: デザイン・インテリア関心層（Instagram）\n"
            "- 第三: テックガジェット好き（X、YouTube コミュニティ）\n\n"
            "訴求ポイント: 3Dセンサーによるスマートチェア体験\n"
            "CTA: ショールームへの来場予約\n"
            "ハッシュタグの提案も含めて、各プラットフォーム向けの投稿文を作成してください。"
        ),
        "file": None,
    },
    {
        "name": "ニュースレターの作成",
        "agent_type": "pr",
        "function_type": "pr_newsletter",
        "message": (
            "顧客向けの月次ニュースレター（2025年1月号）を作成してください。\n\n"
            "今月のトピック:\n"
            "1. 新製品「Finora NEXT」発売開始のお知らせ\n"
            "2. ショールームリニューアルオープン（大阪）のレポート\n"
            "3. お客様導入事例: 〇〇銀行様のオフィスリニューアル\n"
            "4. サステナビリティレポート2024の公開\n"
            "5. 1〜3月の展示会・イベント情報\n\n"
            "対象読者: 既存顧客の総務・施設部門担当者\n"
            "文量: A4で2ページ程度"
        ),
        "file": None,
    },
    {
        "name": "メディア対応の準備",
        "agent_type": "pr",
        "function_type": "pr_media_qa",
        "message": (
            "新製品Finora NEXTの発表会に合わせて、メディア対応の想定Q&Aを準備してください。\n"
            "添付の発表会概要資料を参考にしてください。\n\n"
            "取材メディア: 日経新聞、業界専門誌、テレビ東京WBS\n"
            "特に以下の角度からの質問を想定してください:\n"
            "- 価格の妥当性（競合との比較）\n"
            "- 3Dセンサーのプライバシー懸念\n"
            "- サステナブル素材のコスト増がどう価格に反映されているか\n"
            "- 販売目標の達成可能性"
        ),
        "file": "media_briefing.txt",
    },
    {
        "name": "企業ブランディング戦略立案",
        "agent_type": "pr",
        "function_type": "pr_branding",
        "message": (
            "「オフィス家具メーカー」のイメージから「ワークプレイスソリューション企業」\n"
            "へのブランドイメージ転換を図りたいです。\n\n"
            "現状の課題:\n"
            "- 顧客調査でのブランド連想: 「品質は良いがデザインが地味」「価格が高い」\n"
            "- 認知度: 法人向けは80%だが、個人向けは30%\n"
            "- 競合: ハーマンミラー（デザイン性）、イトーキ（コスパ）に各分野で劣後\n"
            "- Finora NEXTの投入をきっかけにリポジショニングを図りたい\n\n"
            "3カ年のブランディング戦略ロードマップを提案してください。"
        ),
        "file": None,
    },
    {
        "name": "店舗キャンペーンの企画書作成",
        "agent_type": "pr",
        "function_type": "pr_campaign",
        "message": (
            "Finora NEXTの発売記念キャンペーンを企画してください。\n\n"
            "目的: 発売初月に500脚の受注を獲得\n"
            "予算: 500万円\n"
            "期間: 2025年1月15日〜2月28日\n"
            "ターゲット: 従業員200〜1,000名の企業の総務・施設部門\n\n"
            "施策として検討したいもの:\n"
            "- ショールームでの体験会\n"
            "- 早期注文特典\n"
            "- 既存顧客の紹介プログラム\n"
            "- Web/SNSとの連動"
        ),
        "file": None,
    },
    {
        "name": "映像制作の構想",
        "agent_type": "pr",
        "function_type": "pr_video_concept",
        "message": (
            "Finora NEXTのプロモーション映像（90秒）を制作したいです。\n\n"
            "配信チャネル: YouTube、Instagram Reels、展示会ブース\n"
            "ターゲット: 30〜50代のビジネスパーソン、設計事務所\n"
            "テーマ: 「座ることが、変わる」\n"
            "訴求ポイント:\n"
            "- 3Dセンサーによる自動調整の動きを視覚的に表現\n"
            "- 深澤直人氏のデザイン哲学\n"
            "- サステナブル素材のストーリー\n"
            "予算感: 500〜800万円（撮影+編集）"
        ),
        "file": None,
    },
    {
        "name": "写真撮影の構想",
        "agent_type": "pr",
        "function_type": "pr_photo_concept",
        "message": (
            "Finora NEXTのカタログ・Web用の商品撮影を企画してください。\n\n"
            "撮影対象: Finora NEXT全8色 + 使用シーン写真\n"
            "使用媒体: 製品カタログ、公式Web、SNS、プレスリリース添付\n"
            "撮影日数: 2日間\n"
            "ロケーション: スタジオ（製品単体）+ 実際のオフィス（使用シーン）\n"
            "世界観: ミニマル、クリーン、プレミアム感\n"
            "参考イメージ: ハーマンミラーのカタログのようなクリーンな撮り方"
        ),
        "file": None,
    },
]


# ---------------------------------------------------------------------------
# テスト結果
# ---------------------------------------------------------------------------

@dataclass
class TestResult:
    """1つのテストケースの実行結果"""
    name: str
    function_type: str
    status: str  # "PASS", "FAIL", "ERROR", "SKIP"
    status_code: int = 0
    response_length: int = 0
    has_artifact: bool = False
    elapsed_ms: int = 0
    note: str = ""


# ---------------------------------------------------------------------------
# テスト実行
# ---------------------------------------------------------------------------

def run_test(
    case: dict,
    base_url: str,
    timeout: int,
) -> TestResult:
    """1つのテストケースを実行する"""
    name = case["name"]
    function_type = case["function_type"]
    file_name = case.get("file")

    try:
        t0 = time.time()

        if file_name:
            # ファイルアップロード付きリクエスト
            file_path = TEST_DATA_DIR / file_name
            if not file_path.exists():
                return TestResult(
                    name=name,
                    function_type=function_type,
                    status="SKIP",
                    note=f"テストファイルが見つかりません: {file_name}",
                )

            with open(file_path, "r", encoding="utf-8") as f:
                file_content = f.read()

            url = f"{base_url}{CHAT_WITH_FILE_ENDPOINT}"
            # multipart/form-data で送信
            resp = requests.post(
                url,
                data={
                    "agent_type": case["agent_type"],
                    "function_type": function_type,
                    "message": case["message"],
                },
                files={
                    "file": (file_name, file_content.encode("utf-8"), "text/plain"),
                },
                timeout=timeout,
            )
        else:
            # 通常のJSONリクエスト
            url = f"{base_url}{CHAT_ENDPOINT}"
            resp = requests.post(
                url,
                json={
                    "agent_type": case["agent_type"],
                    "function_type": function_type,
                    "message": case["message"],
                },
                timeout=timeout,
            )

        elapsed_ms = int((time.time() - t0) * 1000)
        status_code = resp.status_code

        if status_code != 200:
            return TestResult(
                name=name,
                function_type=function_type,
                status="FAIL",
                status_code=status_code,
                elapsed_ms=elapsed_ms,
                note=f"HTTP {status_code}: {resp.text[:200]}",
            )

        data = resp.json()
        response_text = data.get("response", "")
        response_length = len(response_text)
        artifacts = data.get("artifacts", [])
        has_artifact = len(artifacts) > 0

        # レスポンスの検証
        notes: list[str] = []

        if not response_text:
            return TestResult(
                name=name,
                function_type=function_type,
                status="FAIL",
                status_code=status_code,
                response_length=response_length,
                has_artifact=has_artifact,
                elapsed_ms=elapsed_ms,
                note="レスポンスが空です",
            )

        if response_length < 100:
            notes.append(f"レスポンスが短い({response_length}文字)")

        # Excel artifact が期待される機能の検証
        if function_type in ("finance_report", "mfg_report") and has_artifact:
            notes.append("artifact あり")
        elif function_type in ("finance_report", "mfg_report") and not has_artifact:
            notes.append("artifact なし（Excel実装は未完了の可能性）")

        # 打ち合わせ図解は画像artifactの有無をチェック
        if function_type == "common_meeting_diagram":
            if has_artifact:
                notes.append("画像artifact あり")
            else:
                notes.append("画像artifact なし（Gemini未設定の可能性）")

        # プレゼン資料作成はPPTX artifactの有無をチェック
        if function_type == "sales_presentation_draft":
            if has_artifact:
                notes.append("PPTX artifact あり")
            else:
                notes.append("PPTX artifact なし")

        status = "PASS" if response_length >= 100 else "WARN"

        return TestResult(
            name=name,
            function_type=function_type,
            status=status,
            status_code=status_code,
            response_length=response_length,
            has_artifact=has_artifact,
            elapsed_ms=elapsed_ms,
            note="; ".join(notes) if notes else "",
        )

    except requests.exceptions.Timeout:
        return TestResult(
            name=name,
            function_type=function_type,
            status="ERROR",
            note=f"タイムアウト({timeout}秒)",
        )
    except requests.exceptions.ConnectionError:
        return TestResult(
            name=name,
            function_type=function_type,
            status="ERROR",
            note=f"接続エラー: {base_url} に接続できません",
        )
    except Exception as e:
        return TestResult(
            name=name,
            function_type=function_type,
            status="ERROR",
            note=f"例外: {type(e).__name__}: {e}",
        )


def print_separator(char: str = "=", width: int = 120) -> None:
    print(char * width)


def print_results_table(results: list[TestResult]) -> None:
    """結果を表形式で出力する"""
    print()
    print_separator()
    print("テスト結果サマリー")
    print_separator()

    # ヘッダー
    header = f"{'#':>3} | {'機能名':<24} | {'function_type':<30} | {'結果':<6} | {'HTTP':>4} | {'文字数':>7} | {'時間(ms)':>9} | {'備考'}"
    print(header)
    print_separator("-")

    for i, r in enumerate(results, 1):
        # ステータスに応じた表示
        status_display = r.status
        if r.status == "PASS":
            status_display = "PASS"
        elif r.status == "WARN":
            status_display = "WARN"
        elif r.status == "FAIL":
            status_display = "FAIL"
        elif r.status == "ERROR":
            status_display = "ERROR"
        elif r.status == "SKIP":
            status_display = "SKIP"

        http_code = str(r.status_code) if r.status_code else "-"
        resp_len = str(r.response_length) if r.response_length else "-"
        elapsed = str(r.elapsed_ms) if r.elapsed_ms else "-"

        # 備考の長さを制限
        note = r.note[:50] + "..." if len(r.note) > 50 else r.note

        row = f"{i:>3} | {r.name:<24} | {r.function_type:<30} | {status_display:<6} | {http_code:>4} | {resp_len:>7} | {elapsed:>9} | {note}"
        print(row)

    print_separator()

    # 統計
    total = len(results)
    passed = sum(1 for r in results if r.status == "PASS")
    warned = sum(1 for r in results if r.status == "WARN")
    failed = sum(1 for r in results if r.status == "FAIL")
    errors = sum(1 for r in results if r.status == "ERROR")
    skipped = sum(1 for r in results if r.status == "SKIP")

    print(f"\n合計: {total}件")
    print(f"  PASS:  {passed}件")
    if warned:
        print(f"  WARN:  {warned}件")
    if failed:
        print(f"  FAIL:  {failed}件")
    if errors:
        print(f"  ERROR: {errors}件")
    if skipped:
        print(f"  SKIP:  {skipped}件")

    success_rate = (passed + warned) / total * 100 if total > 0 else 0
    print(f"\n成功率: {success_rate:.1f}% ({passed + warned}/{total})")

    total_time_ms = sum(r.elapsed_ms for r in results)
    print(f"合計所要時間: {total_time_ms / 1000:.1f}秒")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="全37機能のAPIテストスクリプト"
    )
    parser.add_argument(
        "--base-url",
        default=BASE_URL,
        help=f"APIのベースURL (デフォルト: {BASE_URL})",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT,
        help=f"リクエストタイムアウト秒数 (デフォルト: {DEFAULT_TIMEOUT})",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DELAY_BETWEEN_TESTS,
        help=f"テスト間のディレイ秒数 (デフォルト: {DELAY_BETWEEN_TESTS})",
    )
    parser.add_argument(
        "--filter",
        type=str,
        default=None,
        help="特定の機能タイプのみテスト (例: sales_summarize,qa_improvement)",
    )
    args = parser.parse_args()

    base_url = args.base_url
    timeout = args.timeout
    delay = args.delay

    # フィルター処理
    cases = TEST_CASES
    if args.filter:
        filter_types = set(args.filter.split(","))
        cases = [c for c in cases if c["function_type"] in filter_types]

    print_separator()
    print(f"AIエージェント 全機能テスト")
    print_separator()
    print(f"API URL:     {base_url}")
    print(f"タイムアウト: {timeout}秒")
    print(f"テスト件数:   {len(cases)}件")
    print(f"テストデータ: {TEST_DATA_DIR}")
    print_separator()

    # サーバー接続確認
    print("\nサーバー接続確認中...")
    try:
        health = requests.get(f"{base_url}/", timeout=5)
        if health.status_code == 200:
            info = health.json()
            print(f"  サーバー稼働中: version={info.get('version')}, git_hash={info.get('git_hash')}")
        else:
            print(f"  警告: ヘルスチェックが HTTP {health.status_code} を返しました")
    except requests.exceptions.ConnectionError:
        print(f"  エラー: {base_url} に接続できません。サーバーが起動していることを確認してください。")
        sys.exit(1)
    except Exception as e:
        print(f"  警告: ヘルスチェック中にエラー: {e}")

    # テスト実行
    results: list[TestResult] = []
    print(f"\nテスト開始 ({len(cases)}件)")
    print_separator("-")

    for i, case in enumerate(cases):
        print(f"\n[{i + 1}/{len(cases)}] {case['name']} ({case['function_type']})...", end="", flush=True)

        result = run_test(case, base_url, timeout)
        results.append(result)

        # 結果を即時表示
        if result.status == "PASS":
            print(f" PASS ({result.response_length}文字, {result.elapsed_ms}ms)")
        elif result.status == "WARN":
            print(f" WARN ({result.response_length}文字, {result.elapsed_ms}ms) - {result.note}")
        elif result.status == "FAIL":
            print(f" FAIL - {result.note}")
        elif result.status == "ERROR":
            print(f" ERROR - {result.note}")
        elif result.status == "SKIP":
            print(f" SKIP - {result.note}")

        # 最後のテスト以外はディレイを入れる
        if i < len(cases) - 1:
            time.sleep(delay)

    # 結果サマリー表示
    print_results_table(results)


if __name__ == "__main__":
    main()

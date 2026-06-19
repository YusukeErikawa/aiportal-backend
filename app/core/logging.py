# ===== ログ出力 =====
# 標準 logging ベース。slog() のシグネチャ・出力形式は print 時代と互換
# （プレフィックス [Storage:...] は基盤由来の固定文字列で、Storage の意味は
# 持たない。基盤との diff 可能性を優先してそのまま維持している）。
import logging

# uvicorn 等が先に設定済みの場合は no-op（basicConfig は既存ハンドラを上書きしない）。
# 出力先は App Service のログストリーム / ローカルコンソール。
logging.basicConfig(level=logging.INFO, format="%(message)s")

_logger = logging.getLogger("app")


def _format(tag: str, args: tuple) -> str:
    """print(f"[Storage:{tag}]", *args) と同じ見た目の1行に整形する"""
    return " ".join([f"[Storage:{tag}]", *(str(a) for a in args)])


def slog(tag: str, *args):
    """情報ログを1行出力する（既存呼び出しのシグネチャ互換）"""
    try:
        _logger.info(_format(tag, args))
    except Exception:
        # ログ出力で落ちるのは本末転倒なので握りつぶす
        pass


def slog_error(tag: str, *args):
    """エラーログを traceback 付きで出力する（except 節内で使う）

    exc_info=True により現在処理中の例外のスタックトレースを自動で付加する。
    traceback.format_exc() を引数で渡す既存スタイルの置き換え先。
    """
    try:
        _logger.error(_format(tag, args), exc_info=True)
    except Exception:
        # ログ出力で落ちるのは本末転倒なので握りつぶす
        pass

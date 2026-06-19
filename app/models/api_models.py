from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from pydantic import BaseModel

# agent_type / function_type は str として受け、存在検証は router/service 層
# （agents.get_agent() の ValueError → HTTP 400/404）で行う。
# Pydantic 層に enum やレジストリ参照を置かないことで、新職種の追加を
# definitions パッケージの追加だけで完結させ、models→agents の循環依存を防ぐ。


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    agent_type: str
    function_type: str  # 機能タイプは文字列として受け取る
    message: str
    context: Optional[str] = None  # ファイル内容など追加コンテキスト
    history: list[ChatMessage] = []
    # 履歴永続化（Oracle）有効時のルームID。未指定の初回チャットはサーバが採番して
    # レスポンスで返す。旧クライアント（未指定）も後方互換で動作する
    room_id: Optional[str] = None
    # プレゼンストーリー検討（提案の型）専用。フロントが保持する現在の proposalJson を
    # AI 参照用コンテキストとして渡す（他機能では未使用）
    current_proposal_json: Optional[dict] = None


class UsageModel(BaseModel):
    """トークン使用量（BaseAgent._convert_response が詰める形）"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ArtifactModel(BaseModel):
    """チャット応答に添付される成果物（PPTX / Excel / 画像）

    type ごとに任意フィールドが異なる:
    - pptx : slide_count
    - image: mime_type
    """
    type: str
    download_id: str
    title: Optional[str] = None
    size: Optional[int] = None
    slide_count: Optional[int] = None
    mime_type: Optional[str] = None


class ChatResponse(BaseModel):
    agent_type: str
    function_type: str  # 機能タイプは文字列として返す
    response: str
    usage: Optional[UsageModel] = None
    artifacts: Optional[list[ArtifactModel]] = None
    # 履歴永続化が有効な場合のみ付与される
    room_id: Optional[str] = None
    message_order: Optional[int] = None
    # プレゼンストーリー検討（提案の型）専用。今回更新された項目の差分
    # （customer/project → field_id → FieldData）。他機能では None
    proposal_diff: Optional[dict] = None


class AgentInfo(BaseModel):
    id: str
    name: str
    description: str
    functions: list[dict]


class HealthResponse(BaseModel):
    status: str
    version: str


class PresentationRequest(BaseModel):
    """PowerPoint生成リクエスト"""
    content: str  # AIが生成したプレゼン内容
    title: str = "プレゼンテーション"
    subtitle: str = ""
    mode: str = "legacy"  # "legacy" (python-pptx) or "pptxgenjs"


@dataclass(slots=True)
class ChatResult:
    """Tool Use 対応の拡張チャット応答（内部 DTO。API へは ChatResponse で返す）"""
    text: str
    usage: dict[str, Any] = field(default_factory=dict)
    artifacts: list[dict[str, Any]] = field(default_factory=list)

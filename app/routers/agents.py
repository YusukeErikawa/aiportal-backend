"""エージェント情報 API（エージェント機構の共通基盤・職種が増えても不変）"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..agents import get_agent, get_all_agents_info
from ..auth import current_user
from ..models import AgentInfo

router = APIRouter()


@router.get("/api/agents")
async def list_agents(user: dict = Depends(current_user)):
    """利用可能なエージェント一覧を取得"""
    return {"agents": get_all_agents_info()}


@router.get("/api/agents/{agent_type}", response_model=AgentInfo)
async def get_agent_info(agent_type: str, user: dict = Depends(current_user)):
    """特定のエージェント情報を取得"""
    try:
        agent = get_agent(agent_type)
        return {
            "id": agent_type,
            "name": agent.agent_name,
            "description": agent.agent_description,
            "functions": agent.available_functions,
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

"""AI Assistant Settings, Approvals, Rules, Runs, and Playground API router."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import TenantContext, require_permission
from app.schemas.ai import (
    AIRunResponse,
    AISettingResponse,
    AISettingUpdate,
    AISuggestRequest,
    AISuggestResponse,
    AITestPlaygroundRequest,
    AITestPlaygroundResponse,
    ApproveDraftRequest,
    AutomationRuleCreate,
    AutomationRuleResponse,
    AutomationRuleUpdate,
    BulkApproveRequest,
    BulkApproveResponse,
    PauseAIRequest,
    PendingApprovalItem,
    RejectDraftRequest,
)
from app.schemas.auth import MessageResponse
from app.services.ai_engine import AIEngineService

router = APIRouter()


@router.get("/settings", response_model=AISettingResponse)
async def get_ai_settings(
    ctx: Annotated[TenantContext, Depends(require_permission("ai.view"))],
    db: AsyncSession = Depends(get_db),
):
    """Get AI automation settings and monthly quota usage for the active business."""
    return await AIEngineService(db, ctx).get_settings_with_usage()


@router.put("/settings", response_model=AISettingResponse)
async def update_ai_settings(
    body: AISettingUpdate,
    ctx: Annotated[TenantContext, Depends(require_permission("ai.configure"))],
    db: AsyncSession = Depends(get_db),
):
    """Update AI automation mode, voice, thresholds, hours, and guardrails."""
    return await AIEngineService(db, ctx).update_settings(body)


@router.post("/pause", response_model=AISettingResponse)
async def pause_ai(
    ctx: Annotated[TenantContext, Depends(require_permission("ai.pause"))],
    body: PauseAIRequest | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Emergency pause: immediately halt all automatic AI replies for the business."""
    return await AIEngineService(db, ctx).pause_ai(body.reason if body else None)


@router.post("/resume", response_model=AISettingResponse)
async def resume_ai(
    ctx: Annotated[TenantContext, Depends(require_permission("ai.pause"))],
    db: AsyncSession = Depends(get_db),
):
    """Resume AI replies after emergency pause."""
    return await AIEngineService(db, ctx).resume_ai()


@router.get("/approvals", response_model=list[PendingApprovalItem])
async def list_pending_approvals(
    ctx: Annotated[TenantContext, Depends(require_permission("ai.view"))],
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """List pending AI draft replies awaiting human approval."""
    return await AIEngineService(db, ctx).list_pending_approvals(limit=limit)


@router.get("/approvals/count")
async def pending_approvals_count(
    ctx: Annotated[TenantContext, Depends(require_permission("ai.view"))],
    db: AsyncSession = Depends(get_db),
):
    """Return count of pending AI reply approvals for badges."""
    return {"count": await AIEngineService(db, ctx).pending_approvals_count()}


@router.post("/approvals/{ai_run_id}/approve")
async def approve_ai_draft(
    ai_run_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.reply"))],
    body: ApproveDraftRequest | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Approve (and optionally edit) a pending AI draft and queue delivery."""
    return await AIEngineService(db, ctx).approve_draft(
        ai_run_id, edited_reply=body.edited_reply if body else None
    )


@router.post("/approvals/{ai_run_id}/reject")
async def reject_ai_draft(
    ai_run_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.reply"))],
    body: RejectDraftRequest | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Reject a pending AI draft and leave conversation for staff follow-up."""
    return await AIEngineService(db, ctx).reject_draft(
        ai_run_id, reason=body.reason if body else None
    )


@router.post("/approvals/bulk-approve", response_model=BulkApproveResponse)
async def bulk_approve_ai_drafts(
    body: BulkApproveRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.reply"))],
    db: AsyncSession = Depends(get_db),
):
    """Approve multiple pending AI drafts in one batch."""
    return await AIEngineService(db, ctx).bulk_approve(body.ai_run_ids)


@router.post("/conversations/{conversation_id}/suggest", response_model=AISuggestResponse)
async def suggest_conversation_reply(
    conversation_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.reply"))],
    body: AISuggestRequest | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Generate or retrieve an AI reply suggestion card for the Inbox."""
    return await AIEngineService(db, ctx).suggest_reply(
        conversation_id, regenerate=body.regenerate if body else False
    )


@router.post("/conversations/{conversation_id}/summary")
async def summarize_conversation(
    conversation_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("inbox.reply"))],
    db: AsyncSession = Depends(get_db),
):
    """Generate an AI-labelled summary and store it on the conversation."""
    return await AIEngineService(db, ctx).summarize_conversation(conversation_id)


@router.post("/test-playground", response_model=AITestPlaygroundResponse)
async def test_ai_playground(
    body: AITestPlaygroundRequest,
    ctx: Annotated[TenantContext, Depends(require_permission("ai.view"))],
    db: AsyncSession = Depends(get_db),
):
    """Dry-run a test customer message against KB, Policies, and PolicyEngine."""
    return await AIEngineService(db, ctx).test_playground(
        body.message, recent_history=body.recent_history
    )


@router.get("/runs", response_model=list[AIRunResponse])
async def list_ai_runs(
    ctx: Annotated[TenantContext, Depends(require_permission("ai.view"))],
    conversation_id: UUID | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """List AI audit log runs with intent, confidence, grounding, and cost estimates."""
    return await AIEngineService(db, ctx).list_runs(limit=limit, conversation_id=conversation_id)


@router.get("/rules", response_model=list[AutomationRuleResponse])
async def list_automation_rules(
    ctx: Annotated[TenantContext, Depends(require_permission("ai.view"))],
    db: AsyncSession = Depends(get_db),
):
    """List per-business automation rules ordered by priority."""
    return await AIEngineService(db, ctx).list_rules()


@router.post("/rules", response_model=AutomationRuleResponse, status_code=201)
async def create_automation_rule(
    body: AutomationRuleCreate,
    ctx: Annotated[TenantContext, Depends(require_permission("ai.manage_rules"))],
    db: AsyncSession = Depends(get_db),
):
    """Create a deterministic automation rule."""
    return await AIEngineService(db, ctx).create_rule(body)


@router.patch("/rules/{rule_id}", response_model=AutomationRuleResponse)
async def update_automation_rule(
    rule_id: UUID,
    body: AutomationRuleUpdate,
    ctx: Annotated[TenantContext, Depends(require_permission("ai.manage_rules"))],
    db: AsyncSession = Depends(get_db),
):
    """Update an automation rule."""
    return await AIEngineService(db, ctx).update_rule(rule_id, body)


@router.delete("/rules/{rule_id}", response_model=MessageResponse)
async def delete_automation_rule(
    rule_id: UUID,
    ctx: Annotated[TenantContext, Depends(require_permission("ai.manage_rules"))],
    db: AsyncSession = Depends(get_db),
):
    """Delete an automation rule."""
    await AIEngineService(db, ctx).delete_rule(rule_id)
    return {"message": "Automation rule deleted"}

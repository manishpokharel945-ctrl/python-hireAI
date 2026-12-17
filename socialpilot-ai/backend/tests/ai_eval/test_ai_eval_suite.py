"""Pytest wrapper for the Milestone 4 AI evaluation suite."""

import pytest

from app.ai.eval import run_evaluation


@pytest.mark.asyncio
async def test_ai_evaluation_suite_meets_threshold():
    report = await run_evaluation(min_pass_rate=0.95)
    assert report["failures"] == [], f"AI Eval failures: {report['failures']}"
    assert report["meets_threshold"] is True

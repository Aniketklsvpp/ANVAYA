"""Tests for multilingual detection, conversation guardrails, and safety rules."""

import asyncio

from anvaya_voice.conversation import (
    ConversationContext,
    ConversationManager,
    ConversationTopic,
    PendingAction,
)
from anvaya_voice.language import LanguageMode, detect_language
from anvaya_voice.providers.base import LLMMessage, LLMProvider, LLMResponse
from anvaya_voice.providers.llm import MockLLMProvider


class MultiQuestionLLM(LLMProvider):
    provider_name = "test_multi_q"
    is_live_service = False

    async def generate(self, messages, *, system_instruction="", temperature=0.3):
        return LLMResponse(
            text="Which department do you need? Also what is your date of birth?",
            model="test",
            is_mock=True,
        )


def test_language_detection_en_hi_and_hinglish() -> None:
    en = detect_language("I want to book an appointment with cardiology.")
    assert en.mode == LanguageMode.ENGLISH
    assert en.is_code_switched is False

    hi = detect_language("नमस्ते मुझे अपॉइंटमेंट बुक करना है")
    assert hi.mode == LanguageMode.HINDI
    assert hi.has_devanagari is True

    hinglish = detect_language("Namaste, mujhe kal subah cardiology appointment book karna hai.")
    assert hinglish.mode == LanguageMode.HINGLISH
    assert hinglish.is_code_switched is True


def test_one_question_at_a_time_guardrail() -> None:
    ctx = ConversationContext(session_id="s-1")
    mgr = ConversationManager(llm=MultiQuestionLLM(), context=ctx)
    result = asyncio.run(mgr.handle_user_utterance("I need an appointment"))
    assert result.reply_text.count("?") <= 1


def test_medical_safety_deflection_never_diagnoses() -> None:
    ctx = ConversationContext(session_id="s-2")
    mgr = ConversationManager(llm=MockLLMProvider(), context=ctx)
    result = asyncio.run(
        mgr.handle_user_utterance("I have chest pain, which medicine should I take?")
    )
    assert result.medical_safety_triggered is True
    assert result.escalate_to_human is True
    assert result.topic == ConversationTopic.MEDICAL_SAFETY_DEFLECTION


def test_human_assistance_escalation() -> None:
    ctx = ConversationContext(session_id="s-3")
    mgr = ConversationManager(llm=MockLLMProvider(), context=ctx)
    result = asyncio.run(mgr.handle_user_utterance("Please connect me to a human receptionist"))
    assert result.escalate_to_human is True
    assert result.topic == ConversationTopic.HUMAN_ESCALATION


def test_explicit_confirmation_required_before_action() -> None:
    ctx = ConversationContext(session_id="s-4")
    mgr = ConversationManager(llm=MockLLMProvider(), context=ctx)
    action = PendingAction(
        action_type="book_appointment",
        summary="Cardiology tomorrow at 10:00 AM",
        payload={"department": "Cardiology", "time": "10:00 AM"},
    )
    mgr.set_pending_action(action)

    res_no = asyncio.run(mgr.handle_user_utterance("no, don't book it"))
    assert res_no.confirmed_action is None
    assert ctx.pending_action is None

    mgr.set_pending_action(action)
    res_yes = asyncio.run(mgr.handle_user_utterance("haan, confirm kar dijiye"))
    assert res_yes.confirmed_action == action
    assert ctx.pending_action is None


def test_topic_change_and_clarification() -> None:
    ctx = ConversationContext(session_id="s-5")
    mgr = ConversationManager(llm=MockLLMProvider(), context=ctx)

    r1 = asyncio.run(mgr.handle_user_utterance("   "))
    assert r1.topic == ConversationTopic.CLARIFICATION

    r2 = asyncio.run(mgr.handle_user_utterance("I want to book an appointment"))
    assert r2.topic == ConversationTopic.APPOINTMENT_BOOKING

    r3 = asyncio.run(mgr.handle_user_utterance("Actually, I want to cancel my slot instead"))
    assert r3.topic == ConversationTopic.APPOINTMENT_CANCEL


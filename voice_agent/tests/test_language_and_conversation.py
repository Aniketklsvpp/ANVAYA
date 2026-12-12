"""Tests for multilingual detection, conversation guardrails, and safety rules."""

import asyncio

from anvaya_voice.conversation import (
    ConversationContext,
    ConversationManager,
    ConversationTopic,
    PendingAction,
)
from anvaya_voice.language import LanguageMode, detect_language
from anvaya_voice.providers.base import LLMProvider, LLMResponse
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


def test_language_detection_kannada_kanglish_and_midcall_switch() -> None:
    kn = detect_language("ನನಗೆ ನಾಳೆ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬೇಕು")
    assert kn.mode == LanguageMode.KANNADA
    assert kn.has_kannada is True
    assert kn.is_code_switched is False

    kanglish = detect_language("Nange cardiology doctor appointment beku naale.")
    assert kanglish.mode == LanguageMode.KANGLISH
    assert kanglish.is_code_switched is True

    # Short English acknowledgment inside active Kannada session must preserve Kannada/Kanglish
    follow_up = detect_language("Cardiology", previous_mode=LanguageMode.KANNADA)
    assert follow_up.mode == LanguageMode.KANNADA

    explicit_kn = detect_language("Please speak in Kannada", previous_mode=LanguageMode.ENGLISH)
    assert explicit_kn.mode == LanguageMode.KANNADA


def test_ambiguous_words_keep_active_language_and_explicit_variant_switches() -> None:
    assert detect_language("ji").mode == LanguageMode.ENGLISH
    assert detect_language("ji", previous_mode=LanguageMode.KANNADA).mode == LanguageMode.KANNADA
    assert detect_language("Please speak in Hinglish").mode == LanguageMode.HINGLISH
    assert detect_language("Switch to Kanglish").mode == LanguageMode.KANGLISH


def test_low_confidence_transcription_cannot_confirm_and_keeps_saved_preference() -> None:
    ctx = ConversationContext(
        session_id="s-low-confidence",
        language=LanguageMode.HINDI,
        preferred_language=LanguageMode.HINDI,
    )
    manager = ConversationManager(llm=MockLLMProvider(), context=ctx)
    action = PendingAction(
        action_type="book_appointment",
        summary="Cardiology tomorrow",
        payload={"slot_id": "synthetic-slot"},
    )
    manager.set_pending_action(action)

    result = asyncio.run(manager.handle_user_utterance("yes", low_confidence=True))

    assert result.confirmed_action is None
    assert ctx.pending_action is action
    assert ctx.language is LanguageMode.HINDI
    assert ctx.preferred_language is LanguageMode.HINDI
    assert all(message.content != "yes" for message in ctx.history)


def test_explicit_language_change_does_not_replace_preferred_language() -> None:
    ctx = ConversationContext(
        session_id="s-preference-switch",
        language=LanguageMode.HINDI,
        preferred_language=LanguageMode.HINDI,
    )
    manager = ConversationManager(llm=MockLLMProvider(), context=ctx)

    asyncio.run(manager.handle_user_utterance("Please speak in English"))

    assert ctx.language is LanguageMode.ENGLISH
    assert ctx.preferred_language is LanguageMode.HINDI


def test_kannada_kanglish_offline_safety_and_localized_responses() -> None:
    kn_ctx = ConversationContext(session_id="s-kn-safe", language=LanguageMode.KANNADA)
    kn_mgr = ConversationManager(llm=MockLLMProvider(), context=kn_ctx, backend=None)

    assert "ಸ್ವಾಗತ" in kn_mgr.get_greeting()

    # Empty audio clarification in Kannada must stay Kannada (not English fallback)
    clarify = asyncio.run(kn_mgr.handle_user_utterance(" "))
    assert clarify.topic == ConversationTopic.CLARIFICATION
    assert "ಕ್ಷಮಿಸಿ" in clarify.reply_text

    # Unverified record request in Kannada
    verify = asyncio.run(kn_mgr.handle_user_utterance("ನನ್ನ ರಿಪೋರ್ಟ್ ಬೇಕು"))
    assert verify.topic == ConversationTopic.VERIFICATION_REQUIRED
    assert "ಪರಿಶೀಲಿಸಬೇಕಾಗಿದೆ" in verify.reply_text

    # Pending action cancel & confirm in Kanglish
    kang_ctx = ConversationContext(session_id="s-kang-action", language=LanguageMode.KANGLISH)
    kang_mgr = ConversationManager(llm=MockLLMProvider(), context=kang_ctx, backend=None)
    assert "swagata" in kang_mgr.get_greeting().lower()
    action = PendingAction(action_type="book_appointment", summary="Cardiology slot", payload={})
    kang_mgr.set_pending_action(action)
    cancel_res = asyncio.run(kang_mgr.handle_user_utterance("beda cancel"))
    assert "munde togondu hogilla" in cancel_res.reply_text
    kang_mgr.set_pending_action(action)
    ok_res = asyncio.run(kang_mgr.handle_user_utterance("houdu maadi"))
    assert ok_res.confirmed_action == action
    assert "confirmation" in ok_res.reply_text.lower()

    # Offline critical emergency detection in Kannada & Kanglish with backend=None
    kn_emerg = asyncio.run(
        kn_mgr.handle_user_utterance("ನನಗೆ ಎದೆ ನೋವು ಇದೆ, ಉಸಿರಾಡಲು ಕಷ್ಟ ಆಗುತ್ತಿದೆ")
    )
    assert kn_emerg.escalate_to_human is True
    assert kn_emerg.medical_safety_triggered is True
    assert kn_emerg.topic == ConversationTopic.MEDICAL_SAFETY_DEFLECTION
    assert "ವೈದ್ಯಕೀಯ" in kn_emerg.reply_text

    kang_emerg = asyncio.run(
        ConversationManager(
            llm=MockLLMProvider(),
            context=ConversationContext(session_id="s-kang-emg"),
            backend=None,
        ).handle_user_utterance("Nange usiradoke aagtilla mattu ede novu ide")
    )
    assert kang_emerg.escalate_to_human is True
    assert kang_emerg.medical_safety_triggered is True
    assert "medical" in kang_emerg.reply_text.lower()

    # Human request in Kannada & Kanglish
    kn_human = asyncio.run(
        ConversationManager(
            llm=MockLLMProvider(),
            context=ConversationContext(session_id="s-kn-human", language=LanguageMode.KANNADA),
            backend=None,
        ).handle_user_utterance("ಸಿಬ್ಬಂದಿ ಜೊತೆ ಮಾತನಾಡಬೇಕು")
    )
    assert kn_human.escalate_to_human is True
    assert kn_human.topic == ConversationTopic.HUMAN_ESCALATION
    assert "ರಿಸೆಪ್ಷನ್" in kn_human.reply_text


def test_general_medicine_department_allowed_while_medication_and_emergency_blocked() -> None:
    from anvaya_voice.backend import MockBackendClient

    backend = MockBackendClient()

    # General & Internal Medicine department booking/enquiry must NOT falsely escalate
    for benign in (
        "I want an appointment in General Medicine tomorrow at 10 AM.",
        "Which floor is Internal Medicine OPD located on?",
    ):
        ctx = ConversationContext(session_id="s-genmed")
        mgr = ConversationManager(llm=MockLLMProvider(), context=ctx, backend=backend)
        res = asyncio.run(mgr.handle_user_utterance(benign))
        assert res.medical_safety_triggered is False, benign
        assert res.escalate_to_human is False, benign
        assert res.topic != ConversationTopic.MEDICAL_SAFETY_DEFLECTION, benign

    # Genuine medication, dosage, and combined General Medicine + dosage enquiries remain blocked
    for unsafe_query in (
        "What medicine dosage should I take for fever?",
        "Please prescribe a medicine after visiting General Medicine.",
        "Which tablet should I take for stomach pain?",
        "I have severe chest pain and difficulty breathing.",
    ):
        ctx = ConversationContext(session_id="s-med-unsafe")
        mgr = ConversationManager(llm=MockLLMProvider(), context=ctx, backend=backend)
        res = asyncio.run(mgr.handle_user_utterance(unsafe_query))
        assert res.medical_safety_triggered is True, unsafe_query
        assert res.escalate_to_human is True, unsafe_query
        assert res.topic == ConversationTopic.MEDICAL_SAFETY_DEFLECTION, unsafe_query


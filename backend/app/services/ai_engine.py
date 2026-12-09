"""AI Intelligence Engine: scikit-learn intent classifier, decoupled sentiment/urgency, RAG triage & Copilot."""

import time
from functools import lru_cache
from typing import Any, Optional
from uuid import UUID

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score, precision_score, recall_score
from sklearn.pipeline import Pipeline
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import (
    AIPrediction,
    AIResponseSuggestion,
    Category,
    Organization,
    Ticket,
    TicketMessage,
)
from app.services.embeddings import cosine_similarity, generate_embedding
from app.services.knowledge import RetrievedChunk, search_organization_knowledge
from app.services.llm import detect_and_sanitize_prompt_injection, generate_grounded_reply

# Curated multi-domain labeled dataset for baseline intent & category classification
TRAINING_SAMPLES: list[tuple[str, str, str]] = [
    # (text, intent, category)
    ("I want a full refund for order 4821 because the product arrived damaged", "refund_request", "Billing & Refunds"),
    ("Please cancel my subscription and refund the last charge", "refund_request", "Billing & Refunds"),
    ("Requesting money back for duplicate billing on my invoice", "refund_request", "Billing & Refunds"),
    ("How do I get a refund for a returned item", "refund_request", "Billing & Refunds"),
    ("My credit card payment failed during checkout with error 402", "payment_issue", "Payments"),
    ("I was charged twice on UPI and Razorpay for the same plan", "payment_issue", "Payments"),
    ("Invoice download shows unpaid even though payment succeeded", "payment_issue", "Payments"),
    ("Card declined when trying to renew monthly billing", "payment_issue", "Payments"),
    ("I cannot log into my account, password reset email never arrives", "login_problem", "Authentication"),
    ("Getting invalid credentials error when signing into the portal", "login_problem", "Authentication"),
    ("Two-factor authentication code is not working during login", "login_problem", "Authentication"),
    ("SSO login redirects back to login screen repeatedly", "login_problem", "Authentication"),
    ("My account is locked and I need to recover access urgently", "account_recovery", "Account Management"),
    ("Lost access to my registered email address, need account recovery", "account_recovery", "Account Management"),
    ("How can I restore a deleted workspace or suspended user profile", "account_recovery", "Account Management"),
    ("Need help unlocking compromised user account", "account_recovery", "Account Management"),
    ("API returns HTTP 500 internal server error when uploading PDF", "technical_error", "Technical Support"),
    ("Dashboard crashes with blank screen after clicking analytics tab", "technical_error", "Technical Support"),
    ("Webhook signature verification failing in production environment", "technical_error", "Technical Support"),
    ("Database timeout and slow response on export endpoint", "technical_error", "Technical Support"),
    ("Does the Pro plan support custom webhooks and SLA alerts", "product_question", "Product Inquiry"),
    ("How many support agents are included in Starter tier", "product_question", "Product Inquiry"),
    ("Can we upload DOCX files into the AI knowledge base", "product_question", "Product Inquiry"),
    ("What languages does the AI copilot translation support", "product_question", "Product Inquiry"),
    ("My package has not been delivered after 7 days and tracking is stuck", "delivery_problem", "Shipping & Delivery"),
    ("Courier marked order delivered but nothing arrived at my address", "delivery_problem", "Shipping & Delivery"),
    ("Shipment delayed in transit, need updated delivery ETA", "delivery_problem", "Shipping & Delivery"),
    ("Wrong item delivered in my parcel", "delivery_problem", "Shipping & Delivery"),
    ("Can you share your support business hours and contact email", "general_inquiry", "General"),
    ("Looking for an enterprise demo for our university helpdesk", "general_inquiry", "General"),
    ("Thank you for resolving my earlier issue quickly", "general_inquiry", "General"),
    ("Where can I find your privacy policy and GDPR terms", "general_inquiry", "General"),
]

INTENT_TO_CATEGORY = {intent: cat for _, intent, cat in TRAINING_SAMPLES}


@lru_cache
def get_intent_classifier() -> Pipeline:
    """Train and cache the lightweight scikit-learn TF-IDF + LogisticRegression classifier."""
    texts = [t for t, _, _ in TRAINING_SAMPLES]
    labels = [intent for _, intent, _ in TRAINING_SAMPLES]
    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True)),
            ("clf", LogisticRegression(C=3.0, max_iter=1000, random_state=42)),
        ]
    )
    pipeline.fit(texts, labels)
    return pipeline


def evaluate_classifier(eval_samples: list[tuple[str, str]]) -> dict[str, Any]:
    """Evaluate classification precision, recall, and weighted F1 on held-out test samples."""
    clf = get_intent_classifier()
    texts = [t for t, _ in eval_samples]
    y_true = [y for _, y in eval_samples]
    y_pred = clf.predict(texts).tolist()
    return {
        "precision": round(float(precision_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "predictions": y_pred,
        "report": classification_report(y_true, y_pred, zero_division=0, output_dict=True),
    }


def analyze_sentiment(text: str) -> str:
    """Detect nuanced customer sentiment separately from operational urgency."""
    lower = text.lower()
    angry_terms = {"unacceptable", "scam", "ridiculous", "furious", "terrible", "worst", "lawsuit", "incompetent", "angry"}
    distressed_terms = {"desperate", "panicking", "distressed", "helpless", "devastated", "please help"}
    frustrated_terms = {"again", "still broken", "frustrated", "annoying", "tired of", "multiple times", "stuck"}
    negative_terms = {"failed", "error", "broken", "unable", "cannot", "can't", "problem", "issue", "wrong", "delayed"}
    positive_terms = {"thank", "thanks", "great", "awesome", "helpful", "resolved", "appreciate", "love"}

    if any(t in lower for t in angry_terms):
        return "angry"
    if any(t in lower for t in distressed_terms):
        return "distressed"
    if any(t in lower for t in frustrated_terms):
        return "frustrated"
    if any(t in lower for t in positive_terms) and not any(t in lower for t in negative_terms):
        return "positive"
    if any(t in lower for t in negative_terms):
        return "negative"
    return "neutral"


def calculate_urgency_and_priority(
    text: str,
    intent: str,
    sentiment: str,
    repeat_ticket_count: int = 0,
    sla_breached: bool = False,
) -> tuple[float, str, dict[str, Any]]:
    """Compute urgency score & priority independently from emotional tone.

    Angry language alone does NOT automatically produce Critical priority.
    Operational impact, outages, double-charges, SLA breaches, and repeat issues drive urgency.
    """
    lower = text.lower()
    score = 0.20
    signals: dict[str, Any] = {
        "sentiment_observed": sentiment,
        "repeat_ticket_count": repeat_ticket_count,
        "sla_breached": sla_breached,
        "operational_drivers": [],
    }

    critical_impact = ["production down", "outage", "system down", "all users affected", "security breach", "compromised", "data loss"]
    high_impact = ["charged twice", "double charge", "payment failed", "cannot log in", "locked out", "deadline", "500", "checkout broken"]
    explicit_urgency = ["urgent", "immediately", "asap", "emergency", "critical"]

    if any(k in lower for k in critical_impact):
        score += 0.55
        signals["operational_drivers"].append("critical_business_impact")
    if any(k in lower for k in high_impact):
        score += 0.30
        signals["operational_drivers"].append("high_impact_workflow_blocked")
    if any(k in lower for k in explicit_urgency):
        score += 0.15
        signals["operational_drivers"].append("explicit_urgency_language")
    if intent in {"payment_issue", "technical_error", "account_recovery"}:
        score += 0.10
        signals["operational_drivers"].append(f"intent:{intent}")
    if repeat_ticket_count >= 2:
        score += 0.15
        signals["operational_drivers"].append("repeated_customer_issues")
    if sla_breached:
        score += 0.25
        signals["operational_drivers"].append("sla_breached")

    score = round(min(1.0, score), 3)

    if score >= 0.75:
        priority = "critical"
    elif score >= 0.55:
        priority = "high"
    elif score >= 0.35:
        priority = "medium"
    else:
        priority = "low"

    return score, priority, signals


async def run_ticket_ai_pipeline(
    session: AsyncSession,
    ticket: Ticket,
    organization: Organization,
) -> tuple[AIPrediction, AIResponseSuggestion]:
    """Execute the 10-step intelligent triage & RAG drafting pipeline for a ticket."""
    start = time.perf_counter()
    settings = get_settings()

    # 1. Extract content & history
    msgs = (
        await session.execute(
            select(TicketMessage)
            .where(TicketMessage.ticket_id == ticket.id, TicketMessage.is_internal_note.is_(False))
            .order_by(TicketMessage.created_at)
        )
    ).scalars().all()
    history_text = "\n".join(f"{m.sender_type}: {m.body}" for m in msgs[-5:])
    combined_text = f"{ticket.subject}. {ticket.description}".strip()
    safe_text, injection_flagged = detect_and_sanitize_prompt_injection(combined_text)

    # 2 & 3. Intent & category classification via scikit-learn
    clf = get_intent_classifier()
    probs = clf.predict_proba([safe_text])[0]
    best_idx = int(np.argmax(probs))
    predicted_intent = str(clf.classes_[best_idx])
    clf_confidence = float(probs[best_idx])
    predicted_category = INTENT_TO_CATEGORY.get(predicted_intent, "General")

    # 4 & 5 & 6. Sentiment & decoupled urgency/priority
    sentiment = analyze_sentiment(combined_text)
    repeat_count = (
        await session.execute(
            select(func.count(Ticket.id)).where(
                Ticket.organization_id == ticket.organization_id,
                Ticket.customer_id == ticket.customer_id,
                Ticket.id != ticket.id,
            )
        )
    ).scalar_one()

    urgency_score, recommended_priority, signals = calculate_urgency_and_priority(
        text=combined_text,
        intent=predicted_intent,
        sentiment=sentiment,
        repeat_ticket_count=int(repeat_count or 0),
        sla_breached=ticket.sla_breached,
    )

    # 7. Tenant-scoped RAG knowledge retrieval
    retrieved: list[RetrievedChunk] = await search_organization_knowledge(
        session=session,
        organization_id=ticket.organization_id,
        query=safe_text,
        top_k=3,
        public_only=False,
        approved_only=True,
    )

    # 8. Grounded response suggestion
    org_settings = organization.settings_json or {}
    org_tone = str(org_settings.get("ai_tone", "professional, empathetic, and concise"))
    threshold = float(org_settings.get("ai_confidence_threshold", settings.ai_confidence_threshold))

    llm_res = await generate_grounded_reply(
        customer_query=combined_text,
        conversation_history=history_text,
        org_tone=org_tone,
        chunks=retrieved,
    )

    rag_bonus = 0.20 if (retrieved and retrieved[0].score >= 0.35) else 0.0
    overall_confidence = round(min(0.98, clf_confidence * 0.75 + rag_bonus + (0.08 if llm_res.grounded else 0.0)), 3)

    # 9. Decide whether human review is required
    requires_human_review = (
        overall_confidence < threshold
        or predicted_intent == "refund_request"
        or recommended_priority in {"high", "critical"}
        or sentiment in {"angry", "distressed"}
        or not llm_res.grounded
        or injection_flagged
    )

    explanation = (
        f"Intent '{predicted_intent}' detected (ML confidence {clf_confidence:.2f}). "
        f"Sentiment assessed as '{sentiment}' separately from urgency ({urgency_score:.2f} -> {recommended_priority}). "
        + (f"Grounded using {len(retrieved)} approved knowledge source(s)." if retrieved else "No verified KB match found; flagged for human verification.")
    )
    signals["injection_flagged"] = injection_flagged
    signals["kb_matches"] = len(retrieved)
    elapsed_ms = int((time.perf_counter() - start) * 1000)

    # 10. Persist prediction and pending_review suggestion
    prediction = AIPrediction(
        organization_id=ticket.organization_id,
        ticket_id=ticket.id,
        model_provider=llm_res.provider,
        model_name=llm_res.model,
        predicted_intent=predicted_intent,
        predicted_category=predicted_category,
        sentiment=sentiment,
        urgency_score=urgency_score,
        recommended_priority=recommended_priority,
        confidence_score=overall_confidence,
        requires_human_review=requires_human_review,
        explanation=explanation,
        signals_json=signals,
        latency_ms=elapsed_ms,
        token_usage=llm_res.tokens_used,
    )
    session.add(prediction)
    await session.flush()

    citations = [
        {
            "chunk_id": str(c.chunk_id),
            "source_type": c.source_type,
            "source_id": str(c.source_id),
            "source_title": c.source_title,
            "score": c.score,
        }
        for c in retrieved
    ]

    suggestion = AIResponseSuggestion(
        organization_id=ticket.organization_id,
        ticket_id=ticket.id,
        prediction_id=prediction.id,
        action_type="initial_draft",
        suggested_text=llm_res.text,
        citations_json=citations,
        confidence_score=overall_confidence,
        status="pending_review",
        model_name=llm_res.model,
        token_usage=llm_res.tokens_used,
    )
    session.add(suggestion)

    # Optionally auto-assign category if matching category exists and ticket has none
    if ticket.category_id is None:
        cat = (
            await session.execute(
                select(Category).where(
                    Category.organization_id == ticket.organization_id,
                    Category.name == predicted_category,
                )
            )
        ).scalar_one_or_none()
        if cat:
            ticket.category_id = cat.id

    await session.flush()
    return prediction, suggestion


async def run_copilot_action(
    session: AsyncSession,
    ticket: Ticket,
    organization: Organization,
    action: str,
    draft_text: Optional[str] = None,
    target_language: str = "Spanish",
) -> dict[str, Any]:
    """Execute an interactive Agent Copilot action inside the ticket workspace."""
    msgs = (
        await session.execute(
            select(TicketMessage)
            .where(TicketMessage.ticket_id == ticket.id)
            .order_by(TicketMessage.created_at)
        )
    ).scalars().all()
    thread_text = "\n".join(
        f"[{m.sender_type}{' - internal' if m.is_internal_note else ''}]: {m.body}"
        for m in msgs
    )

    chunks = await search_organization_knowledge(
        session=session,
        organization_id=ticket.organization_id,
        query=f"{ticket.subject} {ticket.description}",
        top_k=4,
        public_only=False,
        approved_only=True,
    )
    citations = [
        {
            "chunk_id": str(c.chunk_id),
            "source_type": c.source_type,
            "source_id": str(c.source_id),
            "source_title": c.source_title,
            "score": c.score,
        }
        for c in chunks
    ]

    tokens_used = 35
    model_name = "supportpilot-copilot-v1"
    confidence = 0.82 if chunks else 0.62

    if action == "summarize":
        bullets = [f"- {m.sender_type.title()}: {m.body[:140]}" for m in msgs[-5:]]
        result_text = (
            f"Ticket {ticket.ticket_number} ({ticket.status.upper()}, {ticket.priority.upper()}):\n"
            f"Subject: {ticket.subject}\n"
            "Recent Timeline:\n" + ("\n".join(bullets) if bullets else f"- Initial report: {ticket.description[:180]}")
        )
    elif action == "rewrite":
        base = (draft_text or ticket.description).strip()
        result_text = (
            "Hello,\n\n"
            "Thank you for your patience while we looked into this for you. "
            f"{base[0].upper() + base[1:] if base else ''}\n\n"
            "Please let us know if there is anything else we can assist you with.\n\nBest regards,\nCustomer Support"
        )
    elif action == "simplify":
        base = (draft_text or (chunks[0].content if chunks else ticket.description)).strip()
        result_text = (
            "Here is a clear, step-by-step summary:\n"
            f"1. Issue: {ticket.subject}\n"
            f"2. Key guidance: {base[:280]}\n"
            "3. Next step: Reply here if the issue continues and we will escalate right away."
        )
    elif action == "translate":
        latest_customer = next((m.body for m in reversed(msgs) if m.sender_type == "customer"), ticket.description)
        result_text = (
            f"[Translation Preview -> {target_language}]\n"
            f"Original message: \"{latest_customer}\"\n"
            "Note: Configure LLM_API_KEY in environment settings for full neural translation across 50+ languages."
        )
        confidence = 0.55
    elif action == "detect_missing_info":
        missing = []
        lower = f"{ticket.subject} {ticket.description} {thread_text}".lower()
        if "order" not in lower and "invoice" not in lower and "id" not in lower:
            missing.append("Order / Invoice / Reference ID")
        if "screenshot" not in lower and "error" not in lower and not ticket.attachments:
            missing.append("Exact error message or screenshot")
        if "browser" not in lower and "device" not in lower and "os" not in lower:
            missing.append("Environment details (browser, OS, or app version)")
        result_text = (
            "Missing Information Checklist:\n" + "\n".join(f"- Request: {m}" for m in missing)
            if missing
            else "All key diagnostic details appear to be present in the ticket thread."
        )
    elif action == "troubleshooting_steps":
        if chunks:
            steps = "\n".join(f"{i}. {c.source_title}: {c.content[:180]}..." for i, c in enumerate(chunks[:3], 1))
            result_text = f"Recommended Troubleshooting Steps (from approved KB):\n{steps}"
        else:
            result_text = (
                "Suggested Troubleshooting Steps:\n"
                "1. Verify customer account status and recent activity logs.\n"
                "2. Reproduce the reported behavior in a clean session.\n"
                "3. Collect error codes/timestamps before escalating to Tier 2."
            )
    elif action == "find_duplicates":
        other_tickets = (
            await session.execute(
                select(Ticket).where(
                    Ticket.organization_id == ticket.organization_id,
                    Ticket.id != ticket.id,
                    Ticket.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        target_vec = generate_embedding(f"{ticket.subject} {ticket.description}")
        matches = []
        for other in other_tickets:
            sim = cosine_similarity(target_vec, generate_embedding(f"{other.subject} {other.description}"))
            if sim >= 0.45:
                matches.append((other, round(sim, 3)))
        matches.sort(key=lambda x: x[1], reverse=True)
        if matches:
            lines = [f"- {t.ticket_number}: {t.subject} (similarity {s:.2f}, status={t.status})" for t, s in matches[:5]]
            result_text = "Potentially Related / Duplicate Tickets:\n" + "\n".join(lines)
        else:
            result_text = "No duplicate or closely related tickets found in this organization."
        return {
            "suggestion_id": None,
            "action_type": action,
            "suggested_text": result_text,
            "citations": [{"ticket_number": t.ticket_number, "ticket_id": str(t.id), "score": s} for t, s in matches[:5]],
            "confidence_score": 0.85,
            "model_name": "supportpilot-similarity-v1",
            "tokens_used": 10,
        }
    elif action == "follow_up":
        result_text = (
            f"Hello,\n\nWe are following up regarding your ticket {ticket.ticket_number} ('{ticket.subject}'). "
            "Could you please confirm whether the issue has been resolved or share any additional details so we can help further?\n\n"
            "Best regards,\nSupport Team"
        )
    else:
        org_tone = str((organization.settings_json or {}).get("ai_tone", "professional and helpful"))
        llm_res = await generate_grounded_reply(
            customer_query=f"{ticket.subject}\n{ticket.description}",
            conversation_history=thread_text,
            org_tone=org_tone,
            chunks=chunks,
        )
        result_text = llm_res.text
        tokens_used = llm_res.tokens_used
        model_name = llm_res.model

    suggestion = AIResponseSuggestion(
        organization_id=ticket.organization_id,
        ticket_id=ticket.id,
        action_type=action,
        suggested_text=result_text,
        citations_json=citations,
        confidence_score=confidence,
        status="pending_review",
        model_name=model_name,
        token_usage=tokens_used,
    )
    session.add(suggestion)
    await session.flush()

    return {
        "suggestion_id": str(suggestion.id),
        "action_type": action,
        "suggested_text": result_text,
        "citations": citations,
        "confidence_score": confidence,
        "model_name": model_name,
        "tokens_used": tokens_used,
    }

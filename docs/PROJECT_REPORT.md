# SupportPilot AI — Technical Architecture & Engineering Report

## 1. Executive Summary
SupportPilot AI is a multi-tenant Customer Support & Automation SaaS platform designed around **Human-in-the-Loop (HITL)** AI governance. Rather than replacing human judgment with unverified chatbots, the platform combines deterministic ticketing workflows, `scikit-learn` baseline classification, tenant-scoped Retrieval-Augmented Generation (`pgvector`), and human-gated response drafting.

## 2. System Design Highlights
- **Multi-Tenant Security:** Every tenant resource carries `organization_id`. API dependencies validate JWT claims (`org_id`, `role`), block header spoofing (`X-Organization-ID`), and invoke PostgreSQL `set_config('app.current_org_id', ...)` for RLS compatibility.
- **Decoupled Sentiment & Urgency:** Negative or angry emotional language is tracked separately (`sentiment`) from operational urgency (`urgency_score`), which evaluates outage signals, payment failures, SLA proximity, and repeat unresolved customer issues.
- **Prompt Injection Defenses:** Untrusted customer messages and retrieved document chunks are scanned for instruction-override patterns and wrapped in XML delimiters (`<untrusted_customer_input>`, `<kb_context>`) before reaching any LLM provider.
- **Honest Telemetry & Entitlements:** Analytics compute metrics exclusively from live SQL records (`Ticket`, `CustomerFeedback`, `AIResponseSuggestion`). Plan limits (seats, monthly tickets, KB docs) are enforced server-side with `HTTP 402` entitlement guards and HMAC-SHA256 verified Razorpay webhooks.

## 3. Verification Summary
- **Backend Automated Tests:** Covers health/seeding, RBAC, strict cross-tenant isolation, ticket lifecycle & attachment magic-byte verification, zero-leakage RAG, ML classification F1/precision/recall, prompt-injection neutralization, automation execution logs, live analytics calculations, Razorpay HMAC webhook verification, and Super Admin governance.
- **Frontend Verification:** TypeScript strict compilation, Vite production bundle build, and Vitest + Testing Library component tests.

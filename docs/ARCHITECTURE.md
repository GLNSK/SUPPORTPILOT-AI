# System & Database Architecture — SupportPilot AI

## System Architecture

```mermaid
flowchart TB
    subgraph Clients["Client Layer"]
        WEB["Agent & Admin SPA\n(React + Vite + Tailwind)"]
        PORTAL["Customer Support Portal\n(Responsive React UI)"]
        PUBAPI["External Apps\n(Public Ticket API)"]
    end

    subgraph Edge["Edge & Security"]
        PROXY["Nginx Reverse Proxy\n(TLS, Security Headers, Upload Caps)"]
    end

    subgraph Backend["FastAPI Application Cluster"]
        AUTH["Auth, JWT & RBAC\nMiddleware"]
        TENANT["Tenant Context &\nRate Limiter"]
        API_CORE["Tickets, KB, AI Copilot,\nAutomation & Billing APIs"]
    end

    subgraph Workers["Async Worker Tier (Celery + Redis)"]
        BROKER["Redis Broker & Cache"]
        W_TASKS["AI Triage, KB Indexing,\nSLA Scanner & Notifications"]
    end

    subgraph AI["AI & ML Layer"]
        SKLEARN["Scikit-learn Classifier\n(Intent & Category)"]
        EMBED["384-dim Embeddings\n(Semantic Search)"]
        LLMGW["LLM Gateway\n(Prompt Guard + Low-Cost Providers)"]
    end

    subgraph Data["Persistence Layer"]
        PG["PostgreSQL 16 + pgvector\n(RLS Tenant Isolation)"]
        FILES["Tenant-Scoped Storage"]
    end

    WEB & PORTAL & PUBAPI --> PROXY --> AUTH --> TENANT --> API_CORE
    API_CORE --> PG & FILES
    API_CORE --> BROKER --> W_TASKS
    W_TASKS --> SKLEARN & EMBED & LLMGW
    API_CORE --> EMBED & LLMGW
    W_TASKS --> PG
```

## Entity-Relationship Diagram

```mermaid
erDiagram
    organizations ||--o{ organization_members : has
    users ||--o{ organization_members : belongs_to
    roles ||--o{ organization_members : grants
    roles ||--o{ role_permissions : maps
    permissions ||--o{ role_permissions : included_in

    organizations ||--o{ customers : owns
    users ||--o| customers : links_portal_account
    organizations ||--o{ categories : defines
    organizations ||--o{ sla_policies : defines
    organizations ||--o{ tags : defines

    organizations ||--o{ tickets : scopes
    customers ||--o{ tickets : submits
    categories ||--o{ tickets : classifies
    sla_policies ||--o{ tickets : governs
    organization_members ||--o{ tickets : assigned_to

    tickets ||--o{ ticket_messages : contains
    tickets ||--o{ ticket_attachments : has
    tickets ||--o{ ticket_assignments : tracks
    tickets ||--o{ ticket_tags : tagged_with
    tags ||--o{ ticket_tags : applied_to
    tickets ||--o| customer_feedback : receives

    organizations ||--o{ knowledge_articles : owns
    organizations ||--o{ knowledge_documents : owns
    knowledge_articles ||--o{ document_chunks : splits_into
    knowledge_documents ||--o{ document_chunks : splits_into

    tickets ||--o{ ai_predictions : analyzed_by
    tickets ||--o{ ai_response_suggestions : receives
    ai_predictions ||--o{ ai_response_suggestions : informs

    organizations ||--o{ automation_rules : configures
    automation_rules ||--o{ automation_executions : runs
    tickets ||--o{ automation_executions : evaluated_on

    organizations ||--o{ notifications : scopes
    users ||--o{ notifications : receives

    subscription_plans ||--o{ subscriptions : defines
    organizations ||--|| subscriptions : subscribes
    organizations ||--o{ usage_records : meters
    subscriptions ||--o{ payments : bills
    organizations ||--o{ integrations : connects
    organizations ||--o{ audit_logs : records
```

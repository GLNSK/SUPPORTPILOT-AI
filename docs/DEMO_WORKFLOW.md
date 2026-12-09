# Demonstration & Presentation Workflow

Use this step-by-step live walkthrough to demonstrate all capabilities of **SupportPilot AI** with real data:

1. **Organization Onboarding (`/register` -> `/onboarding`):**
   - Register a new workspace (e.g., *NovaCommerce*, slug `nova-commerce`).
   - Show automatic provisioning of default categories, SLA policies, and Free plan.
   - Configure AI response tone and human-review confidence threshold.

2. **Knowledge Base & Tenant-Isolated RAG (`/app/knowledge`):**
   - Publish a help article (e.g., *Refund Policy 2026*) and upload a `.docx` or `.txt` policy file.
   - Run a semantic search query to show chunk scoring and source citations.

3. **Customer Portal & Ticket Submission (`/portal`):**
   - Register a customer account under `nova-commerce`.
   - Submit a ticket with urgent payment language (e.g., *"Charged twice on checkout"*).

4. **AI Triage, Explainability & Human-Gated Copilot (`/app/tickets/:id`):**
   - Open the ticket as the Organization Owner/Agent.
   - Highlight:
     - Predicted Intent & Category (`scikit-learn`),
     - Decoupled Sentiment vs. Operational Urgency score,
     - Prompt-injection sanitization & confidence badge,
     - Grounded draft response sitting in `pending_review` (never auto-sent).
   - Edit the draft in AI Copilot and click **Approve & Send Reply**.

5. **Smart Automation Engine (`/app/automation`):**
   - Create rule: `IF predicted_category == Payments THEN assign_team Billing`.
   - Submit a second payment ticket and inspect the **Execution History** log.

6. **Live Analytics & CSV Export (`/app/analytics`):**
   - Show updated KPIs (FRT, SLA compliance, AI acceptance rate, Category/Sentiment charts) and export the CSV report.

7. **SaaS Billing & Integrations (`/app/billing`, `/app/integrations`):**
   - Demonstrate Free-plan seat limit enforcement, upgrade via Razorpay sandbox checkout, and generate a Public Support API Key (`sp_live_...`).

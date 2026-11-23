# Reference architecture on AWS

![AWS architecture](../frontend/public/media/aws-architecture.gif)

MP4: [../frontend/public/media/aws-architecture.mp4](../frontend/public/media/aws-architecture.mp4). It also plays in the app under *See it in motion → AWS architecture*.

## How a run flows
1. **Files arrive.** Connector Lambdas (one per source: Fundraise Up / Raiser's Edge, Stripe, CanadaHelps, bank SFTP, GL) and a SharePoint/OneDrive drop folder write originals to **S3** with **Object Lock** (write-once, versioned).
2. **Something starts the run.** Either an **EventBridge** rule on the new file, or **EventBridge Scheduler** (daily 06:00 by default, plus any custom schedules).
3. **Step Functions** runs the workflow, with each step retried, timed and logged: import & fingerprint → match (ECS **Fargate**) → classify & score → AI assist (Map state, only for unresolved items) → persist → digest & notify.
4. **AI gateway** (a Lambda): one interface, any model. **Amazon Bedrock** today; the **Anthropic API** or another provider via an adapter. Only the item's own records are sent.
5. **Results.** Items and decisions in **Aurora PostgreSQL Serverless v2**; run history in **S3** for **Athena / QuickSight**.
6. **People.** **CloudFront + S3** host the web app. **Cognito** federates with **Microsoft Entra ID** (SSO and groups → reviewer / manager roles). **API Gateway + WAF** → API service (Lambda or Fargate). Decisions use optimistic locking.
7. **Events.** An **EventBridge bus** carries `run.completed`, `case.decided` and `rule.approved` to SNS / SES / a Teams webhook, the audit log (S3 Object Lock + hash chain) and the **Learner** Lambda.
8. **Governed learning.** The Learner turns repeated "teach" decisions into proposals. After a manager approves, **AWS AppConfig** deploys the new rule set (validators, gradual rollout, instant rollback). Step Functions reads rules from AppConfig on every run.
9. **Security & ops:** IAM least privilege, KMS everywhere, Secrets Manager (API keys), CloudWatch, X-Ray, CloudTrail.

## Extension points (the "+" badges)
| Want to… | Do this | Code change |
|---|---|---|
| Add a data source | New connector Lambda writing to the S3 prefix | One function |
| Swap or add an AI model | Add an adapter to the AI gateway; select it in config | One adapter |
| React to events (e.g. a CRM update, Slack) | Subscribe a target to the EventBridge bus | None to existing parts |
| Add a workflow step (e.g. an FX-rate fetch) | Add a state to the Step Functions definition | One state |
| Change matching behaviour | Approve a rule-set version in AppConfig | None (no deploy) |

## Mapping from the prototype
| Prototype | AWS |
|---|---|
| `scheduler.py` thread | EventBridge Scheduler |
| `data/inbox/<ws>` | S3 prefix + EventBridge rule |
| `engine/` (matcher, classify, anomaly) | Fargate task in Step Functions |
| `engine/ai.py` providers | AI gateway Lambda (Bedrock / Anthropic / other) |
| SQLite workspace | Aurora PostgreSQL (one schema per entity) |
| `ruleset` table | AWS AppConfig (versioned) |
| hash-chained `audit` table | S3 Object Lock + hash chain, CloudTrail |
| `locks.py` + optimistic checks | Aurora row versioning (`reviewed_at` check) |

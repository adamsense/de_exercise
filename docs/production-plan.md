# Out of scope: what a production version would add

This version runs on one laptop for one user, which is what a one-day exercise needs. This page
lists what I deliberately left out, and for each item how I would build it and with what. None
of it is built. The point is to show that I know it is needed, and to have a plan ready.


## 1. Users, sign-in and permissions

**Now:** no auth. One local user, and every session is visible to whoever opens the app.

**Plan:**
- **Identity:** Amazon Cognito user pools. They provide hosted sign-in and sign-out pages, password
  reset and MFA. Single sign-on through SAML or OIDC lets a client firm's analysts use their
  company login.
- **API:** FastAPI checks the Cognito JWT on every request. The user id and account id come from
  the token, never from the request body.
- **Data model:** add `accounts` (the client firm), `users` (with role) and `memberships` tables.
  Every session, turn, result set and override gets `user_id` and `account_id`. Every query filters
  on them; on Postgres, row-level security enforces this in the database as well.
- **Permissions:** a few roles are enough. Analysts ask questions and accept web values. Viewers
  read shared sessions. Admins manage users and data refreshes. Sharing a session within an
  account is a flag on the session.
- **User profile:** name, default weights and preferred regions. The agent starts from these.
- **Frontend:** a sign-in page, a profile page, and sign-out. The session list shows only the
  user's own sessions and shared ones.

**Why Cognito:** it is managed, sits close to the rest of AWS, and is cheap at this scale. Auth0 or
Clerk would also work and have a nicer developer experience, but they cost more per user and add
another vendor.

## 2. Background jobs (the job queue interface)

**Now:** slow work, such as the data seed or document indexing, runs in the foreground from a
`make` command.

**Plan:** one function, `submit_job(name, payload)`, is the only way to start slow work. Locally it
runs in-process. In production it puts a message on **SQS**, and a worker picks it up. Jobs would
cover the monthly BTS and FAA data refresh, re-indexing documents, and long eval runs. Each job
records its status in a `jobs` table, so the UI can show "data refreshed on …". A dead-letter
queue catches jobs that keep failing.

## 3. Containers

**Now:** `make dev` runs the API and UI directly.

**Plan:** two Dockerfiles. The **API** image (FastAPI with uvicorn) is stateless, because
sessions, result sets and the LangGraph checkpointer all live in the database. The **worker**
image is the same code with a different entry point that reads SQS. The React build is static
files, served from **S3 behind CloudFront**. Images go to ECR, and CI builds them on every merge.

## 4. Where it runs: Lambda or EC2/ECS

The chat API streams one answer for 10 to 60 seconds, and it holds the agent's state while it
works. That decides most of this.

| | Lambda | EC2 or ECS (Fargate) |
|---|---|---|
| Good for | Short, bursty, event-driven work | Long-running requests and streaming |
| Pros | No servers, scales to zero, pay per call | No time limit, no cold starts, simple streaming, the embedding model stays loaded |
| Cons | 15-minute cap; streaming needs Lambda Web Adapter or function URLs; cold starts reload the embedding model | Pay while idle; you manage scaling (less with Fargate) |

- **Scenario A, Lambda:** the background jobs, such as the nightly data refresh, document
  indexing and eval runs. They are short, triggered by SQS or a schedule, and often idle. Lambda
  costs nothing when nothing runs. Embeddings would move to a hosted model (Bedrock), since a cold
  start can't afford to load a local model.
- **Scenario B, ECS on Fargate (or EC2):** the chat API. Streaming for up to a minute, with the
  embedding model kept warm in memory, fits a container behind an Application Load Balancer.
  Fargate saves managing servers. Plain EC2 is cheaper at steady, high load.

So my pick is the API on ECS Fargate, and the workers on Lambda behind SQS.

## 5. Database

**Now:** one SQLite file holds data, vectors, sessions and the checkpointer.

**Plan:** **RDS Postgres** with **pgvector**. SQLAlchemy already hides the engine, so the switch is
the connection string, plus the LangGraph Postgres checkpointer. Reference data (airports, routes)
is loaded by jobs. User data gets backups and point-in-time recovery.

## 6. Secrets and configuration

**Now:** `.env` on the laptop.

**Plan:** **AWS Secrets Manager** for model and API keys, read at startup. Plain settings stay in
environment variables, as now. No key ever appears in an image or in code.

## 7. Observability and cost

**Now:** a JSONL trace file per run.

**Plan:** structured logs to **CloudWatch**, and traces with **LangSmith**, one
span per graph node and per tool call. Track tokens and cost per user and per account, with a
monthly budget per account. Alarms for error rate, slow answers and reviewer-flagged answers.

## 8. Quality and safety in production

- Run the golden evals in CI on every prompt or playbook change, and block the merge on new failures.
- Give analysts a thumbs up and down on each answer, and turn bad answers into new golden questions.
- Rate-limit each user, and cap tool loops and tokens per turn. Part of this exists today.
- Keep an audit log of accepted web values: who accepted what, when, and from which page.

## 9. Data freshness and coverage

- Refresh BTS monthly and FAA yearly as scheduled jobs. The answer already shows each source's
  `as_of`.
- Add cargo (T-100 class G) and international carriers' data, which matters for airports like
  Anchorage.
- Grow the document corpus from 8 documents to every large and medium hub, with a review step,
  because each document is a source of truth for the "why".

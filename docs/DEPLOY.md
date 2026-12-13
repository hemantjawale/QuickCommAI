# Deploy QuickCommAI on Render Free with Neon Free

Use a single Render web service. The [Dockerfile](../Dockerfile) builds React,
then FastAPI serves the dashboard and API at the same address. Neon stores
the data. You need a GitHub account with access to the repo, Neon and Render.
You can skip Docker installation, a separate static site, Redis, persistent
disks, GPU hosting, paid workers, custom domains and paid AI keys.

## 1. Create the database

1. Sign in to [Neon](https://console.neon.tech/) and choose **Free**.
   Create a new project called `quickcomm`. Select AWS Singapore if available,
   near the region in [render.yaml](../render.yaml). Keep scale to zero enabled.
2. Open **SQL Editor** on the branch and database you will use. Run this
   once as the project owner. [Neon supports pgvector](https://neon.com/docs/extensions/pgvector).

   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   SELECT extversion FROM pg_extension WHERE extname = 'vector';
   ```

   Use pgvector 0.8 or newer for iterative vector search.
3. Click **Connect**, choose the same branch, database and owner role,
   and turn off connection pooling for this small single-instance demo.
   Copy the **direct PostgreSQL connection string**, including SSL settings.
   It starts with `postgresql://`. Omit any surrounding quotes or `psql`
   command. See [Neon's connection guide](https://neon.com/docs/connect/connect-from-any-app).
4. Keep this private. It contains a password. Paste it only in Render's
   secret field. Never put it in the frontend, GitHub, screenshots or chat.

## 2. Deploy both parts together

1. Sign in to [Render](https://dashboard.render.com/) with GitHub. Use a
   free Hobby workspace. To avoid overage charges, use a workspace without
   a payment method. Stop if the dashboard requires a paid resource.
2. Click **New → Blueprint**. Connect
   [hemantjawale/QuickCommAI](https://github.com/hemantjawale/QuickCommAI).
   Use branch `main` and path `render.yaml`. The Blueprint name can be
   `quickcomm`. If the service name is taken, change `name` in the YAML
   to a unique lowercase name before deploying.
3. Paste the Neon string into **DATABASE_URL**. Render generates the
   **QUICKCOMM_ADMIN_KEY** and sets **QUICKCOMM_FREE** to `1`.
   Do not add a Render database or use your local Windows database URL.
4. Check the preview. It should create **one Free web service** and
   no other resources. Choose **Deploy Blueprint**. Watch the build log.
   The first build downloads two public ONNX models and verifies their hashes.
   Wait for **Live**. See [Render Blueprints](https://render.com/docs/infrastructure-as-code).
5. Open the web service and copy its assigned HTTPS address ending in
   `.onrender.com`. Use that actual address for all checks below.

If Blueprint setup is unavailable, use **New → Web Service** instead,
select the same repo and branch, leave the root directory blank, select
Docker, Singapore, Free and health path `/healthz`. Add the same three
environment variables manually. For the admin key use a unique random
64-character hexadecimal string from a password manager. Use only one
deployment method. Render builds the Dockerfile and provides the port.

## 3. Verify the deployment

| Open this path on your service | Expected result |
| --- | --- |
| `/healthz` | `{"status":"ok"}` once startup succeeds. This probe does not query Neon. |
| `/api/v1/agents` | Ten demo companies on a new database. This checks Neon connectivity. |
| `/` | Dashboard. A new database starts with an empty feed. |
| `/?view=lab` | Interactive examples and benchmark. Guests can explore without a key. |
| `/docs` | FastAPI documentation. |

Open the service's **Environment** section and privately reveal the generated
`QUICKCOMM_ADMIN_KEY`. Use it in **Connect** on your own HTTPS dashboard.
Keep the key private, including during screen sharing. Guests only need the
public URL. **Custom preview** runs both classifiers without publishing.

For an optional public demo post, select **New post**, choose Swiggy and use
the title “Diwali Food Delivery Discount” with “5% off all deliveries on Diwali.”
as the message. Allow time for the CPU to route it and for the dashboard
to refresh. PhonePe and HDFC Bank should post simulated template replies.
The app initializes tables and profiles automatically. Your private local
database, old posts and operator credentials are never copied.

## Stay within the free plans

- [Render Free](https://render.com/docs/free) sleeps after 15 minutes
  without traffic. Waking it can take about a minute. The workspace shares
  750 free instance hours per month. Bandwidth and build minutes are also
  limited. A payment method can allow overage billing. Check **Usage**
  before large demos. Avoid uptime pingers and unnecessary redeploys.
- [Neon Free](https://neon.com/pricing) includes 100 CU-hours and 5 GB
  of network transfer per project per month. Quotas and pricing can change.
  Check the dashboard and leave the project on Free. Expect service
  suspension if you exhaust a quota.
- The [free Render instance](https://render.com/docs/compute-plans) has
  512 MB RAM and 0.1 CPU. This is a low-traffic interview demo. One process
  shares the two search models and limits concurrent inference. It uses
  catalog replies marked `template` instead of the Windows Qwen executable.
  Service questions use the existing MiniLM models and are marked `semantic`.
  Startup updates the comments source constraint automatically. No new
  environment variables or services are required.
  The trained classifiers remain available in the Routing Lab. Publishing
  still uses the existing live router.
- The hosted worker sleeps between jobs, resumes on publish and checks
  unfinished jobs on startup. Work can pause while Render sleeps. On
  `.onrender.com` the visible dashboard refreshes every 15 seconds and
  pauses after two minutes without a click or keypress. Reload to resume.
- Ordinary code pushes do not auto-deploy. Choose **Manual Deploy →
  Deploy latest commit** when ready. Changes to the Blueprint itself can
  still trigger a sync. No customer data or real financial offers belong
  on this public demo.

## If something fails

Check the first error in the Render service logs. A connection error usually
means the Neon URL, SSL settings, branch or permissions need checking. For
missing vector operators, verify the extension on that exact database.
If a model download fails, retry a single deployment after checking the
download error. For memory errors, confirm the free-mode variable is `1`,
keep the Docker start command and avoid simultaneous tests. Do not scale
up or add a paid service to troubleshoot a free-only demo.
Never share logs containing keys, passwords or connection strings.

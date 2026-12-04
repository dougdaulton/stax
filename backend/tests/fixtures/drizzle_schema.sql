-- The schema the Next.js app built with drizzle-kit migrate: its migrations
-- 0000-0012, concatenated verbatim from code/proto/frontend/drizzle/ (since removed).

-- 0000_new_mentallo.sql
CREATE TYPE "public"."day_sheet_status" AS ENUM('open', 'sent', 'paid');
CREATE TYPE "public"."list_type" AS ENUM('master', 'personal', 'team');
CREATE TYPE "public"."notify_pref" AS ENUM('sms', 'email', 'both');
CREATE TYPE "public"."payment_method" AS ENUM('venmo', 'paypal', 'cashapp', 'zelle', 'cash');
CREATE TYPE "public"."payment_status" AS ENUM('pending', 'sent', 'confirmed');
CREATE TYPE "public"."priority" AS ENUM('p1', 'p2', 'p3');
CREATE TYPE "public"."roadmap_status" AS ENUM('proposed', 'planned', 'building', 'shipped', 'declined');
CREATE TYPE "public"."role" AS ENUM('owner', 'worker');
CREATE TYPE "public"."sent_via" AS ENUM('sms', 'email');
CREATE TYPE "public"."task_status" AS ENUM('backlog', 'assigned', 'in_progress', 'done', 'verified', 'paid');
CREATE TYPE "public"."work_block_status" AS ENUM('proposed', 'accepted', 'declined', 'completed');
CREATE TABLE "accounts" (
	"user_id" text NOT NULL,
	"type" text NOT NULL,
	"provider" text NOT NULL,
	"provider_account_id" text NOT NULL,
	"refresh_token" text,
	"access_token" text,
	"expires_at" integer,
	"token_type" text,
	"scope" text,
	"id_token" text,
	"session_state" text,
	CONSTRAINT "accounts_provider_provider_account_id_pk" PRIMARY KEY("provider","provider_account_id")
);

CREATE TABLE "audit_log" (
	"id" text PRIMARY KEY NOT NULL,
	"actor_id" text,
	"action" text NOT NULL,
	"entity" text NOT NULL,
	"entity_id" text,
	"meta" jsonb,
	"created_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "day_sheets" (
	"id" text PRIMARY KEY NOT NULL,
	"user_id" text NOT NULL,
	"date" date NOT NULL,
	"task_ids" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"total_cents" integer DEFAULT 0 NOT NULL,
	"status" "day_sheet_status" DEFAULT 'open' NOT NULL,
	"sent_via" "sent_via",
	"sent_at" timestamp,
	"created_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "google_sync" (
	"user_id" text PRIMARY KEY NOT NULL,
	"google_tasklist_id" text,
	"google_calendar_connected" boolean DEFAULT false NOT NULL,
	"refresh_token_encrypted" text,
	"last_synced_at" timestamp
);

CREATE TABLE "invites" (
	"id" text PRIMARY KEY NOT NULL,
	"email" text,
	"phone" text,
	"name" text,
	"token" text NOT NULL,
	"role" "role" DEFAULT 'worker' NOT NULL,
	"payment_method" "payment_method",
	"payment_handle" text,
	"invited_by" text NOT NULL,
	"expires_at" timestamp NOT NULL,
	"accepted_at" timestamp,
	"accepted_by_user_id" text,
	"created_at" timestamp DEFAULT now() NOT NULL,
	CONSTRAINT "invites_token_unique" UNIQUE("token")
);

CREATE TABLE "lists" (
	"id" text PRIMARY KEY NOT NULL,
	"name" text NOT NULL,
	"type" "list_type" NOT NULL,
	"owner_user_id" text,
	"team_id" text,
	"created_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "payments" (
	"id" text PRIMARY KEY NOT NULL,
	"payer_id" text NOT NULL,
	"payee_id" text NOT NULL,
	"amount_cents" integer NOT NULL,
	"method" "payment_method" NOT NULL,
	"status" "payment_status" DEFAULT 'pending' NOT NULL,
	"external_note" text,
	"covers_task_ids" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"paid_at" timestamp,
	"deleted_at" timestamp,
	"created_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "push_subs" (
	"id" text PRIMARY KEY NOT NULL,
	"user_id" text NOT NULL,
	"endpoint" text NOT NULL,
	"keys_p256dh" text NOT NULL,
	"keys_auth" text NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL,
	CONSTRAINT "push_subs_endpoint_unique" UNIQUE("endpoint")
);

CREATE TABLE "roadmap_items" (
	"id" text PRIMARY KEY NOT NULL,
	"title" text NOT NULL,
	"description" text,
	"status" "roadmap_status" DEFAULT 'proposed' NOT NULL,
	"created_by" text,
	"created_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "roadmap_votes" (
	"roadmap_item_id" text NOT NULL,
	"user_id" text NOT NULL,
	"vote" integer NOT NULL,
	CONSTRAINT "roadmap_votes_roadmap_item_id_user_id_pk" PRIMARY KEY("roadmap_item_id","user_id")
);

CREATE TABLE "sessions" (
	"session_token" text PRIMARY KEY NOT NULL,
	"user_id" text NOT NULL,
	"expires" timestamp NOT NULL
);

CREATE TABLE "sync_map" (
	"task_id" text NOT NULL,
	"google_task_id" text NOT NULL,
	CONSTRAINT "sync_map_task_id_google_task_id_pk" PRIMARY KEY("task_id","google_task_id")
);

CREATE TABLE "tags" (
	"id" text PRIMARY KEY NOT NULL,
	"name" text NOT NULL,
	"color" text DEFAULT '#6b7280' NOT NULL,
	CONSTRAINT "tags_name_unique" UNIQUE("name")
);

CREATE TABLE "task_tags" (
	"task_id" text NOT NULL,
	"tag_id" text NOT NULL,
	CONSTRAINT "task_tags_task_id_tag_id_pk" PRIMARY KEY("task_id","tag_id")
);

CREATE TABLE "tasks" (
	"id" text PRIMARY KEY NOT NULL,
	"list_id" text NOT NULL,
	"title" text NOT NULL,
	"notes" text,
	"category" text,
	"priority" "priority" DEFAULT 'p2' NOT NULL,
	"status" "task_status" DEFAULT 'backlog' NOT NULL,
	"value_cents" integer,
	"currency" text DEFAULT 'USD' NOT NULL,
	"due_date" date,
	"recurrence_rule" text,
	"source_task_id" text,
	"assigned_to_user_id" text,
	"assigned_team_id" text,
	"photo_required" boolean DEFAULT false NOT NULL,
	"photo_urls" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"completed_at" timestamp,
	"verified_at" timestamp,
	"deleted_at" timestamp,
	"created_by" text NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL,
	"updated_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "team_members" (
	"team_id" text NOT NULL,
	"user_id" text NOT NULL,
	CONSTRAINT "team_members_team_id_user_id_pk" PRIMARY KEY("team_id","user_id")
);

CREATE TABLE "teams" (
	"id" text PRIMARY KEY NOT NULL,
	"name" text NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "users" (
	"id" text PRIMARY KEY NOT NULL,
	"name" text,
	"email" text,
	"email_verified" timestamp,
	"image" text,
	"role" "role" DEFAULT 'worker' NOT NULL,
	"phone" text,
	"payment_method" "payment_method",
	"payment_handle" text,
	"notify_pref" "notify_pref" DEFAULT 'email' NOT NULL,
	"google_tasks_enabled" boolean DEFAULT false NOT NULL,
	"deactivated_at" timestamp,
	"created_at" timestamp DEFAULT now() NOT NULL,
	CONSTRAINT "users_email_unique" UNIQUE("email")
);

CREATE TABLE "verification_tokens" (
	"identifier" text NOT NULL,
	"token" text NOT NULL,
	"expires" timestamp NOT NULL,
	CONSTRAINT "verification_tokens_identifier_token_pk" PRIMARY KEY("identifier","token")
);

CREATE TABLE "work_blocks" (
	"id" text PRIMARY KEY NOT NULL,
	"owner_id" text NOT NULL,
	"assignee_user_id" text,
	"assignee_team_id" text,
	"date" date NOT NULL,
	"start_time" time,
	"end_time" time,
	"task_ids" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"message" text,
	"status" "work_block_status" DEFAULT 'proposed' NOT NULL,
	"responded_at" timestamp,
	"gcal_event_id_owner" text,
	"gcal_event_id_worker" text,
	"created_at" timestamp DEFAULT now() NOT NULL
);

ALTER TABLE "accounts" ADD CONSTRAINT "accounts_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "audit_log" ADD CONSTRAINT "audit_log_actor_id_users_id_fk" FOREIGN KEY ("actor_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "day_sheets" ADD CONSTRAINT "day_sheets_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "google_sync" ADD CONSTRAINT "google_sync_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "invites" ADD CONSTRAINT "invites_invited_by_users_id_fk" FOREIGN KEY ("invited_by") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "invites" ADD CONSTRAINT "invites_accepted_by_user_id_users_id_fk" FOREIGN KEY ("accepted_by_user_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "lists" ADD CONSTRAINT "lists_owner_user_id_users_id_fk" FOREIGN KEY ("owner_user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "lists" ADD CONSTRAINT "lists_team_id_teams_id_fk" FOREIGN KEY ("team_id") REFERENCES "public"."teams"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "payments" ADD CONSTRAINT "payments_payer_id_users_id_fk" FOREIGN KEY ("payer_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "payments" ADD CONSTRAINT "payments_payee_id_users_id_fk" FOREIGN KEY ("payee_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "push_subs" ADD CONSTRAINT "push_subs_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "roadmap_items" ADD CONSTRAINT "roadmap_items_created_by_users_id_fk" FOREIGN KEY ("created_by") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "roadmap_votes" ADD CONSTRAINT "roadmap_votes_roadmap_item_id_roadmap_items_id_fk" FOREIGN KEY ("roadmap_item_id") REFERENCES "public"."roadmap_items"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "roadmap_votes" ADD CONSTRAINT "roadmap_votes_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "sessions" ADD CONSTRAINT "sessions_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "sync_map" ADD CONSTRAINT "sync_map_task_id_tasks_id_fk" FOREIGN KEY ("task_id") REFERENCES "public"."tasks"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "task_tags" ADD CONSTRAINT "task_tags_task_id_tasks_id_fk" FOREIGN KEY ("task_id") REFERENCES "public"."tasks"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "task_tags" ADD CONSTRAINT "task_tags_tag_id_tags_id_fk" FOREIGN KEY ("tag_id") REFERENCES "public"."tags"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "tasks" ADD CONSTRAINT "tasks_list_id_lists_id_fk" FOREIGN KEY ("list_id") REFERENCES "public"."lists"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "tasks" ADD CONSTRAINT "tasks_assigned_to_user_id_users_id_fk" FOREIGN KEY ("assigned_to_user_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "tasks" ADD CONSTRAINT "tasks_assigned_team_id_teams_id_fk" FOREIGN KEY ("assigned_team_id") REFERENCES "public"."teams"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "tasks" ADD CONSTRAINT "tasks_created_by_users_id_fk" FOREIGN KEY ("created_by") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "team_members" ADD CONSTRAINT "team_members_team_id_teams_id_fk" FOREIGN KEY ("team_id") REFERENCES "public"."teams"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "team_members" ADD CONSTRAINT "team_members_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "work_blocks" ADD CONSTRAINT "work_blocks_owner_id_users_id_fk" FOREIGN KEY ("owner_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "work_blocks" ADD CONSTRAINT "work_blocks_assignee_user_id_users_id_fk" FOREIGN KEY ("assignee_user_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "work_blocks" ADD CONSTRAINT "work_blocks_assignee_team_id_teams_id_fk" FOREIGN KEY ("assignee_team_id") REFERENCES "public"."teams"("id") ON DELETE no action ON UPDATE no action;
CREATE UNIQUE INDEX "day_sheets_user_date_idx" ON "day_sheets" USING btree ("user_id","date");
-- 0001_thick_makkari.sql
CREATE TYPE "public"."media_kind" AS ENUM('photo', 'video');
CREATE TYPE "public"."media_role" AS ENUM('instruction', 'proof');
CREATE TABLE "task_comments" (
	"id" text PRIMARY KEY NOT NULL,
	"task_id" text NOT NULL,
	"author_id" text NOT NULL,
	"body" text NOT NULL,
	"media_ids" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"read_at" timestamp,
	"created_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "task_media" (
	"id" text PRIMARY KEY NOT NULL,
	"task_id" text NOT NULL,
	"uploader_id" text NOT NULL,
	"kind" "media_kind" NOT NULL,
	"role" "media_role" NOT NULL,
	"url" text NOT NULL,
	"thumbnail_url" text,
	"caption" text,
	"size_bytes" integer,
	"duration_seconds" integer,
	"created_at" timestamp DEFAULT now() NOT NULL
);

ALTER TABLE "task_comments" ADD CONSTRAINT "task_comments_task_id_tasks_id_fk" FOREIGN KEY ("task_id") REFERENCES "public"."tasks"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "task_comments" ADD CONSTRAINT "task_comments_author_id_users_id_fk" FOREIGN KEY ("author_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
ALTER TABLE "task_media" ADD CONSTRAINT "task_media_task_id_tasks_id_fk" FOREIGN KEY ("task_id") REFERENCES "public"."tasks"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "task_media" ADD CONSTRAINT "task_media_uploader_id_users_id_fk" FOREIGN KEY ("uploader_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
-- 0002_spooky_lizard.sql
CREATE TYPE "public"."task_kind" AS ENUM('chore', 'opportunity', 'work', 'project', 'pool');
ALTER TABLE "tasks" ADD COLUMN "kind" "task_kind" DEFAULT 'work' NOT NULL;
ALTER TABLE "tasks" ADD COLUMN "completed_by_user_id" text;
ALTER TABLE "teams" ADD COLUMN "is_family" boolean DEFAULT false NOT NULL;
-- 0003_typical_tiger_shark.sql
CREATE TYPE "public"."claim_status" AS ENUM('pending', 'approved', 'declined', 'cancelled');
CREATE TYPE "public"."invite_status" AS ENUM('invited', 'accepted', 'declined', 'countered');
CREATE TABLE "pool_claims" (
	"id" text PRIMARY KEY NOT NULL,
	"claimer_user_id" text NOT NULL,
	"task_ids" jsonb DEFAULT '[]'::jsonb NOT NULL,
	"message" text,
	"status" "claim_status" DEFAULT 'pending' NOT NULL,
	"response_message" text,
	"responded_at" timestamp,
	"created_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "work_day_invites" (
	"work_block_id" text NOT NULL,
	"user_id" text NOT NULL,
	"status" "invite_status" DEFAULT 'invited' NOT NULL,
	"counter_date" date,
	"counter_note" text,
	"responded_at" timestamp,
	"created_at" timestamp DEFAULT now() NOT NULL,
	CONSTRAINT "work_day_invites_work_block_id_user_id_pk" PRIMARY KEY("work_block_id","user_id")
);

ALTER TABLE "pool_claims" ADD CONSTRAINT "pool_claims_claimer_user_id_users_id_fk" FOREIGN KEY ("claimer_user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "work_day_invites" ADD CONSTRAINT "work_day_invites_work_block_id_work_blocks_id_fk" FOREIGN KEY ("work_block_id") REFERENCES "public"."work_blocks"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "work_day_invites" ADD CONSTRAINT "work_day_invites_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
-- 0004_busy_assistant.sql
CREATE TYPE "public"."ai_message_role" AS ENUM('user', 'assistant');
CREATE TABLE "ai_conversations" (
	"id" text PRIMARY KEY NOT NULL,
	"owner_user_id" text NOT NULL,
	"title" text DEFAULT 'New chat' NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL,
	"updated_at" timestamp DEFAULT now() NOT NULL
);

CREATE TABLE "ai_messages" (
	"id" text PRIMARY KEY NOT NULL,
	"conversation_id" text NOT NULL,
	"role" "ai_message_role" NOT NULL,
	"content" text DEFAULT '' NOT NULL,
	"proposal" jsonb,
	"committed_at" timestamp,
	"created_at" timestamp DEFAULT now() NOT NULL
);

ALTER TABLE "ai_conversations" ADD CONSTRAINT "ai_conversations_owner_user_id_users_id_fk" FOREIGN KEY ("owner_user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "ai_messages" ADD CONSTRAINT "ai_messages_conversation_id_ai_conversations_id_fk" FOREIGN KEY ("conversation_id") REFERENCES "public"."ai_conversations"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "users" ALTER COLUMN "role" DROP DEFAULT;
ALTER TABLE "invites" ALTER COLUMN "role" DROP DEFAULT;
ALTER TYPE "public"."role" RENAME TO "role_old";
CREATE TYPE "public"."role" AS ENUM('admin', 'captain', 'member');
ALTER TABLE "users" ALTER COLUMN "role" TYPE "public"."role" USING (CASE "role"::text WHEN 'owner' THEN 'admin' WHEN 'worker' THEN 'member' ELSE 'member' END)::"public"."role";
ALTER TABLE "invites" ALTER COLUMN "role" TYPE "public"."role" USING (CASE "role"::text WHEN 'owner' THEN 'admin' WHEN 'worker' THEN 'member' ELSE 'member' END)::"public"."role";
ALTER TABLE "users" ALTER COLUMN "role" SET DEFAULT 'member';
ALTER TABLE "invites" ALTER COLUMN "role" SET DEFAULT 'member';
DROP TYPE "public"."role_old";
CREATE TABLE "settings" (
	"key" text PRIMARY KEY NOT NULL,
	"value" text NOT NULL,
	"updated_at" timestamp DEFAULT now() NOT NULL
);
-- 0005_heavy_tattoo.sql
ALTER TABLE "ai_conversations" ADD COLUMN "archived_at" timestamp;
-- 0006_nosy_betty_brant.sql
CREATE TYPE "public"."project_status" AS ENUM('active', 'done', 'archived');
CREATE TYPE "public"."project_type" AS ENUM('project', 'workday');
CREATE TABLE "projects" (
	"id" text PRIMARY KEY NOT NULL,
	"name" text NOT NULL,
	"type" "project_type" DEFAULT 'project' NOT NULL,
	"notes" text,
	"status" "project_status" DEFAULT 'active' NOT NULL,
	"owner_user_id" text NOT NULL,
	"date" date,
	"start_time" time,
	"end_time" time,
	"gcal_event_id" text,
	"created_at" timestamp DEFAULT now() NOT NULL,
	"updated_at" timestamp DEFAULT now() NOT NULL
);

ALTER TABLE "tasks" ADD COLUMN "project_id" text;
ALTER TABLE "projects" ADD CONSTRAINT "projects_owner_user_id_users_id_fk" FOREIGN KEY ("owner_user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "tasks" ADD CONSTRAINT "tasks_project_id_projects_id_fk" FOREIGN KEY ("project_id") REFERENCES "public"."projects"("id") ON DELETE set null ON UPDATE no action;
-- 0007_far_songbird.sql
CREATE TABLE "project_members" (
	"id" text PRIMARY KEY NOT NULL,
	"project_id" text NOT NULL,
	"user_id" text,
	"team_id" text,
	"created_at" timestamp DEFAULT now() NOT NULL
);

ALTER TABLE "project_members" ADD CONSTRAINT "project_members_project_id_projects_id_fk" FOREIGN KEY ("project_id") REFERENCES "public"."projects"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "project_members" ADD CONSTRAINT "project_members_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "project_members" ADD CONSTRAINT "project_members_team_id_teams_id_fk" FOREIGN KEY ("team_id") REFERENCES "public"."teams"("id") ON DELETE cascade ON UPDATE no action;
CREATE UNIQUE INDEX "project_members_project_user_uq" ON "project_members" USING btree ("project_id","user_id");
CREATE UNIQUE INDEX "project_members_project_team_uq" ON "project_members" USING btree ("project_id","team_id");
-- 0008_loud_blur.sql
CREATE TABLE "project_invites" (
	"project_id" text NOT NULL,
	"user_id" text NOT NULL,
	"status" "invite_status" DEFAULT 'invited' NOT NULL,
	"counter_date" date,
	"counter_note" text,
	"responded_at" timestamp,
	"created_at" timestamp DEFAULT now() NOT NULL,
	CONSTRAINT "project_invites_project_id_user_id_pk" PRIMARY KEY("project_id","user_id")
);

ALTER TABLE "project_invites" ADD CONSTRAINT "project_invites_project_id_projects_id_fk" FOREIGN KEY ("project_id") REFERENCES "public"."projects"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "project_invites" ADD CONSTRAINT "project_invites_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;
-- ----------------------------------------------------------------------------
-- P2 backfill: fold existing work_blocks (those that have crew invites) into
-- the unified projects model. Idempotent — guarded by NOT EXISTS / IS NULL /
-- ON CONFLICT, so re-running is safe. The work_block id is reused as the new
-- workday project id, which keeps task + invite correlation trivial.
-- ----------------------------------------------------------------------------
INSERT INTO "projects" ("id", "name", "type", "notes", "status", "owner_user_id", "date", "start_time", "end_time", "gcal_event_id", "created_at", "updated_at")
SELECT wb."id",
       'Work Day ' || to_char(wb."date", 'YYYY-MM-DD'),
       'workday',
       wb."message",
       CASE wb."status"
         WHEN 'completed' THEN 'done'::"project_status"
         WHEN 'declined' THEN 'archived'::"project_status"
         ELSE 'active'::"project_status"
       END,
       wb."owner_id",
       wb."date", wb."start_time", wb."end_time", wb."gcal_event_id_owner",
       wb."created_at", now()
FROM "work_blocks" wb
WHERE EXISTS (SELECT 1 FROM "work_day_invites" wdi WHERE wdi."work_block_id" = wb."id")
  AND NOT EXISTS (SELECT 1 FROM "projects" p WHERE p."id" = wb."id");
UPDATE "tasks" t
SET "project_id" = wb."id", "updated_at" = now()
FROM "work_blocks" wb
WHERE EXISTS (SELECT 1 FROM "projects" p WHERE p."id" = wb."id" AND p."type" = 'workday')
  AND t."id" IN (SELECT jsonb_array_elements_text(wb."task_ids"))
  AND t."project_id" IS NULL;
INSERT INTO "project_invites" ("project_id", "user_id", "status", "counter_date", "counter_note", "responded_at", "created_at")
SELECT wdi."work_block_id", wdi."user_id", wdi."status", wdi."counter_date", wdi."counter_note", wdi."responded_at", wdi."created_at"
FROM "work_day_invites" wdi
WHERE EXISTS (SELECT 1 FROM "projects" p WHERE p."id" = wdi."work_block_id" AND p."type" = 'workday')
ON CONFLICT ("project_id", "user_id") DO NOTHING;
-- 0009_fluffy_groot.sql
CREATE TABLE "task_dependencies" (
	"task_id" text NOT NULL,
	"depends_on_task_id" text NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL,
	CONSTRAINT "task_dependencies_task_id_depends_on_task_id_pk" PRIMARY KEY("task_id","depends_on_task_id")
);

ALTER TABLE "task_dependencies" ADD CONSTRAINT "task_dependencies_task_id_tasks_id_fk" FOREIGN KEY ("task_id") REFERENCES "public"."tasks"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "task_dependencies" ADD CONSTRAINT "task_dependencies_depends_on_task_id_tasks_id_fk" FOREIGN KEY ("depends_on_task_id") REFERENCES "public"."tasks"("id") ON DELETE cascade ON UPDATE no action;
-- 0010_rare_ultragirl.sql
ALTER TABLE "tasks" ADD COLUMN "color" text;
-- 0011_wise_beast.sql
CREATE TABLE "task_occurrences" (
	"id" text PRIMARY KEY NOT NULL,
	"series_id" text NOT NULL,
	"task_id" text NOT NULL,
	"due_date" date NOT NULL,
	"completed_at" timestamp,
	"was_late" boolean NOT NULL,
	"completed_by_user_id" text,
	"created_at" timestamp DEFAULT now() NOT NULL
);

ALTER TABLE "tasks" ADD COLUMN "days_of_week" jsonb;
ALTER TABLE "tasks" ADD COLUMN "urgent" boolean DEFAULT false NOT NULL;
ALTER TABLE "tasks" ADD COLUMN "quieted_on" date;
ALTER TABLE "tasks" ADD COLUMN "series_id" text;
ALTER TABLE "task_occurrences" ADD CONSTRAINT "task_occurrences_task_id_tasks_id_fk" FOREIGN KEY ("task_id") REFERENCES "public"."tasks"("id") ON DELETE cascade ON UPDATE no action;
ALTER TABLE "task_occurrences" ADD CONSTRAINT "task_occurrences_completed_by_user_id_users_id_fk" FOREIGN KEY ("completed_by_user_id") REFERENCES "public"."users"("id") ON DELETE no action ON UPDATE no action;
-- 0012_vengeful_scream.sql
CREATE TYPE "public"."prioritization_model" AS ENUM('eisenhower', 'triage');
ALTER TABLE "tasks" ADD COLUMN "prioritization_model" "prioritization_model" DEFAULT 'eisenhower' NOT NULL;
ALTER TABLE "tasks" ADD COLUMN "delay_consequence" text;
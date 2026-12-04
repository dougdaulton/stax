-- A Stax database the Python app made before Sane (the old track at 0002), with
-- the Drizzle fixture converted by it. Made with pg_dump --inserts -n public.

CREATE TABLE public.ai_conversations (
    id character varying(36) NOT NULL,
    owner_user_id character varying(36) NOT NULL,
    title text DEFAULT 'New chat'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    archived_at timestamp with time zone,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL
);

CREATE TABLE public.ai_messages (
    id character varying(36) NOT NULL,
    conversation_id character varying(36) NOT NULL,
    role character varying(20) NOT NULL,
    content text DEFAULT ''::text NOT NULL,
    proposal jsonb,
    committed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_ai_messages_role CHECK (((role)::text = ANY ((ARRAY['user'::character varying, 'assistant'::character varying])::text[])))
);

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);

CREATE TABLE public.audit_log (
    id character varying(36) NOT NULL,
    actor_id character varying(36),
    action text NOT NULL,
    entity text NOT NULL,
    entity_id text,
    meta jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL
);

CREATE TABLE public.auth_sessions (
    id character varying(36) NOT NULL,
    user_id character varying(36) NOT NULL,
    token_hash character varying(64) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    user_agent character varying(500),
    ip_address character varying(45),
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.day_sheets (
    id character varying(36) NOT NULL,
    user_id character varying(36) NOT NULL,
    date date NOT NULL,
    task_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    total_cents integer DEFAULT 0 NOT NULL,
    status character varying(20) DEFAULT 'open'::character varying NOT NULL,
    sent_via character varying(20),
    sent_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_day_sheets_sent_via CHECK (((sent_via)::text = ANY ((ARRAY['sms'::character varying, 'email'::character varying])::text[]))),
    CONSTRAINT ck_day_sheets_status CHECK (((status)::text = ANY ((ARRAY['open'::character varying, 'sent'::character varying, 'paid'::character varying])::text[])))
);

CREATE TABLE public.google_sync (
    user_id character varying(36) NOT NULL,
    google_tasklist_id text,
    google_calendar_connected boolean DEFAULT false NOT NULL,
    refresh_token_encrypted text,
    last_synced_at timestamp with time zone
);

CREATE TABLE public.invites (
    id character varying(36) NOT NULL,
    email text,
    phone text,
    name text,
    token text NOT NULL,
    role character varying(20) DEFAULT 'member'::character varying NOT NULL,
    payment_method character varying(20),
    payment_handle text,
    invited_by character varying(36) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    accepted_at timestamp with time zone,
    accepted_by_user_id character varying(36),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_invites_payment_method CHECK (((payment_method)::text = ANY ((ARRAY['venmo'::character varying, 'paypal'::character varying, 'cashapp'::character varying, 'zelle'::character varying, 'cash'::character varying])::text[]))),
    CONSTRAINT ck_invites_role CHECK (((role)::text = ANY ((ARRAY['admin'::character varying, 'captain'::character varying, 'member'::character varying])::text[])))
);

CREATE TABLE public.lists (
    id character varying(36) NOT NULL,
    name text NOT NULL,
    type character varying(20) NOT NULL,
    owner_user_id character varying(36),
    team_id character varying(36),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_lists_type CHECK (((type)::text = ANY ((ARRAY['master'::character varying, 'personal'::character varying, 'team'::character varying])::text[])))
);

CREATE TABLE public.magic_link_tokens (
    id character varying(36) NOT NULL,
    email character varying(255) NOT NULL,
    token_hash character varying(64) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    used_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.payments (
    id character varying(36) NOT NULL,
    payer_id character varying(36) NOT NULL,
    payee_id character varying(36) NOT NULL,
    amount_cents integer NOT NULL,
    method character varying(20) NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    external_note text,
    covers_task_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    paid_at timestamp with time zone,
    deleted_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_payments_method CHECK (((method)::text = ANY ((ARRAY['venmo'::character varying, 'paypal'::character varying, 'cashapp'::character varying, 'zelle'::character varying, 'cash'::character varying])::text[]))),
    CONSTRAINT ck_payments_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'sent'::character varying, 'confirmed'::character varying])::text[])))
);

CREATE TABLE public.pool_claims (
    id character varying(36) NOT NULL,
    claimer_user_id character varying(36) NOT NULL,
    task_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    message text,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    response_message text,
    responded_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_pool_claims_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'approved'::character varying, 'declined'::character varying, 'cancelled'::character varying])::text[])))
);

CREATE TABLE public.project_invites (
    project_id character varying(36) NOT NULL,
    user_id character varying(36) NOT NULL,
    status character varying(20) DEFAULT 'invited'::character varying NOT NULL,
    counter_date date,
    counter_note text,
    responded_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_project_invites_status CHECK (((status)::text = ANY ((ARRAY['invited'::character varying, 'accepted'::character varying, 'declined'::character varying, 'countered'::character varying])::text[])))
);

CREATE TABLE public.project_members (
    id character varying(36) NOT NULL,
    project_id character varying(36) NOT NULL,
    user_id character varying(36),
    team_id character varying(36),
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.projects (
    id character varying(36) NOT NULL,
    name text NOT NULL,
    type character varying(20) DEFAULT 'project'::character varying NOT NULL,
    notes text,
    status character varying(20) DEFAULT 'active'::character varying NOT NULL,
    owner_user_id character varying(36) NOT NULL,
    date date,
    start_time time without time zone,
    end_time time without time zone,
    gcal_event_id text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_projects_status CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'done'::character varying, 'archived'::character varying])::text[]))),
    CONSTRAINT ck_projects_type CHECK (((type)::text = ANY ((ARRAY['project'::character varying, 'workday'::character varying])::text[])))
);

CREATE TABLE public.push_subs (
    id character varying(36) NOT NULL,
    user_id character varying(36) NOT NULL,
    endpoint text NOT NULL,
    keys_p256dh text NOT NULL,
    keys_auth text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.roadmap_items (
    id character varying(36) NOT NULL,
    title text NOT NULL,
    description text,
    status character varying(20) DEFAULT 'proposed'::character varying NOT NULL,
    created_by character varying(36),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_roadmap_items_status CHECK (((status)::text = ANY ((ARRAY['proposed'::character varying, 'planned'::character varying, 'building'::character varying, 'shipped'::character varying, 'declined'::character varying])::text[])))
);

CREATE TABLE public.roadmap_votes (
    roadmap_item_id character varying(36) NOT NULL,
    user_id character varying(36) NOT NULL,
    vote integer NOT NULL
);

CREATE TABLE public.settings (
    key text NOT NULL,
    value text NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.sync_map (
    task_id character varying(36) NOT NULL,
    google_task_id text NOT NULL
);

CREATE TABLE public.tags (
    id character varying(36) NOT NULL,
    name text NOT NULL,
    color text DEFAULT '#6b7280'::text NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL
);

CREATE TABLE public.task_comments (
    id character varying(36) NOT NULL,
    task_id character varying(36) NOT NULL,
    author_id character varying(36) NOT NULL,
    body text NOT NULL,
    media_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    read_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL
);

CREATE TABLE public.task_dependencies (
    task_id character varying(36) NOT NULL,
    depends_on_task_id character varying(36) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE public.task_media (
    id character varying(36) NOT NULL,
    task_id character varying(36) NOT NULL,
    uploader_id character varying(36) NOT NULL,
    kind character varying(20) NOT NULL,
    role character varying(20) NOT NULL,
    url text NOT NULL,
    thumbnail_url text,
    caption text,
    size_bytes integer,
    duration_seconds integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_task_media_kind CHECK (((kind)::text = ANY ((ARRAY['photo'::character varying, 'video'::character varying])::text[]))),
    CONSTRAINT ck_task_media_role CHECK (((role)::text = ANY ((ARRAY['instruction'::character varying, 'proof'::character varying])::text[])))
);

CREATE TABLE public.task_occurrences (
    id character varying(36) NOT NULL,
    series_id character varying(36) NOT NULL,
    task_id character varying(36) NOT NULL,
    due_date date NOT NULL,
    completed_at timestamp with time zone,
    was_late boolean NOT NULL,
    completed_by_user_id character varying(36),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL
);

CREATE TABLE public.task_tags (
    task_id character varying(36) NOT NULL,
    tag_id character varying(36) NOT NULL
);

CREATE TABLE public.tasks (
    id character varying(36) NOT NULL,
    list_id character varying(36) NOT NULL,
    title text NOT NULL,
    notes text,
    category text,
    priority character varying(20) DEFAULT 'p2'::character varying NOT NULL,
    status character varying(20) DEFAULT 'backlog'::character varying NOT NULL,
    value_cents integer,
    currency text DEFAULT 'USD'::text NOT NULL,
    due_date date,
    recurrence_rule text,
    source_task_id character varying(36),
    assigned_to_user_id character varying(36),
    assigned_team_id character varying(36),
    photo_required boolean DEFAULT false NOT NULL,
    photo_urls jsonb DEFAULT '[]'::jsonb NOT NULL,
    completed_at timestamp with time zone,
    verified_at timestamp with time zone,
    deleted_at timestamp with time zone,
    created_by character varying(36) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    kind character varying(20) DEFAULT 'work'::character varying NOT NULL,
    completed_by_user_id character varying(36),
    project_id character varying(36),
    color text,
    days_of_week jsonb,
    urgent boolean DEFAULT false NOT NULL,
    quieted_on date,
    series_id character varying(36),
    prioritization_model character varying(20) DEFAULT 'eisenhower'::character varying NOT NULL,
    delay_consequence text,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_tasks_kind CHECK (((kind)::text = ANY ((ARRAY['chore'::character varying, 'opportunity'::character varying, 'work'::character varying, 'project'::character varying, 'pool'::character varying])::text[]))),
    CONSTRAINT ck_tasks_prioritization_model CHECK (((prioritization_model)::text = ANY ((ARRAY['eisenhower'::character varying, 'triage'::character varying])::text[]))),
    CONSTRAINT ck_tasks_priority CHECK (((priority)::text = ANY ((ARRAY['p1'::character varying, 'p2'::character varying, 'p3'::character varying])::text[]))),
    CONSTRAINT ck_tasks_status CHECK (((status)::text = ANY ((ARRAY['backlog'::character varying, 'assigned'::character varying, 'in_progress'::character varying, 'done'::character varying, 'verified'::character varying, 'paid'::character varying])::text[])))
);

CREATE TABLE public.team_members (
    team_id character varying(36) NOT NULL,
    user_id character varying(36) NOT NULL
);

CREATE TABLE public.teams (
    id character varying(36) NOT NULL,
    name text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    is_family boolean DEFAULT false NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL
);

CREATE TABLE public.users (
    id character varying(36) NOT NULL,
    name text,
    email text,
    email_verified timestamp with time zone,
    image text,
    role character varying(20) DEFAULT 'member'::character varying NOT NULL,
    phone text,
    payment_method character varying(20),
    payment_handle text,
    notify_pref character varying(20) DEFAULT 'email'::character varying NOT NULL,
    google_tasks_enabled boolean DEFAULT false NOT NULL,
    deactivated_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_users_notify_pref CHECK (((notify_pref)::text = ANY ((ARRAY['sms'::character varying, 'email'::character varying, 'both'::character varying])::text[]))),
    CONSTRAINT ck_users_payment_method CHECK (((payment_method)::text = ANY ((ARRAY['venmo'::character varying, 'paypal'::character varying, 'cashapp'::character varying, 'zelle'::character varying, 'cash'::character varying])::text[]))),
    CONSTRAINT ck_users_role CHECK (((role)::text = ANY ((ARRAY['admin'::character varying, 'captain'::character varying, 'member'::character varying])::text[])))
);

CREATE TABLE public.work_blocks (
    id character varying(36) NOT NULL,
    owner_id character varying(36) NOT NULL,
    assignee_user_id character varying(36),
    assignee_team_id character varying(36),
    date date NOT NULL,
    start_time time without time zone,
    end_time time without time zone,
    task_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    message text,
    status character varying(20) DEFAULT 'proposed'::character varying NOT NULL,
    responded_at timestamp with time zone,
    gcal_event_id_owner text,
    gcal_event_id_worker text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id character varying(100) NOT NULL,
    persona_id character varying(100) NOT NULL,
    CONSTRAINT ck_work_blocks_status CHECK (((status)::text = ANY ((ARRAY['proposed'::character varying, 'accepted'::character varying, 'declined'::character varying, 'completed'::character varying])::text[])))
);

CREATE TABLE public.work_day_invites (
    work_block_id character varying(36) NOT NULL,
    user_id character varying(36) NOT NULL,
    status character varying(20) DEFAULT 'invited'::character varying NOT NULL,
    counter_date date,
    counter_note text,
    responded_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_work_day_invites_status CHECK (((status)::text = ANY ((ARRAY['invited'::character varying, 'accepted'::character varying, 'declined'::character varying, 'countered'::character varying])::text[])))
);

INSERT INTO public.ai_conversations VALUES ('c-1', 'u-admin', 'Weekend', '2026-12-04 07:05:34.455355+00', '2026-12-04 07:05:34.455355+00', NULL, 'local', 'default');

INSERT INTO public.ai_messages VALUES ('m-1', 'c-1', 'assistant', 'Here is a plan', '[{"title": "Rake"}]', NULL, '2026-12-04 07:05:34.456132+00');

INSERT INTO public.alembic_version VALUES ('0002');

INSERT INTO public.audit_log VALUES ('a-1', 'u-admin', 'task.create', 'task', 'k-1', '{"title": "Mow the lawn"}', '2026-12-04 07:05:34.468944+00', 'local', 'default');

INSERT INTO public.auth_sessions VALUES ('as-1', 'u-admin', 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', '2026-08-01 00:00:00+00', NULL, NULL, '2026-07-01 00:00:00+00');

INSERT INTO public.day_sheets VALUES ('ds-1', 'u-kid', '2026-07-05', '["k-1"]', 1500, 'paid', NULL, NULL, '2026-12-04 07:05:34.464235+00', 'local', 'default');

INSERT INTO public.google_sync VALUES ('u-admin', 'gl-1', true, NULL, NULL);

INSERT INTO public.invites VALUES ('i-1', 'sam@example.com', NULL, NULL, 'tok-123', 'member', NULL, NULL, 'u-admin', '2026-08-01 00:00:00+00', NULL, NULL, '2026-12-04 07:05:34.454476+00', 'local', 'default');

INSERT INTO public.lists VALUES ('l-master', 'Master List', 'master', 'u-admin', NULL, '2026-12-04 07:05:34.447472+00', 'local', 'default');

INSERT INTO public.magic_link_tokens VALUES ('ml-1', 'kit@example.com', 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb', '2026-08-01 00:00:00+00', NULL, '2026-07-01 00:00:00+00');

INSERT INTO public.payments VALUES ('pay-1', 'u-admin', 'u-kid', 1500, 'venmo', 'sent', NULL, '["k-1"]', NULL, NULL, '2026-12-04 07:05:34.453632+00', 'local', 'default');

INSERT INTO public.pool_claims VALUES ('pc-1', 'u-kid', '["k-2"]', NULL, 'pending', NULL, NULL, '2026-12-04 07:05:34.466432+00', 'local', 'default');

INSERT INTO public.project_invites VALUES ('p-day', 'u-new', 'invited', NULL, NULL, NULL, '2026-12-04 07:05:34.458525+00');

INSERT INTO public.project_members VALUES ('pm-1', 'p-day', 'u-kid', NULL, '2026-12-04 07:05:34.457555+00');

INSERT INTO public.projects VALUES ('p-day', 'Spring cleanup', 'workday', NULL, 'active', 'u-admin', '2026-07-10', '09:00:00', NULL, NULL, '2026-12-04 07:05:34.449026+00', '2026-12-04 07:05:34.449026+00', 'local', 'default');

INSERT INTO public.push_subs VALUES ('ps-1', 'u-kid', 'https://push.example.com/1', 'p256', 'auth', '2026-12-04 07:05:34.463622+00');

INSERT INTO public.roadmap_items VALUES ('r-1', 'Dark mode', NULL, 'planned', 'u-kid', '2026-12-04 07:05:34.467176+00', 'local', 'default');

INSERT INTO public.roadmap_votes VALUES ('r-1', 'u-admin', 1);

INSERT INTO public.settings VALUES ('anthropic_model', 'claude-sonnet-4-6', '2026-12-04 07:05:34.456781+00');

INSERT INTO public.sync_map VALUES ('k-1', 'gt-1');

INSERT INTO public.tags VALUES ('g-yard', 'yard', '#22c55e', 'local', 'default');

INSERT INTO public.task_comments VALUES ('cm-1', 'k-1', 'u-kid', 'All done', '["md-1"]', NULL, '2026-12-04 07:05:34.461131+00', 'local', 'default');

INSERT INTO public.task_dependencies VALUES ('k-2', 'k-1', '2026-12-04 07:05:34.452789+00');

INSERT INTO public.task_media VALUES ('md-1', 'k-1', 'u-kid', 'photo', 'proof', '/api/media/md-1', NULL, NULL, NULL, NULL, '2026-12-04 07:05:34.460072+00', 'local', 'default');

INSERT INTO public.task_occurrences VALUES ('o-1', 'k-1', 'k-1', '2026-07-05', '2026-07-05 18:00:00+00', false, 'u-kid', '2026-12-04 07:05:34.459261+00', 'local', 'default');

INSERT INTO public.task_tags VALUES ('k-1', 'g-yard');

INSERT INTO public.tasks VALUES ('k-1', 'l-master', 'Mow the lawn', NULL, NULL, 'p1', 'done', 1500, 'USD', '2026-07-05', 'weekly', NULL, NULL, NULL, false, '["/a.jpg"]', NULL, NULL, NULL, 'u-admin', '2026-07-04 12:30:00+00', '2026-07-04 12:30:00+00', 'chore', NULL, 'p-day', NULL, '[1, 3]', true, NULL, NULL, 'triage', NULL, 'local', 'default');
INSERT INTO public.tasks VALUES ('k-2', 'l-master', 'Wash the car', NULL, NULL, 'p3', 'backlog', NULL, 'USD', NULL, NULL, NULL, NULL, NULL, false, '[]', NULL, NULL, NULL, 'u-admin', '2026-07-04 13:00:00+00', '2026-07-04 13:00:00+00', 'pool', NULL, NULL, NULL, NULL, false, NULL, NULL, 'eisenhower', NULL, 'local', 'default');

INSERT INTO public.team_members VALUES ('t-fam', 'u-kid');

INSERT INTO public.teams VALUES ('t-fam', 'Family', '2026-12-04 07:05:34.445675+00', true, 'local', 'default');

INSERT INTO public.users VALUES ('u-new', 'Nova', 'nova@example.com', NULL, NULL, 'captain', NULL, NULL, NULL, 'email', false, NULL, '2026-07-03 10:00:00+00');
INSERT INTO public.users VALUES ('u-admin', 'Dana', 'dana@example.com', '2026-07-01 08:00:00+00', NULL, 'admin', NULL, NULL, NULL, 'email', false, NULL, '2026-07-01 08:00:00+00');
INSERT INTO public.users VALUES ('u-kid', 'Kit', 'kit@example.com', '2026-07-02 09:00:00+00', NULL, 'member', NULL, 'venmo', NULL, 'both', false, NULL, '2026-07-02 09:00:00+00');

INSERT INTO public.work_blocks VALUES ('wb-1', 'u-admin', 'u-kid', NULL, '2026-07-06', NULL, NULL, '["k-2"]', NULL, 'accepted', NULL, NULL, NULL, '2026-12-04 07:05:34.464918+00', 'local', 'default');

INSERT INTO public.work_day_invites VALUES ('wb-1', 'u-kid', 'accepted', NULL, NULL, NULL, '2026-12-04 07:05:34.465719+00');

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);

ALTER TABLE ONLY public.ai_conversations
    ADD CONSTRAINT "fk_ai_conversations_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.ai_messages
    ADD CONSTRAINT "fk_ai_messages_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT "fk_audit_log_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.day_sheets
    ADD CONSTRAINT "fk_day_sheets_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.google_sync
    ADD CONSTRAINT "fk_google_sync_user_id_None" PRIMARY KEY (user_id);

ALTER TABLE ONLY public.invites
    ADD CONSTRAINT "fk_invites_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.lists
    ADD CONSTRAINT "fk_lists_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT "fk_payments_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.pool_claims
    ADD CONSTRAINT "fk_pool_claims_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.project_invites
    ADD CONSTRAINT "fk_project_invites_project_id_None" PRIMARY KEY (project_id, user_id);

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT "fk_project_members_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT "fk_projects_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.push_subs
    ADD CONSTRAINT "fk_push_subs_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.roadmap_items
    ADD CONSTRAINT "fk_roadmap_items_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.roadmap_votes
    ADD CONSTRAINT "fk_roadmap_votes_roadmap_item_id_None" PRIMARY KEY (roadmap_item_id, user_id);

ALTER TABLE ONLY public.settings
    ADD CONSTRAINT "fk_settings_key_None" PRIMARY KEY (key);

ALTER TABLE ONLY public.sync_map
    ADD CONSTRAINT "fk_sync_map_task_id_None" PRIMARY KEY (task_id, google_task_id);

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT "fk_tags_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.task_comments
    ADD CONSTRAINT "fk_task_comments_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.task_dependencies
    ADD CONSTRAINT "fk_task_dependencies_task_id_None" PRIMARY KEY (task_id, depends_on_task_id);

ALTER TABLE ONLY public.task_media
    ADD CONSTRAINT "fk_task_media_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.task_occurrences
    ADD CONSTRAINT "fk_task_occurrences_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.task_tags
    ADD CONSTRAINT "fk_task_tags_task_id_None" PRIMARY KEY (task_id, tag_id);

ALTER TABLE ONLY public.tasks
    ADD CONSTRAINT "fk_tasks_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.team_members
    ADD CONSTRAINT "fk_team_members_team_id_None" PRIMARY KEY (team_id, user_id);

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT "fk_teams_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT "fk_users_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.work_blocks
    ADD CONSTRAINT "fk_work_blocks_id_None" PRIMARY KEY (id);

ALTER TABLE ONLY public.work_day_invites
    ADD CONSTRAINT "fk_work_day_invites_work_block_id_None" PRIMARY KEY (work_block_id, user_id);

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT pk_auth_sessions PRIMARY KEY (id);

ALTER TABLE ONLY public.magic_link_tokens
    ADD CONSTRAINT pk_magic_link_tokens PRIMARY KEY (id);

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT uq_auth_sessions_token_hash UNIQUE (token_hash);

ALTER TABLE ONLY public.invites
    ADD CONSTRAINT uq_invites_token UNIQUE (token);

ALTER TABLE ONLY public.magic_link_tokens
    ADD CONSTRAINT uq_magic_link_tokens_token_hash UNIQUE (token_hash);

ALTER TABLE ONLY public.push_subs
    ADD CONSTRAINT uq_push_subs_endpoint UNIQUE (endpoint);

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT uq_tags_scope_name UNIQUE (tenant_id, persona_id, name);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT uq_users_email UNIQUE (email);

CREATE UNIQUE INDEX day_sheets_user_date_idx ON public.day_sheets USING btree (user_id, date);

CREATE INDEX ix_ai_conversations_tenant_id_persona_id ON public.ai_conversations USING btree (tenant_id, persona_id);

CREATE INDEX ix_audit_log_tenant_id_persona_id ON public.audit_log USING btree (tenant_id, persona_id);

CREATE INDEX ix_auth_sessions_user_id ON public.auth_sessions USING btree (user_id);

CREATE INDEX ix_day_sheets_tenant_id_persona_id ON public.day_sheets USING btree (tenant_id, persona_id);

CREATE INDEX ix_invites_tenant_id_persona_id ON public.invites USING btree (tenant_id, persona_id);

CREATE INDEX ix_lists_tenant_id_persona_id ON public.lists USING btree (tenant_id, persona_id);

CREATE INDEX ix_magic_link_tokens_email ON public.magic_link_tokens USING btree (email);

CREATE INDEX ix_payments_tenant_id_persona_id ON public.payments USING btree (tenant_id, persona_id);

CREATE INDEX ix_pool_claims_tenant_id_persona_id ON public.pool_claims USING btree (tenant_id, persona_id);

CREATE INDEX ix_projects_tenant_id_persona_id ON public.projects USING btree (tenant_id, persona_id);

CREATE INDEX ix_roadmap_items_tenant_id_persona_id ON public.roadmap_items USING btree (tenant_id, persona_id);

CREATE INDEX ix_tags_tenant_id_persona_id ON public.tags USING btree (tenant_id, persona_id);

CREATE INDEX ix_task_comments_tenant_id_persona_id ON public.task_comments USING btree (tenant_id, persona_id);

CREATE INDEX ix_task_media_tenant_id_persona_id ON public.task_media USING btree (tenant_id, persona_id);

CREATE INDEX ix_task_occurrences_tenant_id_persona_id ON public.task_occurrences USING btree (tenant_id, persona_id);

CREATE INDEX ix_tasks_tenant_id_persona_id ON public.tasks USING btree (tenant_id, persona_id);

CREATE INDEX ix_teams_tenant_id_persona_id ON public.teams USING btree (tenant_id, persona_id);

CREATE INDEX ix_work_blocks_tenant_id_persona_id ON public.work_blocks USING btree (tenant_id, persona_id);

CREATE UNIQUE INDEX project_members_project_team_uq ON public.project_members USING btree (project_id, team_id);

CREATE UNIQUE INDEX project_members_project_user_uq ON public.project_members USING btree (project_id, user_id);

ALTER TABLE ONLY public.ai_conversations
    ADD CONSTRAINT fk_ai_conversations_owner_user_id_users FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.ai_messages
    ADD CONSTRAINT fk_ai_messages_conversation_id_ai_conversations FOREIGN KEY (conversation_id) REFERENCES public.ai_conversations(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT fk_audit_log_actor_id_users FOREIGN KEY (actor_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT fk_auth_sessions_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.day_sheets
    ADD CONSTRAINT fk_day_sheets_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.google_sync
    ADD CONSTRAINT fk_google_sync_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.invites
    ADD CONSTRAINT fk_invites_accepted_by_user_id_users FOREIGN KEY (accepted_by_user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.invites
    ADD CONSTRAINT fk_invites_invited_by_users FOREIGN KEY (invited_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.lists
    ADD CONSTRAINT fk_lists_owner_user_id_users FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.lists
    ADD CONSTRAINT fk_lists_team_id_teams FOREIGN KEY (team_id) REFERENCES public.teams(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT fk_payments_payee_id_users FOREIGN KEY (payee_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT fk_payments_payer_id_users FOREIGN KEY (payer_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.pool_claims
    ADD CONSTRAINT fk_pool_claims_claimer_user_id_users FOREIGN KEY (claimer_user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.project_invites
    ADD CONSTRAINT fk_project_invites_project_id_projects FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.project_invites
    ADD CONSTRAINT fk_project_invites_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT fk_project_members_project_id_projects FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT fk_project_members_team_id_teams FOREIGN KEY (team_id) REFERENCES public.teams(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.project_members
    ADD CONSTRAINT fk_project_members_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.projects
    ADD CONSTRAINT fk_projects_owner_user_id_users FOREIGN KEY (owner_user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.push_subs
    ADD CONSTRAINT fk_push_subs_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.roadmap_items
    ADD CONSTRAINT fk_roadmap_items_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.roadmap_votes
    ADD CONSTRAINT fk_roadmap_votes_roadmap_item_id_roadmap_items FOREIGN KEY (roadmap_item_id) REFERENCES public.roadmap_items(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.roadmap_votes
    ADD CONSTRAINT fk_roadmap_votes_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.sync_map
    ADD CONSTRAINT fk_sync_map_task_id_tasks FOREIGN KEY (task_id) REFERENCES public.tasks(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.task_comments
    ADD CONSTRAINT fk_task_comments_author_id_users FOREIGN KEY (author_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.task_comments
    ADD CONSTRAINT fk_task_comments_task_id_tasks FOREIGN KEY (task_id) REFERENCES public.tasks(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.task_dependencies
    ADD CONSTRAINT fk_task_dependencies_depends_on_task_id_tasks FOREIGN KEY (depends_on_task_id) REFERENCES public.tasks(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.task_dependencies
    ADD CONSTRAINT fk_task_dependencies_task_id_tasks FOREIGN KEY (task_id) REFERENCES public.tasks(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.task_media
    ADD CONSTRAINT fk_task_media_task_id_tasks FOREIGN KEY (task_id) REFERENCES public.tasks(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.task_media
    ADD CONSTRAINT fk_task_media_uploader_id_users FOREIGN KEY (uploader_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.task_occurrences
    ADD CONSTRAINT fk_task_occurrences_completed_by_user_id_users FOREIGN KEY (completed_by_user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.task_occurrences
    ADD CONSTRAINT fk_task_occurrences_task_id_tasks FOREIGN KEY (task_id) REFERENCES public.tasks(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.task_tags
    ADD CONSTRAINT fk_task_tags_tag_id_tags FOREIGN KEY (tag_id) REFERENCES public.tags(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.task_tags
    ADD CONSTRAINT fk_task_tags_task_id_tasks FOREIGN KEY (task_id) REFERENCES public.tasks(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tasks
    ADD CONSTRAINT fk_tasks_assigned_team_id_teams FOREIGN KEY (assigned_team_id) REFERENCES public.teams(id);

ALTER TABLE ONLY public.tasks
    ADD CONSTRAINT fk_tasks_assigned_to_user_id_users FOREIGN KEY (assigned_to_user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.tasks
    ADD CONSTRAINT fk_tasks_created_by_users FOREIGN KEY (created_by) REFERENCES public.users(id);

ALTER TABLE ONLY public.tasks
    ADD CONSTRAINT fk_tasks_list_id_lists FOREIGN KEY (list_id) REFERENCES public.lists(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.tasks
    ADD CONSTRAINT fk_tasks_project_id_projects FOREIGN KEY (project_id) REFERENCES public.projects(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.team_members
    ADD CONSTRAINT fk_team_members_team_id_teams FOREIGN KEY (team_id) REFERENCES public.teams(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.team_members
    ADD CONSTRAINT fk_team_members_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.work_blocks
    ADD CONSTRAINT fk_work_blocks_assignee_team_id_teams FOREIGN KEY (assignee_team_id) REFERENCES public.teams(id);

ALTER TABLE ONLY public.work_blocks
    ADD CONSTRAINT fk_work_blocks_assignee_user_id_users FOREIGN KEY (assignee_user_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.work_blocks
    ADD CONSTRAINT fk_work_blocks_owner_id_users FOREIGN KEY (owner_id) REFERENCES public.users(id);

ALTER TABLE ONLY public.work_day_invites
    ADD CONSTRAINT fk_work_day_invites_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.work_day_invites
    ADD CONSTRAINT fk_work_day_invites_work_block_id_work_blocks FOREIGN KEY (work_block_id) REFERENCES public.work_blocks(id) ON DELETE CASCADE;


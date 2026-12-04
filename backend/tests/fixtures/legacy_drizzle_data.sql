-- A little data in the Drizzle schema, to check the conversion keeps it.
INSERT INTO users (id, name, email, role, notify_pref, payment_method, created_at)
VALUES ('u-admin', 'Dana', 'dana@example.com', 'admin', 'email', NULL, '2026-07-01 08:00:00'),
       ('u-kid', 'Kit', 'kit@example.com', 'member', 'both', 'venmo', '2026-07-02 09:00:00'),
       ('u-new', 'Nova', 'nova@example.com', 'captain', 'email', NULL, '2026-07-03 10:00:00');
INSERT INTO accounts (user_id, type, provider, provider_account_id)
VALUES ('u-admin', 'oidc', 'google', 'g-1'), ('u-kid', 'email', 'email', 'kit@example.com');
INSERT INTO teams (id, name, is_family) VALUES ('t-fam', 'Family', true);
INSERT INTO team_members (team_id, user_id) VALUES ('t-fam', 'u-kid');
INSERT INTO lists (id, name, type, owner_user_id) VALUES ('l-master', 'Master List', 'master', 'u-admin');
INSERT INTO tags (id, name, color) VALUES ('g-yard', 'yard', '#22c55e');
INSERT INTO projects (id, name, type, status, owner_user_id, date, start_time)
VALUES ('p-day', 'Spring cleanup', 'workday', 'active', 'u-admin', '2026-07-10', '09:00');
INSERT INTO tasks (id, list_id, title, kind, priority, status, value_cents, due_date,
                   recurrence_rule, days_of_week, urgent, prioritization_model, project_id,
                   created_by, created_at, updated_at, photo_urls)
VALUES ('k-1', 'l-master', 'Mow the lawn', 'chore', 'p1', 'done', 1500, '2026-07-05',
        'weekly', '[1,3]', true, 'triage', 'p-day', 'u-admin',
        '2026-07-04 12:30:00', '2026-07-04 12:30:00', '["/a.jpg"]'),
       ('k-2', 'l-master', 'Wash the car', 'pool', 'p3', 'backlog', NULL, NULL,
        NULL, NULL, false, 'eisenhower', NULL, 'u-admin',
        '2026-07-04 13:00:00', '2026-07-04 13:00:00', '[]');
INSERT INTO task_tags (task_id, tag_id) VALUES ('k-1', 'g-yard');
INSERT INTO task_dependencies (task_id, depends_on_task_id) VALUES ('k-2', 'k-1');
INSERT INTO payments (id, payer_id, payee_id, amount_cents, method, status, covers_task_ids)
VALUES ('pay-1', 'u-admin', 'u-kid', 1500, 'venmo', 'sent', '["k-1"]');
INSERT INTO invites (id, email, token, role, invited_by, expires_at)
VALUES ('i-1', 'sam@example.com', 'tok-123', 'member', 'u-admin', '2026-08-01 00:00:00');
INSERT INTO ai_conversations (id, owner_user_id, title) VALUES ('c-1', 'u-admin', 'Weekend');
INSERT INTO ai_messages (id, conversation_id, role, content, proposal)
VALUES ('m-1', 'c-1', 'assistant', 'Here is a plan', '[{"title":"Rake"}]');
INSERT INTO settings (key, value) VALUES ('anthropic_model', 'claude-sonnet-4-6');
-- More of the household, so every carried table has a row.
INSERT INTO project_members (id, project_id, user_id) VALUES ('pm-1', 'p-day', 'u-kid');
INSERT INTO project_invites (project_id, user_id, status) VALUES ('p-day', 'u-new', 'invited');
INSERT INTO task_occurrences (id, series_id, task_id, due_date, completed_at, was_late, completed_by_user_id)
VALUES ('o-1', 'k-1', 'k-1', '2026-07-05', '2026-07-05 18:00:00', false, 'u-kid');
INSERT INTO task_media (id, task_id, uploader_id, kind, role, url)
VALUES ('md-1', 'k-1', 'u-kid', 'photo', 'proof', '/api/media/md-1');
INSERT INTO task_comments (id, task_id, author_id, body, media_ids)
VALUES ('cm-1', 'k-1', 'u-kid', 'All done', '["md-1"]');
INSERT INTO sync_map (task_id, google_task_id) VALUES ('k-1', 'gt-1');
INSERT INTO google_sync (user_id, google_tasklist_id, google_calendar_connected)
VALUES ('u-admin', 'gl-1', true);
INSERT INTO push_subs (id, user_id, endpoint, keys_p256dh, keys_auth)
VALUES ('ps-1', 'u-kid', 'https://push.example.com/1', 'p256', 'auth');
INSERT INTO day_sheets (id, user_id, date, task_ids, total_cents, status)
VALUES ('ds-1', 'u-kid', '2026-07-05', '["k-1"]', 1500, 'paid');
INSERT INTO work_blocks (id, owner_id, assignee_user_id, date, task_ids, status)
VALUES ('wb-1', 'u-admin', 'u-kid', '2026-07-06', '["k-2"]', 'accepted');
INSERT INTO work_day_invites (work_block_id, user_id, status) VALUES ('wb-1', 'u-kid', 'accepted');
INSERT INTO pool_claims (id, claimer_user_id, task_ids, status) VALUES ('pc-1', 'u-kid', '["k-2"]', 'pending');
INSERT INTO roadmap_items (id, title, status, created_by) VALUES ('r-1', 'Dark mode', 'planned', 'u-kid');
INSERT INTO roadmap_votes (roadmap_item_id, user_id, vote) VALUES ('r-1', 'u-admin', 1);
INSERT INTO audit_log (id, actor_id, action, entity, entity_id, meta)
VALUES ('a-1', 'u-admin', 'task.create', 'task', 'k-1', '{"title":"Mow the lawn"}');
-- Sign-in state that isn't carried.
INSERT INTO sessions (session_token, user_id, expires) VALUES ('s-1', 'u-admin', '2026-08-01 00:00:00');
INSERT INTO verification_tokens (identifier, token, expires) VALUES ('kit@example.com', 'v-1', '2026-08-01 00:00:00');

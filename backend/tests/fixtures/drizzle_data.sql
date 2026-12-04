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

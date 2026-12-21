-- TriageFlow Phase 1 Initial Schema
-- Idempotent PostgreSQL + pgvector migration for Supabase

-- 1. Enable required extensions
create extension if not exists vector;

-- 2. Tables

create table if not exists knowledge_chunks (
    id uuid primary key default gen_random_uuid(),
    doc_id uuid not null,
    doc_title text not null,
    chunk_index int not null,
    content text not null,
    embedding vector(768) not null,
    metadata jsonb default '{}'::jsonb,
    created_at timestamptz default now()
);

create table if not exists tickets (
    id uuid primary key default gen_random_uuid(),
    source text not null check (source in ('web', 'webhook', 'simulator')),
    external_ref text,
    subject text not null,
    body text not null,
    requester_email text,
    category text check (category in ('billing', 'access', 'bug', 'network', 'general')),
    priority text check (priority in ('low', 'medium', 'high', 'critical')),
    confidence float,
    status text not null default 'pending' check (status in ('pending', 'processing', 'auto_resolved', 'escalated', 'closed')),
    escalation_reason text,
    draft_reply text,
    final_reply text,
    citations jsonb default '[]'::jsonb,
    created_at timestamptz default now(),
    updated_at timestamptz default now()
);

create table if not exists workflow_runs (
    id uuid primary key default gen_random_uuid(),
    ticket_id uuid not null references tickets(id) on delete cascade,
    step_name text not null,
    status text not null check (status in ('started', 'success', 'failed', 'skipped')),
    latency_ms int default 0,
    details jsonb default '{}'::jsonb,
    error_message text,
    created_at timestamptz default now()
);

create table if not exists webhook_deliveries (
    id uuid primary key default gen_random_uuid(),
    ticket_id uuid not null references tickets(id) on delete cascade,
    channel text not null check (channel in ('webhook', 'smtp')),
    target text not null,
    http_status int,
    status text not null check (status in ('pending', 'delivered', 'failed')),
    attempt_count int not null default 0,
    payload jsonb default '{}'::jsonb,
    error_message text,
    last_attempt_at timestamptz default now()
);

-- Keep tickets.updated_at current on row updates
create or replace function set_tickets_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists trg_tickets_updated_at on tickets;
create trigger trg_tickets_updated_at
before update on tickets
for each row
execute function set_tickets_updated_at();

-- 3. Indexes

create index if not exists idx_knowledge_chunks_embedding_hnsw
    on knowledge_chunks
    using hnsw (embedding vector_cosine_ops);

create index if not exists idx_knowledge_chunks_doc_id
    on knowledge_chunks (doc_id);

create index if not exists idx_tickets_status_created_at
    on tickets (status, created_at desc);

create index if not exists idx_workflow_runs_ticket_id
    on workflow_runs (ticket_id);

create index if not exists idx_webhook_deliveries_ticket_id
    on webhook_deliveries (ticket_id);

-- 4. Vector Similarity Search RPC

create or replace function match_knowledge_chunks(
    query_embedding vector(768),
    match_threshold float default 0.70,
    match_count int default 4
)
returns table (
    id uuid,
    doc_id uuid,
    doc_title text,
    content text,
    similarity float
)
language sql
stable
as $$
    select
        kc.id,
        kc.doc_id,
        kc.doc_title,
        kc.content,
        (1 - (kc.embedding <=> query_embedding))::float as similarity
    from knowledge_chunks kc
    where (1 - (kc.embedding <=> query_embedding)) >= match_threshold
    order by kc.embedding <=> query_embedding asc
    limit match_count;
$$;

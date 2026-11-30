-- Solvant Signal Engine — buyer-quality fixes.
-- 1. "Ready to contact" counts only qualified buyers whose contact route is permitted, usable (source still open) and
--    verified recently at the source, split into direct contact (public forum reply) and marketplace (account needed).
-- 2. Promoting a lead to buyer requires the evidence gate, or a deliberate owner override with a written reason; every
--    change is recorded in the lead's history and the activity log.
-- 3. review_queue() lets the scheduled Claude task qualify everything waiting in Review automatically.
-- 4. Source re-checks can be recorded for forum leads too (not only project boards).

-- ---------------------------------------------------------------- contact route of a lead
create or replace function solvant.contact_route(p_url text)
returns text
language sql immutable set search_path = '' as $$
  select case
    when p_url ~* '^https://(community\.make\.com|community\.n8n\.io|community\.airtable\.com|forum\.bubble\.io|community\.weweb\.io|community\.activepieces\.com|community\.latenode\.com|github\.com)/'
      then 'direct'
    when p_url ~* '^https://(www\.)?(codeur\.com|peopleperhour\.com|freelancermap\.de|upwork\.com|freelancer\.[a-z.]+|malt\.[a-z.]+|workana\.com|twago\.[a-z.]+|guru\.com)/'
      then 'marketplace'
    else 'unknown' end;
$$;

-- verified, still-open source: re-read from the publisher (forums) or confirmed on the board within the last 10 days
create or replace function solvant.contact_verified(p_verification text, p_source_state text, p_meta jsonb)
returns boolean
language sql immutable set search_path = '' as $$
  select coalesce(p_source_state, '') not in ('closed', 'removed')
     and (
       (p_meta -> 'board_check' ->> 'status' in ('verified_open', 'verified_posted')
         and coalesce((p_meta -> 'board_check' ->> 'checked_at')::timestamptz, 'epoch'::timestamptz) >= now() - interval '10 days')
       or (p_meta -> 'source_check' ->> 'status' = 'open'
         and coalesce((p_meta -> 'source_check' ->> 'checked_at')::timestamptz, 'epoch'::timestamptz) >= now() - interval '10 days')
       or (p_verification in ('api_verified', 'reviewer_verified') and not (p_meta ? 'board_check') and not (p_meta ? 'source_check'))
     );
$$;

create or replace function solvant.buyer_dashboard()
returns jsonb
language sql stable security invoker set search_path = '' as $$
  with q as (
    select o.*, solvant.contact_route(o.url) as route, solvant.contact_verified(o.verification, o.source_state, o.meta) as verified
      from solvant.opportunities o
     where o.duplicate_of is null and o.buyer_status in ('genuine_buyer', 'potential_buyer')
       and o.stage not in ('lost', 'archived') and coalesce(o.source_state, '') not in ('closed', 'removed')
  ), ready as (
    select * from q where stage in ('discovered', 'needs_review', 'verified', 'qualified', 'contact_planned')
       and verified and route in ('direct', 'marketplace')
  )
  select jsonb_build_object(
    'qualified', (select count(*) from q),
    'new_today', (select count(*) from q where discovered_at >= date_trunc('day', now())),
    'ready_to_contact', (select count(*) from ready),
    'ready_direct', (select count(*) from ready where route = 'direct'),
    'ready_marketplace', (select count(*) from ready where route = 'marketplace'),
    'unverified_route', (select count(*) from q where stage in ('discovered', 'needs_review', 'verified', 'qualified', 'contact_planned')
                           and not (verified and route in ('direct', 'marketplace'))),
    'contacted', (select count(*) from q where stage in ('contacted', 'replied', 'meeting_scheduled', 'proposal_sent', 'negotiation', 'won')),
    'review', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status = 'review'),
    'partners', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status = 'agency_partnership'),
    'excluded', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status in ('recruitment', 'promotion', 'irrelevant', 'rejected'))
  );
$$;

-- ---------------------------------------------------------------- owner classification with evidence or explicit override
drop function if exists solvant.set_buyer_status(uuid, text);
create or replace function solvant.set_buyer_status(p_id uuid, p_status text, p_reason text default null)
returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_row solvant.opportunities%rowtype;
  v_reason text := nullif(btrim(coalesce(p_reason, '')), '');
  v_override boolean := false;
begin
  if not solvant.can_edit() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_status not in ('genuine_buyer', 'potential_buyer', 'recruitment', 'agency_partnership', 'promotion', 'irrelevant', 'review') then
    raise exception 'invalid status' using errcode = '22023';
  end if;
  select * into v_row from solvant.opportunities where id = p_id for update;
  if not found then
    raise exception 'lead not found' using errcode = 'P0002';
  end if;
  if p_status in ('genuine_buyer', 'potential_buyer') and not solvant._gate_complete(v_row.buyer_gate) then
    if v_reason is null or length(v_reason) < 10 then
      raise exception 'evidence_required: this lead has no complete buying-intent evidence; give an override reason (at least 10 characters)'
        using errcode = '22023';
    end if;
    v_override := true;
  end if;
  update solvant.opportunities
     set buyer_status = p_status,
         buyer_gate = buyer_gate
           || jsonb_build_object('status_history', coalesce(buyer_gate -> 'status_history', '[]'::jsonb)
                || jsonb_build_array(jsonb_build_object('from', v_row.buyer_status, 'to', p_status, 'at', now(), 'by', auth.uid(),
                                                        'reason', v_reason, 'override', v_override)))
           || case when v_override then jsonb_build_object('owner_override', jsonb_build_object('reason', v_reason, 'at', now(), 'by', auth.uid(),
                                                                                              'from', v_row.buyer_status, 'to', p_status))
                   else '{}'::jsonb end
   where id = p_id;
  insert into solvant.activities (opportunity_id, kind, summary, detail)
  values (p_id, 'classification_change',
          left(format('Buyer status: %s → %s%s', v_row.buyer_status, p_status, case when v_override then ' (owner override: ' || v_reason || ')' else '' end), 500),
          jsonb_build_object('from', v_row.buyer_status, 'to', p_status, 'override', v_override, 'reason', v_reason));
end $$;

-- ---------------------------------------------------------------- review queue for the scheduled Claude task
create or replace function solvant.review_queue(p_token text, p_limit int default 60)
returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  if not solvant._discovery_token_ok(p_token) then
    raise exception 'invalid token' using errcode = '28000';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('id', o.id, 'url', o.url, 'title', o.title, 'source_key', o.source_key,
             'posted', o.published_at::date, 'budget', o.budget_text, 'country', o.country, 'organisation', o.organisation,
             'excerpt', left(coalesce(o.body_excerpt, ''), 900), 'source_check', coalesce(o.meta -> 'board_check' ->> 'status', o.meta -> 'source_check' ->> 'status'))
             order by o.discovered_at desc)
      from (select * from solvant.opportunities
             where duplicate_of is null and buyer_status = 'review' and coalesce(source_state, '') not in ('closed', 'removed')
             order by discovered_at desc limit greatest(1, least(p_limit, 200))) o), '[]'::jsonb);
end $$;

-- ---------------------------------------------------------------- source re-checks for forum leads (status open / closed / removed)
create or replace function solvant.record_source_checks(p_token text, p_checks jsonb)
returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_c jsonb;
  v_status text;
  v_n int := 0;
begin
  if not solvant._discovery_token_ok(p_token) then
    raise exception 'invalid token' using errcode = '28000';
  end if;
  if jsonb_typeof(coalesce(p_checks, '[]'::jsonb)) <> 'array' or jsonb_array_length(coalesce(p_checks, '[]'::jsonb)) > 100 then
    raise exception 'checks must be an array of at most 100 entries' using errcode = '22023';
  end if;
  for v_c in select * from jsonb_array_elements(coalesce(p_checks, '[]'::jsonb)) loop
    v_status := v_c ->> 'status';
    continue when v_status is null or v_status not in ('open', 'closed', 'removed', 'unreachable');
    update solvant.opportunities o
       set meta = o.meta || jsonb_build_object('source_check', jsonb_build_object('status', v_status, 'checked_at', now(),
                                               'detail', left(v_c ->> 'detail', 200), 'previous_status', o.meta -> 'source_check' ->> 'status')),
           source_state = case v_status when 'closed' then 'closed' when 'removed' then 'removed' when 'open' then 'open' else o.source_state end
     where coalesce((o.meta ->> 'board_listing')::boolean, false) is false and (o.url = v_c ->> 'url' or o.canonical_url = v_c ->> 'url');
    if found then v_n := v_n + 1; end if;
  end loop;
  return jsonb_build_object('recorded', v_n);
end $$;

create or replace function solvant.source_checks_due(p_token text, p_limit int default 40)
returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  if not solvant._discovery_token_ok(p_token) then
    raise exception 'invalid token' using errcode = '28000';
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('url', o.url, 'title', o.title) order by coalesce(o.meta -> 'source_check' ->> 'checked_at', '') asc)
      from (select * from solvant.opportunities
             where duplicate_of is null and coalesce((meta ->> 'board_listing')::boolean, false) is false
               and buyer_status in ('genuine_buyer', 'potential_buyer', 'review') and coalesce(source_state, '') not in ('closed', 'removed')
             order by coalesce(meta -> 'source_check' ->> 'checked_at', '') asc limit greatest(1, least(p_limit, 100))) o), '[]'::jsonb);
end $$;
revoke all on function solvant.source_checks_due(text, int) from public;
grant execute on function solvant.source_checks_due(text, int) to anon, authenticated;

revoke all on function solvant.contact_route(text) from public;
revoke all on function solvant.contact_verified(text, text, jsonb) from public;
grant execute on function solvant.contact_route(text), solvant.contact_verified(text, text, jsonb) to authenticated;
revoke all on function solvant.set_buyer_status(uuid, text, text) from public, anon;
grant execute on function solvant.set_buyer_status(uuid, text, text) to authenticated;
revoke all on function solvant.review_queue(text, int) from public;
revoke all on function solvant.record_source_checks(text, jsonb) from public;
grant execute on function solvant.review_queue(text, int), solvant.record_source_checks(text, jsonb) to anon, authenticated;

insert into solvant.schema_migrations (version) values ('20261130000021') on conflict do nothing;

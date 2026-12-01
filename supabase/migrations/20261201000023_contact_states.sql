-- Solvant Signal Engine — contact states. A buyer is not unreachable just because a thread stopped taking replies:
--   public_reply     thread open: public reply (free forum account)
--   private_invited  the poster explicitly invites a message/e-mail and the account is active (valid when the thread is closed)
--   unverified       invitation found but the poster could not be confirmed
--   none             closed and no private contact invited (or the poster's account is gone)
-- meta.contact = {state, method, evidence, checked_at, public_reply} is written by the source checks (forum topic + profile API).

create or replace function solvant._contact_fresh(p_meta jsonb, p_state text)
returns boolean
language sql immutable set search_path = '' as $$
  select p_meta -> 'contact' ->> 'state' = p_state
     and coalesce((p_meta -> 'contact' ->> 'checked_at')::timestamptz, 'epoch'::timestamptz) >= now() - interval '10 days';
$$;

create or replace function solvant.contact_verified(p_verification text, p_source_state text, p_meta jsonb)
returns boolean
language sql immutable set search_path = '' as $$
  select case
    when coalesce(p_source_state, '') = 'removed' then false
    when solvant._contact_fresh(p_meta, 'private_invited') then true
    when p_meta -> 'contact' ->> 'state' = 'none' then false
    when coalesce(p_source_state, '') = 'closed' then false
    else (p_meta -> 'board_check' ->> 'status' in ('verified_open', 'verified_posted')
           and coalesce((p_meta -> 'board_check' ->> 'checked_at')::timestamptz, 'epoch'::timestamptz) >= now() - interval '10 days')
      or (p_meta -> 'source_check' ->> 'status' = 'open'
           and coalesce((p_meta -> 'source_check' ->> 'checked_at')::timestamptz, 'epoch'::timestamptz) >= now() - interval '10 days')
      or solvant._contact_fresh(p_meta, 'public_reply')
      or (p_verification in ('api_verified', 'reviewer_verified') and not (p_meta ? 'board_check') and not (p_meta ? 'source_check'))
  end;
$$;

create or replace function solvant.buyer_dashboard()
returns jsonb
language sql stable security invoker set search_path = '' as $$
  with q as (
    select o.*, solvant.contact_route(o.url) as route, solvant.contact_verified(o.verification, o.source_state, o.meta) as verified,
           solvant._contact_fresh(o.meta, 'private_invited') as invited
      from solvant.opportunities o
     where o.duplicate_of is null and o.buyer_status in ('genuine_buyer', 'potential_buyer')
       and o.stage not in ('lost', 'archived')
       and (coalesce(o.source_state, '') not in ('closed', 'removed') or (o.source_state = 'closed' and solvant._contact_fresh(o.meta, 'private_invited')))
  ), open_stage as (
    select * from q where stage in ('discovered', 'needs_review', 'verified', 'qualified', 'contact_planned')
  ), ready as (
    select * from open_stage where verified and (route in ('direct', 'marketplace') or invited)
  )
  select jsonb_build_object(
    'qualified', (select count(*) from q),
    'new_today', (select count(*) from q where discovered_at >= date_trunc('day', now())),
    'ready_to_contact', (select count(*) from ready),
    'ready_direct', (select count(*) from ready where invited or route = 'direct'),
    'ready_public_reply', (select count(*) from ready where route = 'direct' and not invited),
    'ready_private_invited', (select count(*) from ready where invited),
    'ready_marketplace', (select count(*) from ready where route = 'marketplace' and not invited),
    'unverified_route', (select count(*) from open_stage where not (verified and (route in ('direct', 'marketplace') or invited))),
    'contacted', (select count(*) from q where stage in ('contacted', 'replied', 'meeting_scheduled', 'proposal_sent', 'negotiation', 'won')),
    'review', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status = 'review'),
    'partners', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status = 'agency_partnership'),
    'excluded', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status in ('recruitment', 'promotion', 'irrelevant', 'rejected'))
  );
$$;

-- source checks also record the verified contact state
create or replace function solvant.record_source_checks(p_token text, p_checks jsonb)
returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_c jsonb;
  v_status text;
  v_contact jsonb;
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
    v_contact := case when jsonb_typeof(v_c -> 'contact') = 'object' and v_c -> 'contact' ->> 'state' in ('public_reply', 'private_invited', 'unverified', 'none')
                      then jsonb_build_object('state', v_c -> 'contact' ->> 'state', 'method', left(v_c -> 'contact' ->> 'method', 200),
                                              'evidence', left(v_c -> 'contact' ->> 'evidence', 120), 'public_reply', (v_c -> 'contact' ->> 'public_reply')::boolean,
                                              'checked_at', now())
                      when v_status = 'removed' then jsonb_build_object('state', 'none', 'method', 'Post removed at the source', 'checked_at', now())
                      else null end;
    update solvant.opportunities o
       set meta = o.meta || jsonb_build_object('source_check', jsonb_build_object('status', v_status, 'checked_at', now(),
                                               'detail', left(v_c ->> 'detail', 200), 'previous_status', o.meta -> 'source_check' ->> 'status'))
                         || case when v_contact is not null then jsonb_build_object('contact', v_contact) else '{}'::jsonb end,
           source_state = case v_status when 'closed' then 'closed' when 'removed' then 'removed' when 'open' then 'open' else o.source_state end
     where coalesce((o.meta ->> 'board_listing')::boolean, false) is false and (o.url = v_c ->> 'url' or o.canonical_url = v_c ->> 'url');
    if found then v_n := v_n + 1; end if;
  end loop;
  return jsonb_build_object('recorded', v_n);
end $$;

-- closed threads whose poster invited private contact stay on the re-check list (the invitation can lapse)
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
               and buyer_status in ('genuine_buyer', 'potential_buyer', 'review', 'agency_partnership')
               and (coalesce(source_state, '') not in ('closed', 'removed') or (source_state = 'closed' and meta -> 'contact' ->> 'state' = 'private_invited'))
             order by coalesce(meta -> 'source_check' ->> 'checked_at', '') asc limit greatest(1, least(p_limit, 100))) o), '[]'::jsonb);
end $$;

revoke all on function solvant._contact_fresh(jsonb, text) from public;
grant execute on function solvant._contact_fresh(jsonb, text) to authenticated;
revoke all on function solvant.record_source_checks(text, jsonb) from public;
revoke all on function solvant.source_checks_due(text, int) from public;
grant execute on function solvant.record_source_checks(text, jsonb), solvant.source_checks_due(text, int) to anon, authenticated;

insert into solvant.schema_migrations (version) values ('20261201000023') on conflict do nothing;

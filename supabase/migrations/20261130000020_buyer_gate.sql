-- Solvant Signal Engine — buying-intent gate and the simple buyer dashboard.
-- Every lead gets a buyer_status. Only GENUINE and POTENTIAL buyers that passed the gate (who / what / why / evidence /
-- where / contact all answered) appear on the main dashboard. Recruitment, agency partnerships, promotions and
-- irrelevant or unverified records are kept (nothing is deleted) but shown only in their own areas. New records start
-- in 'review' unless they arrive with a complete gate; the commercial score never overrides a failed gate.

alter table solvant.opportunities add column if not exists buyer_status text not null default 'review'
  check (buyer_status in ('genuine_buyer', 'potential_buyer', 'recruitment', 'agency_partnership', 'promotion', 'irrelevant', 'review', 'rejected'));
alter table solvant.opportunities add column if not exists buyer_gate jsonb not null default '{}'::jsonb;
create index if not exists opportunities_buyer_status_idx on solvant.opportunities (buyer_status, discovered_at desc);

create or replace function solvant._gate_complete(p_gate jsonb)
returns boolean
language sql immutable set search_path = '' as $$
  select coalesce(length(trim(p_gate ->> 'who')), 0) > 2 and coalesce(length(trim(p_gate ->> 'what')), 0) > 5
     and coalesce(length(trim(p_gate ->> 'why')), 0) > 10 and coalesce(length(trim(p_gate ->> 'evidence')), 0) > 10
     and coalesce(length(trim(p_gate ->> 'contact')), 0) > 3;
$$;

-- new records: take the gate the discovery task supplied; a buyer status without a complete gate goes to review
create or replace function solvant.apply_buyer_gate() returns trigger
language plpgsql set search_path = '' as $$
declare v_status text := new.meta ->> 'buyer_status';
begin
  new.buyer_gate := coalesce(new.meta -> 'buyer_gate', '{}'::jsonb);
  if v_status in ('recruitment', 'agency_partnership', 'promotion', 'irrelevant') then
    new.buyer_status := v_status;
  elsif v_status in ('genuine_buyer', 'potential_buyer') and solvant._gate_complete(new.buyer_gate) then
    new.buyer_status := v_status;
  else
    new.buyer_status := 'review';
  end if;
  return new;
end $$;
drop trigger if exists opportunities_buyer_gate on solvant.opportunities;
create trigger opportunities_buyer_gate before insert on solvant.opportunities for each row execute function solvant.apply_buyer_gate();

-- audit / re-qualification by the discovery task (token) or an editor; buyers need a complete gate
create or replace function solvant.record_buyer_audit(p_token text, p_audits jsonb)
returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_a jsonb;
  v_status text;
  v_n int := 0;
  v_review int := 0;
begin
  if not solvant._discovery_token_ok(p_token) then
    raise exception 'invalid token' using errcode = '28000';
  end if;
  if jsonb_typeof(coalesce(p_audits, '[]'::jsonb)) <> 'array' or jsonb_array_length(coalesce(p_audits, '[]'::jsonb)) > 300 then
    raise exception 'audits must be an array of at most 300 entries' using errcode = '22023';
  end if;
  for v_a in select * from jsonb_array_elements(coalesce(p_audits, '[]'::jsonb)) loop
    v_status := v_a ->> 'status';
    continue when v_status is null or v_status not in ('genuine_buyer', 'potential_buyer', 'recruitment', 'agency_partnership', 'promotion', 'irrelevant', 'review');
    if v_status in ('genuine_buyer', 'potential_buyer') and not solvant._gate_complete(v_a -> 'gate') then
      v_status := 'review';
      v_review := v_review + 1;
    end if;
    update solvant.opportunities
       set buyer_status = case when buyer_status = 'rejected' then 'rejected' else v_status end,   -- the owner's rejection stands
           buyer_gate = coalesce(v_a -> 'gate', '{}'::jsonb) || jsonb_build_object('audited_at', now(), 'audited_by', coalesce(v_a ->> 'by', 'claude'))
     where id = (v_a ->> 'id')::uuid;
    if found then v_n := v_n + 1; end if;
  end loop;
  return jsonb_build_object('updated', v_n, 'sent_to_review', v_review);
end $$;

create or replace function solvant.reject_lead(p_id uuid, p_reason text default null)
returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not solvant.can_edit() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  update solvant.opportunities
     set buyer_status = 'rejected',
         buyer_gate = buyer_gate || jsonb_build_object('rejected_reason', left(coalesce(p_reason, ''), 300), 'rejected_at', now())
   where id = p_id;
end $$;

create or replace function solvant.set_buyer_status(p_id uuid, p_status text)
returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not solvant.can_edit() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_status not in ('genuine_buyer', 'potential_buyer', 'recruitment', 'agency_partnership', 'promotion', 'irrelevant', 'review') then
    raise exception 'invalid status' using errcode = '22023';
  end if;
  update solvant.opportunities
     set buyer_status = p_status, buyer_gate = buyer_gate || jsonb_build_object('corrected_by_owner_at', now())
   where id = p_id;
end $$;

-- the four numbers on the main dashboard (members; RLS applies)
create or replace function solvant.buyer_dashboard()
returns jsonb
language sql stable security invoker set search_path = '' as $$
  with q as (
    select * from solvant.opportunities
     where duplicate_of is null and buyer_status in ('genuine_buyer', 'potential_buyer')
       and stage not in ('lost', 'archived') and coalesce(source_state, '') not in ('closed', 'removed')
  )
  select jsonb_build_object(
    'qualified', (select count(*) from q),
    'new_today', (select count(*) from q where discovered_at >= date_trunc('day', now())),
    'ready_to_contact', (select count(*) from q where stage in ('discovered', 'needs_review', 'verified', 'qualified', 'contact_planned')),
    'contacted', (select count(*) from q where stage in ('contacted', 'replied', 'meeting_scheduled', 'proposal_sent', 'negotiation', 'won')),
    'review', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status = 'review'),
    'partners', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status = 'agency_partnership'),
    'excluded', (select count(*) from solvant.opportunities where duplicate_of is null and buyer_status in ('recruitment', 'promotion', 'irrelevant', 'rejected'))
  );
$$;

revoke all on function solvant._gate_complete(jsonb) from public;
revoke all on function solvant.record_buyer_audit(text, jsonb) from public;
revoke all on function solvant.reject_lead(uuid, text) from public, anon;
revoke all on function solvant.set_buyer_status(uuid, text) from public, anon;
revoke all on function solvant.buyer_dashboard() from public, anon;
grant execute on function solvant.record_buyer_audit(text, jsonb) to anon, authenticated;
grant execute on function solvant.reject_lead(uuid, text), solvant.set_buyer_status(uuid, text), solvant.buyer_dashboard() to authenticated;

insert into solvant.schema_migrations (version) values ('20261130000020') on conflict do nothing;

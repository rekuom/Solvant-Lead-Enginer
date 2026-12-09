-- Solvant Signal Engine — YouTube API Services Developer Policies: stored YouTube data (comment text) must be refreshed
-- through the API or deleted within 30 days, and deleted comments must not be kept. redact_stale_youtube() clears the
-- comment text of YouTube leads that were not refreshed in the last 30 days, or that the re-check found removed. The lead
-- row, its URL, dates and classification stay, so the pipeline history is preserved; the text can be re-read via the API.
create or replace function solvant.redact_stale_youtube(p_token text)
returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_ids uuid[];
begin
  if not solvant._discovery_token_ok(p_token) then
    raise exception 'invalid token' using errcode = '28000';
  end if;
  select coalesce(array_agg(id), '{}') into v_ids
    from solvant.opportunities
   where source_key = 'youtube_comments'
     and not coalesce((meta ->> 'youtube_text_redacted')::boolean, false)
     and (coalesce(source_state, '') = 'removed'
          or coalesce((meta -> 'source_check' ->> 'checked_at')::timestamptz, discovered_at) < now() - interval '30 days');
  update solvant.opportunities
     set title = 'YouTube comment (text removed: not refreshed within 30 days or deleted on YouTube)',
         body_excerpt = null, requirement_summary = null,
         buyer_gate = buyer_gate - 'evidence' - 'what',
         meta = (meta - 'notes') || jsonb_build_object('youtube_text_redacted', true, 'youtube_redacted_at', now())
   where id = any (v_ids);
  update solvant.evidence set excerpt = null where opportunity_id = any (v_ids) and excerpt is not null;
  update solvant.classifications set positive_evidence = '{}' where opportunity_id = any (v_ids) and positive_evidence <> '{}';
  return jsonb_build_object('redacted', coalesce(array_length(v_ids, 1), 0));
end $$;

revoke all on function solvant.redact_stale_youtube(text) from public;
grant execute on function solvant.redact_stale_youtube(text) to anon, authenticated;

insert into solvant.schema_migrations (version) values ('20261209000026') on conflict do nothing;

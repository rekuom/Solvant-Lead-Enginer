-- Solvant Signal Engine: the ERPNext/Frappe community forum counts as a direct contact route (public reply / invited message).
create or replace function solvant.contact_route(p_url text)
returns text
language sql immutable set search_path = '' as $$
  select case
    when p_url ~* '^https://(community\.make\.com|community\.n8n\.io|community\.airtable\.com|forum\.bubble\.io|community\.weweb\.io|community\.activepieces\.com|community\.latenode\.com|community\.shopify\.com|forum\.uipath\.com|community\.glideapps\.com|community\.softr\.io|community\.retool\.com|discuss\.frappe\.io|github\.com)/'
      then 'direct'
    when p_url ~* '^https://(www\.)?(codeur\.com|peopleperhour\.com|freelancermap\.de|upwork\.com|freelancer\.[a-z.]+|malt\.[a-z.]+|workana\.com|twago\.[a-z.]+|guru\.com)/'
      then 'marketplace'
    else 'unknown' end;
$$;

insert into solvant.schema_migrations (version) values ('20261208000024') on conflict do nothing;

-- Planalto Natal (lgroup 43741): regras de gênero e ancião/SM nas sugestões
insert into public.rules_config (congregation_id, rule_key, rule_value, description)
select c.id,
       'female_preference_categories',
       '["apply1","apply2","apply3","apply1_assistant","apply2_assistant","apply3_assistant"]'::jsonb,
       'Partes 1–3 FM: preferência irmãs (homens excluídos se houver irmã elegível)'
from public.congregations c
where c.lgroup = 43741
on conflict (congregation_id, rule_key) do update
set rule_value = excluded.rule_value,
    description = excluded.description;

insert into public.rules_config (congregation_id, rule_key, rule_value, description)
select c.id,
       'males_only_categories',
       '[]'::jsonb,
       'apply4 discurso é resolvido por meeting_programs; vazio = só runtime com programa'
from public.congregations c
where c.lgroup = 43741
on conflict (congregation_id, rule_key) do nothing;

insert into public.rules_config (congregation_id, rule_key, rule_value, description)
select c.id,
       'elder_ms_only_categories',
       '["spiritual_gems","auxiliary_counselor"]'::jsonb,
       'Joias espirituais e conselheiro auxiliar: ancião ou servo ministerial'
from public.congregations c
where c.lgroup = 43741
on conflict (congregation_id, rule_key) do update
set rule_value = excluded.rule_value,
    description = excluded.description;
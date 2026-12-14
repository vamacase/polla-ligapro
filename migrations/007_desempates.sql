begin;

create table public.desempates (
    polla integer primary key,
    cierre timestamptz not null
);

create table public.desempate_jugadores (
    polla integer references public.desempates,
    jugador_id integer references public.jugadores,
    primary key (polla, jugador_id)
);

create table public.desempate_partidos (
    polla integer references public.desempates,
    event_id bigint,
    local text not null,
    visita text not null,
    kickoff timestamptz not null,
    gl_real integer check (gl_real >= 0),
    gv_real integer check (gv_real >= 0),
    check ((gl_real is null) = (gv_real is null)),
    primary key (polla, event_id)
);

create table public.desempate_pronosticos (
    polla integer,
    event_id bigint,
    jugador_id integer,
    gl integer not null check (gl between 0 and 15),
    gv integer not null check (gv between 0 and 15),
    primary key (polla, event_id, jugador_id),
    foreign key (polla, jugador_id) references public.desempate_jugadores,
    foreign key (polla, event_id) references public.desempate_partidos
);

create function public.validar_cierre_desempate() returns trigger
language plpgsql set search_path = '' as $$
declare
    limite timestamptz;
begin
    select cierre into strict limite from public.desempates where polla = new.polla for share;
    if clock_timestamp() >= limite then
        raise exception 'El plazo del desempate cerró' using errcode = 'P0001';
    end if;
    return new;
end;
$$;

create trigger desempate_plazo before insert on public.desempate_pronosticos
for each row execute function public.validar_cierre_desempate();
create trigger desempate_definitivo before update on public.desempate_pronosticos
for each row execute function public.impedir_modificacion_prediccion();

alter table public.desempates enable row level security;
alter table public.desempate_jugadores enable row level security;
alter table public.desempate_partidos enable row level security;
alter table public.desempate_pronosticos enable row level security;
revoke all on public.desempates, public.desempate_jugadores, public.desempate_partidos,
    public.desempate_pronosticos from public, anon, authenticated, service_role;
grant select on public.desempates, public.desempate_jugadores, public.desempate_partidos,
    public.desempate_pronosticos to service_role;
grant insert on public.desempate_pronosticos to service_role;
grant update (gl_real, gv_real) on public.desempate_partidos to service_role;
-- FOR SHARE necesita permiso de UPDATE de alguna columna en la tabla bloqueada.
-- El trigger usa el propietario para bloquearla, sin otorgar escritura a la app.
alter function public.validar_cierre_desempate() security definer;
revoke all on function public.validar_cierre_desempate() from public, anon, authenticated;

commit;

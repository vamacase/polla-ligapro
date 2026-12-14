begin;

insert into public.desempates (polla, cierre) values (8, '2026-12-19 15:00:00+00');

insert into public.desempate_jugadores (polla, jugador_id) values
    (8, (select id from public.jugadores where nombre = 'Ramiro Aguilar')),
    (8, (select id from public.jugadores where nombre = 'Marlon Trujillo'));

insert into public.desempate_partidos (polla, event_id, local, visita, kickoff) values
    (8, 16363729, 'Manchester City', 'Hull City', '2026-12-19 15:00:00+00'),
    (8, 16363721, 'Arsenal', 'Manchester United', '2026-12-20 16:30:00+00'),
    (8, 16363726, 'Chelsea', 'Aston Villa', '2026-12-21 20:00:00+00');

commit;

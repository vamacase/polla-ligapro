from datetime import datetime, timedelta, timezone

import streamlit as st
from postgrest.exceptions import APIError

from services.desempate import cargar_desempate, guardar_desempate, puntaje_desempate

ECUADOR = timezone(timedelta(hours=-5))


def hora_ecuador(fecha):
    return fecha.astimezone(ECUADOR).strftime('%d/%m/%Y %H:%M')


def mostrar_desempates(db, desempates, jugador_id):
    for desempate in desempates:
        polla = desempate['polla']
        plazo, abierto, jugadores, partidos, jugadas = cargar_desempate(
            db, desempate, jugador_id, datetime.now(timezone.utc))
        st.subheader(f'Desempate — Polla {polla}')
        st.caption(f'Cierre: {hora_ecuador(plazo)} (Ecuador). Los pronósticos guardados son definitivos.')
        pendientes = []
        for partido in partidos:
            eid = partido['event_id']
            if abierto and (eid, jugador_id) not in jugadas:
                pendientes.append(partido)
                continue
            st.markdown(f'**{partido["local"]} – {partido["visita"]}**')
            if partido['gl_real'] is not None:
                st.write(f'Resultado: {partido["gl_real"]}–{partido["gv_real"]}')
            for jugador in jugadores:
                jid = jugador['jugador_id']
                if abierto and jid != jugador_id:
                    continue
                jugada = jugadas.get((eid, jid))
                marcador = f'{jugada[0]}–{jugada[1]}' if jugada is not None else 'Sin pronóstico'
                st.write(f'{jugador["jugadores"]["nombre"]}: {marcador}')
        if pendientes:
            with st.form(f'desempate_{polla}', enter_to_submit=False):
                marcadores = {}
                for partido in pendientes:
                    eid = partido['event_id']
                    local, visita = partido['local'], partido['visita']
                    st.markdown(f'**{local} – {visita}**')
                    st.caption(hora_ecuador(datetime.fromisoformat(partido['kickoff'])) + ' (Ecuador)')
                    gl = st.number_input(f'Goles de {local}', 0, 15, None, step=1, key=f'des_{polla}_{eid}_l')
                    gv = st.number_input(f'Goles de {visita}', 0, 15, None, step=1, key=f'des_{polla}_{eid}_v')
                    marcadores[eid] = (gl, gv)
                if st.form_submit_button('Guardar pronósticos definitivos', type='primary'):
                    if any(None in par for par in marcadores.values()):
                        st.error('Completa los goles de ambos equipos en todos los partidos pendientes.')
                    else:
                        try:
                            guardar_desempate(db, polla, jugador_id, marcadores)
                        except APIError as error:
                            if error.code not in ('23505', 'P0001'):
                                raise
                            st.error('No se guardaron los cambios: el plazo cerró o ya guardaste en otra pestaña. Recarga la vista.')
                        else:
                            st.rerun()
        if not abierto:
            if not partidos or any(p['gl_real'] is None for p in partidos):
                st.info('Desempate cerrado. Aún faltan resultados oficiales.')
                continue
            puntos = []
            for jugador in jugadores:
                total = sum(puntaje_desempate(jugadas.get((p['event_id'], jugador['jugador_id'])),
                                              (p['gl_real'], p['gv_real'])) for p in partidos)
                puntos.append((total, jugador['jugadores']['nombre']))
            puntos.sort(reverse=True)
            for total, nombre in puntos:
                st.write(f'{nombre}: {total} puntos')
            if puntos[0][0] == puntos[1][0]:
                st.warning('El empate continúa. No hay ganador.')
            else:
                st.success(f'Ganador de la Polla {polla}: {puntos[0][1]}.')

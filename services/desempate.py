"""Pronósticos y marcadores aislados del calendario y ranking regulares."""
from datetime import datetime, timezone


def cargar_desempates(db, jugador_id):
    filas = (db.table('desempate_jugadores').select('desempates(polla,cierre)')
             .eq('jugador_id', jugador_id).order('polla', desc=True).execute().data)
    return [fila['desempates'] for fila in filas]


def cargar_desempate(db, desempate, jugador_id, ahora):
    polla = desempate['polla']
    plazo = datetime.fromisoformat(desempate['cierre'])
    abierto = ahora < plazo
    jugadores = db.table('desempate_jugadores').select('jugador_id,jugadores(nombre)').eq('polla', polla).execute().data
    partidos = db.table('desempate_partidos').select('*').eq('polla', polla).order('kickoff').execute().data
    consulta = db.table('desempate_pronosticos').select('event_id,jugador_id,gl,gv').eq('polla', polla)
    if abierto:
        consulta = consulta.eq('jugador_id', jugador_id)
    jugadas = {(j['event_id'], j['jugador_id']): (j['gl'], j['gv']) for j in consulta.execute().data}
    return plazo, abierto, jugadores, partidos, jugadas


def guardar_desempate(db, polla, jugador_id, marcadores):
    filas = [{'polla': polla, 'event_id': event_id, 'jugador_id': jugador_id, 'gl': gl, 'gv': gv}
             for event_id, (gl, gv) in marcadores.items()]
    db.table('desempate_pronosticos').insert(filas).execute()


def puntaje_desempate(pronostico, real):
    if pronostico is None:
        return 0
    if pronostico == real:
        return 2
    gl, gv = pronostico
    rl, rv = real
    return int(((gl > gv) - (gl < gv)) == ((rl > rv) - (rl < rv)))


def sincronizar_desempates(db, fuente, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    pendientes = (db.table('desempate_partidos').select('polla,event_id')
                  .is_('gl_real', 'null').lte('kickoff', ahora.isoformat()).execute().data)
    if not pendientes:
        return
    with fuente() as sofa:
        for fila in pendientes:
            eid = fila['event_id']
            evento = sofa.fetch_json(f'/api/v1/event/{eid}').get('event', {})
            if evento.get('id') != eid or evento.get('status', {}).get('type') != 'finished':
                continue
            gl = evento.get('homeScore', {}).get('current')
            gv = evento.get('awayScore', {}).get('current')
            if gl is None or gv is None:
                continue
            (db.table('desempate_partidos').update({'gl_real': gl, 'gv_real': gv})
             .eq('polla', fila['polla']).eq('event_id', eid).execute())
            print(f'Desempate Polla {fila["polla"]}: evento {eid}, {gl}-{gv}')

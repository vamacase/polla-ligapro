# Polla Liga Pro Ecuador

Webapp para que 10 amigos predigan marcadores de la Liga Pro y compitan en un ranking.

## Arquitectura

- **Base de datos**: Supabase (Postgres gratis, hospedado).
- **Webapp**: Streamlit (`app/app.py`), hospedada en Streamlit Community Cloud.
- **Sync de datos**: `sync/sync_polla.py`, corre en tu PC (necesita Playwright para
  pasar Cloudflare de SofaScore — no puede correr en el hosting gratuito). Reusa
  el scraper de `10-prediction/src/sofascore.py`.

```
11-polla-ligapro/
├── app/app.py            # webapp (login, predicciones, ranking)
├── sync/sync_polla.py    # corre en tu PC: sube fixture y resultados
├── admin_jugadores.py    # alta de jugadores (nombre + PIN)
├── db.py                 # conexión compartida a Supabase
├── schema.sql            # esquema de base de datos
└── requirements.txt
```

## Ambientes: desarrollo vs producción

Hay dos bases de Supabase separadas para no arriesgar los datos reales de la
polla al probar cambios:

| Ambiente | Archivo de credenciales | Quién lo usa |
|---|---|---|
| **Desarrollo** | `.env` | `streamlit run app/app.py` local (por defecto), y `sync_polla.py`/`admin_jugadores.py` sin flags |
| **Producción** | `.env.prod` (local) / Secrets de Streamlit Cloud (deploy) | La app desplegada en `polla-papers-ligapro.streamlit.app`, y los scripts de sync/admin cuando se les pasa `--prod` |

**Regla práctica:** cualquier prueba local (`streamlit run app/app.py`) apunta
siempre a desarrollo — nunca toca los datos reales de los 10 amigos. Para
operar sobre la polla real desde la terminal (cargar el fixture de verdad,
cerrar resultados reales, dar de alta un jugador real) hay que agregar
`--prod` explícitamente:

```bash
python sync_polla.py fixture --prod        # actualiza la POLLA REAL
python sync_polla.py resultados --prod
python admin_jugadores.py agregar "Nombre Apellido" --prod
python sync_polla.py notificaciones --prod  # procesa correos pendientes y reintentos
```

La cola de notificaciones se procesa desde `sync/sync_notificaciones_task.bat`.
La tarea programada local la ejecuta cada 15 minutos; si SMTP falla, los
mensajes quedan pendientes con reintentos escalonados en lugar de bloquear a
los jugadores.

Sin `--prod`, estos mismos comandos operan sobre la base de desarrollo — sirve
para probar el flujo completo (fixture ficticio, predicciones, resultados)
sin riesgo. El código (`app/app.py`) se despliega a producción con cada
`git push` a `master` (Streamlit Cloud redeploya solo), pero **los datos
nunca se mezclan** porque cada ambiente tiene su propio proyecto Supabase.

## Puntaje

- **Marcador exacto**: **1 punto por Exacto** y **1 punto por G/E/P**; total
  **2 puntos** (ej. predices 2-1 y el resultado real es 2-1).
- **G/E/P no exacto**: **0 puntos por Exacto** y **1 punto por G/E/P**;
  total **1 punto**.
- **Fallo**: **0 puntos**.

La columna `es_exacto` en `v_puntos` distingue el marcador exacto. En el
ranking, un exacto suma un acierto en cada columna: `Exacto` y `G/E/P`.

## Setup inicial

### 1. Base de datos (Supabase)

1. Crea proyecto en https://supabase.com.
2. En **SQL Editor**, pega y corre `schema.sql`.
3. Copia **Project URL** y la **service role key** desde Settings → API,
   exclusivamente para el servidor.
4. Aplica `migrations/001_security_prepare.sql` solo si la base ya existía y
   aún conserva PINs planos. Para una base nueva, `schema.sql` ya crea la
   estructura segura.

### 2. Variables de entorno (local)

```bash
cp .env.example .env
# edita .env con SUPABASE_URL, SUPABASE_SERVICE_KEY, SESSION_SECRET y ADMIN_PASSWORD
pip install -r requirements.txt
```

### 3. Dar de alta a los jugadores

```bash
python admin_jugadores.py agregar "Juan Perez"
python admin_jugadores.py agregar "Maria Lopez"
# ... uno por cada amigo (10 en total)
python admin_jugadores.py listar
```

El comando solicita el PIN dos veces sin mostrarlo ni guardarlo en el historial
de comandos. Guarda únicamente su hash scrypt. Si el nombre ya existe,
reemplaza el PIN e invalida las sesiones previas. `listar` y el panel muestran
solo nombre y correo.

### Credenciales y sesiones

Configura `SESSION_SECRET` como un secreto aleatorio largo y `ADMIN_PASSWORD`
como una contraseña fuerte de al menos 16 caracteres. La app no acepta
`ADMIN_PIN` ni `SUPABASE_KEY`. Nunca publiques la service key ni estos secretos.

Los jugadores mantienen PIN de cuatro dígitos. Cinco intentos fallidos
consecutivos bloquean el acceso durante 15 minutos; un acceso correcto o el
vencimiento del bloqueo reinicia el contador. Cambiar el PIN también está
sujeto a ese bloqueo y revoca todas las sesiones anteriores.

La cookie firmada dura 30 días. Firma, vencimiento y versión en la base se
verifican al restaurarla y en cada interacción de la sesión abierta. Las
cookies antiguas que contenían solo el ID ya no dan acceso. Rotar
`SESSION_SECRET` cierra las sesiones existentes.

Para una base existente, aplica primero la preparación y ejecuta una sola vez
`python scripts/migrate_pin_hashes.py` antes de activar este login. La preparación
conserva los PIN existentes y permite altas nuevas con solo hash. No repitas el
script después de cambiar PIN o crear jugadores mediante el flujo nuevo.
Después de comprobar que `select count(*) from jugadores where pin_hash is null`
devuelve cero y validar desarrollo, aplica
`migrations/002_security_enforce.sql`. Esta operación elimina definitivamente
el PIN antiguo y bloquea el acceso `anon` y `authenticated`; no la apliques en
producción durante una ventana de predicción abierta.

Aplica también `migrations/003_prediction_deadlines.sql` antes de desplegar el
guardado de pronósticos. Añade el cierre por partido y una función de base de
datos que rechaza cualquier pronóstico enviado después de su plazo.

Aplica después `migrations/006_immutable_predictions.sql` en desarrollo y
producción **antes de desplegar la interfaz de pronósticos definitivos**.
Reemplaza el guardado con una inserción sin sobrescritura y añade un trigger
que rechaza actualizaciones, incluso directas, sobre `predicciones`.
La regla incluye todos los pronósticos existentes: conserva sus marcadores,
pero ya no permite editarlos. No requiere recargar ni borrar datos.

Aplica `migrations/007_desempates.sql` antes de desplegar la vista **Desempate**.
Para cargar la Polla 8 en producción, ejecuta `scripts/cargar_desempate_polla_8.sql`
una sola vez en el editor SQL. Solo los convocados ven la sección y pueden guardar
marcadores. Los pronósticos son definitivos desde el guardado y se revelan al
cierre común. El desempate conserva su propio puntaje y no altera las fechas
ni el ranking regular. La tarea `resultados` consulta los eventos de desempate
por su ID de SofaScore, aunque sean de otra liga. Para actualizar solo el desempate:
`python sync/sync_polla.py resultados-desempate --prod`. Si los puntos vuelven a
igualarse, la sección muestra que el empate continúa.

La comprobación local sin servicios externos es `python -m pytest -q`.
En desarrollo, verifica además login, refresco, rechazo de cookie manipulada,
bloqueo al quinto fallo, cambio de PIN y ausencia de credenciales en el panel.

### 4. Cargar el primer fixture

```bash
cd sync
python sync_polla.py fixture        # trae los próximos ~10 partidos de SofaScore
```

### 5. Probar la webapp localmente

**Importante:** lanzar desde la **raíz del proyecto** (`11-polla-ligapro/`), no desde
`app/` — el tema de `.streamlit/config.toml` solo se carga si Streamlit arranca con
esa carpeta como directorio de trabajo.

```bash
streamlit run app/app.py
```

## Despliegue en Streamlit Community Cloud

1. Sube este proyecto a un repo de GitHub (puede ser privado).
2. En https://share.streamlit.io → "New app" → selecciona el repo,
   branch, y como **Main file path**: `11-polla-ligapro/app/app.py`.
3. En **Advanced settings → Secrets**, pega el contenido de
   `.streamlit/secrets.toml.example` con tus valores reales de Supabase.
4. Deploy. Comparte el link con tus 10 amigos.

## Flujo de cada fecha (jornada)

Antes de que empiecen los partidos de la fecha:

```bash
cd sync
python sync_polla.py fixture        # sube los próximos partidos
```

Los amigos entran a la webapp y envían sus pronósticos antes del cierre
configurado de cada partido. **Guardar es definitivo**: los marcadores guardados
quedan de solo lectura, aunque todavía no venza el plazo. El formulario solo
envía partidos sin pronóstico; si todos están guardados, deshabilita el envío.
Otra pestaña no puede sobrescribir lo guardado: Postgres rechaza duplicados y
actualizaciones. Los partidos que falten siguen disponibles hasta su cierre.

El correo de revelación se titula **«Pronósticos de la Fecha N»**: puede
publicarse al cierre aunque falten jugadas. Cada partido muestra los
pronósticos recibidos sobre el total de jugadores y mantiene los grupos
local/empate/visitante. Si faltan pronósticos, añade **«Sin predicción (N)»**
con los nombres correspondientes; si todos predijeron, omite ese bloque.
Los faltantes se calculan por ID de jugador y por partido, independientemente
de que el jugador tenga correo configurado. No se inventan marcadores ni se
modifican las predicciones.

Después de jugada la fecha:

```bash
python sync_polla.py resultados     # trae marcadores reales, cierra partidos, calcula puntos
```

El ranking se recalcula solo (es una vista SQL sobre las predicciones).

### ⚠️ Partidos duplicados por reprogramación (SofaScore)

SofaScore a veces publica el **mismo partido dos veces con `event_id`
distintos** cuando lo reprograma de horario (visto en Fecha 31: Manta FC vs
Orense SC apareció primero a las 14:00 y luego otra vez a las 16:00). Una de
las dos filas termina en `status: canceled` (sin marcador) y la otra sí se
juega — pero **cuál de las dos es la cancelada no es predecible por orden de
creación ni por hora**: en Fecha 31 la fila "vieja" (creada primero) resultó
ser la que sí se jugó, y la "nueva" (reprogramada) fue la cancelada. Ya pasó
al revés de lo intuitivo una vez — no asumir.

**Antes de borrar cualquier fila de `partidos` por sospecha de duplicado**,
verificar el `status` real de AMBOS `event_id` contra la API de SofaScore
(`/api/v1/event/<id>`) — solo borrar la que tenga
`status.type == "canceled"`. Si alguna ya tiene predicciones de jugadores,
no borrarla ni trasladarlas con un `update partido_id`: el bloqueo de
pronósticos definitivos rechaza también ese cambio. Una corrección de este
tipo requiere una migración administrativa transaccional revisada que conserve
los marcadores y restablezca la protección; nunca borrar pronósticos válidos.

### ⚠️ Partido reprogramado sin fecha firme (cerrar la fecha sin él)

Puede pasar que un partido de la fecha se suspenda/reprograme y SofaScore no
publique un nuevo horario por días o semanas (visto en Fecha 31: Barcelona SC
vs Independiente del Valle). Esperar a que se juegue bloquearía el cierre de
toda la fecha —y el correo de resultados+tabla— indefinidamente.

**No se borra la fila** (ya hay predicciones de los 10 jugadores contra
ella). En su lugar, se marca `partidos.anulado = true`:

```sql
update partidos set anulado = true where id = <id_del_partido>;
```

Un partido `anulado`:
- No otorga puntos a nadie aunque más tarde se le cargue `gl_real`/`gv_real`
  (`v_puntos` lo excluye explícitamente).
- No cuenta para que `notificar_fechas_terminadas()` considere la fecha
  "completa" — el resto de la fecha se cierra y notifica con normalidad.
- La fila y las predicciones existentes **se conservan** para auditoría.

### ⚠️ SofaScore bloquea el scraper con un captcha explícito

El scraper (`sync/_vendor/sofascore.py`) abre un navegador Playwright y pasa
el challenge normal de Cloudflare la primera vez que visita sofascore.com.
Visto el 2026-10-06: en vez del challenge normal, SofaScore redirigió a un
**captcha explícito** (`/captcha.html`) y desde ahí toda llamada a la API
devolvía `403` — y el código solo revisaba que el `<title>` dejara de decir
"moment" (no la URL), así que `sync_resultados()` reportaba "0 actualizados"
**sin ningún error**, indistinguible de "no hay nada nuevo que bajar". Ya se
corrigió esa detección silenciosa: si la URL contiene `captcha`, el
`__enter__` de `SofaScore` lanza `RuntimeError` explícito.

Causa raíz encontrada: el Chromium embebido de Playwright (con
`--disable-blink-features=AutomationControlled`) ya no basta para evadir el
fingerprinting de SofaScore — probablemente por el `User-Agent` fijo
desactualizado (`Chrome/120` anunciado sobre un Chromium real 143, una
contradicción detectable). **Fix aplicado**: `SofaScore.__enter__()` ahora
lanza el navegador con `channel="chrome"` (el Chrome real instalado en la
máquina, no el Chromium embebido) y deja que anuncie su propio
`User-Agent` real en vez de forzar uno fijo; si Chrome no está instalado
cae al Chromium embebido con el UA fijo (mantenido actualizado a mano) como
mejor esfuerzo.

Si el bloqueo vuelve a aparecer a pesar de `channel="chrome"` (ej.
SofaScore endurece aún más su detección, o cambia el fingerprint de red):
1. Confirmar que es esto y no otra cosa: correr `sync_polla.py resultados
   --prod` y revisar si el `RuntimeError` menciona `captcha.html`.
2. Probar manualmente visitando sofascore.com en el Chrome real de la
   máquina — si ahí también pide captcha, es un bloqueo a nivel de IP/red,
   no de huella del navegador automatizado, y no hay fix de código posible
   desde esta misma conexión (esperar, cambiar de red, o cargar resultados
   a mano mientras se resuelve).
3. Revisar que el `User-Agent` fijo de respaldo (`UA` en `sofascore.py`)
   siga anunciando una versión de Chrome razonable para la fecha actual.

Si `sync_fixture()` vuelve a encontrar ese mismo `event_id` en el "próximos"
de SofaScore (reaparece cuando le ponen un horario tentativo), el `upsert`
por `event_id` lo reubica solo a la fecha que le corresponda — y conserva
`anulado = true` (el `upsert` no toca esa columna). Hay que **des-anularlo a
mano** (`update partidos set anulado = false where id = ...`) una vez que
SofaScore confirme una fecha real y quede claro que sí se va a jugar dentro
de esa fecha.

Ver `migrations/005_partido_anulado.sql`.

### 7. Sync automático de resultados (GitHub Actions)

`.github/workflows/sync-resultados.yml` corre `sync_polla.py resultados --prod`
cada 3 horas (cron) o manualmente desde la pestaña *Actions* del repo
(*Run workflow*) — así no hace falta correrlo a mano en tu PC. Usa una copia
vendorizada de `sofascore.py` en `sync/_vendor/` (el runner de GitHub no tiene
acceso al monorepo local con `10-prediction/src`) y un navegador virtual
(`xvfb`) porque `SofaScore` abre Chromium en modo visible.

Requiere estos **Secrets** del repo (Settings → Secrets and variables →
Actions), tomados de `.env.prod`:

- `POLLA_SUPABASE_URL`
- `POLLA_SUPABASE_KEY`

Solo cubre resultados (no `fixture`, que sigue corriendo local porque depende
de `predecir.py`, no vendorizado).

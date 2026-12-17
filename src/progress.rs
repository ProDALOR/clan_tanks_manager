use super::*;
use rusqlite::{Connection, OptionalExtension, params};

const RETENTION: u64 = 90 * 86400000;
pub fn init(conn: &Connection) -> rusqlite::Result<()> {
    conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS event_progress (
      clan TEXT NOT NULL, event TEXT NOT NULL, player TEXT NOT NULL,
      title TEXT NOT NULL, season TEXT NOT NULL, dates TEXT NOT NULL,
      at INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(clan,event,player));
      CREATE INDEX IF NOT EXISTS clan_latest ON event_progress(clan,at DESC,event);
      CREATE INDEX IF NOT EXISTS event_age ON event_progress(at);",
    )?;
    expire(conn, now())
}
pub fn expire(conn: &Connection, at: u64) -> rusqlite::Result<()> {
    conn.execute(
        "DELETE FROM event_progress WHERE at<=?",
        [at.saturating_sub(RETENTION)],
    )?;
    Ok(())
}

#[derive(utoipa::ToSchema, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Task {
    label: String,
    repeat: bool,
    done: bool,
    value: Option<u64>,
    goal: Option<u64>,
}
#[derive(utoipa::ToSchema, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Level {
    value: u64,
    goal: u64,
}
#[derive(utoipa::ToSchema, Deserialize)]
#[serde(deny_unknown_fields)]
struct Progress {
    title: String,
    season: String,
    dates: String,
    locked: bool,
    level: Option<Level>,
    coupons: Option<u64>,
    tasks: Vec<Task>,
}
#[derive(utoipa::ToSchema, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ProgressUpload {
    player: String,
    name: String,
    clan: String,
    event: Progress,
}

fn db_err(_: rusqlite::Error) -> Code {
    Code::INTERNAL_SERVER_ERROR
}
fn valid(s: &str, n: usize) -> bool {
    text(s, n) && !s.trim().is_empty() && !s.contains('\n')
}
fn counter(value: u64, goal: u64) -> bool {
    value <= 1_000_000_000 && (1..=1_000_000_000).contains(&goal)
}

/// Сохранить личную прогрессию
/// До 32 задач, 32 КиБ. Если счётчики недоступны, передайте пустой список и прогрессию наград или даты этапа.
#[utoipa::path(post,path="/v1/progress",tag="Мод",operation_id="progress_upload",
security(("modToken"=[])),request_body(content=ProgressUpload,content_type="application/json"),
responses((status=200,description="Успешный ответ",body=api::Saved),
(status=400,description="Проверьте параметры и формат данных",body=api::Error),
(status=401,description="Требуется токен мода",body=api::Error),
(status=403,description="Запись отключена",body=api::Error),
(status=409,description="Устаревшая версия или конфликт данных",body=api::Error),
(status=413,description="Превышен размер запроса",body=api::Error),
(status=415,description="Неподдерживаемый формат",body=api::Error),
(status=422,description="Неверные поля JSON",body=api::Error),
(status=429,description="Слишком много запросов",body=api::Error),
(status=500,description="Ошибка сервера",body=api::Error),
(status=503,description="Сервис недоступен",body=api::Error)))]
pub async fn upload(
    State(app): State<Shared>,
    _access: Access,
    Json(input): Json<ProgressUpload>,
) -> Reply<api::Saved> {
    let ProgressUpload {
        player,
        name,
        clan,
        event: e,
    } = input;
    if !numeric(&player)
        || !valid(&name, 64)
        || !valid(&clan, 32)
        || !valid(&e.title, 180)
        || !text(&e.season, 120)
        || !text(&e.dates, 96)
        || e.coupons.is_some_and(|n| n > 1_000_000_000)
        || e.tasks.len() > 32
        || e.level.as_ref().is_some_and(|l| !counter(l.value, l.goal))
        || e.tasks.iter().any(|t| {
            !valid(&t.label, 240)
                || match (t.value, t.goal) {
                    (Some(v), Some(g)) => !counter(v, g),
                    (None, None) => false,
                    _ => true,
                }
        })
        || (e.level.is_none() && (e.dates.trim().is_empty() || !e.tasks.is_empty()))
            && !e
                .tasks
                .iter()
                .any(|t| t.value.is_some() || t.done || e.locked)
    {
        return Err(Code::BAD_REQUEST);
    }
    let identity = serde_json::to_string(&[&clan, &e.season, &e.title, &e.dates])
        .map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
    let id = public_id(&identity);
    let data = serde_json::to_string(&api::Score {
        name: name.clone(),
        at: 0,
        coupons: e.coupons,
        tasks: e.tasks,
        level: e.level,
        locked: e.locked,
    })
    .map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
    let db = app.db.lock().unwrap();
    if let Some(h) = db.hangars.get(&player)
        && (h.name != name || h.clan != clan)
    {
        return Err(Code::CONFLICT);
    }
    let conn = db.disk.as_ref().ok_or(Code::SERVICE_UNAVAILABLE)?;
    let player = public_id(&player);
    let at = now();
    let previous: Option<(u64, String)> = conn
        .query_row(
            "SELECT at,data FROM event_progress WHERE clan=? AND event=? AND player=?",
            params![clan, id, player],
            |r| Ok((r.get(0)?, r.get(1)?)),
        )
        .optional()
        .map_err(db_err)?;
    if let Some((stamp, old)) = previous {
        if old == data && at.saturating_sub(stamp) < 300000 {
            return Ok(Json(api::Saved { ok: true }));
        }
    } else {
        let count: u64 = conn
            .query_row(
                "SELECT COUNT(*) FROM event_progress WHERE clan=?",
                [&clan],
                |r| r.get(0),
            )
            .map_err(db_err)?;
        if count >= 6400 {
            return Err(Code::TOO_MANY_REQUESTS);
        }
    }
    let last: u64 = conn
        .query_row(
            "SELECT COALESCE(MAX(at),0) FROM event_progress WHERE clan=? AND event=?",
            params![clan, id],
            |r| r.get(0),
        )
        .map_err(db_err)?;
    conn.execute(
        "INSERT OR REPLACE INTO event_progress VALUES (?,?,?,?,?,?,?,?)",
        params![
            clan,
            id,
            player,
            e.title,
            e.season,
            e.dates,
            at.max(last + 1),
            data
        ],
    )
    .map_err(db_err)?;
    Ok(Json(api::Saved { ok: true }))
}

/// Прогресс игроков клана
/// Для проверки изменений передайте event и since. При unchanged=true сохраните прежние результаты.
#[utoipa::path(get,path="/api/progress",tag="Сайт",operation_id="progress_list",
params(api::ProgressQuery),
responses((status=200,description="Успешный ответ",body=api::Events),
(status=400,description="Проверьте параметры и формат данных",body=api::Error),
(status=500,description="Ошибка сервера",body=api::Error),
(status=503,description="Сервис недоступен",body=api::Error)))]
pub async fn list(
    State(app): State<Shared>,
    Query(q): Query<api::ProgressQuery>,
) -> Reply<api::Events> {
    let clan = &q.clan;
    if !text(clan, 32) {
        return Err(Code::BAD_REQUEST);
    }
    let db = app.db.lock().unwrap();
    let conn = db.disk.as_ref().ok_or(Code::SERVICE_UNAVAILABLE)?;
    let mut stmt = conn
        .prepare(
            "SELECT event,title,season,dates,MAX(at),COUNT(*) FROM event_progress
      WHERE clan=? GROUP BY event ORDER BY MAX(at) DESC,event LIMIT 64",
        )
        .map_err(db_err)?;
    let events = stmt
        .query_map([clan], |r| {
            Ok(api::EventInfo {
                id: r.get(0)?,
                title: r.get(1)?,
                season: r.get(2)?,
                dates: r.get(3)?,
                revision: format!("{}-{}", r.get::<_, u64>(4)?, r.get::<_, u64>(5)?),
            })
        })
        .map_err(db_err)?
        .collect::<Result<Vec<_>, _>>()
        .map_err(db_err)?;
    let Some(event) = events
        .iter()
        .find(|e| Some(e.id.as_str()) == q.event.as_deref())
        .or(events.first())
        .cloned()
    else {
        return Ok(Json(api::Events::default()));
    };
    let id = event.id.as_str();
    if q.event.as_deref() == Some(id) && q.since.as_ref() == Some(&event.revision) {
        return Ok(Json(api::Events {
            events,
            unchanged: Some(true),
            ..Default::default()
        }));
    }
    let mut stmt=conn.prepare("SELECT player,at,data FROM event_progress WHERE clan=? AND event=? ORDER BY at DESC LIMIT 500").map_err(db_err)?;
    let mut rows = stmt.query(params![clan, id]).map_err(db_err)?;
    let mut scores = Map::new();
    while let Some(row) = rows.next().map_err(db_err)? {
        let value: String = row.get(2).map_err(db_err)?;
        let mut data: api::Score =
            serde_json::from_str(&value).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        data.at = row.get(1).map_err(db_err)?;
        scores.insert(row.get(0).map_err(db_err)?, data);
    }
    Ok(Json(api::Events {
        events,
        event: Some(event),
        scores: Some(scores),
        unchanged: None,
    }))
}

// Match the website's most recently updated event, even for a guest from another clan.
// Missing or invalid progress must never prevent loading a garage.
pub fn latest(conn: &Connection, clan: &str, player: &str) -> Option<api::EventStatus> {
    let mut stmt = conn
        .prepare_cached(
            "SELECT title,at,data,dates FROM event_progress
 WHERE clan=?1 AND player=?2 AND event=(
 SELECT event FROM event_progress WHERE clan=?1 ORDER BY at DESC,event LIMIT 1)",
        )
        .ok()?;
    let (title, at, data, dates): (String, u64, String, String) = stmt
        .query_row(params![clan, public_id(player)], |row| {
            Ok((row.get(0)?, row.get(1)?, row.get(2)?, row.get(3)?))
        })
        .ok()?;
    let mut score: api::Score = serde_json::from_str(&data).ok()?;
    score.at = at;
    Some(api::EventStatus {
        title,
        score,
        dates,
    })
}

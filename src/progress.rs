use super::*;
use rusqlite::{Connection, OptionalExtension, params};

#[path = "event_rules.rs"]
mod rules;
pub use rules::{Rules, watch_rules};
const RETENTION: u64 = 90 * 86400000;
pub fn init(conn: &Connection) -> rusqlite::Result<()> {
    conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS event_progress (
      clan TEXT NOT NULL, event TEXT NOT NULL, player TEXT NOT NULL,
      title TEXT NOT NULL, season TEXT NOT NULL, dates TEXT NOT NULL,
      at INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(clan,event,player));
      CREATE INDEX IF NOT EXISTS clan_latest ON event_progress(clan,at DESC,event);
      CREATE INDEX IF NOT EXISTS event_age ON event_progress(at);
      CREATE TABLE IF NOT EXISTS event_snapshots (
        clan TEXT NOT NULL,event TEXT NOT NULL,player TEXT NOT NULL,payload TEXT NOT NULL,
        PRIMARY KEY(clan,event,player)) WITHOUT ROWID;
      CREATE TRIGGER IF NOT EXISTS remove_snapshot AFTER DELETE ON event_progress BEGIN
        DELETE FROM event_snapshots WHERE clan=OLD.clan AND event=OLD.event AND player=OLD.player;
      END;
      CREATE TABLE IF NOT EXISTS event_config(id INTEGER PRIMARY KEY,rules TEXT NOT NULL);",
    )?;
    expire(conn, now()).map(|_| ())
}
pub fn expire(conn: &Connection, at: u64) -> rusqlite::Result<usize> {
    conn.execute(
        "DELETE FROM event_progress WHERE at<=?",
        [at.saturating_sub(RETENTION)],
    )
}

#[derive(utoipa::ToSchema, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Metric {
    role: Role,
    order: u16,
    id: String,
    icon: String,
    label: String,
    repeat: bool,
    done: bool,
    value: Option<u64>,
    goal: Option<u64>,
}
#[derive(utoipa::ToSchema, Deserialize, Serialize, PartialEq, Eq, Copy, Clone)]
#[serde(rename_all = "lowercase")]
enum Role {
    Task,
    Summary,
    Counter,
}
#[derive(utoipa::ToSchema, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Level {
    value: u64,
    goal: u64,
}
#[derive(utoipa::ToSchema, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Progress {
    title: String,
    season: String,
    dates: String,
    locked: bool,
    level: Option<Level>,
    stage: String,
    #[schema(value_type=Object)]
    quests: Option<serde_json::Value>,
    #[schema(value_type=Object)]
    stats: Option<serde_json::Value>,
}
#[derive(utoipa::ToSchema, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct ProgressUpload {
    #[serde(skip_serializing, default)]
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
/// JSON или zlib в Base64 с типом application/x-ctm-zlib-base64. Снимок игровых счётчиков, до 32 задач и 32 КиБ после распаковки. Пропущенные источники сохраняют предыдущее значение.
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
    headers: HeaderMap,
    bytes: axum::body::Bytes,
) -> Reply<api::Saved> {
    let raw = decode_upload(&headers, &bytes, 32768)?;
    let mut input: ProgressUpload = serde_json::from_slice(&raw).map_err(|_| Code::BAD_REQUEST)?;
    let ProgressUpload {
        player: account,
        name,
        clan,
        event: e,
    } = &input;
    if !numeric(account)
        || !valid(name, 64)
        || !valid(clan, 32)
        || !valid(&e.title, 180)
        || !valid(&e.season, 120)
        || !valid(&e.stage, 120)
        || !text(&e.dates, 96)
        || e.level.as_ref().is_some_and(|l| !counter(l.value, l.goal))
        || (e.quests.is_none() && e.level.is_none() && e.stats.is_none() && e.dates.is_empty())
    {
        return Err(Code::BAD_REQUEST);
    }
    let id = public_id(&serde_json::to_string(&[clan, &e.stage]).map_err(|_| Code::BAD_REQUEST)?);
    let account = account.clone();
    let player = public_id(&account);
    let clan = clan.clone();
    let mut db = app.db.lock().unwrap();
    if db
        .hangars
        .get(&account)
        .is_some_and(|h| h.name != *name || h.clan != clan)
    {
        return Err(Code::CONFLICT);
    }
    let conn = db.disk.as_ref().ok_or(Code::SERVICE_UNAVAILABLE)?;
    let previous: Option<(String, String)> = conn.query_row(
        "SELECT s.payload,p.data FROM event_snapshots s JOIN event_progress p USING(clan,event,player)
         WHERE s.clan=? AND s.event=? AND s.player=?",
        params![clan,id,player],
        |r| Ok((r.get(0)?,r.get(1)?))
    ).optional().map_err(db_err)?;
    let same_header = if let Some((payload, _)) = &previous {
        let old: ProgressUpload =
            serde_json::from_str(payload).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        let e = &mut input.event;
        e.quests = e.quests.take().or(old.event.quests);
        e.stats = e.stats.take().or(old.event.stats);
        e.level = e.level.take().or(old.event.level);
        e.title == old.event.title && e.season == old.event.season && e.dates == old.event.dates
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
        false
    };
    let payload = serde_json::to_string(&input).map_err(|_| Code::BAD_REQUEST)?;
    if payload.len() > 32768 {
        return Err(Code::PAYLOAD_TOO_LARGE);
    }
    if previous.as_ref().is_some_and(|(old, _)| old == &payload) {
        return Ok(Json(api::Saved { ok: true }));
    }
    let score = db.rules.score(&input)?;
    if let Some((_, data)) = &previous {
        let old: api::Score =
            serde_json::from_str(data).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        if rules::lost_counters(&old, &score) {
            return Err(Code::CONFLICT);
        }
    }
    let data = serde_json::to_string(&score).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
    if same_header && previous.as_ref().is_some_and(|(_, old)| old == &data) {
        // Keep new source fields for future rules without invalidating unchanged rosters.
        conn.execute(
            "UPDATE event_snapshots SET payload=?4 WHERE clan=?1 AND event=?2 AND player=?3",
            params![clan, id, player, payload],
        )
        .map_err(db_err)?;
        return Ok(Json(api::Saved { ok: true }));
    }
    let e = &input.event;
    let at = now();
    let latest: Option<(String, u64)> = conn
        .query_row(
            "SELECT event,at FROM event_progress WHERE clan=? ORDER BY at DESC,event LIMIT 1",
            [&clan],
            |r| Ok((r.get(0)?, r.get(1)?)),
        )
        .optional()
        .map_err(db_err)?;
    let stamp = latest.as_ref().map_or(at, |(_, last)| at.max(last + 1));
    let tx = conn.unchecked_transaction().map_err(db_err)?;
    tx.execute(
        "INSERT OR REPLACE INTO event_progress VALUES (?,?,?,?,?,?,?,?)",
        params![clan, id, player, e.title, e.season, e.dates, stamp, data],
    )
    .map_err(db_err)?;
    tx.execute(
        "INSERT OR REPLACE INTO event_snapshots VALUES(?,?,?,?)",
        params![clan, id, player, payload],
    )
    .map_err(db_err)?;
    tx.commit().map_err(db_err)?;
    if latest.is_some_and(|(event, _)| event != id) {
        for h in db.hangars.values_mut().filter(|h| h.clan == clan) {
            h.progress_changed = stamp;
        }
    } else if let Some(h) = db.hangars.get_mut(&account) {
        h.progress_changed = stamp;
    }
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
                revision: format!(
                    "{}-{}-{}",
                    r.get::<_, u64>(4)?,
                    r.get::<_, u64>(5)?,
                    db.rules_revision
                ),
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

use super::*;
use rusqlite::{Connection, OptionalExtension, params};
#[path = "event_rules.rs"]
mod rules;
pub use rules::{Catalog, Columns, watch_rules};
const RETENTION: u64 = 90 * 86400000;
pub fn init(conn: &Connection) -> rusqlite::Result<()> {
    conn.execute_batch("CREATE TABLE IF NOT EXISTS event_progress(
      clan TEXT NOT NULL,event TEXT NOT NULL,player TEXT NOT NULL,season TEXT NOT NULL,
      stage INTEGER NOT NULL,starts INTEGER NOT NULL,ends INTEGER NOT NULL,
      at INTEGER NOT NULL,captured INTEGER NOT NULL,revision INTEGER NOT NULL,
      data TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(clan,event,player));
      CREATE INDEX IF NOT EXISTS clan_latest ON event_progress(clan,starts DESC,stage DESC,event DESC);
      CREATE INDEX IF NOT EXISTS event_age ON event_progress(at);
      CREATE TABLE IF NOT EXISTS event_config(id TEXT PRIMARY KEY,rules TEXT NOT NULL);")?;
    expire(conn, now()).map(|_| ())
}
pub fn expire(conn: &Connection, at: u64) -> rusqlite::Result<usize> {
    conn.execute(
        "DELETE FROM event_progress WHERE at<=?",
        [at.saturating_sub(RETENTION)],
    )
}
impl Store {
    pub(super) fn next_event_revision(&mut self) -> u64 {
        self.event_clock = now().max(self.event_clock + 1);
        self.event_clock
    }
    fn mark_progress(&mut self, clan: &str, player: Option<&str>, stamp: u64) {
        self.event_changes.insert(clan.to_owned(), stamp);
        if let Some(pid) = player {
            if let Some(h) = self.hangars.get_mut(pid) {
                h.status.take();
                h.progress_changed = stamp
            }
        } else {
            for h in self.hangars.values_mut().filter(|h| h.clan == clan) {
                h.status.take();
                h.progress_changed = stamp
            }
        }
    }
}
#[derive(Clone, utoipa::ToSchema, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Metric {
    role: Role,
    order: u16,
    id: String,
    icon: String,
    label: String,
    done: bool,
    value: Option<u64>,
    goal: Option<u64>,
    percent: Option<u8>,
}
impl Metric {
    fn finish(&mut self) {
        self.percent = if self.done {
            Some(100)
        } else {
            self.value
                .zip(self.goal)
                .map(|(v, g)| (100 * v / g).min(100) as u8)
        };
        self.done = self.percent == Some(100);
    }
}
#[derive(utoipa::ToSchema, Deserialize, Serialize, PartialEq, Eq, Copy, Clone)]
#[serde(rename_all = "lowercase")]
enum Role {
    Task,
    Repeatable,
    Summary,
    Counter,
}
#[derive(utoipa::ToSchema, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Progress {
    season: String,
    stage: u32,
    start: u64,
    end: u64,
    #[schema(value_type=Object)]
    level: Option<serde_json::Value>,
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
    /// Время чтения в миллисекундах UTC, сохраняется при повторе запроса.
    captured: u64,
    event: Progress,
}
fn db_err(_: rusqlite::Error) -> Code {
    Code::INTERNAL_SERVER_ERROR
}
fn valid(s: &str, n: usize) -> bool {
    text(s, n) && !s.trim().is_empty() && !s.contains('\n')
}
fn current(conn: &Connection, clan: &str) -> rusqlite::Result<Option<String>> {
    conn.query_row("SELECT event FROM event_progress WHERE clan=? ORDER BY starts DESC,stage DESC,event DESC LIMIT 1",[clan],|r|r.get(0)).optional()
}
fn title(stage: u32) -> String {
    if stage == 0 {
        "Клановое событие".into()
    } else {
        format!("Этап {stage}")
    }
}
fn season(code: &str) -> String {
    format!(
        "Клановый сезон {}",
        code.rsplit("progress_")
            .next()
            .unwrap_or(code)
            .replace('_', " · ")
    )
}
fn dates(conn: &Connection, start: u64, end: u64) -> rusqlite::Result<String> {
    if start == 0 || end == 0 {
        return Ok(String::new());
    }
    conn.prepare_cached("SELECT strftime('%d.%m.%Y',?1,'unixepoch') || ' – ' || strftime('%d.%m.%Y',?2,'unixepoch')")?
        .query_row([start,end],|row|row.get(0))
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
    let e = &input.event;
    if !numeric(&input.player)
        || !valid(&input.name, 64)
        || !valid(&input.clan, 32)
        || !valid(&e.season, 96)
        || input.captured == 0
        || input.captured > now() + 300000
        || e.start > 253402300799
        || e.end > 253402300799
        || (e.end > 0 && e.start >= e.end)
        || (e.stage == 0 && e.start == 0)
        || [&e.level, &e.stats, &e.quests]
            .into_iter()
            .flatten()
            .any(|v| !v.is_object())
        || (e.quests.is_none() && e.level.is_none() && e.stats.is_none() && e.start == 0)
    {
        return Err(Code::BAD_REQUEST);
    }
    let id = public_id(&format!(
        "{}\n{}\n{}",
        input.clan,
        e.season,
        if e.stage == 0 {
            e.start
        } else {
            e.stage as u64
        }
    ));
    let account = std::mem::take(&mut input.player);
    let player = public_id(&account);
    let clan = input.clan.clone();
    let mut db = app.db.lock().unwrap();
    if db
        .hangars
        .get(&account)
        .is_some_and(|h| h.name != input.name || h.clan != clan)
    {
        return Err(Code::CONFLICT);
    }
    let conn = db.disk.as_ref().ok_or(Code::SERVICE_UNAVAILABLE)?;
    let rules = db.rules.get(&input.event.season);
    let previous:Option<(String,String,u64)>=conn.prepare_cached("SELECT payload,data,captured FROM event_progress WHERE clan=? AND event=? AND player=?").map_err(db_err)?
        .query_row(params![clan,id,player],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?))).optional().map_err(db_err)?;
    let mut same_header = false;
    if let Some((payload, _, captured)) = &previous {
        if input.captured <= *captured {
            return Ok(Json(api::Saved { ok: true }));
        }
        let old: ProgressUpload =
            serde_json::from_str(payload).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        let bounds = (old.event.start, old.event.end);
        rules.merge(&mut input.event, old.event)?;
        same_header = bounds == (input.event.start, input.event.end);
    } else if conn
        .query_row(
            "SELECT COUNT(*) FROM event_progress WHERE clan=?",
            [&clan],
            |r| r.get::<_, usize>(0),
        )
        .map_err(db_err)?
        >= 6400
    {
        return Err(Code::TOO_MANY_REQUESTS);
    }
    let score = rules.score(&input)?;
    let data = serde_json::to_string(&score).map_err(|_| Code::BAD_REQUEST)?;
    let payload = serde_json::to_string(&input).map_err(|_| Code::BAD_REQUEST)?;
    if payload.len() > 32768 {
        return Err(Code::PAYLOAD_TOO_LARGE);
    }
    if same_header && previous.as_ref().is_some_and(|(_, old, _)| old == &data) {
        conn.execute("UPDATE event_progress SET captured=?4,payload=?5 WHERE clan=?1 AND event=?2 AND player=?3",params![clan,id,player,input.captured,payload]).map_err(db_err)?;
        db.next_event_revision();
        return Ok(Json(api::Saved { ok: true }));
    }
    let before = current(conn, &clan).map_err(db_err)?;
    let revision = now().max(db.event_clock + 1);
    let e = &input.event;
    conn.execute(
        "INSERT OR REPLACE INTO event_progress VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        params![
            clan,
            id,
            player,
            e.season,
            e.stage,
            e.start,
            e.end,
            now(),
            input.captured,
            revision,
            data,
            payload
        ],
    )
    .map_err(db_err)?;
    let active = current(conn, &clan).map_err(db_err)?;
    db.event_clock = revision;
    let mut audience = db.audience(&account);
    if active != before {
        db.mark_progress(&clan, None, revision);
        for (pid, h) in &db.hangars {
            if h.clan == clan {
                audience.extend(db.audience(pid))
            }
        }
    } else if active.as_ref() == Some(&id) {
        db.mark_progress(&clan, Some(&account), revision)
    } else {
        db.event_changes.insert(clan.clone(), revision);
    }
    audience.insert(clan);
    drop(db);
    app.signal(Some(&audience));
    Ok(Json(api::Saved { ok: true }))
}

/// Прогресс игроков клана
/// Передайте since с версией этапа. Без event сервер выбирает последний этап. При наличии ids сохраните прежние результаты перечисленных игроков и примените изменения из scores. Для команды передайте players вместо event и since. При unchanged=true сохраните прежние результаты.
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
    if let Some(players) = q.players {
        let requested: HashSet<_> = players.split(',').collect();
        if requested.len() > 128
            || requested
                .iter()
                .any(|id| id.len() != 16 || !id.bytes().all(|c| c.is_ascii_hexdigit()))
        {
            return Err(Code::BAD_REQUEST);
        }
        let scope = db.scope(clan).0;
        let ids = scope
            .iter()
            .map(|pid| pid.as_str())
            .filter(|pid| requested.contains(public_id(pid).as_str()));
        let team = latest_batch(&db, ids)?
            .into_iter()
            .map(|(id, status)| (public_id(id), status))
            .collect();
        return Ok(Json(api::Events {
            team: Some(team),
            ..Default::default()
        }));
    }
    let mut stmt = conn
        .prepare_cached(
            "SELECT event,season,stage,starts,ends,MAX(revision),COUNT(*) FROM event_progress
        WHERE clan=? GROUP BY event ORDER BY starts DESC,stage DESC,event DESC LIMIT 64",
        )
        .map_err(db_err)?;
    let events = stmt
        .query_map([clan], |r| {
            let season_code: String = r.get(1)?;
            Ok(api::EventInfo {
                season_code: season_code.clone(),
                id: r.get(0)?,
                season: season(&season_code),
                title: title(r.get(2)?),
                dates: dates(conn, r.get(3)?, r.get(4)?)?,
                revision: format!(
                    "{}-{}-{}-{}",
                    r.get::<_, u64>(5)?,
                    r.get::<_, u64>(6)?,
                    r.get::<_, String>(0)?,
                    db.rules.columns(&season_code).version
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
    if q.since.as_ref() == Some(&event.revision)
        && q.event.as_ref().is_none_or(|id| id == &event.id)
    {
        return Ok(Json(api::Events {
            events,
            unchanged: Some(true),
            ..Default::default()
        }));
    }
    let after = q
        .since
        .as_deref()
        .and_then(|v| v.split_once('-'))
        .filter(|(_, suffix)| {
            event.revision.split_once('-').is_some_and(|(_, current)| {
                suffix.rsplit_once('-').map(|s| s.0) == current.rsplit_once('-').map(|s| s.0)
            })
        })
        .and_then(|(v, _)| v.parse::<u64>().ok())
        .unwrap_or_default();
    let mut stmt=conn.prepare_cached("SELECT player,at,CASE WHEN revision>?3 THEN data END FROM event_progress WHERE clan=?1 AND event=?2 ORDER BY at DESC LIMIT 500").map_err(db_err)?;
    let mut rows = stmt.query(params![clan, event.id, after]).map_err(db_err)?;
    let mut scores = Map::new();
    let mut ids = Vec::new();
    while let Some(row) = rows.next().map_err(db_err)? {
        let id: String = row.get(0).map_err(db_err)?;
        if let Some(value) = row.get::<_, Option<String>>(2).map_err(db_err)? {
            let mut score: api::Score =
                serde_json::from_str(&value).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
            score.at = row.get(1).map_err(db_err)?;
            scores.insert(id.clone(), score);
        }
        ids.push(id);
    }
    Ok(Json(api::Events {
        events,
        columns: (after == 0
            || q.since
                .as_deref()
                .and_then(|v| v.rsplit_once('-'))
                .map(|v| v.1)
                != event.revision.rsplit_once('-').map(|v| v.1))
        .then(|| db.rules.columns(&event.season_code).clone()),
        event: Some(event),
        scores: Some(scores),
        ids: (after > 0).then_some(ids),
        ..Default::default()
    }))
}
// One indexed query per clan, even when many roster rows change together.
// Cache both hits and misses until mark_progress invalidates the slot.
pub(super) fn latest_batch<'a>(
    db: &Store,
    ids: impl IntoIterator<Item = &'a str>,
) -> Result<Map<&'a str, api::EventStatus>, Code> {
    let mut result = Map::new();
    let Some(conn) = db.disk.as_ref() else {
        return Ok(result);
    };
    let mut missing: Map<&str, Map<String, &str>> = Map::new();
    for pid in ids {
        let Some(h) = db.hangars.get(pid) else {
            continue;
        };
        match h.status.get() {
            Some(Some(event)) => {
                result.insert(pid, event.clone());
            }
            Some(None) => {}
            None => {
                missing
                    .entry(&h.clan)
                    .or_default()
                    .insert(public_id(pid), pid);
            }
        }
    }
    for (clan, players) in missing {
        let keys = serde_json::to_string(&players).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        let mut stmt=conn.prepare_cached("SELECT player,stage,at,data,season,
          CASE WHEN starts=0 OR ends=0 THEN '' ELSE strftime('%d.%m.%Y',starts,'unixepoch') || ' – ' || strftime('%d.%m.%Y',ends,'unixepoch') END
          FROM event_progress WHERE clan=?1 AND player IN (SELECT key FROM json_each(?2))
          AND event=(SELECT event FROM event_progress WHERE clan=?1 ORDER BY starts DESC,stage DESC,event DESC LIMIT 1)").map_err(db_err)?;
        let rows = stmt
            .query_map(params![clan, keys], |row| {
                let mut score: api::Score = serde_json::from_str(&row.get::<_, String>(3)?)
                    .map_err(|_| rusqlite::Error::InvalidQuery)?;
                score.at = row.get(2)?;
                let season_code: String = row.get(4)?;
                Ok((
                    row.get::<_, String>(0)?,
                    api::EventStatus {
                        score,
                        title: title(row.get(1)?),
                        dates: row.get(5)?,
                        season: season(&season_code),
                    },
                ))
            })
            .map_err(db_err)?;
        for row in rows {
            let (id, event) = row.map_err(db_err)?;
            if let Some(&pid) = players.get(&id) {
                result.insert(pid, event);
            }
        }
        for &pid in players.values() {
            let _ = db.hangars[pid].status.set(result.get(pid).cloned());
        }
    }
    Ok(result)
}

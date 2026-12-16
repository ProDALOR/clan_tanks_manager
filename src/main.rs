mod api;
use utoipa_axum::{router::OpenApiRouter, routes};
mod art;
mod installer;
mod progress;
use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, Path, Query, State},
    http::{HeaderMap, StatusCode as Code},
    response::{
        IntoResponse,
        sse::{Event, KeepAlive, Sse},
    },
};
use serde::{Deserialize, Serialize};
use serde_json::{Value as V, json};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap as Map, HashSet},
    convert::Infallible,
    sync::{Arc, Mutex, Weak},
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tokio::sync::watch;
use tower_http::compression::{CompressionLayer, CompressionLevel};
use tower_http::services::{ServeDir, ServeFile};

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_millis() as u64
}
fn public_id(key: &str) -> String {
    format!("{:x}", Sha256::digest(key.as_bytes()))[..16].to_owned()
}
fn numeric(s: &str) -> bool {
    s.len() <= 20 && !s.starts_with('0') && !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())
}
fn text(s: &str, n: usize) -> bool {
    s.chars().count() <= n
        && !s.contains(['<', '>', '{', '}', '&'])
        && !s.chars().any(|c| c.is_control() && c != '\n')
}
#[derive(Serialize, Deserialize)]
struct Hangar {
    version: String,
    revision: u64,
    name: String,
    clan: String,
    at: u64,
    tanks: Vec<V>,
    summary: Vec<V>,
    #[serde(skip)]
    content_revision: u64,
    timing: V,
}
#[derive(
    Clone, Debug, Hash, Eq, PartialEq, Ord, PartialOrd, Serialize, Deserialize, utoipa::ToSchema,
)]
struct RoomKey {
    kind: String,
    id: String,
}

#[derive(Deserialize, utoipa::ToSchema)]
#[serde(untagged)]
enum RoomInput {
    Key(RoomKey),
    Lobby(Lobby),
}
#[derive(Deserialize, utoipa::ToSchema)]
enum Lobby {
    #[serde(rename = "hangar")]
    Hangar,
}
impl RoomInput {
    fn into_key(self) -> Result<Option<RoomKey>, Code> {
        let Self::Key(room) = self else {
            return Ok(None);
        };
        if !matches!(
            room.kind.as_str(),
            "special" | "train" | "fort" | "comp7" | "squad"
        ) || !numeric(&room.id)
        {
            return Err(Code::BAD_REQUEST);
        }
        Ok(Some(room))
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
struct Member {
    unselected: Option<bool>,
    commander: Option<bool>,
    group: Option<String>,
    #[serde(rename(deserialize = "player"), skip_serializing)]
    player: String,
    name: String,
    cd: Option<u64>,
    ready: Option<bool>,
    vehicle: Option<String>,
    art: Option<String>,
    level: Option<u8>,
    #[serde(rename = "type")]
    class: Option<String>,
}

fn roster(card: &V, owner: &str) -> Result<Vec<Member>, Code> {
    let Some(value) = card.get("roster") else {
        return Ok(vec![]);
    };
    let rows: Vec<Member> = serde_json::from_value(value.clone()).map_err(|_| Code::BAD_REQUEST)?;
    let mut ids = HashSet::new();
    if rows.len() > 64
        || !rows.iter().any(|r| r.player == owner)
        || rows.iter().any(|r| {
            !numeric(&r.player)
                || !ids.insert(&r.player)
                || r.group
                    .as_ref()
                    .is_some_and(|g| !matches!(g.as_str(), "main" | "reserve" | "observer"))
                || !text(&r.name, 100)
                || r.name.is_empty()
                || !text(r.vehicle.as_deref().unwrap_or(""), 100)
                || !text(r.class.as_deref().unwrap_or(""), 32)
                || r.art.as_ref().is_some_and(|s| {
                    s.len() > 100
                        || !s
                            .bytes()
                            .all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c))
                })
        })
    {
        return Err(Code::BAD_REQUEST);
    }
    Ok(rows)
}

fn compact_items(key: &str, items: &[V]) -> Result<V, Code> {
    let mut clean = Vec::new();
    for item in items {
        let name = item["name"]
            .as_str()
            .filter(|n| text(n, 100))
            .ok_or(Code::BAD_REQUEST)?;
        let icon = item["icon"].as_str().unwrap_or("");
        if icon.len() > 70
            || !icon
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c))
        {
            return Err(Code::BAD_REQUEST);
        }
        let mut slot = json!({"name":name,"icon":icon,"count":item["count"].as_u64()});
        if key == "optDevices"
            && matches!(
                item["variant"].as_str(),
                Some("bond" | "trophy" | "trophyUp" | "exp1" | "exp2" | "exp3")
            )
        {
            slot["variant"] = item["variant"].clone();
        }
        clean.push(slot);
    }
    Ok(V::Array(clean))
}
fn setup(card: &V) -> Result<V, Code> {
    let Some(value) = card.get("setup") else {
        return Ok(V::Null);
    };
    let Some(groups) = value.as_object() else {
        return Err(Code::BAD_REQUEST);
    };
    let mut result = json!({});
    for (key, items) in groups {
        if !matches!(
            key.as_str(),
            "optDevices" | "consumables" | "shells" | "battleBoosters"
        ) {
            continue;
        }
        let items = items
            .as_array()
            .filter(|v| v.len() <= 6)
            .ok_or(Code::BAD_REQUEST)?;
        result[key] = compact_items(key, items)?;
    }
    Ok(result)
}
#[derive(Deserialize, Serialize, PartialEq)]
struct RoomRules {
    levels: Vec<u8>,
    slot: Vec<u32>,
    blocked: Vec<u32>,
}
impl RoomRules {
    fn read(value: &V) -> Option<Self> {
        let r: Self = serde_json::from_value(value.clone()).ok()?;
        (r.levels.len() <= 20
            && r.levels.iter().all(|l| (1..=20).contains(l))
            && r.slot.len() <= 2000
            && r.blocked.len() <= 2000
            && !r.slot.contains(&0)
            && !r.blocked.contains(&0))
        .then_some(r)
    }
}
#[derive(PartialEq)]
struct Live {
    visit: u64,
    unselected: bool,
    candidate: Option<u64>,
    rules: Option<RoomRules>,
    excluded: bool,
    observed: Map<String, (u64, u64)>,
    room: Option<RoomKey>,
    cd: u64,
    body: String,
    ready: Option<bool>,
    roster: Vec<Member>,
    setup: V,
    at: u64,
}
#[derive(Default)]
struct FinishedRoom {
    at: u64,
    visits: Map<String, u64>,
}
impl FinishedRoom {
    fn blocks(&self, player: &str, visit: u64, at: u64) -> bool {
        // Visit numbers are compared only within one player's client.
        match self.visits.get(player) {
            Some(&old) if old != 0 && visit != 0 => visit <= old,
            _ => at.saturating_sub(self.at) < 25000,
        }
    }
}

#[derive(Default)]
struct Store {
    finished: Map<RoomKey, FinishedRoom>,
    disk: Option<rusqlite::Connection>,
    hangars: Map<String, Hangar>,
    // Each player owns exactly one live slot. Leaving an old room cannot clear a new one.
    slots: Map<String, Live>,
    merged: Map<RoomKey, Map<String, Member>>,
    versions: Map<String, (u64, u64)>,
    order: u64,
    revision: u64,
}
// A successful unchanged check extends the lifetime of the existing snapshot.
fn expire_disk(conn: &rusqlite::Connection, cutoff: u64) -> rusqlite::Result<()> {
    conn.execute("DELETE FROM sync_log WHERE at<=?1", [cutoff])?;
    conn.execute(
        "DELETE FROM hangars WHERE at<=?1 AND NOT EXISTS
        (SELECT 1 FROM sync_log WHERE player=hangars.player)",
        [cutoff],
    )?;
    conn.execute(
        "DELETE FROM sync_log WHERE player NOT IN (SELECT player FROM hangars)",
        [],
    )?;
    Ok(())
}
impl Store {
    fn init_schema(conn: &mut rusqlite::Connection) -> rusqlite::Result<()> {
        const SCHEMA: i64 = 1;
        conn.execute_batch("PRAGMA secure_delete=ON")?;
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let version: i64 = tx.pragma_query_value(None, "user_version", |row| row.get(0))?;
        let tables: i64 = tx.query_row(
            "SELECT count(*) FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'",
            [],
            |row| row.get(0),
        )?;
        let columns = |table: &str| -> rusqlite::Result<Vec<String>> {
            tx.prepare("SELECT name FROM pragma_table_info(?1) ORDER BY cid")?
                .query_map([table], |row| row.get(0))?
                .collect()
        };
        let hangars = columns("hangars")?;
        if version > SCHEMA || (tables > 0 && hangars != ["player", "at", "data"]) {
            return Err(rusqlite::Error::InvalidQuery);
        }
        let log = columns("sync_log")?;
        let events = columns("event_progress")?;
        let outdated = log != ["player", "revision", "at", "vehicles", "skipped", "timing"]
            || (!events.is_empty()
                && events
                    != [
                        "clan", "event", "player", "title", "season", "dates", "at", "data",
                    ]);
        if !hangars.is_empty() && outdated {
            eprintln!("Resetting incompatible CTM tables");
            tx.execute_batch("DROP TABLE IF EXISTS event_progress; DROP TABLE IF EXISTS sync_log; DROP TABLE hangars;")?;
        }
        tx.execute_batch("CREATE TABLE IF NOT EXISTS hangars(player TEXT PRIMARY KEY, at INTEGER NOT NULL, data BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS sync_log(player TEXT, revision INTEGER, at INTEGER, vehicles INTEGER, skipped INTEGER, timing TEXT, PRIMARY KEY(player,revision));")?;
        progress::init(&tx)?;
        tx.pragma_update(None, "user_version", SCHEMA)?;
        tx.commit()
    }
    fn open(path: &str) -> Result<Self, Box<dyn std::error::Error>> {
        let mut conn = rusqlite::Connection::open(path)?;
        Self::init_schema(&mut conn)?;
        expire_disk(&conn, now().saturating_sub(86400000))?;
        let mut store = Self::default();
        {
            let mut query = conn.prepare(
                "SELECT h.player,h.data,l.revision,l.at,l.timing FROM hangars h
                LEFT JOIN sync_log l ON l.player=h.player AND l.revision=(
                SELECT MAX(revision) FROM sync_log WHERE player=h.player)",
            )?;
            let mut rows = query.query([])?;
            while let Some(row) = rows.next()? {
                let mut h: Hangar = serde_json::from_slice(&row.get::<_, Vec<u8>>(1)?)?;
                h.content_revision = h.revision;
                if let Some(rev) = row.get::<_, Option<u64>>(2)?.filter(|r| *r > h.revision) {
                    h.revision = rev;
                    h.at = row.get(3)?;
                    if let Some(timing) = row.get::<_, Option<String>>(4)? {
                        h.timing = serde_json::from_str(&timing)?;
                    }
                }
                store.revision = store.revision.max(h.revision);
                store.hangars.insert(row.get(0)?, h);
            }
        }
        store.revision = store.revision.max(now());
        store.disk = Some(conn);
        Ok(store)
    }
    fn finish_room(&mut self, key: &RoomKey, player: &str, visit: u64, at: u64) -> bool {
        if visit == 0
            || !self.slots.get(player).is_some_and(|s| {
                s.room.as_ref() == Some(key) && s.visit == visit && at.saturating_sub(s.at) < 25000
            })
        {
            return false;
        }
        let closed = self.finished.entry(key.clone()).or_default();
        closed.at = at;
        self.slots.retain(|pid, s| {
            if s.room.as_ref() != Some(key) {
                return true;
            }
            closed.visits.insert(pid.clone(), s.visit);
            false
        });
        self.merged.remove(key);
        true
    }

    fn prune(&mut self, at: u64) -> bool {
        self.finished
            .retain(|_, r| at.saturating_sub(r.at) < 600000);
        let old = self.slots.len();
        self.slots.retain(|_, s| at.saturating_sub(s.at) < 25000);
        self.versions
            .retain(|_, (_, t)| at.saturating_sub(*t) < 600000);
        let count = self.hangars.len();
        self.hangars
            .retain(|_, h| at.saturating_sub(h.at) < 86400000);
        if old != self.slots.len() || count != self.hangars.len() {
            self.merged = self.reports(None);
        }
        if count != self.hangars.len() {
            if let Some(conn) = &self.disk {
                if let Err(e) = expire_disk(conn, at.saturating_sub(86400000)) {
                    eprintln!("SQLite expiry: {e}");
                }
            }
            self.revision += 1;
            return true;
        }
        old != self.slots.len()
    }
    // Each observer owns a separate snapshot. Only compare claims about the same
    // participant in the same room. Repeated heartbeats do not win conflicts.
    fn reports(&self, only: Option<&RoomKey>) -> Map<RoomKey, Map<String, Member>> {
        let mut claims: Map<RoomKey, Map<String, Vec<(&str, &Member, (u64, u64))>>> = Map::new();
        for (src, live) in &self.slots {
            let Some(key) = &live.room else { continue };
            if only.is_some_and(|k| k != key) || !self.hangars.contains_key(src) {
                continue;
            }
            for row in &live.roster {
                if self
                    .slots
                    .get(&row.player)
                    .is_some_and(|s| s.room.is_some() && s.room != live.room)
                {
                    continue;
                }
                claims
                    .entry(key.clone())
                    .or_default()
                    .entry(row.player.clone())
                    .or_default()
                    .push((src, row, live.observed[&row.player]));
            }
        }
        let mut reports = Map::new();
        for (key, members) in claims {
            let mut rows = Map::new();
            for (pid, mut observations) in members {
                observations.sort_by_key(|(src, _, stamp)| (*src == pid, stamp.0, *src));
                let own = self
                    .slots
                    .get(&pid)
                    .filter(|s| s.room.as_ref() == Some(&key));
                let mut row = observations.last().unwrap().1.clone();
                row.commander = observations.iter().rev().find_map(|(_, m, _)| m.commander);
                row.group = observations
                    .iter()
                    .rev()
                    .find_map(|(_, m, _)| m.group.clone());
                let confirmed = own.filter(|s| s.cd > 0 || s.unselected);
                let pick = if let Some(s) = confirmed {
                    row.unselected = Some(s.unselected);
                    (s.cd > 0).then_some(s.cd)
                } else if matches!(key.kind.as_str(), "squad" | "comp7") {
                    let last = observations
                        .iter()
                        .rev()
                        .map(|(_, m, _)| *m)
                        .find(|m| m.cd.unwrap_or(0) > 0 || m.unselected == Some(true));
                    row.unselected = last.and_then(|m| m.unselected);
                    last.and_then(|m| m.cd.filter(|v| *v > 0))
                } else {
                    row.cd
                };
                row.cd = pick;
                observations.sort_by_key(|(src, _, stamp)| (*src == pid, stamp.1, *src));
                row.ready = own
                    .and_then(|s| s.ready)
                    .or_else(|| observations.iter().rev().find_map(|(_, m, _)| m.ready));
                let matching = || {
                    observations
                        .iter()
                        .rev()
                        .filter(|(_, m, _)| pick.is_some() && m.cd == pick)
                };
                row.art = matching().find_map(|(_, m, _)| m.art.clone());
                row.vehicle = matching().find_map(|(_, m, _)| m.vehicle.clone());
                row.level = matching().find_map(|(_, m, _)| m.level);
                row.class = matching().find_map(|(_, m, _)| m.class.clone());
                rows.insert(pid, row);
            }
            reports.insert(key, rows);
        }
        reports
    }
    fn rebuild(&mut self, key: &RoomKey) {
        if let Some(rows) = self.reports(Some(key)).remove(key) {
            self.merged.insert(key.clone(), rows);
        } else {
            self.merged.remove(key);
        }
    }
    fn refresh_membership(&mut self, pid: &str, old: Option<RoomKey>) {
        let mut keys = HashSet::new();
        keys.extend(old);
        for (src, s) in &self.slots {
            if let Some(k) = &s.room
                && (src == pid || s.roster.iter().any(|r| r.player == pid))
            {
                keys.insert(k.clone());
            }
        }
        for k in keys {
            self.rebuild(&k)
        }
    }
    // Include direct teammates only. A guest's other rooms never expand the scope.
    fn scope(&self, clan: &str) -> (HashSet<String>, Map<RoomKey, ()>) {
        self.scope_for(clan, &self.merged)
    }
    fn scope_for(
        &self,
        clan: &str,
        reports: &Map<RoomKey, Map<String, Member>>,
    ) -> (HashSet<String>, Map<RoomKey, ()>) {
        let mut ids: HashSet<_> = self
            .hangars
            .iter()
            .filter(|(_, h)| h.clan == clan)
            .map(|(id, _)| id.clone())
            .collect();
        let mut rooms = Map::new();
        for (pid, s) in &self.slots {
            if let Some(key) = &s.room
                && ids.contains(pid)
            {
                rooms.insert(key.clone(), ());
            }
        }
        for (key, rows) in reports {
            if rows.keys().any(|id| ids.contains(id)) {
                rooms.insert(key.clone(), ());
            }
        }
        for (id, s) in &self.slots {
            if s.room.as_ref().is_some_and(|k| rooms.contains_key(k))
                && self.hangars.contains_key(id)
            {
                ids.insert(id.clone());
            }
        }
        for key in rooms.keys() {
            if let Some(rows) = reports.get(key) {
                ids.extend(
                    rows.keys()
                        .filter(|id| self.hangars.contains_key(*id))
                        .cloned(),
                );
            }
        }
        (ids, rooms)
    }
    // IDs are compared separately, so removal or a newly visible older
    // hangar is detected even if the maximum revision stays the same.
    fn visible_revision(&self, ids: &HashSet<String>) -> u64 {
        ids.iter()
            .filter_map(|id| self.hangars.get(id))
            .map(|h| h.revision)
            .max()
            .unwrap_or(0)
    }
    fn presence(&self, clan: Option<&str>) -> V {
        let reports = &self.merged;
        let scope = clan.map(|tag| self.scope_for(tag, reports));
        let mut players = Map::new();
        let mut rooms: Map<RoomKey, Vec<String>> = Map::new();

        for (pid, h) in &self.hangars {
            if scope.as_ref().is_some_and(|(ids, _)| !ids.contains(pid)) {
                continue;
            }
            let id = public_id(pid);
            if let Some(s) = self.slots.get(pid) {
                if scope.as_ref().is_some_and(|(_, rooms)| {
                    s.room.as_ref().is_none_or(|k| !rooms.contains_key(k))
                        && clan != Some(h.clan.as_str())
                }) {
                    continue;
                }
                if let Some(key) = &s.room
                    && scope
                        .as_ref()
                        .is_none_or(|(_, rooms)| rooms.contains_key(key))
                {
                    rooms.entry(key.clone()).or_default().push(id.clone());
                }
                let seen = s.room.as_ref().and_then(|k| reports.get(k)?.get(pid));
                let fallback = !s.unselected
                    && s.cd == 0
                    && s.room
                        .as_ref()
                        .is_some_and(|k| matches!(k.kind.as_str(), "squad" | "comp7"));
                let cd = if fallback {
                    seen.and_then(|m| m.cd).unwrap_or(0)
                } else {
                    s.cd
                };
                players.insert(
                    id,
                    json!({"at":s.at,"cd":cd,"room":s.room,"ready":s.ready.or_else(||seen.and_then(|m|m.ready)),
                           "setup":if cd==0 || fallback {&V::Null} else {&s.setup},"rules":s.rules,"excluded":s.excluded,
                           "unselected":s.unselected || seen.is_some_and(|m|m.unselected==Some(true) && cd==0),"candidate":s.candidate.filter(|_|cd==0 && !s.unselected),"indirect":fallback && cd>0}),
                );
            }
        }
        let rooms = rooms
            .into_iter()
            .map(|(key, mut members)| {
                let mut visible = Map::new();
                if let Some(report) = reports.get(&key) {
                    for row in report.values() {
                        let id = public_id(&row.player);
                        if !members.contains(&id) {
                            members.push(id.clone())
                        }
                        visible.insert(id, row);
                    }
                }
                json!({"kind":key.kind,"id":key.id,"members":members,"roster":visible})
            })
            .collect::<Vec<_>>();
        let revision = scope
            .as_ref()
            .map_or(self.revision, |(ids, _)| self.visible_revision(ids));
        let mut ids = scope
            .map(|(ids, _)| ids.iter().map(|id| public_id(id)).collect::<Vec<_>>())
            .unwrap_or_default();
        ids.sort();
        json!({"revision":revision,"rooms":rooms,"players":players,"ids":ids,"now":now()})
    }
}
struct App {
    db: Mutex<Store>,
    updates: watch::Sender<u64>,
    feeds: Mutex<Map<Option<String>, Weak<Mutex<Feed>>>>,
    key: String,
    art: art::Catalog,
    installer: installer::Installer,
}
enum Access {
    Owner,
    Installer,
}
type Shared = Arc<App>;
type Reply = Result<Json<V>, Code>;
impl App {
    fn feed(&self, clan: Option<String>) -> Arc<Mutex<Feed>> {
        let mut feeds = self.feeds.lock().unwrap();
        if let Some(feed) = feeds.get(&clan).and_then(Weak::upgrade) {
            return feed;
        }
        feeds.retain(|_, feed| feed.strong_count() > 0);
        let feed = Arc::new(Mutex::new(Feed::default()));
        feeds.insert(clan, Arc::downgrade(&feed));
        feed
    }
    fn signal(&self) {
        self.updates.send_modify(|n| *n += 1)
    }
    fn authorize(&self, h: &HeaderMap) -> Result<Access, Code> {
        if self.key.is_empty() {
            return Err(Code::FORBIDDEN);
        }
        let token = h
            .get("authorization")
            .and_then(|v| v.to_str().ok())
            .and_then(|v| v.strip_prefix("Bearer "))
            .unwrap_or("");
        if Sha256::digest(token) == Sha256::digest(&self.key) {
            Ok(Access::Owner)
        } else if self.installer.accepts(token) {
            Ok(Access::Installer)
        } else {
            Err(Code::UNAUTHORIZED)
        }
    }
}
fn delta(old: &V, new: &V) -> V {
    let mut patch = json!({"delta":true,"now":new["now"],"revision":new["revision"]});
    if new["ids"] != old["ids"] {
        patch["ids"] = new["ids"].clone()
    }
    if new["rooms"] != old["rooms"] {
        let before = old["rooms"].as_array().unwrap();
        let after = new["rooms"].as_array().unwrap();
        let mut edits = Vec::new();
        if before.len() != after.len()
            || before.iter().zip(after).any(|(a, b)| {
                a["kind"] != b["kind"]
                    || a["id"] != b["id"]
                    || a["members"] != b["members"]
                    || a["roster"]
                        .as_object()
                        .unwrap()
                        .keys()
                        .ne(b["roster"].as_object().unwrap().keys())
            })
        {
            patch["rooms"] = new["rooms"].clone()
        } else {
            for (i, (a, b)) in before.iter().zip(after).enumerate() {
                for (id, m) in b["roster"].as_object().unwrap() {
                    if a["roster"][id] != *m {
                        edits.push(json!([i, id, m]));
                    }
                }
            }
            patch["rosterEdits"] = V::Array(edits);
        }
    }
    let mut players = serde_json::Map::new();
    if let Some(rows) = new["players"].as_object() {
        for (pid, v) in rows {
            if old["players"][pid] != *v {
                let prior = &old["players"][pid];
                if let Some(fields) = v.as_object()
                    && prior.is_object()
                {
                    let changed = fields
                        .iter()
                        .filter(|(k, f)| prior[*k] != **f)
                        .map(|(k, f)| (k.clone(), f.clone()))
                        .collect();
                    players.insert(pid.clone(), V::Object(changed));
                } else {
                    players.insert(pid.clone(), v.clone());
                }
            }
        }
    }
    if let Some(rows) = old["players"].as_object() {
        for pid in rows.keys() {
            if new["players"][pid].is_null() {
                players.insert(pid.clone(), V::Null);
            }
        }
    }
    patch["players"] = V::Object(players);
    patch
}
// One snapshot and at most one serialized patch per watched clan. A slow
// client that missed a patch receives the full current state instead.
#[derive(Default)]
struct Feed {
    signal: Option<u64>,
    checked: u64,
    seq: u64,
    snapshot: V,
    full: String,
    patch: String,
}
impl Feed {
    fn refresh(&mut self, app: &App, clan: Option<&str>, signal: u64) {
        let at = now();
        if self.signal == Some(signal) && at.saturating_sub(self.checked) < 9000 {
            return;
        }
        let data = app.db.lock().unwrap().presence(clan);
        self.signal = Some(signal);
        self.checked = at;
        if !self.snapshot.is_null() {
            let change = delta(&self.snapshot, &data);
            if change["revision"] == self.snapshot["revision"]
                && change["ids"].is_null()
                && change["rooms"].is_null()
                && change["rosterEdits"].is_null()
                && change["players"].as_object().is_some_and(|p| p.is_empty())
                && at.saturating_sub(self.snapshot["now"].as_u64().unwrap_or(0)) < 9000
            {
                return;
            }
            self.patch = change.to_string();
        }
        self.seq += 1;
        self.full = data.to_string();
        self.snapshot = data;
    }
}
/// Поток команд (SSE)
/// Первый пакет соответствует /api/presence. При delta=1 возможны частичные обновления.
#[utoipa::path(get,path="/api/events",tag="Сайт",operation_id="main_events",
params(api::StreamQuery),
responses((status=200,description="Успешный ответ",body=String,content_type="text/event-stream")))]
async fn events(State(app): State<Shared>, Query(q): Query<api::StreamQuery>) -> impl IntoResponse {
    let mut rx = app.updates.subscribe();
    let clan = q.clan;
    let feed = app.feed(clan.clone());
    let stream = Sse::new(async_stream::stream! {
        let incremental=q.delta.as_deref()==Some("1");
        let mut seen=0;
        let mut deadline=tokio::time::Instant::now();
        loop {
            let signal=*rx.borrow_and_update();
            let event={
                let mut state=feed.lock().unwrap();
                state.refresh(&app,clan.as_deref(),signal);
                if seen==state.seq {None} else {
                    let patch=incremental && seen>0 && seen+1==state.seq;
                    seen=state.seq;
                    Some(Event::default().data(if patch {&state.patch} else {&state.full}))
                }
            };
            if let Some(event)=event {
                deadline=tokio::time::Instant::now()+Duration::from_secs(10);
                yield Ok::<_,Infallible>(event);
            }
            match tokio::time::timeout_at(deadline,rx.changed()).await {
                Ok(Err(_))=>break,
                Ok(Ok(())) if incremental=>tokio::time::sleep(Duration::from_millis(60)).await,
                Err(_)=>deadline=tokio::time::Instant::now()+Duration::from_secs(1),
                _=>{}
            }
        }
    })
    .keep_alive(KeepAlive::new().interval(Duration::from_secs(12)));
    (
        [("x-accel-buffering", "no"), ("cache-control", "no-store")],
        stream,
    )
}

/// Текущие команды, выбранная техника и готовность
#[utoipa::path(get,path="/api/presence",tag="Сайт",operation_id="main_presence",
params(api::ClanQuery),
responses((status=200,description="Успешный ответ",body=api::Presence)))]
async fn presence(State(app): State<Shared>, Query(q): Query<api::ClanQuery>) -> Json<V> {
    Json(app.db.lock().unwrap().presence(q.clan.as_deref()))
}
/// Кланы и количество игроков с опубликованными ангарами
#[utoipa::path(get,path="/api/clans",tag="Сайт",operation_id="main_clans",
responses((status=200,description="Успешный ответ",body=[api::Clan])))]
async fn clans(State(app): State<Shared>) -> Json<V> {
    let db = app.db.lock().unwrap();
    let mut counts = Map::new();
    for h in db.hangars.values() {
        *counts.entry(&h.clan).or_insert(0) += 1
    }
    Json(V::Array(
        counts
            .into_iter()
            .map(|(tag, count)| json!({"tag":tag,"count":count}))
            .collect(),
    ))
}
/// Ангары игроков
/// Передайте clan или all=1. При since объедините изменения по id и удалите отсутствующих в ids.
#[utoipa::path(get,path="/api/hangars",tag="Сайт",operation_id="main_list",
params(api::PlayersQuery),
responses((status=200,description="Успешный ответ",body=api::Players),
(status=400,description="Проверьте параметры и формат данных",body=api::Error)))]
async fn list(State(app): State<Shared>, Query(q): Query<api::PlayersQuery>) -> Reply {
    let db = app.db.lock().unwrap();
    let clan = q.clan.as_ref();
    let scope = clan
        .filter(|_| q.teams.as_deref() == Some("1"))
        .map(|tag| db.scope(tag));
    if clan.is_none() && q.all.as_deref() != Some("1") {
        return Err(Code::BAD_REQUEST);
    }
    let since = q.since.filter(|v| *v <= db.revision);
    let revision = scope
        .as_ref()
        .map_or(db.revision, |(ids, _)| db.visible_revision(ids));
    let include: HashSet<&str> = q
        .include
        .as_deref()
        .unwrap_or("")
        .split(',')
        .take(80)
        .collect();
    let mut ids = Vec::new();
    let mut meta = serde_json::Map::new();
    let mut players = Vec::new();
    for (pid, h) in &db.hangars {
        if scope.as_ref().map_or_else(
            || clan.is_some_and(|c| c != &h.clan),
            |(ids, _)| !ids.contains(pid),
        ) || q.name.as_ref().is_some_and(|n| n != &h.name)
        {
            continue;
        }
        let id = public_id(pid);
        let since = since.filter(|_| !include.contains(id.as_str()));
        ids.push(id.clone());
        if since.is_some_and(|v| h.revision <= v) {
            continue;
        }
        if q.meta.as_deref() == Some("1") && since.is_some_and(|v| h.content_revision <= v) {
            meta.insert(id, json!({"at":h.at,"timing":h.timing}));
            continue;
        }
        if q.roster.as_deref() == Some("1") {
            players
                .push(json!({"id":id,"name":h.name,"clan":h.clan,"at":h.at,"tanks":[],"rooms":[]}));
            continue;
        }
        let rooms = db
            .slots
            .get(pid)
            .and_then(|s| {
                let key = s.room.as_ref()?;
                scope
                    .as_ref()
                    .is_none_or(|(_, rooms)| rooms.contains_key(key))
                    .then(|| json!({"id":key.id,"kind":key.kind,"cd":s.cd}))
            })
            .into_iter()
            .collect::<Vec<_>>();
        let tanks = if q.name.is_some() {
            &h.tanks
        } else {
            &h.summary
        };
        players.push(json!({"id":id,"name":h.name,"clan":h.clan,"at":h.at,"tanks":tanks,"rooms":rooms,"timing":h.timing,"version":h.version}))
    }
    Ok(Json(
        json!({"players":players,"meta":meta,"ids":ids,"revision":revision,"now":now()}),
    ))
}
impl Store {
    fn public_hangar(&self, id: &str) -> Result<(&String, &Hangar), Code> {
        self.hangars
            .iter()
            .find(|(k, _)| public_id(k) == id)
            .ok_or(Code::NOT_FOUND)
    }
}
fn preview_items(value: &V) -> Option<Vec<api::PreviewItem>> {
    value
        .as_array()?
        .iter()
        .take(6)
        .map(|item| {
            let name = item["name"].as_str().filter(|v| text(v, 100))?;
            let icon = item["icon"].as_str().unwrap_or("");
            if icon.len() > 70
                || !icon
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b"_-".contains(&b))
            {
                return None;
            }
            Some(api::PreviewItem {
                name: name.into(),
                icon: icon.into(),
                variant: item["variant"]
                    .as_str()
                    .filter(|v| text(v, 16))
                    .map(String::from),
            })
        })
        .collect()
}

/// Оборудование и снаряжение из ангаров для видимых вариантов состава.
/// Неизвестные пары пропускаются. Пустой список слотов отличается от отсутствующих данных.
#[utoipa::path(get,path="/api/loadouts",tag="Сайт",operation_id="main_loadouts",
params(api::LoadoutQuery),
responses((status=200,description="Комплектации из последних снимков",body=[api::LoadoutPreview]),
(status=400,description="Ожидается от 1 до 48 пар id:cd",body=api::Error)))]
async fn loadouts(
    State(app): State<Shared>,
    Query(q): Query<api::LoadoutQuery>,
) -> Result<Json<Vec<api::LoadoutPreview>>, Code> {
    let mut wanted: Map<&str, HashSet<u64>> = Map::new();
    for (n, item) in q.items.split(',').enumerate() {
        let (id, cd) = item.split_once(':').ok_or(Code::BAD_REQUEST)?;
        if n >= 48 || id.len() != 16 || !id.bytes().all(|c| c.is_ascii_hexdigit()) || !numeric(cd) {
            return Err(Code::BAD_REQUEST);
        }
        wanted
            .entry(id)
            .or_default()
            .insert(cd.parse().map_err(|_| Code::BAD_REQUEST)?);
    }
    let db = app.db.lock().unwrap();
    let mut out = Vec::new();
    for (pid, h) in &db.hangars {
        let id = public_id(pid);
        let Some(mut codes) = wanted.remove(id.as_str()) else {
            continue;
        };
        for tank in &h.tanks {
            let Some(cd) = tank["cd"].as_u64().filter(|cd| codes.remove(cd)) else {
                continue;
            };
            let data = &tank["details"]["loadout"];
            out.push(api::LoadoutPreview {
                id: id.clone(),
                cd,
                opt_devices: preview_items(&data["optDevices"]),
                consumables: preview_items(&data["consumables"]),
            });
            if codes.is_empty() {
                break;
            }
        }
        if wanted.is_empty() {
            break;
        }
    }
    Ok(Json(out))
}

/// До 12 последних синхронизаций за сутки
#[utoipa::path(get,path="/api/history/{id}",tag="Сайт",operation_id="main_history",
params(("id"=String,Path,description="Публичный id игрока")),
responses((status=200,description="Успешный ответ",body=[api::History]),
(status=404,description="Нет данных",body=api::Error),
(status=500,description="Ошибка сервера",body=api::Error),
(status=503,description="Сервис недоступен",body=api::Error)))]
async fn history(State(app): State<Shared>, Path(id): Path<String>) -> Reply {
    let db = app.db.lock().unwrap();
    let (pid, _) = db.public_hangar(&id)?;
    let conn = db.disk.as_ref().ok_or(Code::SERVICE_UNAVAILABLE)?;
    let mut stmt=conn.prepare("SELECT at,vehicles,skipped FROM sync_log WHERE player=?1 AND at>=?2 ORDER BY revision DESC LIMIT 12").map_err(|_|Code::INTERNAL_SERVER_ERROR)?;
    let rows=stmt.query_map(rusqlite::params![pid,now().saturating_sub(86400000)],|row|Ok(json!({"at":row.get::<_,u64>(0)?,"count":row.get::<_,u64>(1)?,"skipped":row.get::<_,u64>(2)?}))).map_err(|_|Code::INTERNAL_SERVER_ERROR)?;
    Ok(Json(V::Array(
        rows.collect::<Result<Vec<_>, _>>()
            .map_err(|_| Code::INTERNAL_SERVER_ERROR)?,
    )))
}
/// Комплектация машины с учётом последнего выбора
#[utoipa::path(get,path="/api/tank/{id}/{cd}",tag="Сайт",operation_id="main_detail",
params(("id"=String,Path,description="Публичный id игрока"),("cd"=u64,Path,description="Код машины")),
responses((status=200,description="Успешный ответ",body=api::Tank),
(status=400,description="Проверьте параметры и формат данных",body=api::Error),
(status=404,description="Нет данных",body=api::Error)))]
async fn detail(State(app): State<Shared>, Path((id, cd)): Path<(String, u64)>) -> Reply {
    let db = app.db.lock().unwrap();
    let (pid, h) = db.public_hangar(&id)?;
    let mut tank = h
        .tanks
        .iter()
        .find(|t| t["cd"] == cd)
        .cloned()
        .ok_or(Code::NOT_FOUND)?;
    if let Some(live) = db.slots.get(pid)
        && live.cd == cd
        && live.at >= h.at
        && !live.body.is_empty()
    {
        tank["body"] = json!(live.body);
        if live.setup.is_object() {
            if !tank["details"].is_object() {
                tank["details"] = json!({})
            }
            tank["details"]["loadout"] = live.setup.clone();
        }
    }
    Ok(Json(tank))
}
#[derive(Deserialize, utoipa::ToSchema)]
struct Upload {
    #[serde(default)]
    base: Option<u64>,
    #[serde(default)]
    removed: Vec<u64>,
    #[serde(default)]
    version: String,
    player: String,
    #[serde(default)]
    name: String,
    #[serde(default)]
    clan: String,
    #[schema(value_type=Option<Vec<api::Tank>>,required=true)]
    tanks: V,
    #[serde(default)]
    timing: V,
}
fn valid(t: &V) -> bool {
    t["cd"].as_u64().is_some_and(|n| n > 0)
        && t["level"].as_u64().is_some_and(|n| (1..=20).contains(&n))
        && t["elite"].is_boolean()
        && (t["progress"].is_null() || t["progress"].as_u64().is_some_and(|n| n <= 100))
        && t["name"]
            .as_str()
            .is_some_and(|n| text(n, 100) && !n.trim().is_empty())
        && t["type"].as_str().is_some_and(|n| text(n, 30))
        && t["body"].as_str().is_some_and(|n| text(n, 2400))
        && t["crew"].as_str().is_some_and(|s| {
            s.split_once('/')
                .is_some_and(|(a, b)| a.parse::<u8>().is_ok() && b.parse::<u8>().is_ok())
        })
        && matches!(
            t["state"].as_str(),
            Some("ready" | "crew" | "repair" | "busy" | "locked" | "unknown")
        )
}
const UPLOAD_LIMIT: usize = 24 * 1024 * 1024;

fn log_check(
    tx: &rusqlite::Transaction,
    player: &str,
    revision: u64,
    at: u64,
    count: usize,
    timing: &V,
) -> Result<(), Code> {
    tx.execute("INSERT INTO sync_log(player,revision,at,vehicles,skipped,timing) VALUES (?1,?2,?3,?4,?5,?6)",
        rusqlite::params![player,revision,at,count,timing["skipped"].as_u64().unwrap_or(0),timing.to_string()])
        .map_err(|_|Code::INTERNAL_SERVER_ERROR)?;
    tx.execute("DELETE FROM sync_log WHERE player=?1 AND (at<?2 OR revision NOT IN (SELECT revision FROM sync_log WHERE player=?1 ORDER BY revision DESC LIMIT 12))",rusqlite::params![player,at.saturating_sub(86400000)]).map_err(|_|Code::INTERNAL_SERVER_ERROR)?;
    Ok(())
}

/// Загрузить ангар или изменения
/// До 24 МиБ. Удаление доступно только с серверным ключом. Для изменений передайте base и removed. При конфликте базы отправьте полный снимок. tanks=null удаляет ангар.
#[utoipa::path(post,path="/v1/hangars",tag="Мод",operation_id="main_upload",
params(("Content-Encoding"=Option<String>,Header,description="identity или deflate (zlib)")),
security(("modToken"=[])),request_body(content=Upload,content_type="application/json"),
responses((status=200,description="Успешный ответ",body=api::Uploaded),
(status=400,description="Проверьте параметры и формат данных",body=api::Error),
(status=401,description="Требуется токен мода",body=api::Error),
(status=403,description="Операция запрещена",body=api::Error),
(status=409,description="Устаревшая версия или конфликт данных",body=api::Error),
(status=413,description="Превышен размер запроса",body=api::Error),
(status=415,description="Неподдерживаемый формат",body=api::Error),
(status=429,description="Слишком много запросов",body=api::Error),
(status=500,description="Ошибка сервера",body=api::Error),
(status=503,description="Сервис недоступен",body=api::Error)))]
async fn upload(
    State(app): State<Shared>,
    access: Access,
    headers: HeaderMap,
    bytes: axum::body::Bytes,
) -> Reply {
    let compressed = match headers.get("content-encoding") {
        None => false,
        Some(v) if v.as_bytes().eq_ignore_ascii_case(b"identity") => false,
        Some(v) if v.as_bytes().eq_ignore_ascii_case(b"deflate") => true,
        _ => return Err(Code::UNSUPPORTED_MEDIA_TYPE),
    };
    static WORKERS: tokio::sync::Semaphore = tokio::sync::Semaphore::const_new(2);
    let permit = WORKERS
        .acquire()
        .await
        .map_err(|_| Code::SERVICE_UNAVAILABLE)?;
    tokio::task::spawn_blocking(move || {
        let _permit = permit;
        if !compressed {
            return store_upload(&app, &bytes, access);
        }
        let mut raw = Vec::new();
        let mut chunk = [0u8; 32768];
        let mut decoder = flate2::Decompress::new(true);
        loop {
            let start = decoder.total_in() as usize;
            let status = decoder
                .decompress(&bytes[start..], &mut chunk, flate2::FlushDecompress::None)
                .map_err(|_| Code::BAD_REQUEST)?;
            let end = decoder.total_in() as usize;
            let size = decoder.total_out() as usize;
            if size > UPLOAD_LIMIT {
                return Err(Code::PAYLOAD_TOO_LARGE);
            }
            let added = size - raw.len();
            raw.extend_from_slice(&chunk[..added]);
            if status == flate2::Status::StreamEnd {
                if end != bytes.len() {
                    return Err(Code::BAD_REQUEST);
                }
                break;
            }
            if start == end && added == 0 {
                return Err(Code::BAD_REQUEST);
            }
        }
        store_upload(&app, &raw, access)
    })
    .await
    .map_err(|_| Code::INTERNAL_SERVER_ERROR)?
}

fn store_upload(app: &Shared, bytes: &[u8], access: Access) -> Reply {
    let Upload {
        base,
        removed,
        version,
        player,
        name,
        clan,
        tanks,
        timing,
    } = serde_json::from_slice(bytes).map_err(|_| Code::BAD_REQUEST)?;
    if !numeric(&player) || !text(&version, 20) {
        return Err(Code::BAD_REQUEST);
    }
    if tanks.is_null() {
        if matches!(access, Access::Installer) {
            return Err(Code::FORBIDDEN);
        }
        if base.is_some() {
            return Err(Code::BAD_REQUEST);
        }
        let mut db = app.db.lock().unwrap();
        if let Some(conn) = &db.disk {
            conn.execute("DELETE FROM sync_log WHERE player=?1", [&player])
                .map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
            conn.execute("DELETE FROM hangars WHERE player=?1", [&player])
                .map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        }
        db.hangars.remove(&player);
        db.slots.remove(&player);
        db.merged = db.reports(None);
        db.revision += 1;
        app.signal();
        return Ok(Json(json!({})));
    }
    let V::Array(mut tanks) = tanks else {
        return Err(Code::BAD_REQUEST);
    };
    let timing = json!({"start":timing["start"].as_u64(),"finish":timing["finish"].as_u64(),"skipped":timing["skipped"].as_u64()});
    if let Some(expected) = base.filter(|_| tanks.is_empty() && removed.is_empty()) {
        let mut db = app.db.lock().unwrap();
        let previous = db
            .hangars
            .get(&player)
            .filter(|h| h.revision == expected)
            .ok_or(Code::CONFLICT)?;
        if previous.name == name && previous.clan == clan && previous.version == version {
            // The snapshot is immutable for this check. Only append its timestamp and timing.
            let count = previous.tanks.len();
            let revision = db.revision + 1;
            let at = now();
            if let Some(conn) = &db.disk {
                let tx = conn
                    .unchecked_transaction()
                    .map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
                log_check(&tx, &player, revision, at, count, &timing)?;
                tx.commit().map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
            }
            let h = db.hangars.get_mut(&player).unwrap();
            h.at = at;
            h.timing = timing;
            h.revision = revision;
            db.revision = revision;
            app.signal();
            return Ok(Json(json!({"count":count,"base":revision})));
        }
    }
    if let Some(expected) = base {
        let db = app.db.lock().unwrap();
        let old = db
            .hangars
            .get(&player)
            .filter(|h| h.revision == expected)
            .ok_or(Code::CONFLICT)?;
        let mut replaced: HashSet<u64> = removed.into_iter().collect();
        replaced.extend(tanks.iter().filter_map(|t| t["cd"].as_u64()));
        tanks.extend(
            old.tanks
                .iter()
                .filter(|t| !replaced.contains(&t["cd"].as_u64().unwrap()))
                .cloned(),
        );
    }
    if base.is_some() {
        tanks.sort_by_key(|t| t["cd"].as_u64());
    }
    if !text(&name, 64) || name.trim().is_empty() || !text(&clan, 32) || tanks.len() > 2000 {
        return Err(Code::BAD_REQUEST);
    }
    let mut seen = HashSet::new();
    let mut summary = Vec::new();
    for t in &mut tanks {
        if !valid(t) || !seen.insert(t["cd"].as_u64().unwrap()) {
            return Err(Code::BAD_REQUEST);
        }
        let code = t["art"].as_str().unwrap_or("");
        if code.len() > 100
            || !code
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c))
        {
            t["art"] = json!("")
        }
        t.as_object_mut().unwrap().retain(|k, _| {
            matches!(
                k.as_str(),
                "cd" | "name"
                    | "level"
                    | "type"
                    | "crew"
                    | "art"
                    | "progress"
                    | "elite"
                    | "state"
                    | "body"
                    | "details"
                    | "schema"
            )
        });
        summary.push(V::Object(
            t.as_object()
                .unwrap()
                .iter()
                .filter(|(k, _)| k.as_str() != "body" && k.as_str() != "details")
                .map(|(k, v)| (k.clone(), v.clone()))
                .collect(),
        ));
    }
    let count = tanks.len();

    let mut db = app.db.lock().unwrap();
    if db.hangars.len() >= 500 && !db.hangars.contains_key(&player) {
        return Err(Code::TOO_MANY_REQUESTS);
    }
    if base.is_some_and(|r| !db.hangars.get(&player).is_some_and(|h| h.revision == r)) {
        return Err(Code::CONFLICT);
    }
    let revision = db.revision + 1;
    let h = Hangar {
        version,
        revision,
        name,
        clan,
        at: now(),
        tanks,
        summary,
        content_revision: revision,
        timing,
    };
    if let Some(conn) = &db.disk {
        let data = serde_json::to_vec(&h).map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        if data.len() > 32 * 1024 * 1024 {
            return Err(Code::PAYLOAD_TOO_LARGE);
        }
        let tx = conn
            .unchecked_transaction()
            .map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        log_check(&tx, &player, revision, h.at, count, &h.timing)?;
        tx.execute(
            "INSERT OR REPLACE INTO hangars(player,at,data) VALUES (?1,?2,?3)",
            rusqlite::params![player, h.at, data],
        )
        .map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
        tx.commit().map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
    }
    db.revision = revision;
    if db.hangars.insert(player.clone(), h).is_none() {
        db.refresh_membership(&player, None);
    }
    app.signal();
    Ok(Json(json!({"count":count,"base":revision})))
}

#[derive(Deserialize, utoipa::ToSchema)]
struct Change {
    #[serde(default)]
    visit: u64,
    #[serde(default)]
    battle: bool,
    room: RoomInput,
    player: String,
    #[schema(value_type=Option<api::Card>,required=true)]
    card: V,
    #[serde(default)]
    seq: u64,
}
#[derive(Deserialize, utoipa::ToSchema)]
struct PlayerRequest {
    room: RoomKey,
    player: String,
}

#[derive(Deserialize, utoipa::ToSchema)]
struct TankRequest {
    room: RoomKey,
    player: String,
    cd: u64,
}

// Only a matching live slot can supply readiness. A garage snapshot is explicitly
// marked and never establishes which vehicle a player has selected.
fn lookup_card(app: &Shared, room: RoomKey, player: String, requested: Option<u64>) -> Reply {
    if !numeric(&player) || requested == Some(0) {
        return Err(Code::BAD_REQUEST);
    }
    let key = RoomInput::Key(room).into_key()?;
    let db = app.db.lock().unwrap();
    let at = now();
    if let Some(slot) = db.slots.get(&player)
        && slot.room == key
        && at.saturating_sub(slot.at) < 25000
        && slot.cd != 0
        && requested.is_none_or(|cd| cd == slot.cd)
        && (slot.setup.is_object() || slot.body.contains('\n'))
    {
        return Ok(Json(
            json!({"cd":slot.cd,"body":slot.body,"ready":slot.ready,
            "setup":slot.setup,"excluded":slot.excluded,"age":at.saturating_sub(slot.at)}),
        ));
    }
    if let Some(cd) = requested
        && let Some(h) = db.hangars.get(&player)
        && at.saturating_sub(h.at) < 86400000
        && let Some(tank) = h.tanks.iter().find(|t| t["cd"] == cd)
    {
        let loadout = &tank["details"]["loadout"];
        let mut gear = json!({});
        for group in ["optDevices", "shells", "consumables", "battleBoosters"] {
            if let Some(items) = loadout[group].as_array()
                && let Ok(slots) = compact_items(group, &items[..items.len().min(6)])
            {
                gear[group] = slots;
            }
        }
        return Ok(Json(json!({"cd":cd,"body":tank["body"],"setup":gear,
            "snapshot":true,"age":at.saturating_sub(h.at)})));
    }
    Ok(Json(V::Null))
}

/// Краткий список машин игрока для панели Scaleform. Учитывает его ограничения в этой команде.
#[utoipa::path(post,path="/v1/vehicles",tag="Мод",operation_id="mod_vehicles",
security(("modToken"=[])),request_body=PlayerRequest,
responses((status=200,description="Список машин без комплектаций или null, если игрок не передал ангар",body=Object),
(status=400,description="Некорректный игрок или команда"),(status=401,description="Требуется токен мода")))]
async fn mod_vehicles(
    State(app): State<Shared>,
    _access: Access,
    Json(q): Json<PlayerRequest>,
) -> Reply {
    if !numeric(&q.player) {
        return Err(Code::BAD_REQUEST);
    }
    let room = RoomInput::Key(q.room).into_key()?;
    let db = app.db.lock().unwrap();
    let at = now();
    let Some(h) = db.hangars.get(&q.player) else {
        return Ok(Json(V::Null));
    };
    let rules = db
        .slots
        .get(&q.player)
        .filter(|s| s.room == room && at.saturating_sub(s.at) < 25000)
        .and_then(|s| s.rules.as_ref());
    let mut tanks = Vec::new();
    for t in &h.summary {
        let Some(cd) = t["cd"].as_u64() else { continue };
        if let Some(r) = rules {
            let lvl = t["level"].as_u64().unwrap_or(0) as u8;
            if (!r.levels.is_empty() && !r.levels.contains(&lvl))
                || (!r.slot.is_empty() && !r.slot.contains(&(cd as u32)))
                || r.blocked.contains(&(cd as u32))
            {
                continue;
            }
        }
        tanks.push(json!({"cd":cd,"name":t["name"],"level":t["level"],"type":t["type"],"state":t["state"],"art":t["art"]}));
    }
    Ok(Json(
        json!({"tanks":tanks,"age":at.saturating_sub(h.at),"restricted":rules.is_some()}),
    ))
}

/// Текущая карточка одного участника в указанной команде.
#[utoipa::path(post,path="/v1/player",tag="Мод",operation_id="mod_player",
security(("modToken"=[])),request_body=PlayerRequest,
responses((status=200,description="Текущая машина или null, если выбор неизвестен",body=Object),
(status=400,description="Некорректный игрок или команда"),(status=401,description="Требуется токен мода")))]
async fn mod_player(
    State(app): State<Shared>,
    _access: Access,
    Json(q): Json<PlayerRequest>,
) -> Reply {
    lookup_card(&app, q.room, q.player, None)
}

/// Комплектация конкретной машины. Снимок ангара помечен snapshot=true.
#[utoipa::path(post,path="/v1/tank",tag="Мод",operation_id="mod_tank",
security(("modToken"=[])),request_body=TankRequest,
responses((status=200,description="Комплектация или null, возраст age в мс",body=Object),
(status=400,description="Некорректный игрок, команда или машина"),(status=401,description="Требуется токен мода")))]
async fn mod_tank(State(app): State<Shared>, _access: Access, Json(q): Json<TankRequest>) -> Reply {
    lookup_card(&app, q.room, q.player, Some(q.cd))
}

/// room — объект с kind и строковым id или значение hangar. До 64 КиБ. seq возрастает. card=null означает выход. Для начала боя передайте battle, visit и seq. Ответ содержит карточки по номерам аккаунтов и при необходимости _needHangar или closed.
#[utoipa::path(post,path="/v1/sync",tag="Мод",operation_id="main_sync",
security(("modToken"=[])),request_body(content=Change,content_type="application/json"),
responses((status=200,description="Успешный ответ",body=Object),
(status=400,description="Проверьте параметры и формат данных",body=api::Error),
(status=401,description="Требуется токен мода",body=api::Error),
(status=403,description="Запись отключена",body=api::Error),
(status=409,description="Устаревшая версия или конфликт данных",body=api::Error),
(status=413,description="Превышен размер запроса",body=api::Error),
(status=429,description="Слишком много запросов",body=api::Error)))]
async fn sync(State(app): State<Shared>, _access: Access, bytes: axum::body::Bytes) -> Reply {
    let Change {
        visit,
        battle,
        room,
        player,
        card,
        seq,
    } = serde_json::from_slice(&bytes).map_err(|_| Code::BAD_REQUEST)?;
    let room = room.into_key()?;
    if !numeric(&player) {
        return Err(Code::BAD_REQUEST);
    }
    let mut db = app.db.lock().unwrap();
    let at = now();
    if seq != 0 && db.versions.get(&player).is_some_and(|(v, _)| seq <= *v) {
        return Err(Code::CONFLICT);
    }
    if battle {
        let key = room.as_ref().ok_or(Code::BAD_REQUEST)?;
        if !card.is_null() || visit == 0 || seq == 0 {
            return Err(Code::BAD_REQUEST);
        }
        let closed = db.finish_room(key, &player, visit, at);
        if closed {
            db.versions.insert(player, (seq, at));
            app.signal();
        }
        return Ok(Json(json!({"closed":closed})));
    }
    if let Some(key) = &room
        && db
            .finished
            .get(key)
            .is_some_and(|r| r.blocks(&player, visit, at))
    {
        // A delayed heartbeat or leave cannot recreate or remove a later room.
        return Ok(Json(json!({})));
    }
    let old_room = db.slots.get(&player).and_then(|s| s.room.clone());
    let changed = if card.is_null() {
        if db
            .slots
            .get(&player)
            .is_some_and(|v| v.room == room && (visit == 0 || v.visit == visit))
        {
            db.slots.remove(&player);
            true
        } else {
            false
        }
    } else {
        let cd = card["cd"]
            .as_u64()
            .filter(|v| *v > 0 || room.is_some())
            .ok_or(Code::BAD_REQUEST)?;
        let body = card["body"]
            .as_str()
            .filter(|v| text(v, 2400) && !v.is_empty())
            .ok_or(Code::BAD_REQUEST)?;
        if db.slots.len() >= 2000 && !db.slots.contains_key(&player) {
            return Err(Code::TOO_MANY_REQUESTS);
        }
        if room.is_some()
            && db
                .slots
                .iter()
                .filter(|(k, s)| *k != &player && s.room == room)
                .count()
                >= 64
        {
            return Err(Code::TOO_MANY_REQUESTS);
        }
        let ready = if room.is_some() {
            card["ready"].as_bool()
        } else {
            None
        };
        let rules = room.as_ref().and_then(|_| RoomRules::read(&card["rules"]));
        let mut entry = Live {
            visit,
            unselected: cd == 0 && card["unselected"] == true,
            candidate: card["candidate"].as_u64().filter(|v| {
                *v > 0
                    && cd == 0
                    && room
                        .as_ref()
                        .is_some_and(|k| matches!(k.kind.as_str(), "comp7" | "squad"))
            }),
            excluded: rules.is_some() && cd != 0 && card["excluded"] == true,
            rules,
            observed: Map::new(),
            room: room.clone(),
            cd,
            body: body.to_string(),
            at,
            ready,
            setup: setup(&card)?,
            roster: roster(&card, &player)?,
        };
        db.order += 1;
        let previous = db.slots.get(&player).filter(|old| old.room == entry.room);
        for row in &entry.roster {
            let mut stamp = (db.order, db.order);
            if let Some(old) = previous
                && let Some(m) = old.roster.iter().find(|m| m.player == row.player)
            {
                let last = old.observed[&row.player];
                if m.cd == row.cd && m.unselected == row.unselected {
                    stamp.0 = last.0
                }
                if m.ready == row.ready {
                    stamp.1 = last.1
                }
            }
            entry.observed.insert(row.player.clone(), stamp);
        }
        let changed = db.slots.get_mut(&player).is_none_or(|old| {
            old.at = at;
            *old != entry
        });
        db.slots.insert(player.clone(), entry);
        changed
    };
    if changed {
        if old_room != room || card.is_null() {
            db.refresh_membership(&player, old_room)
        } else if let Some(key) = &room {
            db.rebuild(key)
        }
    }
    let missing = card["checkHangar"] == true && !db.hangars.contains_key(&player);
    if seq != 0 {
        db.versions.insert(player, (seq, at));
    }
    if changed {
        app.signal()
    }
    let mut out = serde_json::Map::new();
    if missing {
        out.insert("_needHangar".into(), json!(true));
    }
    if room.is_some() && !card.is_null() {
        for (pid, s) in &db.slots {
            if s.room == room {
                out.insert(
                    pid.clone(),
                    json!({"cd":s.cd,"body":s.body,"ready":s.ready,"setup":s.setup,"excluded":s.excluded,"age":at.saturating_sub(s.at)}),
                );
            }
        }
    }
    // Send inferred model IDs only for peers already in this client's roster.
    // Never attach an old setup or body to a different vehicle.
    if let Some(key) = &room
        && matches!(key.kind.as_str(), "comp7" | "squad")
        && !card.is_null()
        && let Some(local) = card["roster"].as_array()
        && let Some(rows) = db.merged.get(key)
    {
        for member in local {
            let Some(pid) = member["player"].as_str() else {
                continue;
            };
            if out.get(pid).and_then(|v| v["cd"].as_u64()).unwrap_or(0) > 0 {
                continue;
            }
            let Some(row) = rows.get(pid) else { continue };
            let Some(cd) = row.cd.filter(|v| *v > 0) else {
                continue;
            };
            let observed = db
                .slots
                .values()
                .filter(|s| {
                    s.room == room && s.roster.iter().any(|m| m.player == pid && m.cd == Some(cd))
                })
                .map(|s| s.at)
                .max()
                .unwrap_or(at);
            out.insert(pid.into(),json!({"cd":cd,"body":"Комплектация не передана","ready":row.ready,"age":at.saturating_sub(observed)}));
        }
    }
    Ok(Json(V::Object(out)))
}
fn main() {
    let port = std::env::var("CLAN_PORT")
        .unwrap_or_else(|_| "8787".into())
        .parse::<u16>()
        .expect("Invalid CLAN_PORT");
    if std::env::args().nth(1).as_deref() == Some("--healthcheck") {
        use std::io::{BufRead, BufReader, Write};
        let timeout = Duration::from_secs(2);
        let mut connection =
            std::net::TcpStream::connect_timeout(&([127, 0, 0, 1], port).into(), timeout)
                .expect("Server not listening");
        connection.set_read_timeout(Some(timeout)).unwrap();
        connection
            .write_all(b"GET /healthz HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
            .unwrap();
        let mut status = String::new();
        BufReader::new(connection).read_line(&mut status).unwrap();
        assert!(status.starts_with("HTTP/1.1 200 "));
        return;
    }
    serve(port);
}

/// Проверить доступность сервера
#[utoipa::path(get,path="/healthz",tag="Сервис",operation_id="main_health",
responses((status=200,description="Успешный ответ",body=String,content_type="text/plain")))]
async fn health_check() -> &'static str {
    "ok"
}
#[tokio::main]
async fn serve(port: u16) {
    let key = std::env::var("CLAN_KEY")
        .ok()
        .filter(|v| !v.is_empty())
        .unwrap_or_else(|| {
            let path = match std::env::var("CLAN_CONFIG") {
                Ok(path) => path,
                Err(_) if cfg!(windows) => "C:/Games/Tanki/mods/configs/clan_cards.json".into(),
                Err(_) => return String::new(),
            };
            let config = std::fs::read_to_string(path).unwrap_or_default();
            let data = serde_json::from_str::<V>(config.trim_start_matches('\u{feff}'))
                .unwrap_or_default();
            if data["url"] == "http://127.0.0.1:8787/v1/sync" {
                data["key"].as_str().unwrap_or("").to_string()
            } else {
                String::new()
            }
        });
    assert!(
        key.is_empty()
            || ((32..=100).contains(&key.len())
                && key
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c)))
    );
    let path = std::env::var("CLAN_DB").unwrap_or_else(|_| {
        if std::env::var("CLAN_PORT").as_deref() == Ok("0") {
            return ":memory:".to_owned();
        }
        let dir = std::path::PathBuf::from(
            std::env::var_os("LOCALAPPDATA").unwrap_or_else(|| ".".into()),
        )
        .join("ClanCards");
        std::fs::create_dir_all(&dir).expect("Cannot create ClanCards directory");
        dir.join("hangars.sqlite3").to_string_lossy().into_owned()
    });
    let app = Arc::new(App {
        installer: installer::Installer::load(&key),
        key,
        db: Mutex::new(Store::open(&path).expect("Cannot open Clan Tanks Manager SQLite database")),
        updates: watch::channel(0).0,
        feeds: Mutex::default(),
        art: art::catalog(),
    });
    let cleanup = app.clone();
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(Duration::from_secs(3600)).await;
            if let Some(conn) = cleanup.db.lock().unwrap().disk.as_ref() {
                if let Err(error) = progress::expire(conn, now()) {
                    eprintln!("Event cleanup failed: {error}")
                }
            }
        }
    });
    let cleaner = app.clone();
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(Duration::from_secs(1)).await;
            if cleaner.db.lock().unwrap().prune(now()) {
                cleaner.signal()
            }
        }
    });
    // Compress public JSON and static files only. Keep the stream, installer
    // configuration, mod downloads and game uploads outside this middleware.
    let gzip = CompressionLayer::new().quality(CompressionLevel::Fastest);
    let public = OpenApiRouter::<Shared>::default()
        .routes(routes!(clans))
        .routes(routes!(progress::list))
        .routes(routes!(list))
        .routes(routes!(presence))
        .routes(routes!(history))
        .routes(routes!(detail))
        .routes(routes!(loadouts))
        .layer(gzip.clone());
    let (routes, spec) = OpenApiRouter::<Shared>::new()
        .merge(public)
        .routes(routes!(health_check))
        .routes(routes!(installer::info))
        .routes(routes!(installer::file))
        .routes(routes!(installer::config))
        .routes(routes!(events))
        .routes(routes!(art::image))
        .merge(
            OpenApiRouter::default()
                .routes(routes!(progress::upload))
                .layer(DefaultBodyLimit::max(32768)),
        )
        .merge(
            OpenApiRouter::default()
                .routes(routes!(sync))
                .routes(routes!(mod_player))
                .routes(routes!(mod_vehicles))
                .routes(routes!(mod_tank))
                .layer(DefaultBodyLimit::max(65536)),
        )
        .merge(
            OpenApiRouter::default()
                .routes(routes!(upload))
                .layer(DefaultBodyLimit::max(UPLOAD_LIMIT)),
        )
        .split_for_parts();
    let mut routes = routes
        .layer(axum::middleware::from_fn(api::errors))
        .merge(api::docs(spec).layer(gzip.clone()))
        .merge(
            Router::new()
                .fallback_service(ServeDir::new("web"))
                .layer(gzip),
        );
    if std::env::var("CLAN_DEMO").as_deref() == Ok("1") {
        routes = routes.route_service("/demo", ServeFile::new("web/index.html"));
    }
    let web = routes.with_state(app);
    let bind = std::env::var("CLAN_BIND")
        .unwrap_or_else(|_| "127.0.0.1".into())
        .parse::<std::net::IpAddr>()
        .expect("Invalid CLAN_BIND");
    let listener = tokio::net::TcpListener::bind((bind, port))
        .await
        .expect("Cannot bind server port");
    println!(
        "Clan Tanks Manager http://{}/",
        listener.local_addr().unwrap()
    );
    axum::serve(listener, web).await.unwrap()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reset_only_outdated_ctm_tables() {
        let mut db = rusqlite::Connection::open_in_memory().unwrap();
        db.execute_batch("CREATE TABLE hangars(player TEXT PRIMARY KEY, at INTEGER, data BLOB);
        INSERT INTO hangars VALUES('1',0,x'01');
        CREATE TABLE sync_log(player TEXT, revision INTEGER, at INTEGER, vehicles INTEGER, skipped INTEGER);
        CREATE TABLE other(value INTEGER); INSERT INTO other VALUES(42);").unwrap();
        Store::init_schema(&mut db).unwrap();
        assert_eq!(
            db.query_row("SELECT count(*) FROM hangars", [], |row| row
                .get::<_, i64>(0))
                .unwrap(),
            0
        );
        assert_eq!(
            db.query_row("SELECT value FROM other", [], |row| row.get::<_, i64>(0))
                .unwrap(),
            42
        );
        db.execute_batch("INSERT INTO hangars VALUES('2',0,x'02'); PRAGMA user_version=0;")
            .unwrap();
        Store::init_schema(&mut db).unwrap();
        db.execute_batch("PRAGMA user_version=9").unwrap();
        assert!(Store::init_schema(&mut db).is_err());
        assert_eq!(
            db.query_row("SELECT count(*) FROM hangars", [], |row| row
                .get::<_, i64>(0))
                .unwrap(),
            1
        );
    }
    #[test]
    fn expiration() {
        let mut db = Store::default();
        db.slots.insert(
            "1".into(),
            Live {
                visit: 0,
                candidate: None,
                unselected: false,
                rules: None,
                excluded: false,
                observed: Map::new(),
                room: Some(RoomKey {
                    kind: "train".into(),
                    id: "1".into(),
                }),
                ready: None,
                setup: V::Null,
                roster: vec![],
                cd: 3,
                body: "test".into(),
                at: 500,
            },
        );
        assert!(!db.prune(25499));
        assert!(db.prune(25500));
        assert!(db.slots.is_empty());
    }
}

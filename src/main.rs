mod api;
use utoipa_axum::{router::OpenApiRouter, routes};
mod art;
mod installer;
mod live;
mod progress;
use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, Path, Query, State},
    http::{HeaderMap, StatusCode as Code, header},
    response::{
        IntoResponse,
        sse::{Event, KeepAlive, Sse},
    },
};
use live::Channel;
use serde::{Deserialize, Serialize};

use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap as Map, HashSet},
    convert::Infallible,
    sync::{Arc, Mutex, Weak},
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tokio::sync::watch;
use tower_http::compression::{CompressionLayer, CompressionLevel};
use tower_http::services::ServeDir;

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
    tanks: Vec<api::Tank>,
    #[serde(skip)]
    content_revision: u64,
    #[serde(skip)]
    progress_changed: u64,
    timing: api::Timing,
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

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, utoipa::ToSchema)]
struct Member {
    unselected: Option<bool>,
    commander: Option<bool>,
    group: Option<String>,
    slot: Option<u8>,
    name: String,
    cd: Option<u64>,
    ready: Option<bool>,
    vehicle: Option<String>,
    art: Option<String>,
    level: Option<u8>,
    #[serde(rename = "type")]
    class: Option<String>,
}

#[derive(Clone, Debug, Deserialize, PartialEq, utoipa::ToSchema)]
struct MemberReport {
    player: String,
    #[serde(flatten)]
    member: Member,
    #[serde(skip)]
    observed: Observed,
}

#[derive(Clone, Copy, PartialEq, Debug, Default)]
struct Observed {
    selection: u64,
    ready: u64,
    assignment: u64,
}

type Claim<'a> = (&'a str, &'a Member, Observed);

// A position only makes sense relative to the other rows in the same snapshot.
// Prefer the most complete ordering, then the last actual assignment change.
// Partial reports can fill gaps but must never displace a higher-ranked row.
fn room_assignments<'a>(members: &Map<String, Vec<Claim<'a>>>) -> Map<&'a str, (usize, u64)> {
    let mut ranks = Map::new();
    for &(src, row, stamp) in members.values().flatten() {
        if row.slot.is_some() || row.group.is_some() {
            let rank = ranks.entry(src).or_insert((0, 0));
            rank.0 += 1;
            rank.1 = rank.1.max(stamp.assignment);
        }
    }
    ranks
}

fn roster(card: &api::Card, owner: &str) -> Result<Vec<MemberReport>, Code> {
    let Some(rows) = card.roster.as_ref() else {
        return Ok(vec![]);
    };
    let mut ids = HashSet::new();
    if rows.len() > 64
        || !rows.iter().any(|r| r.player == owner)
        || rows.iter().any(
            |MemberReport {
                 player, member: r, ..
             }| {
                !numeric(player)
                    || r.slot.is_some_and(|slot| slot >= 64)
                    || !ids.insert(player)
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
            },
        )
    {
        return Err(Code::BAD_REQUEST);
    }
    Ok(rows.clone())
}

fn compact_items(equipment: bool, mut items: Vec<api::Slot>) -> Result<Vec<api::Slot>, Code> {
    if items.len() > 6 {
        return Err(Code::BAD_REQUEST);
    }
    for item in &mut items {
        if !text(&item.name, 100)
            || item.icon.len() > 70
            || !item
                .icon
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"_-".contains(&b))
        {
            return Err(Code::BAD_REQUEST);
        }
        if !equipment
            || !matches!(
                item.variant.as_deref(),
                Some("bond" | "trophy" | "trophyUp" | "exp1" | "exp2" | "exp3")
            )
        {
            item.variant = None;
        }
    }
    Ok(items)
}
fn setup(groups: Option<api::Setup>) -> Result<Option<api::Setup>, Code> {
    let Some(g) = groups else { return Ok(None) };
    Ok(Some(api::Setup {
        opt_devices: g.opt_devices.map(|v| compact_items(true, v)).transpose()?,
        shells: g.shells.map(|v| compact_items(false, v)).transpose()?,
        consumables: g.consumables.map(|v| compact_items(false, v)).transpose()?,
        battle_boosters: g
            .battle_boosters
            .map(|v| compact_items(false, v))
            .transpose()?,
    }))
}
#[derive(Deserialize, Serialize, PartialEq, Hash, Clone, utoipa::ToSchema)]
struct RoomRules {
    levels: Vec<u8>,
    slot: Vec<u32>,
    blocked: Vec<u32>,
}
impl RoomRules {
    fn validated(r: Self) -> Option<Self> {
        (r.levels.len() <= 20
            && r.levels.iter().all(|l| (1..=20).contains(l))
            && r.slot.len() <= 2000
            && r.blocked.len() <= 2000
            && !r.slot.contains(&0)
            && !r.blocked.contains(&0))
        .then_some(r)
    }
}
// A heartbeat or a change to one field must not promote stale values in others.
#[derive(Clone, Default, PartialEq)]
struct Observation<T> {
    value: Option<T>,
    order: u64,
}
impl<T: PartialEq> Observation<T> {
    fn update(&mut self, value: Option<T>, order: u64) {
        if value.is_some() && self.value != value {
            self.value = value;
            self.order = order;
        }
    }
}

#[derive(Clone, Default, PartialEq)]
struct RoomInfo {
    version: Option<u64>,
    title: Observation<String>,
    map: Observation<String>,
    side: Observation<String>,
    opponent: Observation<String>,
    start_time: Observation<u64>,
    level: Observation<u8>,
}
impl RoomInfo {
    fn update(&mut self, d: api::Description, order: u64, version: Option<u64>) {
        self.version = version;
        if version.is_some() {
            if d.title.is_none() {
                self.title = Default::default()
            }
            if d.map.is_none() {
                self.map = Default::default()
            }
            if d.opponent.is_none() {
                self.opponent = Default::default()
            }
            if d.side.is_none() {
                self.side = Default::default()
            }
            if d.start_time.is_none() {
                self.start_time = Default::default()
            }
            if d.level.is_none() {
                self.level = Default::default()
            }
        }
        let valid = |s: &String| !s.trim().is_empty() && text(s, 64) && !s.contains('\n');
        self.title.update(d.title.filter(valid), order);
        self.map.update(d.map.filter(valid), order);
        self.side.update(
            d.side
                .filter(|s| matches!(s.as_str(), "attack" | "defence")),
            order,
        );
        self.opponent
            .update(d.opponent.filter(|s| valid(s) && s.len() <= 24), order);
        self.start_time.update(
            d.start_time
                .filter(|t| (1_000_000_000..4_102_444_800).contains(t)),
            order,
        );
        self.level
            .update(d.level.filter(|l| (1..=20).contains(l)), order);
    }

    fn merge(rows: Vec<&Self>) -> Option<api::Description> {
        macro_rules! latest {
            ($field:ident) => {
                rows.iter()
                    .max_by_key(|r| r.$field.order)?
                    .$field
                    .value
                    .clone()
            };
        }
        let d = api::Description {
            title: latest!(title),
            map: latest!(map),
            side: latest!(side),
            opponent: latest!(opponent),
            start_time: latest!(start_time),
            level: latest!(level),
        };
        (d != api::Description::default()).then_some(d)
    }
}

#[derive(PartialEq)]
struct Live {
    info: Option<std::sync::Arc<RoomInfo>>,
    visit: u64,
    unselected: bool,
    candidate: Option<u64>,
    rules: Option<RoomRules>,
    excluded: bool,
    room: Option<RoomKey>,
    cd: u64,
    body: String,
    crew: Option<Vec<api::CrewMember>>,
    ready: Option<bool>,
    roster: Vec<MemberReport>,
    setup: Option<api::Setup>,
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
    rules: progress::Catalog,
    event_clock: u64,
    event_changes: Map<String, u64>,
    finished: Map<RoomKey, FinishedRoom>,
    disk: Option<rusqlite::Connection>,
    hangars: Map<String, Hangar>,
    // Each player owns exactly one live slot. Leaving an old room cannot clear a new one.
    slots: Map<String, Live>,
    merged: Map<RoomKey, Map<String, Member>>,
    descriptions: Map<RoomKey, api::Description>,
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
        const SCHEMA: i64 = 3;
        conn.execute_batch("PRAGMA secure_delete=ON")?;
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let version: i64 = tx.pragma_query_value(None, "user_version", |row| row.get(0))?;
        const CTM: i64 = 0x43544D; // SQLite application_id
        let owner: i64 = tx.pragma_query_value(None, "application_id", |r| r.get(0))?;
        let populated: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%')",
            [],
            |row| row.get(0),
        )?;
        if owner != 0 && owner != CTM {
            return Err(rusqlite::Error::InvalidQuery);
        }
        if populated {
            let columns = |table: &str| -> rusqlite::Result<String> {
                tx.query_row("SELECT COALESCE(group_concat(name,',' ORDER BY cid),'') FROM pragma_table_info(?1)", [table], |r|r.get(0))
            };
            let hangars = columns("hangars")?;
            let log = columns("sync_log")?;
            // Unmarked CTM databases must have both recognizable core tables.
            if owner == 0
                && (hangars != "player,at,data" || !log.starts_with("player,revision,at,"))
            {
                return Err(rusqlite::Error::InvalidQuery);
            }
            if version != SCHEMA
                || hangars != "player,at,data"
                || log != "player,revision,at,vehicles,skipped,timing"
                || columns("event_progress")?
                    != "clan,event,player,season,stage,starts,ends,at,captured,revision,data,payload"
                || columns("event_config")? != "id,rules"
            {
                eprintln!(
                    "Resetting incompatible CTM database (schema {version}, expected {SCHEMA})"
                );
                tx.execute_batch(
                    "DROP TRIGGER IF EXISTS remove_snapshot;
                     DROP TABLE IF EXISTS event_snapshots;
                     DROP TABLE IF EXISTS event_progress;
                     DROP TABLE IF EXISTS event_config;
                     DROP TABLE IF EXISTS sync_log;
                     DROP TABLE IF EXISTS hangars;",
                )?;
            }
        }
        tx.execute_batch("CREATE TABLE IF NOT EXISTS hangars(player TEXT PRIMARY KEY, at INTEGER NOT NULL, data BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS sync_log(player TEXT, revision INTEGER, at INTEGER, vehicles INTEGER, skipped INTEGER, timing TEXT, PRIMARY KEY(player,revision));")?;
        progress::init(&tx)?;
        tx.pragma_update(None, "application_id", CTM)?;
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
                for t in &mut h.tanks {
                    t.sort_skills();
                }
                h.content_revision = h.revision;
                h.progress_changed = now();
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
        store.event_clock = conn
            .query_row(
                "SELECT COALESCE(MAX(revision),0) FROM event_progress",
                [],
                |row| row.get::<_, u64>(0),
            )?
            .max(now());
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
        self.descriptions.remove(key);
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
            self.rebuild_all();
        }
        if count != self.hangars.len() {
            if let Some(conn) = &self.disk
                && let Err(e) = expire_disk(conn, at.saturating_sub(86400000))
            {
                eprintln!("SQLite expiry: {e}");
            }
            self.revision += 1;
            return true;
        }
        old != self.slots.len()
    }
    // Each observer owns a separate snapshot. Only compare claims about the same
    // participant in the same room. Repeated heartbeats do not win conflicts.
    fn reports(&self, only: Option<&RoomKey>) -> Map<RoomKey, Map<String, Member>> {
        let mut claims: Map<RoomKey, Map<String, Vec<Claim<'_>>>> = Map::new();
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
                    .push((src, &row.member, row.observed));
            }
        }
        let mut reports = Map::new();
        for (key, members) in claims {
            let mut rows = Map::new();
            let ranks = room_assignments(&members);
            let mut positions = Vec::new();
            for (pid, mut observations) in members {
                observations.sort_by_key(|(src, _, stamp)| (*src == pid, stamp.selection, *src));
                let own = self
                    .slots
                    .get(&pid)
                    .filter(|s| s.room.as_ref() == Some(&key));
                let mut row = observations.last().unwrap().1.clone();
                row.commander = observations.iter().rev().find_map(|(_, m, _)| m.commander);
                row.slot = None;
                row.group = None;
                if let Some(&(src, assignment, _)) = observations
                    .iter()
                    .filter(|(_, m, _)| m.group.is_some() || m.slot.is_some())
                    .max_by_key(|(src, _, _)| (ranks[src], *src))
                {
                    row.group = assignment.group.clone();
                    if let Some(slot) = assignment.slot {
                        positions.push((std::cmp::Reverse((ranks[src], src)), slot, pid.clone()));
                    }
                }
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
                observations.sort_by_key(|(src, _, stamp)| (*src == pid, stamp.ready, *src));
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
            positions.sort_unstable();
            let mut used = [false; 64];
            for (_, slot, pid) in positions {
                if !std::mem::replace(&mut used[slot as usize], true) {
                    rows.get_mut(&pid).unwrap().slot = Some(slot);
                }
            }
            reports.insert(key, rows);
        }
        reports
    }
    fn rebuild_all(&mut self) {
        self.merged = self.reports(None);
        let mut info: Map<&RoomKey, Vec<&RoomInfo>> = Map::new();
        for s in self.slots.values() {
            if let (Some(key), Some(row)) = (&s.room, s.info.as_deref()) {
                info.entry(key).or_default().push(row);
            }
        }
        self.descriptions = info
            .into_iter()
            .filter_map(|(k, rows)| RoomInfo::merge(rows).map(|d| (k.clone(), d)))
            .collect();
    }
    fn rebuild_description(&mut self, key: &RoomKey) {
        let rows = self
            .slots
            .values()
            .filter(|s| s.room.as_ref() == Some(key))
            .filter_map(|s| s.info.as_deref())
            .collect();
        if let Some(description) = RoomInfo::merge(rows) {
            self.descriptions.insert(key.clone(), description);
        } else {
            self.descriptions.remove(key);
        }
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
            self.rebuild_description(&k);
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
    fn presence(&self, clan: Option<&str>) -> api::Presence {
        self.project(clan, None)
    }
    fn project(
        &self,
        clan: Option<&str>,
        mut compact: Option<&mut Map<String, api::DirectoryPlayer>>,
    ) -> api::Presence {
        let reports = &self.merged;
        let scope = clan.map(|tag| self.scope_for(tag, reports));
        let mut players = Map::new();
        let mut rooms: Map<RoomKey, Vec<String>> = Map::new();
        // Keep peer observations separate from garage slots. Never guess between teams.
        let mut observed = Map::new();
        for (key, rows) in reports {
            if scope
                .as_ref()
                .is_some_and(|(_, keys)| !keys.contains_key(key))
            {
                continue;
            }
            for pid in rows.keys() {
                if self.slots.get(pid).is_some_and(|s| s.room.is_none()) {
                    observed
                        .entry(pid)
                        .and_modify(|v| *v = None)
                        .or_insert(Some(key));
                }
            }
        }

        for (pid, h) in &self.hangars {
            if scope.as_ref().is_some_and(|(ids, _)| !ids.contains(pid)) {
                continue;
            }
            let id = public_id(pid);
            if let Some(s) = self.slots.get(pid) {
                let peer = observed.get(pid).copied().flatten();
                let room = s.room.as_ref().or(peer);
                if scope.as_ref().is_some_and(|(_, rooms)| {
                    room.is_none_or(|k| !rooms.contains_key(k)) && clan != Some(h.clan.as_str())
                }) {
                    continue;
                }
                if let Some(key) = room
                    && scope
                        .as_ref()
                        .is_none_or(|(_, rooms)| rooms.contains_key(key))
                {
                    rooms.entry(key.clone()).or_default().push(id.clone());
                }
                let seen = room.and_then(|k| reports.get(k)?.get(pid));
                let fallback = !s.unselected
                    && s.cd == 0
                    && s.room
                        .as_ref()
                        .is_some_and(|k| matches!(k.kind.as_str(), "squad" | "comp7"));
                let cd = if fallback || peer.is_some() {
                    seen.and_then(|m| m.cd).unwrap_or(0)
                } else {
                    s.cd
                };
                if let Some(out) = compact.as_mut() {
                    out.insert(
                        id,
                        api::DirectoryPlayer {
                            room: room.cloned(),
                            cd,
                            rules: s.rules.clone(),
                        },
                    );
                    continue;
                }
                players.insert(
                    id,
                    api::Status {
                        at: s.at,
                        cd,
                        room: room.cloned(),
                        ready: s.ready.or_else(|| seen.and_then(|m| m.ready)),
                        setup: if cd == 0 || fallback || peer.is_some() {
                            None
                        } else {
                            s.setup.clone()
                        },
                        rules: s.rules.clone(),
                        excluded: s.excluded,
                        unselected: s.unselected
                            || seen.is_some_and(|m| m.unselected == Some(true) && cd == 0),
                        candidate: s.candidate.filter(|_| cd == 0 && !s.unselected),
                        indirect: (fallback || peer.is_some()) && cd > 0,
                    },
                );
            }
        }
        let rooms = rooms
            .into_iter()
            .map(|(key, mut members)| {
                let mut visible = Map::new();
                if let Some(report) = reports.get(&key) {
                    for (pid, row) in report {
                        let id = public_id(pid);
                        if !members.contains(&id) {
                            members.push(id.clone())
                        }
                        visible.insert(id, row.clone());
                    }
                }
                members.sort_by_key(|id| {
                    let row = visible.get(id);
                    (
                        row.is_some_and(|m| m.group.as_deref() == Some("reserve")),
                        row.and_then(|m| m.slot).unwrap_or(u8::MAX),
                    )
                });
                api::Room {
                    description: self.descriptions.get(&key).cloned(),
                    kind: key.kind,
                    id: key.id,
                    members,
                    roster: visible,
                }
            })
            .collect::<Vec<_>>();
        let revision = scope
            .as_ref()
            .map_or(self.revision, |(ids, _)| self.visible_revision(ids));
        let mut progress = Map::new();
        let mut ids = Vec::new();
        if let Some((members, _)) = scope {
            for id in members {
                let key = public_id(&id);
                if let Some(h) = self.hangars.get(&id)
                    && (compact.is_none() || Some(h.clan.as_str()) == clan)
                {
                    progress.insert(key.clone(), h.progress_changed);
                }
                ids.push(key);
            }
        }
        ids.sort();
        api::Presence {
            progress,
            events: clan
                .and_then(|tag| self.event_changes.get(tag))
                .copied()
                .unwrap_or_default(),
            revision,
            rooms,
            players,
            ids,
            now: now(),
        }
    }
}
struct DirectorySnapshot {
    stamp: u64,
    data: api::Presence,
    players: Map<String, api::DirectoryPlayer>,
    tags: std::sync::OnceLock<[String; 3]>,
}
struct App {
    directories: Mutex<Map<Option<String>, Arc<DirectorySnapshot>>>,
    db: Mutex<Store>,
    feeds: Mutex<Map<Option<String>, Weak<Channel>>>,
    key: String,
    art: art::Catalog,
    installer: installer::Installer,
}
enum Access {
    Owner,
    Installer,
}
type Shared = Arc<App>;
type Reply<T> = Result<Json<T>, Code>;
impl App {
    fn feed(&self, clan: Option<String>) -> Arc<Channel> {
        let mut feeds = self.feeds.lock().unwrap();
        if let Some(feed) = feeds.get(&clan).and_then(Weak::upgrade) {
            return feed;
        }
        feeds.retain(|_, feed| feed.strong_count() > 0);
        let feed = Arc::new(Channel::new());
        feeds.insert(clan, Arc::downgrade(&feed));
        feed
    }
    fn signal(&self, clans: Option<&HashSet<String>>) {
        self.directories.lock().unwrap().retain(|tag, _| {
            tag.as_ref()
                .is_some_and(|t| clans.is_some_and(|c| !c.contains(t)))
        });
        self.feeds.lock().unwrap().retain(|tag, weak| {
            let Some(channel) = weak.upgrade() else {
                return false;
            };
            if tag
                .as_ref()
                .is_none_or(|t| clans.is_none_or(|set| set.contains(t)))
            {
                channel.updates.send_modify(|n| *n += 1);
            }
            true
        });
    }
    fn authorize(&self, h: &HeaderMap) -> Result<Access, Code> {
        if self.key.is_empty() {
            return Err(Code::FORBIDDEN);
        }
        let token = h
            .get(header::AUTHORIZATION)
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
/// Поток команд (SSE)
/// Первый пакет соответствует /api/presence. При delta=1 возможны частичные обновления.
#[utoipa::path(get,path="/api/events",tag="Сайт",operation_id="stream_presence",
params(api::StreamQuery),
responses((status=200,description="Успешный ответ",body=String,content_type="text/event-stream")))]
async fn events(State(app): State<Shared>, Query(q): Query<api::StreamQuery>) -> impl IntoResponse {
    let clan = q.clan;
    let feed = app.feed(clan.clone());
    let mut rx = feed.updates.subscribe();
    let stream = Sse::new(async_stream::stream! {
        let incremental=q.delta.as_deref()==Some("1");
        let mut seen=0;
        let mut deadline=tokio::time::Instant::now();
        loop {
            let signal=*rx.borrow_and_update();
            let event={
                let mut state=feed.state.lock().unwrap();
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
#[utoipa::path(get,path="/api/presence",tag="Сайт",operation_id="get_presence",
params(api::ClanQuery),
responses((status=200,description="Успешный ответ",body=api::PresenceResult)))]
async fn presence(
    State(app): State<Shared>,
    Query(q): Query<api::ClanQuery>,
) -> Json<api::PresenceResult> {
    let Some(since) = q.since else {
        return Json(api::PresenceResult::Full(
            app.db.lock().unwrap().presence(q.clan.as_deref()),
        ));
    };
    // Lock order matches signal(). Never serialize or hash under the store lock.
    let cached = app.directories.lock().unwrap().get(&q.clan).cloned();
    let snapshot = cached.unwrap_or_else(|| {
        let db = app.db.lock().unwrap();
        let mut cache = app.directories.lock().unwrap();
        if let Some(snapshot) = cache.get(&q.clan) {
            snapshot.clone()
        } else {
            let mut players = Map::new();
            let mut data = db.project(q.clan.as_deref(), Some(&mut players));
            for room in &mut data.rooms {
                for m in room.roster.values_mut() {
                    m.vehicle = None;
                    m.art = None;
                    m.class = None;
                    m.level = None;
                }
            }
            let snapshot = Arc::new(DirectorySnapshot {
                stamp: data.progress.values().copied().max().unwrap_or_default(),
                data,
                players,
                tags: Default::default(),
            });
            if !snapshot.data.ids.is_empty() || q.clan.is_none() {
                if cache.len() >= 64 {
                    cache.pop_first();
                }
                cache.insert(q.clan, snapshot.clone());
            }
            snapshot
        }
    });
    let full = &snapshot.data;
    let previous = since.split('.').nth(3).and_then(|v| v.parse::<u64>().ok());
    let stamp = snapshot.stamp;
    let progress = previous.filter(|&v| v != stamp).map(|v| {
        full.progress
            .iter()
            .filter(|(_, t)| **t > v)
            .map(|(id, _)| id.clone())
            .collect()
    });
    fn tag(data: &impl Serialize) -> String {
        let bytes = serde_json::to_vec(data).expect("serializable presence");
        format!("{:x}", Sha256::digest(bytes))[..16].to_owned()
    }
    let tags = snapshot
        .tags
        .get_or_init(|| [tag(&full.ids), tag(&full.rooms), tag(&snapshot.players)]);
    let mut known = since.split('.');
    Json(api::PresenceResult::Compact(api::Directory {
        revision: full.revision,
        cursor: format!("{}.{stamp}", tags.join(".")),
        progress,
        ids: (known.next() != Some(tags[0].as_str())).then(|| full.ids.clone()),
        rooms: (known.next() != Some(tags[1].as_str())).then(|| full.rooms.clone()),
        players: (known.next() != Some(tags[2].as_str())).then(|| snapshot.players.clone()),
    }))
}
/// Ангары игроков
/// Передайте clan или all=1. При since объедините изменения по id и удалите отсутствующих в ids.
#[utoipa::path(get,path="/api/hangars",tag="Сайт",operation_id="list_hangars",
params(api::PlayersQuery),
responses((status=200,description="Успешный ответ",body=api::Players),
(status=400,description="Проверьте параметры и формат данных",body=api::Error)))]
async fn list(
    State(app): State<Shared>,
    Query(q): Query<api::PlayersQuery>,
) -> Reply<api::Players> {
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
    let mut meta = Map::new();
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
            meta.insert(
                id,
                api::Meta {
                    at: h.at,
                    timing: h.timing.clone(),
                },
            );
            continue;
        }
        let mut player = api::Player {
            content: h.content_revision,
            id,
            name: h.name.clone(),
            clan: h.clan.clone(),
            at: h.at,
            tanks: api::TankList::Brief(vec![]),
            rooms: vec![],
            timing: None,
            version: None,
        };
        if q.roster.as_deref() == Some("1") {
            players.push(player);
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
                    .then(|| api::Selection {
                        room: key.clone(),
                        cd: s.cd,
                    })
            })
            .into_iter()
            .collect::<Vec<_>>();
        player.tanks = if q.name.is_some() {
            api::TankList::Full(h.tanks.clone())
        } else {
            api::TankList::Brief(
                h.tanks
                    .iter()
                    .map(|t| {
                        let mut summary = t.summary.clone();
                        summary.filled = filled_slots(t);
                        summary
                    })
                    .collect(),
            )
        };
        player.rooms = rooms;
        player.timing = Some(h.timing.clone());
        player.version = Some(h.version.clone());
        players.push(player);
    }
    Ok(Json(api::Players {
        players,
        meta,
        ids,
        revision,
        now: now(),
    }))
}
impl Store {
    fn public_hangar(&self, id: &str) -> Result<(&String, &Hangar), Code> {
        self.hangars
            .iter()
            .find(|(k, _)| public_id(k) == id)
            .ok_or(Code::NOT_FOUND)
    }
}
fn preview_items(value: Option<&[api::Slot]>) -> Option<Vec<api::PreviewItem>> {
    value?
        .iter()
        .take(6)
        .map(|item| {
            let name = item.name.as_str();
            if !text(name, 100) {
                return None;
            }
            let icon = item.icon.as_str();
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
                variant: item
                    .variant
                    .as_deref()
                    .filter(|v| text(v, 16))
                    .map(String::from),
            })
        })
        .collect()
}

/// Оборудование, снаряжение и инструкции из ангаров для видимых вариантов состава.
/// Неизвестные пары пропускаются. Пустой список слотов отличается от отсутствующих данных.
#[utoipa::path(get,path="/api/loadouts",tag="Сайт",operation_id="get_loadouts",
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
            let Some(cd) = Some(tank.summary.vehicle.cd).filter(|cd| codes.remove(cd)) else {
                continue;
            };
            let data = tank.loadout();
            out.push(api::LoadoutPreview {
                id: id.clone(),
                cd,
                opt_devices: preview_items(data.and_then(|g| g.opt_devices.as_deref())),
                consumables: preview_items(data.and_then(|g| g.consumables.as_deref())),
                battle_boosters: preview_items(data.and_then(|g| g.battle_boosters.as_deref())),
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

/// Комплектация машины с учётом последнего выбора
#[utoipa::path(get,path="/api/tank/{id}/{cd}",tag="Сайт",operation_id="get_tank",
params(("id"=String,Path,description="Публичный id игрока"),("cd"=u64,Path,description="Код машины")),
responses((status=200,description="Успешный ответ",body=api::Tank),
(status=400,description="Проверьте параметры и формат данных",body=api::Error),
(status=404,description="Нет данных",body=api::Error)))]
async fn detail(
    State(app): State<Shared>,
    Path((id, cd)): Path<(String, u64)>,
) -> Reply<api::Tank> {
    let db = app.db.lock().unwrap();
    let (pid, h) = db.public_hangar(&id)?;
    let mut tank = h
        .tanks
        .iter()
        .find(|t| t.summary.vehicle.cd == cd)
        .cloned()
        .ok_or(Code::NOT_FOUND)?;
    if let Some(live) = db.slots.get(pid)
        && live.cd == cd
        && live.at >= h.at
        && !live.body.is_empty()
    {
        if let Some(crew) = &live.crew {
            tank.summary.crew = format!(
                "{}/{}",
                crew.iter().filter(|m| m.filled).count(),
                crew.len()
            );
            tank.details.get_or_insert_with(Default::default).crew = Some(crew.clone());
        }
        if let Some(setup) = &live.setup {
            tank.details.get_or_insert_with(Default::default).loadout = Some(setup.clone());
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
    #[serde(deserialize_with = "api::required_nullable")]
    #[schema(required = true)]
    tanks: Option<Vec<api::Tank>>,
    #[serde(default)]
    timing: api::Timing,
}
fn valid_crew(crew: Option<&[api::CrewMember]>) -> bool {
    let label = |s: &Option<String>| s.as_deref().is_none_or(|v| text(v, 100));
    let percent = |v: Option<f64>| v.is_none_or(|v| (0.0..=1000.0).contains(&v));
    crew.is_none_or(|rows| {
        rows.len() <= 8
            && rows.iter().all(|m| {
                label(&m.role)
                    && label(&m.role_user_name)
                    && percent(m.role_level)
                    && m.skills.as_ref().is_none_or(|skills| {
                        skills.len() <= 24
                            && skills
                                .iter()
                                .all(|s| label(&s.name) && label(&s.user_name) && percent(s.level))
                    })
            })
    })
}

fn valid(t: &api::Tank) -> bool {
    let v = &t.summary.vehicle;
    v.cd > 0
        && (1..=20).contains(&v.level)
        && text(&v.name, 100)
        && !v.name.trim().is_empty()
        && text(&v.r#type, 30)
        && valid_crew(t.details.as_ref().and_then(|d| d.crew.as_deref()))
        && t.summary
            .crew
            .split_once('/')
            .is_some_and(|(a, b)| a.parse::<u8>().is_ok() && b.parse::<u8>().is_ok())
        && matches!(
            v.state.as_str(),
            "ready" | "crew" | "repair" | "busy" | "locked" | "unknown"
        )
}
const UPLOAD_LIMIT: usize = 24 * 1024 * 1024;

fn log_check(
    tx: &rusqlite::Transaction,
    player: &str,
    revision: u64,
    at: u64,
    count: usize,
    timing: &api::Timing,
) -> Result<(), Code> {
    tx.execute("INSERT INTO sync_log(player,revision,at,vehicles,skipped,timing) VALUES (?1,?2,?3,?4,?5,?6)",
        rusqlite::params![player,revision,at,count,timing.skipped.unwrap_or(0),serde_json::to_string(timing).map_err(|_|Code::INTERNAL_SERVER_ERROR)?])
        .map_err(|_|Code::INTERNAL_SERVER_ERROR)?;
    tx.execute(
        "DELETE FROM sync_log WHERE player=?1 AND revision<>?2",
        rusqlite::params![player, revision],
    )
    .map_err(|_| Code::INTERNAL_SERVER_ERROR)?;
    Ok(())
}

/// Загрузить ангар или изменения
/// JSON или zlib в Base64 с типом application/x-ctm-zlib-base64. До 24 МиБ. Удаление доступно только с серверным ключом. Для изменений передайте base и removed. При конфликте базы отправьте полный снимок. tanks=null удаляет ангар.
#[utoipa::path(post,path="/v1/hangars",tag="Мод",operation_id="upload_hangar",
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
) -> Reply<api::Uploaded> {
    static WORKERS: tokio::sync::Semaphore = tokio::sync::Semaphore::const_new(2);
    let permit = WORKERS
        .acquire()
        .await
        .map_err(|_| Code::SERVICE_UNAVAILABLE)?;
    tokio::task::spawn_blocking(move || {
        let _permit = permit;
        let raw = decode_upload(&headers, &bytes, UPLOAD_LIMIT)?;
        store_upload(&app, &raw, access)
    })
    .await
    .map_err(|_| Code::INTERNAL_SERVER_ERROR)?
}

fn decode_upload<'a>(
    headers: &HeaderMap,
    bytes: &'a [u8],
    limit: usize,
) -> Result<std::borrow::Cow<'a, [u8]>, Code> {
    let ascii = headers.get(header::CONTENT_TYPE).is_some_and(|v| {
        v.as_bytes()
            .eq_ignore_ascii_case(b"application/x-ctm-zlib-base64")
    });
    if headers
        .get(header::CONTENT_ENCODING)
        .is_some_and(|h| !h.as_bytes().eq_ignore_ascii_case(b"identity"))
    {
        return Err(Code::UNSUPPORTED_MEDIA_TYPE);
    }
    if !ascii {
        return Ok(std::borrow::Cow::Borrowed(bytes));
    }
    // BigWorld truncates binary request bodies at a NUL byte.
    use base64::Engine;
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(bytes)
        .map_err(|_| Code::BAD_REQUEST)?;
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
        if size > limit {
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
    Ok(std::borrow::Cow::Owned(raw))
}

fn store_upload(app: &Shared, bytes: &[u8], access: Access) -> Reply<api::Uploaded> {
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
    let Some(mut tanks) = tanks else {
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
        db.rebuild_all();
        db.revision += 1;
        app.signal(None);
        return Ok(Json(api::Uploaded::default()));
    };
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
            app.signal(Some(&db.audience(&player)));
            return Ok(Json(api::Uploaded {
                count: Some(count),
                base: Some(revision),
            }));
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
        replaced.extend(tanks.iter().map(|t| t.summary.vehicle.cd));
        tanks.extend(
            old.tanks
                .iter()
                .filter(|t| !replaced.contains(&t.summary.vehicle.cd))
                .cloned(),
        );
    }
    if base.is_some() {
        tanks.sort_by_key(|t| t.summary.vehicle.cd);
    }
    if !text(&name, 64) || name.trim().is_empty() || !text(&clan, 32) || tanks.len() > 2000 {
        return Err(Code::BAD_REQUEST);
    }
    let mut seen = HashSet::new();

    for t in &mut tanks {
        if !valid(t) || !seen.insert(t.summary.vehicle.cd) {
            return Err(Code::BAD_REQUEST);
        }
        t.sort_skills();
        let art = &mut t.summary.vehicle.art;
        if art.as_ref().is_some_and(|code| {
            code.len() > 100
                || !code
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c))
        }) {
            *art = None;
        }
    }
    let count = tanks.len();

    let mut db = app.db.lock().unwrap();
    if db.hangars.len() >= 500 && !db.hangars.contains_key(&player) {
        return Err(Code::TOO_MANY_REQUESTS);
    }
    if base.is_some_and(|r| db.hangars.get(&player).is_none_or(|h| h.revision != r)) {
        return Err(Code::CONFLICT);
    }
    let revision = db.revision + 1;
    let h = Hangar {
        version,
        revision,
        name,
        at: now(),
        tanks,
        content_revision: revision,
        progress_changed: db
            .hangars
            .get(&player)
            .filter(|old| old.clan == clan)
            .map_or(0, |h| h.progress_changed),
        clan,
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
    let mut audience = db.audience(&player);
    if db.hangars.insert(player.clone(), h).is_none() {
        db.refresh_membership(&player, None);
    }
    audience.extend(db.audience(&player));
    app.signal(Some(&audience));
    Ok(Json(api::Uploaded {
        count: Some(count),
        base: Some(revision),
    }))
}

#[derive(Deserialize, utoipa::ToSchema)]
struct Change {
    #[serde(default)]
    visit: u64,
    #[serde(default)]
    battle: bool,
    room: RoomInput,
    player: String,
    #[serde(deserialize_with = "api::required_nullable")]
    #[schema(required = true)]
    card: Option<api::Card>,
    #[serde(default)]
    seq: u64,
}
#[derive(Deserialize, utoipa::ToSchema)]
struct TankRequest {
    room: RoomInput,
    player: String,
    /// Без кода машины возвращается текущий выбор в команде.
    cd: Option<u64>,
}

impl Live {
    fn card(&self, at: u64) -> api::PlayerCard {
        api::PlayerCard {
            cd: self.cd,
            body: self.body.clone(),
            crew: self.crew.clone(),
            age: at.saturating_sub(self.at),
            ready: self.ready,
            setup: self.setup.clone(),
            excluded: Some(self.excluded),
            snapshot: None,
        }
    }
}
fn lookup_card(
    db: &Store,
    key: &Option<RoomKey>,
    player: &str,
    requested: Option<u64>,
    at: u64,
) -> Option<api::PlayerCard> {
    if let Some(slot) = db.slots.get(player)
        && key.is_some()
        && slot.room == *key
        && at.saturating_sub(slot.at) < 25000
        && slot.cd != 0
        && requested.is_none_or(|cd| cd == slot.cd)
        && (slot.setup.is_some() || slot.crew.is_some())
    {
        return Some(slot.card(at));
    }
    if let Some(cd) = requested
        && let Some(h) = db.hangars.get(player)
        && at.saturating_sub(h.at) < 86400000
        && let Some(tank) = h.tanks.iter().find(|t| t.summary.vehicle.cd == cd)
    {
        let gear = setup(tank.loadout().cloned()).unwrap_or_default();
        return Some(api::PlayerCard {
            cd,
            body: tank.summary.vehicle.name.clone(),
            crew: tank.details.as_ref().and_then(|d| d.crew.clone()),
            setup: gear,
            snapshot: Some(true),
            age: at.saturating_sub(h.at),
            ..Default::default()
        });
    }
    None
}

fn filled_slots(tank: &api::Tank) -> Option<u8> {
    let setup = tank.loadout()?;
    Some(
        (setup.opt_devices.as_ref()?.len().min(3) + setup.consumables.as_ref()?.len().min(3)) as u8,
    )
}

fn garage_revision(h: &Hangar, rules: Option<&RoomRules>) -> String {
    use std::hash::{Hash, Hasher};
    let mut hash = std::collections::hash_map::DefaultHasher::new();
    h.content_revision.hash(&mut hash);
    rules.hash(&mut hash);
    format!("{:x}", hash.finish())
}

#[derive(Deserialize, utoipa::ToSchema)]
struct RosterQuery {
    room: RoomInput,
    /// Идентификатор игрока и последняя известная версия, пустая строка при открытии.
    players: Map<String, String>,
    /// До 16 видимых комплектаций суммарно по запрошенным игрокам.
    #[serde(default)]
    kits: Map<String, Vec<u64>>,
}

#[derive(Serialize, utoipa::ToSchema)]
struct RosterUpdate {
    version: String,
    revision: String,
    /// При совпадении version сохраните прежний прогресс, иначе замените (включая null).
    progress: Option<api::EventStatus>,
    /// Карточки по коду машины. Отсутствие запрошенного кода означает, что комплектация недоступна.
    kits: Map<u64, api::PlayerCard>,
}

/// Изменения ангаров и прогресса, а также запрошенные комплектации. Для списка клана передайте room со значением hangar.
#[utoipa::path(post,path="/v1/roster",tag="Мод",operation_id="mod_roster",
security(("modToken"=[])),request_body=RosterQuery,
responses((status=200,description="Изменившиеся участники и игроки с запрошенными комплектациями",body=std::collections::BTreeMap<String,RosterUpdate>),
(status=400,description="До 64 игроков и 16 комплектаций",body=api::Error),(status=401,description="Требуется токен мода",body=api::Error)))]
async fn mod_roster(
    State(app): State<Shared>,
    _access: Access,
    Json(q): Json<RosterQuery>,
) -> Reply<Map<String, RosterUpdate>> {
    if q.kits.values().map(Vec::len).sum::<usize>() > 16
        || q.kits
            .iter()
            .any(|(pid, codes)| !q.players.contains_key(pid) || codes.contains(&0))
        || q.players.len() > 64
        || q.players.iter().any(|(id, v)| !numeric(id) || v.len() > 64)
    {
        return Err(Code::BAD_REQUEST);
    }
    let room = q.room.into_key()?;
    let db = app.db.lock().unwrap();
    let at = now();
    let mut out = Map::new();
    for (id, known) in q.players {
        let h = db.hangars.get(&id);
        let rules = db
            .slots
            .get(&id)
            .filter(|s| room.is_some() && s.room == room && at.saturating_sub(s.at) < 25000)
            .and_then(|s| s.rules.as_ref());
        let revision = h.map(|h| garage_revision(h, rules)).unwrap_or_default();
        let version = format!("{}:{}", revision, h.map_or(0, |h| h.progress_changed));
        let changed = known != version;
        let mut kits = Map::new();
        if let Some(codes) = q.kits.get(&id) {
            for &cd in codes {
                if let Some(card) = lookup_card(&db, &room, &id, Some(cd), at) {
                    kits.insert(cd, card);
                }
            }
        }
        if changed || q.kits.contains_key(&id) {
            // A kit-only response preserves the progress already held by the client.
            let progress = h.filter(|_| changed).and_then(|h| {
                db.disk
                    .as_ref()
                    .and_then(|conn| progress::latest(conn, &h.clan, &id))
            });
            out.insert(
                id,
                RosterUpdate {
                    kits,
                    version,
                    revision,
                    progress,
                },
            );
        }
    }
    Ok(Json(out))
}

#[derive(Deserialize, utoipa::ToSchema)]
struct VehiclesRequest {
    room: RoomInput,
    player: String,
}

/// Краткий список машин игрока для панели Scaleform. Значение hangar возвращает весь ангар без ограничений комнаты. Учитывает его ограничения в этой команде. Прогресс и раскрытые комплектации возвращает /v1/roster.
#[utoipa::path(post,path="/v1/vehicles",tag="Мод",operation_id="mod_vehicles",
security(("modToken"=[])),request_body=VehiclesRequest,
responses((status=200,description="Список машин без комплектаций или null, если игрок не передал ангар",body=Option<api::Vehicles>),
(status=400,description="Некорректный игрок или команда",body=api::Error),(status=401,description="Требуется токен мода",body=api::Error)))]
async fn mod_vehicles(
    State(app): State<Shared>,
    _access: Access,
    Json(q): Json<VehiclesRequest>,
) -> Reply<Option<api::Vehicles>> {
    if !numeric(&q.player) {
        return Err(Code::BAD_REQUEST);
    }
    let room = q.room.into_key()?;
    let db = app.db.lock().unwrap();
    let at = now();
    let Some(h) = db.hangars.get(&q.player) else {
        return Ok(Json(None));
    };
    let rules = db
        .slots
        .get(&q.player)
        .filter(|s| room.is_some() && s.room == room && at.saturating_sub(s.at) < 25000)
        .and_then(|s| s.rules.as_ref());
    let mut tanks = Vec::new();
    for tank in &h.tanks {
        let v = &tank.summary.vehicle;
        if let Some(r) = rules
            && ((!r.levels.is_empty() && !r.levels.contains(&v.level))
                || (!r.slot.is_empty() && !r.slot.contains(&(v.cd as u32)))
                || r.blocked.contains(&(v.cd as u32)))
        {
            continue;
        }
        use std::hash::{Hash, Hasher};
        let mut hash = std::collections::hash_map::DefaultHasher::new();
        tank.loadout().hash(&mut hash);
        if let Some(crew) = tank.details.as_ref().and_then(|d| d.crew.as_ref()) {
            for m in crew {
                (
                    m.filled,
                    &m.role,
                    &m.role_user_name,
                    m.role_level.map(f64::to_bits),
                )
                    .hash(&mut hash);
                for skill in m.skills.iter().flatten() {
                    (&skill.name, &skill.user_name, skill.level.map(f64::to_bits)).hash(&mut hash);
                }
            }
        }
        tanks.push(api::RosterVehicle {
            kit: format!("{:x}", hash.finish()),
            vehicle: v.clone(),
            filled: filled_slots(tank),
        });
    }
    Ok(Json(Some(api::Vehicles {
        revision: garage_revision(h, rules),
        tanks,
        age: at.saturating_sub(h.at),
        restricted: rules.is_some(),
    })))
}

/// Текущий выбор игрока или конкретная машина при переданном cd.
#[utoipa::path(post,path="/v1/tank",tag="Мод",operation_id="mod_tank",
security(("modToken"=[])),request_body=TankRequest,
responses((status=200,description="Комплектация или null, возраст age в мс",body=Option<api::PlayerCard>),
(status=400,description="Некорректный игрок, команда или машина",body=api::Error),(status=401,description="Требуется токен мода",body=api::Error)))]
async fn mod_tank(
    State(app): State<Shared>,
    _access: Access,
    Json(q): Json<TankRequest>,
) -> Reply<Option<api::PlayerCard>> {
    if !numeric(&q.player) || q.cd == Some(0) {
        return Err(Code::BAD_REQUEST);
    }
    let room = q.room.into_key()?;
    Ok(Json(lookup_card(
        &app.db.lock().unwrap(),
        &room,
        &q.player,
        q.cd,
        now(),
    )))
}

/// При активной команде выбор из ангара игнорируется до выхода, начала боя или истечения 25 секунд без сигнала команды. room — объект с kind и строковым id или значение hangar. До 64 КиБ. seq возрастает. card=null означает выход. Для начала боя передайте battle, visit и seq. Ответ содержит карточки по номерам аккаунтов и при необходимости _needHangar или closed.
#[utoipa::path(post,path="/v1/sync",tag="Мод",operation_id="sync_room",
security(("modToken"=[])),request_body(content=Change,content_type="application/json"),
responses((status=200,description="Успешный ответ",body=api::SyncResult),
(status=400,description="Проверьте параметры и формат данных",body=api::Error),
(status=401,description="Требуется токен мода",body=api::Error),
(status=403,description="Запись отключена",body=api::Error),
(status=409,description="Устаревшая версия или конфликт данных",body=api::Error),
(status=413,description="Превышен размер запроса",body=api::Error),
(status=429,description="Слишком много запросов",body=api::Error)))]
async fn sync(
    State(app): State<Shared>,
    _access: Access,
    bytes: axum::body::Bytes,
) -> Reply<api::SyncResult> {
    let Change {
        visit,
        battle,
        room,
        player,
        mut card,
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
        if card.is_some() || visit == 0 || seq == 0 {
            return Err(Code::BAD_REQUEST);
        }
        let audience = db.audience(&player);
        let closed = db.finish_room(key, &player, visit, at);
        if closed {
            db.versions.insert(player, (seq, at));
            app.signal(Some(&audience));
        }
        return Ok(Json(api::SyncResult {
            closed: Some(closed),
            ..Default::default()
        }));
    }
    if let Some(key) = &room
        && db
            .finished
            .get(key)
            .is_some_and(|r| r.blocks(&player, visit, at))
    {
        // A delayed heartbeat or leave cannot recreate or remove a later room.
        return Ok(Json(api::SyncResult::default()));
    }
    let old_room = db.slots.get(&player).and_then(|s| s.room.clone());
    // A garage heartbeat cannot end a live team session or prolong its lease.
    // Only a leave, another team, battle start or expiry can replace it.
    if room.is_none()
        && old_room.is_some()
        && db
            .slots
            .get(&player)
            .is_some_and(|s| at.saturating_sub(s.at) < 25000)
    {
        return Ok(Json(api::SyncResult::default()));
    }
    let mut audience = db.audience(&player);
    let mut info_changed = false;
    let mut need_description = None;
    let changed = if let Some(card) = &mut card {
        let cd = card.cd;
        if (cd == 0 && room.is_none())
            || card.body.is_empty()
            || !text(&card.body, 2400)
            || !valid_crew(card.crew.as_deref())
        {
            return Err(Code::BAD_REQUEST);
        }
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
        if let Some(crew) = card.crew.as_mut() {
            api::sort_skills(crew);
        }
        let ready = if room.is_some() { card.ready } else { None };
        let rules = room
            .as_ref()
            .and_then(|_| card.rules.take().and_then(RoomRules::validated));
        let mut entry = Live {
            info: None,
            visit,
            unselected: cd == 0 && card.unselected == Some(true),
            candidate: card.candidate.filter(|v| {
                *v > 0
                    && cd == 0
                    && room
                        .as_ref()
                        .is_some_and(|k| matches!(k.kind.as_str(), "comp7" | "squad"))
            }),
            excluded: rules.is_some() && cd != 0 && card.excluded == Some(true),
            rules,
            room: room.clone(),
            cd,
            body: std::mem::take(&mut card.body),
            crew: card.crew.take(),
            at,
            ready,
            setup: setup(card.setup.take())?,
            roster: roster(card, &player)?,
        };
        db.order += 1;
        let previous = db.slots.get(&player).filter(|old| old.room == entry.room);
        for row in &mut entry.roster {
            let mut stamp = Observed {
                selection: db.order,
                ready: db.order,
                assignment: db.order,
            };
            if let Some(old) = previous
                && let Some(m) = old.roster.iter().find(|m| m.player == row.player)
            {
                let last = m.observed;
                if m.member.cd == row.member.cd && m.member.unselected == row.member.unselected {
                    stamp.selection = last.selection
                }
                if m.member.group == row.member.group && m.member.slot == row.member.slot {
                    stamp.assignment = last.assignment
                }
                if m.member.ready == row.member.ready {
                    stamp.ready = last.ready
                }
            }
            row.observed = stamp;
        }
        if room.is_some() {
            entry.info = previous
                .filter(|old| old.visit == visit)
                .and_then(|old| old.info.clone());
            if let Some(description) = card.description.take() {
                let row = entry.info.get_or_insert_with(Default::default);
                std::sync::Arc::make_mut(row).update(
                    description,
                    db.order,
                    card.description_version,
                );
            }
        }
        info_changed = previous.and_then(|s| s.info.as_ref()) != entry.info.as_ref();
        if card.description_version.is_some()
            && entry.info.as_ref().and_then(|i| i.version) != card.description_version
        {
            need_description = Some(true);
        }
        let changed = db.slots.get_mut(&player).is_none_or(|old| {
            old.at = at;
            *old != entry
        });
        db.slots.insert(player.clone(), entry);
        changed
    } else if db
        .slots
        .get(&player)
        .is_some_and(|v| v.room == room && (visit == 0 || v.visit == visit))
    {
        db.slots.remove(&player);
        true
    } else {
        false
    };
    if changed {
        if old_room != room || card.is_none() {
            db.refresh_membership(&player, old_room)
        } else if let Some(key) = &room {
            if info_changed {
                db.rebuild_description(key);
            }
            db.rebuild(key)
        }
    }
    let missing = card.as_ref().is_some_and(|c| c.check_hangar == Some(true))
        && !db.hangars.contains_key(&player);
    if changed {
        audience.extend(db.audience(&player));
        app.signal(Some(&audience))
    }
    if seq != 0 {
        db.versions.insert(player, (seq, at));
    }
    let mut out = api::SyncResult {
        need_hangar: missing.then_some(true),
        need_description,
        ..Default::default()
    };
    if room.is_some() && card.is_some() {
        for (pid, s) in &db.slots {
            if s.room == room {
                out.cards.insert(pid.clone(), s.card(at));
            }
        }
    }
    // Send inferred model IDs only for peers already in this client's roster.
    // Never attach an old setup or body to a different vehicle.
    if let Some(key) = &room
        && matches!(key.kind.as_str(), "comp7" | "squad")
        && let Some(local) = card.as_ref().and_then(|c| c.roster.as_ref())
        && let Some(rows) = db.merged.get(key)
    {
        for member in local {
            let pid = member.player.as_str();
            if out.cards.get(pid).is_some_and(|c| c.cd > 0) {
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
                    s.room == room
                        && s.roster
                            .iter()
                            .any(|m| m.player == pid && m.member.cd == Some(cd))
                })
                .map(|s| s.at)
                .max()
                .unwrap_or(at);
            out.cards.insert(
                pid.into(),
                api::PlayerCard {
                    cd,
                    body: "Комплектация не передана".into(),
                    ready: row.ready,
                    age: at.saturating_sub(observed),
                    ..Default::default()
                },
            );
        }
    }
    Ok(Json(out))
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
#[utoipa::path(get,path="/healthz",tag="Сервис",operation_id="health_check",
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
            #[derive(Deserialize, Default)]
            struct LocalConfig {
                url: String,
                key: String,
            }
            let data = serde_json::from_str::<LocalConfig>(config.trim_start_matches('\u{feff}'))
                .unwrap_or_default();
            if data.url == "http://127.0.0.1:8787/v1/sync" {
                data.key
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
        feeds: Mutex::default(),
        directories: Mutex::default(),
        art: art::catalog(),
    });
    progress::watch_rules(&app);
    let cleanup = app.clone();
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(Duration::from_secs(3600)).await;
            let mut db = cleanup.db.lock().unwrap();
            let at = now();
            if let Some(conn) = db.disk.as_ref() {
                match progress::expire(conn, at) {
                    Ok(0) => (),
                    Ok(_) => {
                        let stamp = db.next_event_revision();
                        for h in db.hangars.values_mut() {
                            h.progress_changed = stamp;
                        }
                        for v in db.event_changes.values_mut() {
                            *v = stamp
                        }
                        drop(db);
                        cleanup.signal(None);
                    }
                    Err(error) => eprintln!("Event cleanup failed: {error}"),
                }
            }
        }
    });
    let cleaner = app.clone();
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(Duration::from_secs(1)).await;
            if cleaner.db.lock().unwrap().prune(now()) {
                cleaner.signal(None)
            }
        }
    });
    // Compress public JSON and static files only. Keep the stream, installer
    // configuration, mod downloads and game uploads outside this middleware.
    let gzip = CompressionLayer::new().quality(CompressionLevel::Fastest);
    let public = OpenApiRouter::<Shared>::default()
        .routes(routes!(progress::list))
        .routes(routes!(list))
        .routes(routes!(presence))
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
                .routes(routes!(mod_vehicles))
                .routes(routes!(mod_roster))
                .routes(routes!(mod_tank))
                .layer(DefaultBodyLimit::max(65536)),
        )
        .merge(
            OpenApiRouter::default()
                .routes(routes!(upload))
                .layer(DefaultBodyLimit::max(UPLOAD_LIMIT)),
        )
        .split_for_parts();
    let index = std::fs::read_to_string("web/index.html")
        .map(|html| {
            let attr = |name| {
                std::env::var(name)
                    .unwrap_or_default()
                    .trim()
                    .replace('&', "&amp;")
                    .replace('"', "&quot;")
                    .replace('<', "&lt;")
                    .replace('>', "&gt;")
            };
            html.replacen(
                r#"<div id="root">"#,
                &format!(
                    r#"<div id="root" data-portal="{}" data-clan="{}">"#,
                    attr("CLAN_PORTAL_URL"),
                    attr("CLAN_DEFAULT_CLAN")
                ),
                1,
            )
        })
        .ok();
    let page = axum::routing::get(move || {
        let html = index.clone();
        async move {
            html.map(axum::response::Html)
                .ok_or(axum::http::StatusCode::NOT_FOUND)
        }
    });
    let mut routes = routes
        .layer(axum::middleware::from_fn(api::errors))
        .merge(api::docs(spec).layer(gzip.clone()))
        .merge(
            Router::new()
                .route("/", page.clone())
                .route("/index.html", page.clone())
                .fallback_service(ServeDir::new("web"))
                .layer(gzip),
        );
    if std::env::var("CLAN_DEMO").as_deref() == Ok("1") {
        routes = routes.route("/demo", page);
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
        let count = |db: &rusqlite::Connection, table: &str| {
            db.query_row(&format!("SELECT count(*) FROM {table}"), [], |r| {
                r.get::<_, usize>(0)
            })
            .unwrap()
        };
        for version in [0, 1, 9] {
            db.execute_batch(
                "INSERT INTO hangars VALUES('2',0,x'02');
                INSERT INTO sync_log VALUES('2',1,0,1,0,NULL);
                INSERT INTO event_config VALUES(1,'old');
                INSERT INTO event_progress VALUES('C','E','P','S',1,1,2,9999999999999,2,3,'{}','{}')",
            )
            .unwrap();
            Store::init_schema(&mut db).unwrap();
            assert_eq!(count(&db, "hangars"), 1);
            db.pragma_update(None, "user_version", version).unwrap();
            Store::init_schema(&mut db).unwrap();
            for table in ["hangars", "sync_log", "event_progress", "event_config"] {
                assert_eq!(count(&db, table), 0);
            }
            assert_eq!(count(&db, "other"), 1);
        }
        db.execute_batch("INSERT INTO hangars VALUES('2',0,x'02'); ALTER TABLE event_config ADD COLUMN extra TEXT").unwrap();
        Store::init_schema(&mut db).unwrap();
        assert_eq!(count(&db, "hangars"), 0);
        let mut foreign = rusqlite::Connection::open_in_memory().unwrap();
        foreign
            .execute_batch("CREATE TABLE other(id INTEGER); INSERT INTO other VALUES(1)")
            .unwrap();
        assert!(Store::init_schema(&mut foreign).is_err());
        assert_eq!(count(&foreign, "other"), 1);
    }
    #[test]
    fn expiration() {
        let mut db = Store::default();
        db.slots.insert(
            "1".into(),
            Live {
                info: None,
                visit: 0,
                candidate: None,
                unselected: false,
                rules: None,
                excluded: false,
                room: Some(RoomKey {
                    kind: "train".into(),
                    id: "1".into(),
                }),
                ready: None,
                setup: None,
                roster: vec![],
                cd: 3,
                body: "test".into(),
                crew: None,
                at: 500,
            },
        );
        assert!(!db.prune(25499));
        assert!(db.prune(25500));
        assert!(db.slots.is_empty());
    }
}

//! One notification channel per active clan, shared by its SSE readers.
use super::*;

pub(super) struct Channel {
    pub state: Mutex<Feed>,
    pub updates: watch::Sender<u64>,
}
impl Channel {
    pub fn new() -> Self {
        Self {
            state: Mutex::default(),
            updates: watch::channel(0).0,
        }
    }
}

impl Store {
    // Include both sides of mixed-clan rooms, even when only a peer reports the player.
    pub(super) fn audience(&self, player: &str) -> HashSet<String> {
        let mut tags = HashSet::new();
        let mut include = |id: &str| {
            if let Some(h) = self.hangars.get(id) {
                tags.insert(h.clan.clone());
            }
        };
        include(player);
        let own = self.slots.get(player).and_then(|s| s.room.as_ref());
        // The game can publish just the owner's slot without a roster.
        for (id, slot) in &self.slots {
            if let Some(key) = &slot.room
                && (Some(key) == own
                    || self
                        .merged
                        .get(key)
                        .is_some_and(|members| members.contains_key(player)))
            {
                include(id);
            }
        }
        for (key, rows) in &self.merged {
            if Some(key) == own || rows.contains_key(player) {
                for id in rows.keys() {
                    include(id);
                }
            }
        }
        tags
    }
}
// Only changed fields are sent. A changed Option::None must serialize as null.
struct PlayerChange<'a> {
    before: Option<&'a api::Status>,
    after: &'a api::Status,
}
impl Serialize for PlayerChange<'_> {
    fn serialize<S: serde::Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        use serde::ser::SerializeMap;
        let Some(old) = self.before else {
            return self.after.serialize(serializer);
        };
        let mut map = serializer.serialize_map(None)?;
        macro_rules! fields {
            ($($field:ident),*) => { $(if old.$field!=self.after.$field {
                map.serialize_entry(stringify!($field), &self.after.$field)?;
            })* };
        }
        fields!(
            at, cd, room, ready, setup, rules, excluded, unselected, candidate, indirect
        );
        map.end()
    }
}
#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct Delta<'a> {
    delta: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    columns: Option<&'a crate::progress::Columns>,
    #[serde(skip_serializing_if = "Map::is_empty")]
    progress: Map<&'a str, u64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    events: Option<u64>,
    now: u64,
    revision: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    ids: Option<&'a [String]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    rooms: Option<&'a [api::Room]>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    roster_edits: Vec<(usize, &'a str, &'a Member)>,
    players: Map<&'a str, Option<PlayerChange<'a>>>,
}
fn delta<'a>(old: &'a api::Presence, new: &'a api::Presence) -> Delta<'a> {
    let mut patch = Delta {
        delta: true,
        columns: (new.columns.version != old.columns.version).then_some(&new.columns),
        progress: new
            .progress
            .iter()
            .filter(|(k, v)| old.progress.get(*k) != Some(*v))
            .map(|(k, v)| (k.as_str(), *v))
            .collect(),
        events: (new.events != old.events).then_some(new.events),
        now: new.now,
        revision: new.revision,
        ids: (old.ids != new.ids).then_some(&new.ids),
        rooms: None,
        roster_edits: Vec::new(),
        players: Map::new(),
    };
    if old.rooms.len() != new.rooms.len()
        || old.rooms.iter().zip(&new.rooms).any(|(a, b)| {
            a.kind != b.kind
                || a.id != b.id
                || a.description != b.description
                || a.members != b.members
                || a.roster.keys().ne(b.roster.keys())
        })
    {
        patch.rooms = Some(&new.rooms);
    } else {
        for (i, (a, b)) in old.rooms.iter().zip(&new.rooms).enumerate() {
            for (id, m) in &b.roster {
                if a.roster.get(id) != Some(m) {
                    patch.roster_edits.push((i, id, m));
                }
            }
        }
    }
    for (id, after) in &new.players {
        let before = old.players.get(id);
        if before != Some(after) {
            patch
                .players
                .insert(id, Some(PlayerChange { before, after }));
        }
    }
    for id in old.players.keys() {
        if !new.players.contains_key(id) {
            patch.players.insert(id, None);
        }
    }
    patch
}
// One snapshot and at most one serialized patch per watched clan. A slow
// client that missed a patch receives the full current state instead.
#[derive(Default)]
pub(super) struct Feed {
    signal: Option<u64>,
    checked: u64,
    pub(super) seq: u64,
    snapshot: Option<api::Presence>,
    pub(super) full: String,
    pub(super) patch: String,
}
impl Feed {
    pub(super) fn refresh(&mut self, app: &App, clan: Option<&str>, signal: u64) {
        let at = now();
        if self.signal == Some(signal) && at.saturating_sub(self.checked) < 9000 {
            return;
        }
        let snapshot = app.db.lock().unwrap().presence(clan);
        self.signal = Some(signal);
        self.checked = at;
        if let Some(old) = &self.snapshot {
            let change = delta(old, &snapshot);
            if change.revision == old.revision
                && change.ids.is_none()
                && change.rooms.is_none()
                && change.roster_edits.is_empty()
                && change.progress.is_empty()
                && change.events.is_none()
                && change.columns.is_none()
                && change.players.is_empty()
                && at.saturating_sub(old.now) < 9000
            {
                return;
            }
            self.patch = serde_json::to_string(&change).expect("serializable presence delta");
        }
        self.seq += 1;
        self.full = serde_json::to_string(&snapshot).expect("serializable presence");
        self.snapshot = Some(snapshot);
    }
}

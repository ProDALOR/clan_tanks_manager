use super::*;
use serde_json::Value;

#[derive(Clone, Deserialize, Serialize, utoipa::ToSchema, Hash, Default)]
#[serde(rename_all = "lowercase")]
enum ColumnFormat {
    #[default]
    Auto,
    Ratio,
    Value,
    Percent,
}

#[derive(Clone, Deserialize, Serialize, utoipa::ToSchema, Hash)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Colors {
    name: String,
    neutral: String,
    empty: String,
    progress: String,
    complete: String,
    header: String,
    selected: String,
    bar: String,
    bar_complete: String,
    track: String,
}

#[derive(Clone, Deserialize, Serialize, utoipa::ToSchema, Hash)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Visibility {
    #[serde(default = "enabled")]
    roster: bool,
    #[serde(default = "enabled")]
    details: bool,
    #[serde(default = "enabled")]
    web: bool,
}
impl Default for Visibility {
    fn default() -> Self {
        Self {
            roster: true,
            details: true,
            web: true,
        }
    }
}

#[derive(Clone, Deserialize, Serialize, utoipa::ToSchema, Hash)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Column {
    #[serde(default)]
    visible: Visibility,
    #[serde(default = "enabled")]
    sortable: bool,
    #[serde(default)]
    featured: bool,
    id: String,
    #[serde(default = "default_width")]
    width: u16,
    #[serde(default = "default_size")]
    size: u8,
    #[serde(default)]
    format: ColumnFormat,
    #[serde(skip_serializing_if = "Option::is_none")]
    color: Option<String>,
    #[serde(default = "enabled")]
    bar: bool,
    #[serde(default)]
    label: String,
    #[serde(default)]
    icon: String,
}
fn default_width() -> u16 {
    64
}
fn default_size() -> u8 {
    11
}
fn enabled() -> bool {
    true
}

#[derive(Clone, Deserialize, Serialize, utoipa::ToSchema, Hash)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
pub struct Columns {
    player_width: u16,
    player_size: u8,
    header_size: u8,
    items: Vec<Column>,
    colors: Colors,
    #[serde(skip_deserializing)]
    pub version: String,
}

fn color_ok(v: &str) -> bool {
    v.len() == 7 && v.starts_with('#') && v.as_bytes()[1..].iter().all(u8::is_ascii_hexdigit)
}

impl Columns {
    fn validate(
        &mut self,
        tasks: &Map<String, Display>,
        metrics: &Map<String, MetricRule>,
    ) -> Option<()> {
        use std::hash::{Hash, Hasher};
        let c = &self.colors;
        let space = 496u32.checked_sub(self.player_width.into())?;
        if !(124..=220).contains(&self.player_width)
            || !(10..=14).contains(&self.player_size)
            || !(10..=14).contains(&self.header_size)
            || self.items.len() > 48
            || self.items.iter().filter(|c| c.featured).count() > 1
            || self.items.iter().filter(|c| c.visible.roster).count() > (space / 32) as usize
            || ![
                &c.name,
                &c.neutral,
                &c.empty,
                &c.progress,
                &c.complete,
                &c.header,
                &c.selected,
                &c.bar,
                &c.bar_complete,
                &c.track,
            ]
            .iter()
            .all(|v| color_ok(v))
        {
            return None;
        }
        let mut ids = HashSet::new();
        let mut total = 0u32;
        for col in &mut self.items {
            if !ids.insert(&col.id)
                || !(32..=372).contains(&col.width)
                || !(10..=14).contains(&col.size)
                || col.color.as_deref().is_some_and(|v| !color_ok(v))
            {
                return None;
            }
            let mut parts = col.id.split(':');
            let kind = parts.next()?;
            let (label, icon) = if let Some(metric) = metrics.get(kind) {
                if parts.next().is_some() {
                    return None;
                }
                (&metric.label, &metric.icon)
            } else {
                let task = tasks.get(kind)?;
                if let Some(identity) = parts.next()
                    && (!key(identity)
                        || parts.next()?.parse::<u8>().ok()? == 0
                        || parts.next().is_some())
                {
                    return None;
                }
                (&task.label, &task.icon)
            };
            if col.label.is_empty() {
                col.label.clone_from(label);
            }
            if col.icon.is_empty() {
                col.icon.clone_from(icon);
            }
            if !presentation_ok(&col.label, &col.icon) {
                return None;
            }
            if col.visible.roster {
                total += u32::from(col.width);
            }
        }
        // Keep a minimum hit area and distribute remaining pixels without rounding drift.
        let count = self.items.iter().filter(|c| c.visible.roster).count() as u32;
        let min = 32 * count;
        let divisor = if total == min { count } else { total - min };
        let mut used = 0;
        let mut prev = 0;
        for col in self.items.iter_mut().filter(|c| c.visible.roster) {
            used += if total == min {
                1
            } else {
                u32::from(col.width) - 32
            };
            let next = used * (space - min) / divisor;
            col.width = (32 + next - prev) as u16;
            prev = next;
        }
        let mut hash = std::collections::hash_map::DefaultHasher::new();
        self.hash(&mut hash);
        self.version = format!("{:x}", hash.finish());
        Some(())
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Mapping {
    identity: String,
    groups: String,
    state: String,
    tasks: String,
    r#type: String,
    target: String,
    current: String,
    status: String,
    repeat: String,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Display {
    label: String,
    icon: String,
    order: u16,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Rules {
    columns: Columns,
    mapping: Mapping,
    active: String,
    planned: String,
    completed: Vec<String>,
    tasks: Map<String, Display>,
    metrics: Map<String, MetricRule>,
    #[serde(default)]
    stages: Map<String, Map<String, Display>>,
}
#[derive(Deserialize, PartialEq)]
#[serde(rename_all = "lowercase")]
enum Source {
    Stats,
    Level,
    Quests,
    Group,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MetricRule {
    source: Source,
    value: String,
    goal: Option<String>,
    role: Role,
    label: String,
    icon: String,
    order: u16,
}
fn path_ok(p: &str) -> bool {
    p.len() <= 160 && p.split(['.', '|']).all(key)
}
fn presentation_ok(label: &str, icon: &str) -> bool {
    valid(label, 48)
        && matches!(
            icon,
            "flag" | "experience" | "kills" | "damage" | "task" | "coupon" | "reward"
        )
}
fn count(v: &Value, p: &str) -> Result<Option<u64>, Code> {
    field(v, p)
        .map(|v| number(v).ok_or(Code::BAD_REQUEST))
        .transpose()
}

const DEFAULT: &str = include_str!("../config/events/default.json");
impl Default for Rules {
    fn default() -> Self {
        Self::parse(DEFAULT).expect("Invalid bundled default.json")
    }
}
fn key(s: &str) -> bool {
    !s.is_empty() && s.len() <= 96 && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
}
fn field<'a>(v: &'a Value, path: &str) -> Option<&'a Value> {
    path.split('|').find_map(|candidate| {
        candidate
            .split('.')
            .try_fold(v, |v, k| v.get(k))
            .filter(|n| !n.is_null())
    })
}
fn number(v: &Value) -> Option<u64> {
    let n = v.as_f64()?;
    (n.fract() == 0. && (0.0..=1e9).contains(&n)).then_some(n as u64)
}
fn field_mut<'a>(v: &'a mut Value, path: &str) -> Option<&'a mut Value> {
    let p = path.split('|').find(|k| field(v, k).is_some())?;
    p.split('.').try_fold(v, |v, k| v.get_mut(k))
}
fn fill_missing(new: &mut Value, old: Value) {
    if let (Value::Object(n), Value::Object(o)) = (new, old) {
        for (k, v) in o {
            if let Some(item) = n.get_mut(&k).filter(|x| !x.is_null()) {
                fill_missing(item, v)
            } else {
                n.insert(k, v);
            }
        }
    }
}
// Preserve the current value when two reports use different aliases for one field.
fn merge_value(new: &mut Value, old: &Value, path: &str, monotonic: bool) -> Result<(), Code> {
    if let Some(value) = count(new, path)?
        && let Some(previous) = count(old, path)?
    {
        let value = if monotonic {
            value.max(previous)
        } else {
            value
        };
        let alias = path.split('|').find(|p| field(old, p).is_some());
        if let Some(slot) = field_mut(new, path) {
            *slot = value.into()
        }
        if let Some(alias) = alias.filter(|a| !a.contains('.')) {
            new[alias] = value.into()
        }
    }
    Ok(())
}
fn flag(item: &Value, path: &str) -> bool {
    field(item, path)
        .is_some_and(|v| v.as_bool() == Some(true) || v.as_f64().is_some_and(|n| n > 0.))
}
impl Rules {
    fn group_index(&self, raw: &Value) -> Option<usize> {
        let groups = field(raw, &self.mapping.groups)?.as_array()?;
        let find = |state: &str| {
            groups
                .iter()
                .position(|g| field(g, &self.mapping.state).and_then(Value::as_str) == Some(state))
        };
        find(&self.active)
            .or_else(|| find(&self.planned))
            .or_else(|| (!groups.is_empty()).then_some(0))
    }
    fn ids(&self, items: &[Value]) -> Vec<String> {
        let m = &self.mapping;
        let mut seen = Map::new();
        items
            .iter()
            .map(|t| {
                let kind = field(t, &m.r#type).and_then(Value::as_str).unwrap_or("");
                let raw = field(t, &m.identity).and_then(|v| match v {
                    Value::Number(n) => Some(n.to_string()),
                    Value::String(s) if key(s) => Some(s.clone()),
                    _ => None,
                });
                let id = match raw {
                    Some(k) => format!("{kind}:{k}"),
                    None => format!(
                        "{kind}:g{}",
                        field(t, &m.target).and_then(number).unwrap_or_default()
                    ),
                };
                let index = seen.entry(id.clone()).or_insert(0);
                *index += 1;
                format!("{id}:{}", *index)
            })
            .collect()
    }
    pub(super) fn merge(&self, e: &mut Progress, old: Progress) -> Result<(), Code> {
        if e.start == 0 {
            e.start = old.start
        }
        if e.end == 0 {
            e.end = old.end
        }
        if e.end > 0 && e.start >= e.end {
            return Err(Code::BAD_REQUEST);
        }
        let m = &self.mapping;
        for (new, previous, source) in [
            (&mut e.stats, old.stats, Source::Stats),
            (&mut e.level, old.level, Source::Level),
        ] {
            if let Some(old) = previous {
                if let Some(n) = new {
                    for rule in self.metrics.values().filter(|r| r.source == source) {
                        merge_value(n, &old, &rule.value, rule.role == Role::Task)?;
                    }
                    fill_missing(n, old)
                } else {
                    *new = Some(old)
                }
            }
        }
        let Some(mut raw) = old.quests else {
            return Ok(());
        };
        let Some(n) = e.quests.as_mut() else {
            e.quests = Some(raw);
            return Ok(());
        };
        let Some(i) = self.group_index(n) else {
            e.quests = Some(raw);
            return Ok(());
        };
        let Some(j) = self.group_index(&raw) else {
            return Ok(());
        };
        let g = field_mut(n, &m.groups)
            .and_then(|a| a.get_mut(i))
            .ok_or(Code::BAD_REQUEST)?;
        let mut prev = field_mut(&mut raw, &m.groups)
            .and_then(|a| a.get_mut(j))
            .ok_or(Code::BAD_REQUEST)?
            .take();
        if !g.is_object() {
            return Err(Code::BAD_REQUEST);
        }
        if field(g, &m.state).and_then(Value::as_str) == Some(&self.planned)
            && field(&prev, &m.state).and_then(Value::as_str) == Some(&self.active)
        {
            *g = prev;
            return Ok(());
        }
        if let (Some(items), Some(previous)) = (
            field_mut(g, &m.tasks).and_then(Value::as_array_mut),
            field_mut(&mut prev, &m.tasks).and_then(Value::as_array_mut),
        ) {
            let keys = self.ids(items);
            let mut older: std::collections::BTreeMap<_, _> = self
                .ids(previous)
                .into_iter()
                .zip(previous.drain(..))
                .collect();
            for (id, item) in keys.into_iter().zip(items.iter_mut()) {
                let Some(old) = older.remove(&id) else {
                    continue;
                };
                let current = count(item, &m.current)?;
                let progress = count(&old, &m.current)?;
                let finished = field(&old, &m.status)
                    .and_then(Value::as_str)
                    .is_some_and(|s| self.completed.iter().any(|k| k == s));
                if !flag(item, &m.repeat)
                    && !flag(&old, &m.repeat)
                    && (finished || current.zip(progress).is_some_and(|(new, old)| new < old))
                {
                    *item = old;
                } else {
                    merge_value(item, &old, &m.current, false)?;
                    fill_missing(item, old)
                }
            }
            items.extend(older.into_values());
        }
        for rule in self.metrics.values().filter(|r| r.source == Source::Group) {
            merge_value(g, &prev, &rule.value, rule.role == Role::Task)?;
        }
        fill_missing(g, prev);
        for rule in self.metrics.values().filter(|r| r.source == Source::Quests) {
            merge_value(n, &raw, &rule.value, rule.role == Role::Task)?;
        }
        fill_missing(n, raw);
        Ok(())
    }
}
impl Rules {
    fn parse(raw: &str) -> Option<Self> {
        let mut r: Self = serde_json::from_str(raw).ok()?;
        r.columns.validate(&r.tasks, &r.metrics)?;
        let m = &r.mapping;
        if ![
            &m.identity,
            &m.groups,
            &m.state,
            &m.tasks,
            &m.r#type,
            &m.target,
            &m.current,
            &m.status,
            &m.repeat,
        ]
        .iter()
        .all(|p| path_ok(p))
            || r.metrics.len() > 16
            || !r.metrics.iter().all(|(id, v)| {
                key(id)
                    && path_ok(&v.value)
                    && v.goal.as_deref().is_none_or(path_ok)
                    && presentation_ok(&v.label, &v.icon)
                    && (!matches!(v.role, Role::Task | Role::Repeatable) || v.goal.is_some())
            })
            || !key(&r.active)
            || !key(&r.planned)
            || r.active == r.planned
            || r.completed.is_empty()
            || !r.completed.iter().all(|s| key(s))
            || !r.stages.keys().all(|stage| valid(stage, 120))
            || !r
                .tasks
                .iter()
                .chain(r.stages.values().flatten())
                .all(|(k, t)| key(k) && presentation_ok(&t.label, &t.icon))
        {
            return None;
        }
        Some(r)
    }
    pub(super) fn score(&self, input: &ProgressUpload) -> Result<api::Score, Code> {
        let e = &input.event;
        let m = &self.mapping;
        let stage = format!("{}:{}", e.season, e.stage);
        let display_for = |kind: &str| {
            self.stages
                .get(&stage)
                .and_then(|stage| stage.get(kind))
                .or_else(|| self.tasks.get(kind))
        };
        let mut locked = input.captured / 1000 < e.start;
        let mut metrics = Vec::new();
        let mut selected = None;
        if let Some(raw) = &e.quests {
            let groups = field(raw, &m.groups)
                .and_then(Value::as_array)
                .ok_or(Code::BAD_REQUEST)?;
            let state = |g: &Value, expected: &str| {
                field(g, &m.state).and_then(Value::as_str) == Some(expected)
            };
            let group = &groups[self.group_index(raw).ok_or(Code::BAD_REQUEST)?];
            selected = Some(group);
            let planned = state(group, &self.planned);
            if planned || state(group, &self.active) {
                locked = planned
            }
            let items = match field(group, &m.tasks) {
                Some(Value::Array(items)) => items.as_slice(),
                None => &[],
                _ => return Err(Code::BAD_REQUEST),
            };
            if items.len() > 32 {
                return Err(Code::BAD_REQUEST);
            }
            for (i, (t, id)) in items.iter().zip(self.ids(items)).enumerate() {
                let kind = field(t, &m.r#type)
                    .and_then(Value::as_str)
                    .filter(|s| key(s))
                    .ok_or(Code::BAD_REQUEST)?;
                let display = display_for(kind);
                let done = field(t, &m.status)
                    .and_then(Value::as_str)
                    .is_some_and(|s| self.completed.iter().any(|k| k == s));
                let goal = count(t, &m.target)?;
                if goal == Some(0) {
                    return Err(Code::BAD_REQUEST);
                }
                let value = count(t, &m.current)?.or_else(|| (planned && !done).then_some(0));
                metrics.push(Metric {
                    role: if flag(t, &m.repeat) {
                        Role::Repeatable
                    } else {
                        Role::Task
                    },
                    order: display.map_or(u16::MAX, |d| d.order),
                    id,
                    label: display.map_or_else(|| format!("Задача {}", i + 1), |d| d.label.clone()),
                    icon: display.map_or("task", |d| &d.icon).to_owned(),
                    done,
                    percent: None,
                    value,
                    goal,
                });
            }
        }
        for (id, rule) in &self.metrics {
            let Some(source) = (match rule.source {
                Source::Level => e.level.as_ref(),
                Source::Stats => e.stats.as_ref(),
                Source::Quests => e.quests.as_ref(),
                Source::Group => selected,
            }) else {
                continue;
            };
            let Some(value) = count(source, &rule.value)? else {
                continue;
            };
            let goal = match &rule.goal {
                Some(path) => Some(
                    count(source, path)?
                        .filter(|n| *n > 0)
                        .ok_or(Code::BAD_REQUEST)?,
                ),
                None => None,
            };
            let display = self.stages.get(&stage).and_then(|stage| stage.get(id));
            metrics.push(Metric {
                id: id.clone(),
                role: rule.role,
                order: display.map_or(rule.order, |v| v.order),
                label: display.map_or(&rule.label, |v| &v.label).clone(),
                icon: display.map_or(&rule.icon, |v| &v.icon).clone(),
                percent: None,
                done: goal.is_some_and(|g| value >= g),
                value: Some(value),
                goal,
            });
        }
        if e.quests.is_some() && metrics.is_empty() {
            return Err(Code::BAD_REQUEST);
        }
        for metric in &mut metrics {
            metric.finish()
        }
        metrics.sort_by_key(|m| m.order);
        Ok(api::Score {
            name: input.name.clone(),
            at: 0,
            locked,
            metrics,
        })
    }
}

// A file stem matches a season prefix. Longest match wins.
#[derive(Clone, Default)]
pub struct Catalog(Map<String, Arc<Rules>>);
impl Catalog {
    pub(crate) fn active_columns(&self, conn: Option<&Connection>, clan: Option<&str>) -> &Columns {
        if self.0.keys().any(|key|key!="default")
            && let (Some(db),Some(tag))=(conn,clan)
            && let Ok(mut stmt)=db.prepare_cached("SELECT season FROM event_progress WHERE clan=?1 ORDER BY starts DESC,stage DESC,event DESC LIMIT 1")
            && let Ok(season)=stmt.query_row([tag],|row|row.get::<_,String>(0)) {
            return self.columns(&season);
        }
        self.columns("")
    }
    pub(crate) fn columns(&self, season: &str) -> &Columns {
        &self.get(season).columns
    }

    fn profile(&self, season: &str) -> &str {
        self.0
            .keys()
            .filter(|k| k.as_str() != "default" && season.starts_with(k.as_str()))
            .max_by_key(|s| s.len())
            .map_or("default", String::as_str)
    }
    pub(super) fn get(&self, season: &str) -> &Rules {
        static FALLBACK: std::sync::OnceLock<Rules> = std::sync::OnceLock::new();
        self.0
            .get(self.profile(season))
            .map_or_else(|| FALLBACK.get_or_init(Rules::default), Arc::as_ref)
    }
}
fn scoring_rules(raw: &str) -> Option<Value> {
    let mut v: Value = serde_json::from_str(raw).ok()?;
    v.as_object_mut()?.remove("columns");
    Some(v)
}
fn install(app: &Shared, key: &str, raw: &str, previous: Option<&String>) -> Result<bool, String> {
    let rules = Rules::parse(raw).ok_or("invalid rules")?;
    let (mut catalog, clock) = {
        let db = app.db.lock().unwrap();
        (db.rules.clone(), db.event_clock)
    };
    let layout_only = catalog.0.contains_key(key)
        && previous.is_some_and(|old| scoring_rules(old) == scoring_rules(raw));
    catalog.0.insert(key.to_owned(), Arc::new(rules));
    let mut changes = Vec::new();
    let mut clans = HashSet::new();
    let mut cursor = 0i64;
    let run = || -> rusqlite::Result<bool> {
        if !layout_only {
            loop {
                let batch = {
                    let db = app.db.lock().unwrap();
                    let conn = db.disk.as_ref().ok_or(rusqlite::Error::InvalidQuery)?;
                    let mut stmt = conn.prepare_cached(
                        "SELECT rowid,season,payload,data FROM event_progress
                    WHERE rowid>?1 AND instr(season,?2)=1 ORDER BY rowid LIMIT 32",
                    )?;
                    let prefix = if key == "default" { "" } else { key };
                    stmt.query_map(params![cursor, prefix], |r| {
                        Ok((
                            r.get::<_, i64>(0)?,
                            r.get::<_, String>(1)?,
                            r.get::<_, String>(2)?,
                            r.get::<_, String>(3)?,
                        ))
                    })?
                    .collect::<Result<Vec<_>, _>>()?
                };
                if batch.is_empty() {
                    break;
                }
                for (row, season, payload, old) in batch {
                    cursor = row;
                    if catalog.profile(&season) != key {
                        continue;
                    }
                    let input: ProgressUpload = serde_json::from_str(&payload)
                        .map_err(|_| rusqlite::Error::InvalidQuery)?;
                    let score = catalog
                        .get(&season)
                        .score(&input)
                        .map_err(|_| rusqlite::Error::InvalidQuery)?;
                    let data =
                        serde_json::to_string(&score).map_err(|_| rusqlite::Error::InvalidQuery)?;
                    if old == data {
                        continue;
                    }
                    let old: api::Score =
                        serde_json::from_str(&old).map_err(|_| rusqlite::Error::InvalidQuery)?;
                    if old.metrics.iter().any(|a| {
                        a.value.is_some()
                            && (a.id.contains(':')
                                || catalog.get(&season).metrics.contains_key(&a.id))
                            && !score
                                .metrics
                                .iter()
                                .any(|b| a.id == b.id && (b.value.is_some() || b.done))
                    }) {
                        return Err(rusqlite::Error::InvalidQuery);
                    }
                    changes.push((row, input.clan, data));
                }
            }
        }
        let mut db = app.db.lock().unwrap();
        if !layout_only && db.event_clock != clock {
            return Ok(false);
        }
        let stamp = db.next_event_revision();
        let tx = db
            .disk
            .as_mut()
            .ok_or(rusqlite::Error::InvalidQuery)?
            .transaction()?;
        {
            let mut save =
                tx.prepare("UPDATE event_progress SET data=?2,revision=?3 WHERE rowid=?1")?;
            for (row, clan, data) in changes {
                save.execute(params![row, data, stamp])?;
                clans.insert(clan);
            }
        }
        let mut affected = HashSet::new();
        {
            let mut stmt = tx.prepare_cached("SELECT DISTINCT clan,season FROM event_progress")?;
            let mut rows = stmt.query([])?;
            while let Some(row) = rows.next()? {
                if catalog.profile(&row.get::<_, String>(1)?) == key {
                    affected.insert(row.get::<_, String>(0)?);
                }
            }
        }
        tx.execute(
            "INSERT OR REPLACE INTO event_config VALUES(?,?)",
            params![key, raw],
        )?;
        tx.commit()?;
        db.rules = catalog;
        for clan in affected {
            db.event_changes.insert(clan, stamp);
        }
        for clan in &clans {
            db.mark_progress(clan, None, stamp)
        }
        drop(db);
        app.signal(None);
        Ok(true)
    };
    run().map_err(|e| e.to_string())
}
pub fn watch_rules(app: &Shared) {
    let folder = std::env::var_os("CLAN_EVENTS_DIR")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| "config/events".into());
    let mut previous = Map::new();
    {
        let mut db = app.db.lock().unwrap();
        if let Some(conn) = db.disk.as_ref()
            && let Ok(mut stmt) = conn.prepare("SELECT id,rules FROM event_config")
            && let Ok(rows) =
                stmt.query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?)))
        {
            previous.extend(rows.flatten());
        }
        for (k, v) in &previous {
            if let Some(r) = Rules::parse(v) {
                db.rules.0.insert(k.clone(), Arc::new(r));
            }
        }
    }
    let weak = Arc::downgrade(app);
    let mut stamps = Map::new();
    let mut check = move || {
        let Some(app) = weak.upgrade() else {
            return false;
        };
        let Ok(entries) = std::fs::read_dir(&folder) else {
            return true;
        };
        for entry in entries.flatten() {
            let file = entry.path();
            let Some(name) = file.file_stem().and_then(|s| s.to_str()).filter(|s| key(s)) else {
                continue;
            };
            if file.extension().is_none_or(|v| v != "json") {
                continue;
            }
            let Ok(meta) = entry.metadata() else { continue };
            let stamp = (meta.modified().ok(), meta.len());
            if !meta.is_file() || meta.len() > 65536 || stamps.get(name) == Some(&stamp) {
                continue;
            }
            let Ok(raw) = std::fs::read_to_string(&file) else {
                continue;
            };
            if previous.get(name) != Some(&raw) {
                match install(&app, name, &raw, previous.get(name)) {
                    Ok(true) => {
                        previous.insert(name.to_string(), raw);
                    }
                    Ok(false) => continue,
                    Err(e) => eprintln!("Ignoring event profile {name}: {e}"),
                }
            }
            stamps.insert(name.to_string(), stamp);
        }
        true
    };
    check();
    std::thread::spawn(move || {
        loop {
            std::thread::sleep(Duration::from_secs(10));
            if !check() {
                break;
            }
        }
    });
}

#[cfg(test)]
mod column_tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn layout_is_bounded_and_validated() {
        let mut profile: Value = serde_json::from_str(DEFAULT).unwrap();
        for n in 0..=10 {
            profile["columns"]["items"] = Value::Array(
                (1..=n)
                    .map(|i| json!({"id":format!("GAIN_EXP_PROGRESSIVE:12:{i}"),"width":32}))
                    .collect(),
            );
            let layout = Rules::parse(&profile.to_string()).unwrap().columns;
            assert_eq!(layout.items.len(), n);
            if n > 0 {
                assert!(layout.items.iter().all(|c| c.width >= 32));
                assert_eq!(
                    layout.items.iter().map(|c| c.width).sum::<u16>() + layout.player_width,
                    496
                );
            }
        }
        for invalid in [
            json!([{"id":"unknown"}]),
            json!([{"id":"rewards"},{"id":"rewards"}]),
            json!([{"id":"coupons","color":"#zzz"}]),
            json!([{"id":"coupons","format":"unknown"}]),
            json!([{"id":"coupons","size":9}]),
            json!([{"id":"coupons","width":31}]),
            json!([{"id":"GAIN_EXP_PROGRESSIVE:bad"}]),
        ] {
            profile["columns"]["items"] = invalid;
            assert!(Rules::parse(&profile.to_string()).is_none());
        }
    }
}

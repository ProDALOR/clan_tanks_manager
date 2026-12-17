use super::*;
use serde_json::Value;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Mapping {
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
    mapping: Mapping,
    active: String,
    planned: String,
    completed: Vec<String>,
    tasks: Map<String, Display>,
    metrics: Map<String, MetricRule>,
    #[serde(default)]
    stages: Map<String, Map<String, Display>>,
}
#[derive(Deserialize)]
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

const DEFAULT: &str = include_str!("../config/events.json");
impl Default for Rules {
    fn default() -> Self {
        Self::parse(DEFAULT).expect("Invalid bundled events.json")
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
impl Rules {
    fn parse(raw: &str) -> Option<Self> {
        let r: Self = serde_json::from_str(raw).ok()?;
        let m = &r.mapping;
        if ![
            &m.groups, &m.state, &m.tasks, &m.r#type, &m.target, &m.current, &m.status, &m.repeat,
        ]
        .iter()
        .all(|p| path_ok(p))
            || r.metrics.len() > 16
            || r.metrics
                .values()
                .filter(|v| v.role == Role::Summary)
                .count()
                > 1
            || !r.metrics.iter().all(|(id, v)| {
                key(id)
                    && path_ok(&v.value)
                    && v.goal.as_deref().is_none_or(path_ok)
                    && presentation_ok(&v.label, &v.icon)
                    && (v.role != Role::Task || v.goal.is_some())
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
        let display_for = |kind: &str| {
            self.stages
                .get(&e.stage)
                .and_then(|stage| stage.get(kind))
                .or_else(|| self.tasks.get(kind))
        };
        let mut locked = e.locked;
        let mut metrics = Vec::new();
        let mut selected = None;
        if let Some(raw) = &e.quests {
            let groups = field(raw, &m.groups)
                .and_then(Value::as_array)
                .ok_or(Code::BAD_REQUEST)?;
            let state = |g: &Value, expected: &str| {
                field(g, &m.state).and_then(Value::as_str) == Some(expected)
            };
            let group = groups
                .iter()
                .find(|g| state(g, &self.active))
                .or_else(|| groups.iter().find(|g| state(g, &self.planned)))
                .or(groups.first())
                .ok_or(Code::BAD_REQUEST)?;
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
            for (i, t) in items.iter().enumerate() {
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
                    role: Role::Task,
                    order: display.map_or(u16::MAX, |d| d.order),
                    id: kind.to_owned(),
                    label: display.map_or_else(|| format!("Задача {}", i + 1), |d| d.label.clone()),
                    icon: display.map_or("task", |d| &d.icon).to_owned(),
                    done,
                    repeat: field(t, &m.repeat).is_some_and(|v| {
                        v.as_bool() == Some(true) || v.as_f64().is_some_and(|f| f > 0.)
                    }),
                    value,
                    goal,
                });
            }
        }
        let level = e
            .level
            .as_ref()
            .map(serde_json::to_value)
            .transpose()
            .map_err(|_| Code::BAD_REQUEST)?;
        for (id, rule) in &self.metrics {
            let Some(source) = (match rule.source {
                Source::Level => level.as_ref(),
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
            let display = self.stages.get(&e.stage).and_then(|stage| stage.get(id));
            metrics.push(Metric {
                id: id.clone(),
                role: rule.role,
                order: display.map_or(rule.order, |v| v.order),
                label: display.map_or(&rule.label, |v| &v.label).clone(),
                icon: display.map_or(&rule.icon, |v| &v.icon).clone(),
                repeat: false,
                done: goal.is_some_and(|g| value >= g),
                value: Some(value),
                goal,
            });
        }
        if e.quests.is_some() && metrics.is_empty() {
            return Err(Code::BAD_REQUEST);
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

pub(super) fn lost_counters(old: &api::Score, new: &api::Score) -> bool {
    if old.metrics.iter().any(|m| m.role == Role::Task)
        && !new.metrics.iter().any(|m| m.role == Role::Task)
    {
        return true;
    }
    old.metrics.iter().any(|a| {
        a.value.is_some()
            && new
                .metrics
                .iter()
                .any(|b| a.role == b.role && a.id == b.id && b.value.is_none() && !b.done)
    })
}

// Rebuild projections only when the rules change. Leave the original capture time intact.
fn install(store: &mut Store, raw: &str) -> Result<(), String> {
    let rules = Rules::parse(raw).ok_or("invalid rules")?;
    let conn = store.disk.as_mut().ok_or("storage unavailable")?;
    let mut update = || -> rusqlite::Result<()> {
        let tx = conn.transaction()?;
        {
            let mut query = tx.prepare("SELECT clan,event,player,payload,data FROM event_snapshots JOIN event_progress USING(clan,event,player)")?;
            let mut rows = query.query([])?;
            let mut save = tx.prepare(
                "UPDATE event_progress SET data=?4 WHERE clan=?1 AND event=?2 AND player=?3",
            )?;
            while let Some(row) = rows.next()? {
                let input: ProgressUpload = serde_json::from_str(&row.get::<_, String>(3)?)
                    .map_err(|_| rusqlite::Error::InvalidQuery)?;
                let score = rules
                    .score(&input)
                    .map_err(|_| rusqlite::Error::InvalidQuery)?;
                let data =
                    serde_json::to_string(&score).map_err(|_| rusqlite::Error::InvalidQuery)?;
                let old: String = row.get(4)?;
                if old == data {
                    continue;
                }
                let old: api::Score =
                    serde_json::from_str(&old).map_err(|_| rusqlite::Error::InvalidQuery)?;
                if lost_counters(&old, &score) {
                    return Err(rusqlite::Error::InvalidQuery);
                }
                save.execute(params![
                    row.get::<_, String>(0)?,
                    row.get::<_, String>(1)?,
                    row.get::<_, String>(2)?,
                    data
                ])?;
            }
        }
        tx.execute(
            "INSERT OR REPLACE INTO event_config(id,rules) VALUES(1,?)",
            [raw],
        )?;
        tx.commit()
    };
    update().map_err(|e| format!("cannot reprocess snapshots ({e})"))?;
    store.rules = rules;
    store.rules_revision = public_id(raw);
    let at = now();
    for h in store.hangars.values_mut() {
        h.progress_changed = at.max(h.progress_changed + 1)
    }
    Ok(())
}

pub fn watch_rules(app: &Shared) {
    let path = std::env::var_os("CLAN_EVENTS_FILE")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| "config/events.json".into());
    let mut previous = String::new();
    {
        let mut store = app.db.lock().unwrap();
        if let Some(raw) = store.disk.as_ref().and_then(|db| {
            db.query_row("SELECT rules FROM event_config WHERE id=1", [], |row| {
                row.get::<_, String>(0)
            })
            .ok()
        }) && let Some(rules) = Rules::parse(&raw)
        {
            store.rules = rules;
            store.rules_revision = public_id(&raw);
            previous = raw;
        }
    }
    let weak = Arc::downgrade(app);
    let mut stamp = None;
    let mut check = move || {
        let Some(app) = weak.upgrade() else {
            return false;
        };
        let meta = std::fs::metadata(&path).ok();
        let current = meta
            .as_ref()
            .and_then(|m| Some((m.modified().ok()?, m.len())));
        if stamp.is_some() && stamp == current {
            return true;
        }
        stamp = current;
        let raw = match meta {
            Some(m) if m.len() <= 65536 => match std::fs::read_to_string(&path) {
                Ok(raw) => raw,
                Err(_) => {
                    stamp = None;
                    return true;
                }
            },
            _ if previous.is_empty() => DEFAULT.to_owned(),
            _ => return true,
        };
        if raw != previous {
            if let Err(e) = install(&mut app.db.lock().unwrap(), &raw) {
                eprintln!("Ignoring events config: {e}")
            }
            previous = raw;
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
mod tests {
    use super::*;
    #[test]
    fn metrics_without_tasks() {
        let mut config: Value = serde_json::from_str(DEFAULT).unwrap();
        config["metrics"]["points"] = serde_json::json!({"source":"group","value":"points","goal":"limit","role":"summary","order":1,"label":"Points","icon":"reward"});
        config["metrics"].as_object_mut().unwrap().remove("rewards");
        let rules = Rules::parse(&config.to_string()).unwrap();
        let input:ProgressUpload=serde_json::from_value(serde_json::json!({
            "clan":"XX","name":"One","event":{"title":"Cup","season":"S","stage":"S:1","dates":"","locked":false,
            "stats":{"coupon_balance":0},"quests":{"quest_set":[{"status":"ACTIVE","points":10,"limit":10}]}}
        })).unwrap();
        let score = rules.score(&input).unwrap();
        assert_eq!(score.metrics.len(), 2);
        let points = score.metrics.iter().find(|m| m.id == "points").unwrap();
        assert!(points.done && points.role == Role::Summary);
        let balance = score
            .metrics
            .iter()
            .find(|m| m.role == Role::Counter)
            .unwrap();
        assert_eq!(
            (balance.value, balance.goal, balance.done),
            (Some(0), None, false)
        );
    }
    #[test]
    fn rollback_and_expiration() {
        let conn = Connection::open_in_memory().unwrap();
        init(&conn).unwrap();
        let payload = serde_json::json!({"clan":"XX","name":"One","event":{
            "title":"Test","season":"S","stage":"S:1","dates":"","locked":false,
            "quests":{"quest_set":[{"status":"ACTIVE","tasks":[
                {"condition_type":"GAIN_WINS_PROGRESSIVE","progress":{"current_value":4},"target_value":8}
            ]}]}
        }});
        let mut store = Store {
            disk: Some(conn),
            ..Default::default()
        };
        let input: ProgressUpload = serde_json::from_value(payload.clone()).unwrap();
        let data = serde_json::to_string(&store.rules.score(&input).unwrap()).unwrap();
        let conn = store.disk.as_ref().unwrap();
        conn.execute(
            "INSERT INTO event_progress VALUES('XX','E','P','Test','S','',123,?)",
            [&data],
        )
        .unwrap();
        conn.execute(
            "INSERT INTO event_snapshots VALUES('XX','E','P',?)",
            [payload.to_string()],
        )
        .unwrap();
        install(&mut store, DEFAULT).unwrap();
        assert!(
            install(
                &mut store,
                &DEFAULT.replace("progress.current_value", "progress.missing")
            )
            .is_err()
        );
        assert!(install(&mut store, &DEFAULT.replace("flag", "invalid")).is_err());
        let conn = store.disk.as_ref().unwrap();
        assert_eq!(
            conn.query_row("SELECT data FROM event_progress", [], |r| r
                .get::<_, String>(0))
                .unwrap(),
            data
        );
        assert_eq!(expire(conn, RETENTION + 123).unwrap(), 1);
        assert_eq!(
            conn.query_row("SELECT count(*) FROM event_snapshots", [], |r| r
                .get::<_, u64>(0))
                .unwrap(),
            0
        );
    }
}

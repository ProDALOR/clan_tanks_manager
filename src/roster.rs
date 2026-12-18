use super::*;
impl Live {
    pub(super) fn card(&self, at: u64) -> api::PlayerCard {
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
        && at.saturating_sub(slot.at) < LIVE_MS
        && slot.cd != 0
        && requested.is_none_or(|cd| cd == slot.cd)
        && (slot.setup.is_some() || slot.crew.is_some())
    {
        return Some(slot.card(at));
    }
    if let Some(cd) = requested
        && let Some(h) = db.hangars.get(player)
        && at.saturating_sub(h.at) < HANGAR_MS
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

pub(super) fn filled_slots(tank: &api::Tank) -> Option<u8> {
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
pub(super) struct RosterQuery {
    room: RoomInput,
    /// Идентификатор игрока и последняя известная версия, пустая строка при открытии.
    #[serde(default)]
    players: Map<String, String>,
    /// До четырёх списков техники. Не требует запроса прогресса.
    #[serde(default)]
    vehicles: Vec<String>,
    /// Игрок и код машины. null запрашивает текущий выбор.
    #[serde(default)]
    cards: Map<String, Option<u64>>,
    /// До 16 видимых комплектаций суммарно по запрошенным игрокам.
    #[serde(default)]
    kits: Map<String, Vec<u64>>,
}

#[derive(Serialize, utoipa::ToSchema)]
pub(super) struct RosterUpdate {
    #[serde(skip_serializing_if = "Option::is_none")]
    vehicles: Option<api::Vehicles>,
    #[serde(skip_serializing_if = "Option::is_none")]
    card: Option<api::PlayerCard>,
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
pub(super) async fn mod_roster(
    State(app): State<Shared>,
    _access: Access,
    Json(q): Json<RosterQuery>,
) -> Reply<Map<String, RosterUpdate>> {
    let mut ids: HashSet<_> = q
        .players
        .keys()
        .chain(q.vehicles.iter())
        .chain(q.cards.keys())
        .collect();
    if ids.len() > 64
        || ids.iter().any(|id| !numeric(id))
        || q.players.values().any(|v| v.len() > 64)
        || q.vehicles.len() > 4
        || q.cards.len() + q.kits.values().map(Vec::len).sum::<usize>() > 16
        || q.cards.values().any(|c| *c == Some(0))
        || q.kits
            .iter()
            .any(|(id, codes)| !q.players.contains_key(id) || codes.contains(&0))
    {
        return Err(Code::BAD_REQUEST);
    }
    let room = q.room.into_key()?;
    let db = app.db.lock().unwrap();
    let at = now();
    let mut out = Map::new();
    let mut changed_ids = Vec::new();
    for id in ids.drain() {
        let h = db.hangars.get(id);
        let personal = db
            .slots
            .get(id)
            .filter(|s| room.is_some() && s.room == room && at.saturating_sub(s.at) < LIVE_MS)
            .and_then(|s| s.rules.as_ref());
        let rules = db.effective_rules(room.as_ref(), personal);
        let revision = h
            .map(|h| garage_revision(h, rules.as_ref()))
            .unwrap_or_default();
        let version = format!("{}:{}", revision, h.map_or(0, |h| h.progress_changed));
        let changed = q.players.get(id).is_some_and(|known| known != &version);
        if !changed
            && !q.kits.contains_key(id)
            && !q.cards.contains_key(id)
            && !q.vehicles.contains(id)
        {
            continue;
        }
        if changed {
            changed_ids.push(id.as_str())
        }
        let kits = q
            .kits
            .get(id)
            .into_iter()
            .flatten()
            .filter_map(|&cd| lookup_card(&db, &room, id, Some(cd), at).map(|c| (cd, c)))
            .collect();
        let card = q
            .cards
            .get(id)
            .and_then(|&cd| lookup_card(&db, &room, id, cd, at));
        let vehicles = h
            .filter(|_| q.vehicles.contains(id))
            .map(|h| vehicles(h, rules.as_ref(), at));
        out.insert(
            id.clone(),
            RosterUpdate {
                version,
                revision,
                kits,
                card,
                vehicles,
                progress: None,
            },
        );
    }
    for (id, event) in progress::latest_batch(&db, changed_ids)? {
        out.get_mut(id).unwrap().progress = Some(event);
    }
    Ok(Json(out))
}

impl Store {
    pub(super) fn effective_rules(
        &self,
        room: Option<&RoomKey>,
        personal: Option<&RoomRules>,
    ) -> Option<RoomRules> {
        let mut rules = personal.cloned();
        if let Some(key) = room
            && let Some(level) = self.descriptions.get(key).and_then(|d| d.level)
            && (matches!(key.kind.as_str(), "special" | "fort")
                || (matches!(key.kind.as_str(), "train" | "comp7")
                    && rules.as_ref().is_none_or(|r| r.levels.is_empty())))
        {
            rules.get_or_insert_with(Default::default).levels = vec![level];
        }
        rules
    }
}
fn kit_hash(tank: &api::Tank) -> String {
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
    format!("{:x}", hash.finish())
}
fn vehicles(h: &Hangar, rules: Option<&RoomRules>, at: u64) -> api::Vehicles {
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
        tanks.push(api::RosterVehicle {
            kit: tank.kit.get_or_init(|| kit_hash(tank)).clone(),
            vehicle: v.clone(),
            filled: filled_slots(tank),
        });
    }
    api::Vehicles {
        revision: garage_revision(h, rules),
        tanks,
        age: at.saturating_sub(h.at),
        restricted: rules.is_some(),
    }
}
